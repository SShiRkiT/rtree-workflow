"""Check the v2 CLI and MCP contracts without mutating a repository."""

import importlib.util
import inspect
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import patch

import rtree_workflow
from rtree_workflow import cli, engine, mcp_server

_ROOT = "project root"
_SOURCE = "hotfix/patch"
_VERSION = "v1.2.3"
_UPSTREAM = "a" * 40
_MERGE = "b" * 40
_PUBLISH_OPTIONS = {
    "source": _SOURCE,
    "version": _VERSION,
    "upstream_commit": _UPSTREAM,
    "strategy": "allow_clean_merge",
}
_ARCHIVE_OPTIONS = {
    "branch": "feat/example",
    "merge_commit": _MERGE,
    "confirmed": True,
}


def _rpc(method: str, **params: Any) -> dict[str, Any]:
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    wire = (json.dumps(request) + "\n").encode("utf-8")
    sink = io.BytesIO()
    mcp_server.serve(io.BytesIO(wire), sink)
    return json.loads(sink.getvalue())


class V2ContractTests(unittest.TestCase):
    def test_cli_forces_utf8_with_legacy_console_encoding(self) -> None:
        root = Path(__file__).resolve().parents[1]
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(root / "src")
        environment["PYTHONIOENCODING"] = "cp1252"
        environment["PYTHONUTF8"] = "0"

        help_result = subprocess.run(
            [sys.executable, "-m", "rtree_workflow", "--help"],
            cwd=root,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn("检查目标目录", help_result.stdout.decode("utf-8"))

        with tempfile.TemporaryDirectory() as temporary_directory:
            project = Path(temporary_directory) / "中文项目"
            project.mkdir()
            inspect_result = subprocess.run(
                [
                    sys.executable, "-m", "rtree_workflow", "inspect",
                    str(project),
                ],
                cwd=root,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertEqual(
                inspect_result.returncode, 0, inspect_result.stderr,
            )
            inspect_output = inspect_result.stdout.decode("utf-8")
            self.assertIn("中文项目", inspect_output)
            json_output = inspect_output.split("\n", 1)[1]
            self.assertEqual(json.loads(json_output)["path"], str(project))

    def test_cli_publish_forwards_all_options(self) -> None:
        args = [
            "publish", _ROOT, "--source", _SOURCE, "--version", _VERSION,
            "--upstream-commit", _UPSTREAM, "--strategy", "allow_clean_merge",
            "--dry-run", "--json",
        ]
        for result, code in [({"ok": True}, 0), ({"ok": False}, 1)]:
            with self.subTest(code=code):
                output = io.StringIO()
                with patch.object(
                    engine, "publish", return_value=result, create=True,
                ) as publish, redirect_stdout(output):
                    self.assertEqual(cli.main(args), code)
                publish.assert_called_once_with(
                    _ROOT, **_PUBLISH_OPTIONS, dry_run=True,
                )
                self.assertEqual(json.loads(output.getvalue()), result)

    def test_cli_archive_forwards_all_options(self) -> None:
        args = [
            "--json", "archive-branch", _ROOT, "--branch", "feat/example",
            "--merge-commit", _MERGE, "--confirmed",
        ]
        results = [
            ({"ok": True}, 0),
            ({"ok": False}, 1),
            ({"ok": False, "needs_confirmation": True}, 2),
        ]
        for result, code in results:
            with self.subTest(code=code):
                output = io.StringIO()
                with patch.object(
                    engine, "archive_branch", return_value=result, create=True,
                ) as archive, redirect_stdout(output):
                    self.assertEqual(cli.main(args), code)
                archive.assert_called_once_with(_ROOT, **_ARCHIVE_OPTIONS)
                self.assertEqual(json.loads(output.getvalue()), result)

    def test_cli_requires_archive_arguments_and_rejects_bad_strategy(
        self,
    ) -> None:
        invalid_commands = [
            ["archive-branch", "--branch", "feat/example"],
            ["archive-branch", "--merge-commit", _MERGE],
            ["publish", "--strategy", "unsupported"],
        ]
        for args in invalid_commands:
            with self.subTest(args=args), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    cli.main(args)
                self.assertEqual(raised.exception.code, 2)

    def test_mcp_lists_compact_input_schemas(self) -> None:
        tools = _rpc("tools/list")["result"]["tools"]
        schemas = {tool["name"]: tool["inputSchema"] for tool in tools}
        path_schema = {"type": "string"}
        path_only = {
            "type": "object",
            "properties": {"path": path_schema},
            "required": ["path"],
            "additionalProperties": False,
        }
        self.assertEqual(schemas["rtree_inspect"], path_only)
        self.assertEqual(schemas["rtree_sync_check"], path_only)
        self.assertEqual(schemas["rtree_validate"], {
            **path_only,
            "properties": {
                "path": path_schema,
                "diff": {"type": "boolean", "default": False},
            },
        })
        self.assertEqual(schemas["rtree_apply"]["properties"], {
            "path": path_schema,
            "mode": {"type": "string", "enum": ["takeover", "non_invasive"]},
            "init_git": {"type": "boolean"},
            "confirmed": {"type": "boolean"},
            "expected_fingerprint": {"type": "string"},
        })
        publish = schemas["rtree_publish"]
        self.assertEqual(publish["type"], "object")
        self.assertEqual(publish["required"], ["path"])
        self.assertFalse(publish["additionalProperties"])
        self.assertEqual(publish["properties"], {
            "path": path_schema,
            "source": {"type": "string"},
            "version": {"type": "string"},
            "upstream_commit": {"type": "string"},
            "strategy": {"enum": ["ff_only", "allow_clean_merge"]},
            "dry_run": {"type": "boolean"},
        })
        archive = schemas["rtree_archive_branch"]
        self.assertEqual(archive["type"], "object")
        self.assertEqual(
            archive["required"], ["path", "branch", "merge_commit"],
        )
        self.assertFalse(archive["additionalProperties"])
        self.assertEqual(archive["properties"], {
            "path": path_schema,
            "branch": {"type": "string", "minLength": 1},
            "merge_commit": {"type": "string", "minLength": 1},
            "confirmed": {"type": "boolean"},
        })

    def test_mcp_schema_matches_public_engine_signatures(self) -> None:
        tools = _rpc("tools/list")["result"]["tools"]
        self.assertEqual(len(tools), 10)
        engine_names = {
            "rtree_publish": "publish",
            "rtree_archive_branch": "archive_branch",
            "rtree_abandon_branch": "abandon_branch",
        }
        # The CLI compatibility alias and migration flag are not MCP inputs.
        excluded = {
            "rtree_validate": {"check_diff"},
            "rtree_upgrade": {"migrate_to_v2"},
        }
        path_alias = {"root": "path"}
        for tool in tools:
            name = tool["name"]
            with self.subTest(name=name):
                operation = getattr(engine, engine_names.get(name, name))
                parameters = inspect.signature(operation).parameters
                aliases = path_alias if name in engine_names else {}
                public = {
                    aliases.get(key, key): parameter
                    for key, parameter in parameters.items()
                    if key not in excluded.get(name, ())
                }
                schema = tool["inputSchema"]
                self.assertEqual(set(schema["properties"]), set(public))
                required = {
                    key for key, parameter in public.items()
                    if parameter.default is inspect.Parameter.empty
                }
                self.assertEqual(set(schema["required"]), required)

    def test_mcp_forwards_options_and_serializes_results(self) -> None:
        published = {"ok": True, "message": "纯净发布"}
        cases = [
            ("publish", _PUBLISH_OPTIONS, published),
            ("publish", {**_PUBLISH_OPTIONS, "dry_run": True}, published),
            ("publish", {**_PUBLISH_OPTIONS, "dry_run": False}, published),
            ("archive_branch", _ARCHIVE_OPTIONS, {"ok": False}),
        ]
        for name, options, result in cases:
            with self.subTest(name=name, dry_run=options.get("dry_run")):
                with patch.object(
                    engine, name, return_value=result,
                ) as operation:
                    response = _rpc(
                        "tools/call", name=f"rtree_{name}",
                        arguments={"path": _ROOT, **options},
                    )["result"]
                expected = options
                if name == "publish":
                    expected = {"dry_run": False, **options}
                operation.assert_called_once_with(_ROOT, **expected)
                self.assertEqual(response["structuredContent"], result)
                self.assertEqual(response["isError"], not result["ok"])
                self.assertEqual(
                    json.loads(response["content"][0]["text"]), result,
                )

    @unittest.skipUnless(
        importlib.util.find_spec("rtree_workflow.branch_archive"),
        "待核心合回后运行真实 Git 升级集成",
    )
    @unittest.skipUnless(shutil.which("git"), "Git executable not available")
    def test_apply_mcp_and_upgrade_cli_report_local_exclude(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proposal = _rpc(
                "tools/call", name="rtree_plan", arguments={"path": directory},
            )["result"]["structuredContent"]
            response = _rpc(
                "tools/call", name="rtree_apply", arguments={
                    "path": directory, "confirmed": True,
                    "expected_fingerprint": proposal["fingerprint"],
                },
            )["result"]
            self.assertFalse(response["isError"], response)
            applied = response["structuredContent"]
            self.assertTrue(applied["local_exclude"]["added"])
            self.assertEqual(json.loads(response["content"][0]["text"]), applied)

            exclude = root / ".git/info/exclude"
            exclude.write_bytes(b"/user-rule\n")
            output = io.StringIO()
            with redirect_stdout(output):
                code = cli.main(["upgrade", directory, "--dry-run", "--json"])
            self.assertEqual(code, 0, output.getvalue())
            preview = json.loads(output.getvalue())
            self.assertIn("git:info/exclude", preview["proposed"])
            self.assertFalse(preview["local_exclude"]["present"])
            self.assertFalse(preview["local_exclude"]["added"])
            self.assertEqual(exclude.read_bytes(), b"/user-rule\n")

    def test_mcp_rejects_invalid_publish_arguments(self) -> None:
        cases = (
            ("dry_run", "true", "dry_run must be boolean"),
            ("dry_run", 1, "dry_run must be boolean"),
            ("dry_run", None, "dry_run must be boolean"),
            ("strategy", "unsupported", "Invalid option for strategy"),
            ("strategy", 1, "Invalid option for strategy"),
        )
        for key, value, message in cases:
            with self.subTest(key=key, value=value):
                with patch.object(engine, "publish") as publish:
                    response = _rpc(
                        "tools/call", name="rtree_publish",
                        arguments={"path": _ROOT, key: value},
                    )
                publish.assert_not_called()
                self.assertEqual(response["error"], {
                    "code": -32602, "message": message,
                })

    def test_mcp_rejects_blank_path_fingerprint_and_message(self) -> None:
        cases = (
            ("rtree_inspect", "path"),
            ("rtree_apply", "expected_fingerprint"),
            ("rtree_snapshot", "message"),
        )
        for name, key in cases:
            for value in ("", "   "):
                with self.subTest(name=name, key=key, value=value):
                    response = _rpc(
                        "tools/call", name=name,
                        arguments={"path": _ROOT, key: value},
                    )
                    self.assertEqual(response["error"], {
                        "code": -32602, "message": f"{key} cannot be empty",
                    })

    def test_mcp_validates_required_archive_arguments(self) -> None:
        for key in ("branch", "merge_commit"):
            with self.subTest(key=key):
                arguments = {"path": _ROOT, **_ARCHIVE_OPTIONS}
                del arguments[key]
                with patch.object(
                    engine, "archive_branch", create=True,
                ) as archive:
                    response = _rpc(
                        "tools/call", name="rtree_archive_branch",
                        arguments=arguments,
                    )
                archive.assert_not_called()
                self.assertEqual(response["error"], {
                    "code": -32602,
                    "message": f"arguments.{key} is required",
                })

    def test_package_exports_both_operations(self) -> None:
        self.assertIn("abandon_branch", rtree_workflow.__all__)
        self.assertTrue(callable(rtree_workflow.abandon_branch))
        self.assertIn("publish", rtree_workflow.__all__)
        self.assertIn("archive_branch", rtree_workflow.__all__)
        self.assertTrue(callable(rtree_workflow.publish))
        self.assertTrue(callable(rtree_workflow.archive_branch))

    def test_skill_documents_v2_publication_and_archive_rules(self) -> None:
        root = Path(__file__).resolve().parents[1]
        skill_path = root / "skills/rtree-init/SKILL.md"
        skill = skill_path.read_text(encoding="utf-8")
        for keyword in (
            "repo-publish", "rtree_publish", "rtree_archive_branch",
            "release-base/", "rtree.privateBackupRemote",
            "upstream_commit", "allow_clean_merge",
        ):
            with self.subTest(keyword=keyword):
                self.assertIn(keyword, skill)
        self.assertRegex(skill, r"禁止[^\n]*git push --tags")


if __name__ == "__main__":
    unittest.main()
