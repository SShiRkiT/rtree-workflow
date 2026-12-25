"""M13 custom publish message, trailer, pending clues, and warnings tests."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO / "src") not in sys.path:
    sys.path.insert(0, str(_REPO / "src"))

from rtree_workflow import engine, publish, rtree_apply  # noqa: E402
from rtree_workflow.git_ops import (  # noqa: E402
    _format_publish_message,
    publish_clean_tree,
)


def _run_cli(*args: str) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_REPO / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "rtree_workflow", *args],
        env=env, cwd=str(_REPO), input=b"", capture_output=True,
        timeout=60, check=False,
    )


def _rpc(method: str, id_: int | None = None, **params: Any) -> bytes:
    request: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
    if id_ is not None:
        request["id"] = id_
    request["params"] = params
    return json.dumps(request, ensure_ascii=False).encode("utf-8")


class PublishMessageTests(unittest.TestCase):
    """Exercise publish message behavior on isolated v2 repositories."""

    def setUp(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("Git executable not available")
        directory = tempfile.TemporaryDirectory(prefix="rtree publish msg ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        applied = rtree_apply(self.root)
        self.assertTrue(applied["ok"], applied)
        self._git("config", "user.name", "Rtree Test")
        self._git("config", "user.email", "tests@localhost")
        self._git("config", "commit.gpgsign", "false")
        self._git("config", "core.hooksPath", ".git/rtree-test-no-hooks")
        self._write("README.md", "# Demo Product\n")
        self._write("src/app.py", "VALUE = 1\n")
        self._git("add", "-A")
        self._git("commit", "-m", "chore: commit rtree baseline")
        self.initial_publish = self._git("rev-parse", "repo-publish").strip()

    def _git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            stdin=subprocess.DEVNULL, capture_output=True, check=True,
        )
        return result.stdout.decode("utf-8", errors="replace")

    def _write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))

    def _commit_files(
        self, changes: dict[str, str | None], subject: str,
    ) -> str:
        for name, content in changes.items():
            target = self.root / name
            if content is None:
                target.unlink()
            else:
                self._write(name, content)
        self._git("add", "-A", "--", *changes.keys())
        self._git("commit", "-m", subject)
        return self._git("rev-parse", "HEAD").strip()

    def _publish_tip(self) -> str:
        return self._git("rev-parse", "refs/heads/repo-publish").strip()

    def test_formal_publish_requires_non_blank_message(self) -> None:
        self._commit_files({"src/extra.py": "X = 1\n"}, "feat: add extra")
        before_refs = self._git("for-each-ref")
        cases = [
            (
                None,
                "正式发布必须提供非空提交消息（message）；"
                "可先执行 dry_run=true 获取待发布变更线索。",
            ),
            ("", "发布提交消息不能为空。"),
            ("   \r\n\t ", "发布提交消息不能为空。"),
        ]
        for value, expected in cases:
            with self.subTest(message=value):
                res = publish(self.root, dry_run=False, message=value)
                self.assertFalse(res["ok"], res)
                self.assertEqual(res["error"], expected)
                self.assertIsNone(res["publish_commit"])
                self.assertFalse(res["changed"])
                self.assertIsNone(res["message"])
                self.assertEqual(res["message_warnings"], [])
                self.assertEqual(res["pending_commits"], [])
                self.assertEqual(self._git("for-each-ref"), before_refs)

        raw = publish_clean_tree(self.root, dry_run=False, message=None)
        self.assertFalse(raw["ok"])
        self.assertEqual(
            raw["error"],
            "正式发布必须提供非空提交消息（message）；"
            "可先执行 dry_run=true 获取待发布变更线索。",
        )
        fallback = engine.publish(self.root / "missing-dir", dry_run=True)
        self.assertFalse(fallback["ok"])
        self.assertIn("message", fallback)
        self.assertEqual(fallback["message_warnings"], [])
        self.assertEqual(fallback["pending_commits"], [])

    def test_dry_run_without_message_returns_audit_pending_no_commit(
        self,
    ) -> None:
        base = publish(self.root, dry_run=False, message="feat: baseline release")
        self.assertTrue(base["ok"], base)
        oid_pub = self._commit_files(
            {"src/feature.py": "print(1)\n"}, "feat: add feature module",
        )
        oid_meta = self._commit_files(
            {".rtree/STATE.md": "# Updated state\n"},
            "chore(rtree): update internal state",
        )
        before_refs = self._git("for-each-ref")

        res = publish(self.root, dry_run=True)
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["changed"])
        self.assertIsNone(res["publish_commit"])
        self.assertIsNone(res["message"])
        self.assertEqual(res["message_warnings"], [])
        self.assertEqual(res["tags"], [])
        self.assertIn("src/feature.py", res["audit"]["paths"])
        self.assertEqual(res["audit"]["violations"], [])
        pending = {item["oid"]: item["subject"] for item in res["pending_commits"]}
        self.assertEqual(pending.get(oid_pub), "feat: add feature module")
        self.assertNotIn(oid_meta, pending)
        self.assertEqual(self._git("for-each-ref"), before_refs)

        unchanged = publish(
            self.root, dry_run=True, source=base["source_commit"],
        )
        self.assertTrue(unchanged["ok"], unchanged)
        self.assertFalse(unchanged["changed"])
        self.assertEqual(
            unchanged["publish_commit"], unchanged["previous_publish"],
        )
        self.assertIsNone(unchanged["message"])

    def test_custom_message_single_and_multiline_and_trailer(self) -> None:
        self._commit_files({"src/feature.py": "V = 2\n"}, "feat: local work")
        single = publish(
            self.root, dry_run=True, message="  feat: 支持自定义发布  \r\n",
        )
        source_oid = single["source_commit"]
        expected_single = f"feat: 支持自定义发布\n\nRtree-Source: {source_oid}\n"
        self.assertTrue(single["ok"], single)
        self.assertTrue(single["changed"])
        self.assertEqual(single["message"], expected_single)
        self.assertEqual(single["message_warnings"], [])
        self.assertEqual(
            self._git("log", "-1", "--format=%s", single["publish_commit"]).strip(),
            "feat: 支持自定义发布",
        )
        self.assertEqual(
            self._git("log", "-1", "--format=%B", single["publish_commit"]).strip(),
            expected_single.strip(),
        )
        self.assertEqual(self._publish_tip(), self.initial_publish)

        multi = publish(
            self.root,
            dry_run=False,
            message="fix(core): 支持多行发布\r\n\r\n第一段说明\n第二段说明\r\n",
        )
        expected_multi = (
            f"fix(core): 支持多行发布\n\n第一段说明\n第二段说明\n\n"
            f"Rtree-Source: {multi['source_commit']}\n"
        )
        self.assertTrue(multi["ok"], multi)
        self.assertEqual(multi["message"], expected_multi)
        self.assertEqual(multi["message_warnings"], [])
        self.assertEqual(self._publish_tip(), multi["publish_commit"])
        self.assertEqual(
            self._git("log", "-1", "--format=%s", "repo-publish").strip(),
            "fix(core): 支持多行发布",
        )
        self.assertEqual(
            self._git("log", "-1", "--format=%B", "repo-publish").strip(),
            expected_multi.strip(),
        )

    def test_existing_trailer_not_duplicated(self) -> None:
        source_oid = self._git("rev-parse", "rtree-workflow").strip()
        base_message = f"chore: release candidate\n\nRtree-Source: {source_oid}"
        res = publish(
            self.root, dry_run=True, message=base_message + "  \n\n",
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["message"], f"{base_message}\n")
        self.assertEqual(res["message"].count("Rtree-Source:"), 1)
        self.assertEqual(_format_publish_message(base_message, source_oid),
                         f"{base_message}\n")

    def test_pending_commits_filters_noise_and_handles_missing_trailer(
        self,
    ) -> None:
        first_dry = publish(self.root, dry_run=True)
        self.assertTrue(first_dry["ok"], first_dry)
        self.assertEqual(first_dry["pending_commits"], [])

        init = publish(
            self.root, dry_run=False, message="feat: initial public release",
        )
        self.assertTrue(init["ok"], init)
        self.assertEqual(init["pending_commits"], [])

        oid_pub = self._commit_files(
            {"src/public_mod.py": "A = 1\n"}, "feat: add public module",
        )
        oid_meta = self._commit_files(
            {
                ".rtree/STATE.md": "# state\n",
                "AGENTS.md": "# agents\n",
            },
            "chore(rtree): metadata only",
        )
        oid_deny = self._commit_files(
            {"docs/zh/private.md": "secret\n"}, "docs: internal zh doc",
        )
        oid_remove = self._commit_files(
            {"docs/zh/private.md": None}, "chore: remove internal zh doc",
        )
        oid_mixed = self._commit_files(
            {
                ".rtree/DECISION.md": "# decision\n",
                "src/mixed.py": "B = 2\n",
            },
            "fix: mixed public and metadata",
        )

        res = publish(self.root, dry_run=True)
        self.assertTrue(res["ok"], res)
        pending = {item["oid"]: item["subject"] for item in res["pending_commits"]}
        self.assertEqual(pending.get(oid_pub), "feat: add public module")
        self.assertEqual(pending.get(oid_mixed), "fix: mixed public and metadata")
        self.assertNotIn(oid_meta, pending)
        self.assertNotIn(oid_deny, pending)
        self.assertNotIn(oid_remove, pending)
        for item in res["pending_commits"]:
            self.assertEqual(set(item), {"oid", "subject"})

        same_range = publish(
            self.root,
            dry_run=True,
            source=init["source_commit"],
            message="feat: same source",
        )
        self.assertTrue(same_range["ok"], same_range)
        self.assertEqual(same_range["pending_commits"], [])

    def test_unchanged_tree_still_computes_warnings(self) -> None:
        init = publish(
            self.root, dry_run=False, message="feat: initial public release",
        )
        self.assertTrue(init["ok"], init)
        res = publish(
            self.root, dry_run=False, message="非语义化发布",
        )
        self.assertTrue(res["ok"], res)
        self.assertFalse(res["changed"])
        self.assertEqual(res["publish_commit"], init["publish_commit"])
        self.assertTrue(res["message_warnings"])
        self.assertIn("非语义化发布", res["message"])

    def test_message_warnings_hygiene_rules(self) -> None:
        self._commit_files({"src/warn.py": "W = 1\n"}, "feat: warn fixture")

        long_line = publish(
            self.root, dry_run=True, message="feat: " + "长" * 70,
        )
        self.assertTrue(long_line["ok"], long_line)
        self.assertTrue(any("72" in w for w in long_line["message_warnings"]))
        self.assertTrue(
            any("折行" in w or "截断" in w for w in long_line["message_warnings"])
        )

        non_conv = publish(self.root, dry_run=True, message="发布新版本")
        self.assertTrue(non_conv["ok"], non_conv)
        self.assertTrue(any("语义化" in w for w in non_conv["message_warnings"]))

        for valid in ("feat: 新增发布消息", "fix: 修复边界崩溃", "bugfix(scope): 修复空值"):
            with self.subTest(message=valid):
                res = publish(self.root, dry_run=True, message=valid)
                self.assertTrue(res["ok"], res)
                self.assertEqual(res["message_warnings"], [])
                self.assertIn("Rtree-Source:", res["message"])

        leak = publish(
            self.root,
            dry_run=True,
            message=("feat: 同步 .rtree 与 AGENTS.md 到 RTREE-WORKFLOW、.scratch、"
                     "release-base/v1、archive/abandoned/x、.state-files、"
                     ".decisions-files 和 .manifest.json"),
        )
        self.assertTrue(leak["ok"], leak)
        leaks = [w for w in leak["message_warnings"] if "内部研发元数据" in w]
        self.assertEqual(len(leaks), 1)
        for word in (
            ".rtree", "AGENTS.md", "rtree-workflow", ".scratch", "release-base/",
            "archive/abandoned/", ".state-files", ".decisions-files",
            ".manifest.json",
        ):
            self.assertIn(word.lower(), leaks[0].lower())

        partial = publish(
            self.root, dry_run=True, message="fix: update RTREE-WORKFLOW",
        )
        partial_leaks = [
            w for w in partial["message_warnings"] if "内部研发元数据" in w
        ]
        self.assertEqual(len(partial_leaks), 1)
        self.assertIn("rtree-workflow", partial_leaks[0])
        self.assertNotIn(".rtree", partial_leaks[0])

        body_leak = publish(
            self.root,
            dry_run=True,
            message="feat: valid subject\r\n\r\nbody mentions .rtree",
        )
        self.assertTrue(body_leak["ok"], body_leak)
        self.assertTrue(
            any(".rtree" in w for w in body_leak["message_warnings"])
        )

    def test_cli_publish_message_end_to_end(self) -> None:
        self._commit_files({"src/cli_feat.py": "C = 1\n"}, "feat: cli work")

        dry_msg = _run_cli(
            "--json", "publish", str(self.root), "--dry-run",
            "-m", "feat: cli dry run",
        )
        self.assertEqual(dry_msg.returncode, 0, dry_msg.stdout + dry_msg.stderr)
        payload = json.loads(dry_msg.stdout)
        self.assertTrue(payload["ok"], payload)
        self.assertIsNotNone(payload["publish_commit"])
        self.assertTrue(
            payload["message"].startswith("feat: cli dry run\n\nRtree-Source: "),
        )
        self.assertEqual(self._publish_tip(), self.initial_publish)

        dry_omit = _run_cli(
            "--json", "publish", str(self.root), "--dry-run",
        )
        self.assertEqual(dry_omit.returncode, 0, dry_omit.stderr)
        payload = json.loads(dry_omit.stdout)
        self.assertTrue(payload["ok"], payload)
        self.assertIsNone(payload["message"])
        self.assertIsNone(payload["publish_commit"])
        self.assertIsInstance(payload["pending_commits"], list)

        missing = _run_cli("--json", "publish", str(self.root))
        self.assertEqual(missing.returncode, 1, missing.stdout + missing.stderr)
        payload = json.loads(missing.stdout)
        self.assertFalse(payload["ok"])
        self.assertIn("正式发布必须提供非空提交消息", payload["error"])
        self.assertEqual(self._publish_tip(), self.initial_publish)

        formal = _run_cli(
            "--json", "publish", str(self.root),
            "--message", "fix: cli formal release",
        )
        self.assertEqual(formal.returncode, 0, formal.stdout + formal.stderr)
        payload = json.loads(formal.stdout)
        self.assertTrue(payload["ok"], payload)
        self.assertEqual(self._publish_tip(), payload["publish_commit"])
        self.assertEqual(
            self._git("log", "-1", "--format=%s", "repo-publish").strip(),
            "fix: cli formal release",
        )

    def test_mcp_publish_message_end_to_end(self) -> None:
        self._commit_files({"src/mcp_feat.py": "M = 1\n"}, "feat: mcp work")
        requests = [
            _rpc("tools/list", 0),
            _rpc("tools/call", 1, name="rtree_publish",
                 arguments={"path": str(self.root), "dry_run": True,
                            "message": "feat: mcp dry run"}),
            _rpc("tools/call", 2, name="rtree_publish",
                 arguments={"path": str(self.root), "dry_run": True,
                            "message": "   "}),
            _rpc("tools/call", 3, name="rtree_publish",
                 arguments={"path": str(self.root), "dry_run": True,
                            "message": ""}),
            _rpc("tools/call", 4, name="rtree_publish",
                 arguments={"path": str(self.root), "dry_run": True}),
            _rpc("tools/call", 5, name="rtree_publish",
                 arguments={"path": str(self.root)}),
            _rpc("tools/call", 6, name="rtree_publish",
                 arguments={"path": str(self.root),
                            "message": "feat: mcp formal release"}),
        ]
        proc = _run_cli("mcp")
        env = os.environ.copy()
        env["PYTHONPATH"] = str(_REPO / "src")
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(
            [sys.executable, "-m", "rtree_workflow", "mcp"],
            env=env, cwd=str(_REPO), input=b"\n".join(requests) + b"\n",
            capture_output=True, timeout=60, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        replies = {
            item["id"]: item
            for item in map(json.loads, proc.stdout.splitlines())
            if "id" in item
        }
        tools = {
            tool["name"]: tool
            for tool in replies[0]["result"]["tools"]
        }
        schema = tools["rtree_publish"]["inputSchema"]
        self.assertEqual(schema["properties"]["message"], {"type": "string"})
        self.assertEqual(schema["required"], ["path"])

        dry = replies[1]["result"]
        self.assertFalse(dry["isError"])
        self.assertTrue(dry["structuredContent"]["ok"])
        self.assertTrue(
            dry["structuredContent"]["message"].startswith("feat: mcp dry run")
        )
        self.assertEqual(replies[2]["error"]["code"], -32602)
        self.assertEqual(replies[3]["error"]["code"], -32602)

        omit = replies[4]["result"]["structuredContent"]
        self.assertTrue(omit["ok"], omit)
        self.assertIsNone(omit["message"])
        self.assertIsNone(omit["publish_commit"])

        missing = replies[5]["result"]
        self.assertTrue(missing["isError"])
        self.assertFalse(missing["structuredContent"]["ok"])
        self.assertIsNone(missing["structuredContent"]["message"])
        self.assertIn("message_warnings", missing["structuredContent"])
        self.assertIn("pending_commits", missing["structuredContent"])

        formal = replies[6]["result"]
        self.assertFalse(formal["isError"])
        self.assertTrue(formal["structuredContent"]["ok"])
        self.assertEqual(
            self._publish_tip(), formal["structuredContent"]["publish_commit"],
        )


if __name__ == "__main__":
    unittest.main()
