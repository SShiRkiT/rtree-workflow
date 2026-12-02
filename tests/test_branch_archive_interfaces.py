"""Check archive interfaces without substituting a fake archive core."""

import importlib.util
import inspect
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import patch

import rtree_workflow
from rtree_workflow import cli, engine, mcp_server
from rtree_workflow.models import WorkflowError

_CORE_AVAILABLE = bool(importlib.util.find_spec(
    "rtree_workflow.branch_archive",
))
_BRANCH = "feat/example"
_REASON = "方案已由 ADR-0009 替代"
_TOKEN = "a" * 64
_REF = f"refs/tags/archive/abandoned/{_BRANCH}/{'b' * 40}"
_OPTIONS = {
    "branch": _BRANCH,
    "reason": _REASON,
    "confirmed": True,
    "superseded_by": "ADR-0009",
    "confirm_token": _TOKEN,
}


def _rpc(arguments: dict[str, Any]) -> dict[str, Any]:
    request = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "rtree_abandon_branch", "arguments": arguments},
    }
    sink = io.BytesIO()
    mcp_server.serve(
        io.BytesIO((json.dumps(request) + "\n").encode("utf-8")), sink,
    )
    return json.loads(sink.getvalue())


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *arguments], check=True,
        capture_output=True, encoding="utf-8",
    )
    return result.stdout.strip()


def _repository(root: Path) -> str:
    _git(root, "init", "-b", "rtree-workflow")
    _git(root, "config", "user.name", "Interface test")
    _git(root, "config", "user.email", "interface@example.invalid")
    _git(root, "commit", "--allow-empty", "-m", "base")
    return _git(root, "rev-parse", "HEAD")


class AbandonInterfaceTests(unittest.TestCase):
    """Verify transport contracts; mocked receipts test forwarding only."""

    def test_cli_preview_and_confirmation_forward_all_arguments(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cases = [
                ([], {
                    "branch": _BRANCH, "reason": _REASON,
                    "confirmed": False, "superseded_by": None,
                    "confirm_token": None,
                }),
                (["--confirmed"], {
                    "branch": _BRANCH, "reason": _REASON,
                    "confirmed": True, "superseded_by": None,
                    "confirm_token": None,
                }),
                (["--confirmed", "--superseded-by", "ADR-0009",
                  "--confirm-token", _TOKEN], _OPTIONS),
            ]
            receipt = {"ok": False, "error": "adapter boundary only"}
            for flags, expected in cases:
                with self.subTest(flags=flags):
                    output = io.StringIO()
                    with patch.object(
                        engine, "abandon_branch", return_value=receipt,
                    ) as operation, redirect_stdout(output):
                        code = cli.main([
                            "abandon-branch", directory, "--branch", _BRANCH,
                            "--reason", _REASON, *flags, "--json",
                        ])
                    operation.assert_called_once_with(directory, **expected)
                    self.assertEqual(code, 1)
                    self.assertEqual(json.loads(output.getvalue()), receipt)

    def test_cli_defaults_and_required_options(self) -> None:
        parser = cli._parser()
        parsed = parser.parse_args([
            "abandon-branch", "--branch", _BRANCH, "--reason", _REASON,
        ])
        self.assertEqual(parsed.path, ".")
        self.assertFalse(parsed.confirmed)
        for arguments in (
            ["abandon-branch", "--reason", _REASON],
            ["abandon-branch", "--branch", _BRANCH],
            ["abandon-branch", "--branch", _BRANCH, "--reason", _REASON,
             "--dry-run"],
        ):
            with self.subTest(arguments=arguments), ExitStack() as stack:
                stack.enter_context(redirect_stderr(io.StringIO()))
                stack.enter_context(self.assertRaises(SystemExit))
                parser.parse_args(arguments)

    def test_mcp_schema_contains_exact_six_typed_parameters(self) -> None:
        tool = mcp_server._TOOLS["rtree_abandon_branch"]
        schema = tool.schema("rtree_abandon_branch")["inputSchema"]
        self.assertEqual(schema["properties"], {
            key: {"type": "boolean" if key == "confirmed" else "string"}
            for key in ("path", "branch", "reason", "confirmed",
                        "superseded_by", "confirm_token")
        })
        self.assertEqual(schema["required"], ["path", "branch", "reason"])
        self.assertIs(schema["additionalProperties"], False)
        self.assertEqual(len(mcp_server._TOOLS), 10)
        expected = {
            "root", "branch", "reason", "confirmed", "superseded_by",
            "confirm_token",
        }
        operations = (engine.abandon_branch, rtree_workflow.abandon_branch)
        for operation in operations:
            parameters = inspect.signature(operation).parameters
            self.assertEqual(set(parameters), expected)

    def test_mcp_preview_and_explicit_options_preserve_receipt(self) -> None:
        receipt = {"ok": False, "error": "adapter boundary only", "plan": {}}
        with tempfile.TemporaryDirectory() as directory:
            for options in (
                {"branch": _BRANCH, "reason": _REASON},
                {"branch": _BRANCH, "reason": _REASON, "confirmed": False},
                {"branch": _BRANCH, "reason": _REASON, "confirmed": True},
                _OPTIONS,
            ):
                with self.subTest(options=options):
                    with patch.object(
                        engine, "abandon_branch", return_value=receipt,
                    ) as operation:
                        reply = _rpc({"path": directory, **options})["result"]
                    expected = {
                        "confirmed": False, "superseded_by": None,
                        "confirm_token": None, **options,
                    }
                    operation.assert_called_once_with(directory, **expected)
                    self.assertEqual(reply["structuredContent"], receipt)
                    text = json.loads(reply["content"][0]["text"])
                    self.assertEqual(text, receipt)
                    self.assertTrue(reply["isError"])

    def test_mcp_rejects_missing_blank_type_and_extra_arguments(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = {"path": directory, **_OPTIONS}
            cases: list[tuple[dict[str, Any], str]] = []
            for key in ("path", "branch", "reason"):
                missing = {
                    name: value for name, value in base.items() if name != key
                }
                cases.append((missing, f"arguments.{key} is required"))
            strings = (
                "path", "branch", "reason", "superseded_by", "confirm_token",
            )
            for key in strings:
                for value in ("", "  "):
                    cases.append((
                        {**base, key: value}, f"{key} cannot be empty",
                    ))
                for value in (None, 1, True, [], {}):
                    cases.append((
                        {**base, key: value}, f"{key} must be a string",
                    ))
            for value in (None, 0, 1, "false", "true", [], {}):
                cases.append((
                    {**base, "confirmed": value}, "confirmed must be boolean",
                ))
            cases.append((
                {**base, "dry_run": True}, "Unknown argument: dry_run",
            ))
            for arguments, message in cases:
                with self.subTest(arguments=arguments):
                    with patch.object(engine, "abandon_branch") as operation:
                        reply = _rpc(arguments)
                    operation.assert_not_called()
                    self.assertEqual(reply["error"], {
                        "code": -32602, "message": message,
                    })

    def test_engine_checks_git_root_before_loading_core(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = engine.abandon_branch(
                directory, branch=_BRANCH, reason=_REASON,
            )
            self.assertFalse(result["ok"])
            self.assertIn("目标不是 Git 工作区根目录", result["error"])
        with patch.object(
            engine, "_git_project_root",
            side_effect=WorkflowError("root failure"),
        ):
            self.assertEqual(engine.abandon_branch(
                "unresolved", branch=_BRANCH, reason=_REASON,
            ), {"ok": False, "error": "root failure"})

    @unittest.skipUnless(_CORE_AVAILABLE, "待核心合回后验证延迟导入适配")
    def test_engine_forwards_options_and_core_errors(self) -> None:
        from rtree_workflow import branch_archive

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = {"ok": False, "error": "core rejection"}
            with patch.object(engine, "_git_project_root", return_value=root):
                with patch.object(
                    branch_archive, "abandon_branch", return_value=receipt,
                ) as operation:
                    result = engine.abandon_branch(root, **_OPTIONS)
                    self.assertIs(result, receipt)
                operation.assert_called_once_with(root, **_OPTIONS)
                with patch.object(
                    branch_archive, "abandon_branch",
                    side_effect=WorkflowError("unsafe"),
                ):
                    result = engine.abandon_branch(root, **_OPTIONS)
                    self.assertEqual(result, {"ok": False, "error": "unsafe"})


@unittest.skipUnless(shutil.which("git"), "Git executable not available")
class ArchiveDiagnosticsTests(unittest.TestCase):
    """Verify diagnostic routing and the unchanged merged-archive adapter."""

    def test_inspect_and_validate_inventory_diagnostics(self) -> None:
        inventory = {
            "records": [{"ref": _REF, "status": "abandoned"}],
            "errors": ["archive invalid"], "warnings": ["archive warning"],
            "info": ["archive info"],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _repository(root)
            with patch.object(
                engine, "_branch_archive_inventory", return_value=inventory,
            ):
                inspected = engine.rtree_inspect(root)
                validated = engine.rtree_validate(root)
                diff = engine.rtree_validate(root, check_diff=True)
            self.assertTrue(inspected["ok"], inspected)
            self.assertEqual(
                inspected["branch_archives"], inventory["records"],
            )
            self.assertEqual(inspected["branch_archive_diagnostics"], {
                key: inventory[key] for key in ("errors", "warnings", "info")
            })
            self.assertIn("archive invalid", validated["errors"])
            self.assertIn("archive warning", validated["warnings"])
            self.assertIn("archive info", validated["info"])
            self.assertIn("archive info", diff["info"]["messages"])
            self.assertIn("sync_check", diff["info"])
            self.assertFalse(validated["ok"])
            self.assertIsNone(validated["history_baseline"])

    def test_legacy_inventory_and_recreated_branch_are_permitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _repository(root)
            _git(root, "branch", _BRANCH)
            records = [
                {"ref": "refs/tags/archive/feat/old",
                 "status": "unclassified"},
                {"ref": _REF, "status": "abandoned", "branch": _BRANCH},
            ]
            inventory = {
                "records": records, "errors": [], "warnings": [], "info": [],
            }
            with patch.object(
                engine, "_branch_archive_inventory", return_value=inventory,
            ):
                inspected = engine.rtree_inspect(root)
            self.assertTrue(inspected["ok"])
            self.assertEqual(inspected["branch_archives"], records)
            diagnostics = inspected["branch_archive_diagnostics"]
            self.assertEqual(diagnostics["errors"], [])

    def test_public_history_audit_never_receives_archive_refs(self) -> None:
        refs = {
            engine.WORKFLOW_REF: "a" * 40,
            "HEAD": "a" * 40,
            engine.PUBLISH_REF: "c" * 40,
        }
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            root = Path(directory)
            stack.enter_context(patch.object(
                engine, "ref_commit",
                side_effect=lambda _, ref: refs.get(ref),
            ))
            stack.enter_context(patch.object(
                engine.git_ops, "public_tip", return_value="c" * 40,
            ))
            stack.enter_context(patch.object(
                engine.git_ops, "public_history_baseline", return_value=None,
            ))
            tree = stack.enter_context(patch.object(
                engine.git_ops, "audit_tree", return_value=[],
            ))
            history = stack.enter_context(patch.object(
                engine.git_ops, "audit_history", return_value=[],
            ))
            engine._committed_policy_audit(root, {})
            self.assertEqual(
                [call.args[2] for call in tree.call_args_list],
                ["a" * 40, "c" * 40],
            )
            history.assert_called_once_with(root, {}, "c" * 40)

    def test_old_archive_receipts_and_signature_are_unchanged(self) -> None:
        parameters = inspect.signature(engine.archive_branch).parameters
        self.assertEqual(list(parameters), [
            "root", "branch", "merge_commit", "confirmed",
        ])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            oid = _repository(root)
            _git(root, "branch", _BRANCH)
            base = {
                "ok": False, "branch": _BRANCH, "branch_commit": "",
                "merge_commit": "", "tag": f"archive/{_BRANCH}",
            }
            self.assertEqual(engine.archive_branch(
                root, branch=_BRANCH, merge_commit=oid,
            ), {**base, "needs_confirmation": True,
                "error": "归档分支需要 confirmed=True。"})
            self.assertEqual(engine.archive_branch(
                root, branch=_BRANCH, merge_commit=oid, confirmed=True,
            ), {**base, "ok": True, "branch_commit": oid, "merge_commit": oid})

    def test_old_archive_keeps_both_ancestor_gates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = _repository(root)
            _git(root, "checkout", "-b", _BRANCH)
            _git(root, "commit", "--allow-empty", "-m", "unmerged")
            tip = _git(root, "rev-parse", "HEAD")
            _git(root, "checkout", "rtree-workflow")
            cases = (
                (base, "合并提交不包含待归档分支尖端。"),
                (tip, "合并提交不在 rtree-workflow 历史上。"),
            )
            for commit, message in cases:
                result = engine.archive_branch(
                    root, branch=_BRANCH, merge_commit=commit, confirmed=True,
                )
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"], message)
                self.assertEqual(_git(root, "rev-parse", _BRANCH), tip)


class CancelledStateTests(unittest.TestCase):
    """Apply cancellation fields only to explicitly cancelled task nodes."""

    def _fixture(
        self, root: Path, marker: str = "[-]", *,
        state: str | None = "[-] 已取消",
    ) -> Path:
        detail = root / ".rtree/.state-files/M99-example/01-feature.md"
        detail.parent.mkdir(parents=True)
        (root / ".rtree/STATE.md").write_text(
            f"- `{marker}` 取消方案｜"
            "[详档](<.state-files/M99-example/01-feature.md>)\n",
            encoding="utf-8",
        )
        text = "" if state is None else f"**状态：** `{state}`\n"
        detail.write_text(text + (
            f"**分支：** `{_BRANCH}`\n**取消原因：** {_REASON}\n"
            f"**归档引用：** 拟归档 `{_REF}`\n"
        ), encoding="utf-8")
        return detail

    def test_cancelled_marker_precedes_completion_words(self) -> None:
        for text in ("[-] 已取消；未完成", "[-] 已取消；停止进行中方案"):
            self.assertEqual(engine._state_semantics(text), "cancelled")

    def test_valid_cancelled_node_needs_no_acceptance_success(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._fixture(root)
            self.assertEqual(engine._state_cross_checks(root), ([], []))
            sync = engine.rtree_sync_check(root)
            self.assertTrue(sync["ok"], sync)
            self.assertEqual(sync["warnings"], [])
            self.assertEqual(sync["suggestions"], [])

    def test_missing_fields_produce_sync_reminders(self) -> None:
        cases = (
            ("**取消原因：** " + _REASON, "**取消原因：**   ", "取消原因"),
            (f"**归档引用：** 拟归档 `{_REF}`", "**归档引用：** ``", "归档引用"),
            ("**状态：** `[-] 已取消`\n", "", "明确状态"),
            (f"**归档引用：** 拟归档 `{_REF}`",
             "**归档引用：** archive/short", "完整 abandoned"),
        )
        for old, new, expected in cases:
            with self.subTest(expected=expected):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    detail = self._fixture(root)
                    text = detail.read_text(encoding="utf-8").replace(old, new)
                    detail.write_text(text, encoding="utf-8")
                    errors, warnings = engine._state_cross_checks(root)
                    self.assertEqual(errors, [])
                    self.assertTrue(
                        any(expected in warning for warning in warnings),
                        warnings,
                    )
                    sync = engine.rtree_sync_check(root)
                    self.assertTrue(any(
                        expected in item["reason"]
                        for item in sync["suggestions"]
                    ))
                    validated = engine.rtree_validate(root)
                    self.assertTrue(any(
                        expected in warning
                        for warning in validated["warnings"]
                    ))

    def test_state_conflicts_keep_completed_node_gate(self) -> None:
        cases = (("[x]", "[-] 已取消"), ("[-]", "[>] 进行中"))
        for marker, detail_state in cases:
            with self.subTest(marker=marker):
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self._fixture(root, marker, state=detail_state)
                    errors, _ = engine._state_cross_checks(root)
                    self.assertTrue(
                        any("状态冲突" in error for error in errors), errors,
                    )

    def test_old_details_need_no_new_cancellation_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            detail = self._fixture(root, "[x]", state="[x] 已完成")
            detail.write_text("**状态：** `[x]` 已完成\n", encoding="utf-8")
            self.assertEqual(engine._state_cross_checks(root), ([], []))

    def test_optional_adr_keeps_existing_decision_checks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            detail = self._fixture(root)
            with detail.open("a", encoding="utf-8") as stream:
                stream.write("**替代依据：** ADR-0008\n")
            directory_path = root / ".rtree/.decisions-files"
            directory_path.mkdir()
            adr = directory_path / "0008-public-history-baseline.md"
            adr.write_text("# ADR-0008\n**状态：** Accepted\n", encoding="utf-8")
            (root / ".rtree/DECISION.md").write_text(
                "| [ADR-0008](<.decisions-files/"
                "0008-public-history-baseline.md>) | 已接受 |\n",
                encoding="utf-8",
            )
            self.assertEqual(engine._state_cross_checks(root), ([], []))
            self.assertEqual(engine._decision_cross_checks(root), ([], []))
            adr.write_text(
                "# ADR-0008\n**状态：** Deprecated\n", encoding="utf-8",
            )
            self.assertTrue(engine._decision_cross_checks(root)[0])


@unittest.skipUnless(_CORE_AVAILABLE, "待核心合回后运行真实废弃归档接口集成")
@unittest.skipUnless(shutil.which("git"), "Git executable not available")
class AbandonCoreIntegrationTests(unittest.TestCase):
    """Run real archive integration only when its core module is available."""

    def test_preview_token_gate_and_confirmed_execution(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _repository(root)
            _git(root, "checkout", "-b", _BRANCH)
            _git(root, "commit", "--allow-empty", "-m", "abandoned work")
            tip = _git(root, "rev-parse", "HEAD")
            _git(root, "checkout", "rtree-workflow")
            preview = engine.abandon_branch(
                root, branch=_BRANCH, reason=_REASON,
            )
            self.assertTrue(preview["ok"], preview)
            self.assertFalse(preview["executed"])
            self.assertTrue(preview["needs_confirmation"])
            self.assertEqual(_git(root, "rev-parse", _BRANCH), tip)
            denied = engine.abandon_branch(
                root, branch=_BRANCH, reason=_REASON, confirmed=True,
            )
            self.assertFalse(denied["ok"], denied)
            confirmed = engine.abandon_branch(
                root, branch=_BRANCH, reason=_REASON, confirmed=True,
                confirm_token=str(preview["confirm_token"]),
            )
            self.assertTrue(confirmed["ok"], confirmed)
            reference = f"refs/tags/archive/abandoned/{_BRANCH}/{tip}^{{}}"
            self.assertEqual(_git(root, "rev-parse", reference), tip)


if __name__ == "__main__":
    unittest.main()
