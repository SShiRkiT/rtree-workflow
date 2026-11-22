"""Integration tests for the core's side effects and data preservation."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "src"))

from rtree_workflow import (  # noqa: E402
    rtree_apply,
    rtree_inspect,
    rtree_plan,
    rtree_snapshot,
    rtree_upgrade,
    rtree_validate,
)
from rtree_workflow import detector  # noqa: E402
from rtree_workflow.models import (  # noqa: E402
    HOOK_NAMES,
    MANIFEST_PATH,
    RULE_FILES,
    WORKFLOW_SKILL,
    ProjectState,
)


class EngineTests(unittest.TestCase):
    """Exercise core operations in isolated, temporary project directories."""

    root: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="rtree 测试 ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def _write(self, name: str, content: str | bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8") if isinstance(content, str)
                         else content)
        return path

    def _git(self, *args: str) -> bytes:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            stdin=subprocess.DEVNULL, capture_output=True, check=True,
        )
        return result.stdout

    def _require_git(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("Git executable not available")

    def _init_existing(self) -> None:
        self._require_git()
        self._git("init", "-b", "main", "--template=")
        self._git("config", "user.name", "Rtree Test")
        self._git("config", "user.email", "tests@localhost")
        self._git("config", "commit.gpgsign", "false")
        self._git("config", "core.hooksPath", ".git/hooks")

    def _assert_nested_git_plan(self, target: Path, state: ProjectState) -> None:
        status = rtree_inspect(target)
        self.assertTrue(status["ok"], status)
        self.assertEqual(status["state"], state)
        self.assertEqual(status["git"]["ancestor_root"], str(self.root.resolve()))

        plan = rtree_plan(target)
        self.assertTrue(plan["ok"], plan)
        self.assertEqual(plan["git_init"], "blocked_nested_git")
        self.assertEqual(plan["install_hooks"], [])
        self.assertEqual(plan["conflicts"], [])
        warnings = "\n".join(plan["warnings"])
        self.assertIn("禁止嵌套建仓", warnings)
        self.assertIn(str(self.root.resolve()), warnings)
        self.assertIn("init_git=true", warnings)
        self.assertIn("init_git=false", warnings)
        self.assertFalse((target / ".git").exists())
        self.assertFalse((target / ".rtree").exists())

    def test_inspect_and_plan_empty_child_of_git_repository(self) -> None:
        self._init_existing()
        child = self.root / "workspace" / "空目录"
        child.mkdir(parents=True)
        self._assert_nested_git_plan(child, "Empty")
        self.assertEqual(list(child.iterdir()), [])

    def test_inspect_and_plan_local_code_child_of_git_repository(self) -> None:
        self._init_existing()
        product = self._write("workspace/本地代码/product.txt", b"customer data")
        self._assert_nested_git_plan(product.parent, "LocalCodeNoGit")
        self.assertEqual(list(product.parent.iterdir()), [product])
        self.assertEqual(product.read_bytes(), b"customer data")

    def test_apply_rejects_nested_git_initialization_without_writes(self) -> None:
        self._init_existing()
        empty = self.root / "empty"
        empty.mkdir()
        product = self._write("local/product.txt", b"customer data")
        for child in (empty, product.parent):
            with self.subTest(child=child.name):
                before = list(child.iterdir())
                plan = rtree_plan(child)
                result = rtree_apply(
                    child,
                    init_git=True,
                    confirmed=True,
                    expected_fingerprint=plan["fingerprint"],
                )
                self.assertFalse(result["ok"], result)
                self.assertEqual(
                    result["error"], "目标位于已有 Git 仓库，拒绝嵌套建仓。"
                )
                self.assertEqual(result["changed"], [])
                self.assertEqual(list(child.iterdir()), before)

    def test_apply_without_git_leaves_ancestor_hooks_and_refs_untouched(
        self,
    ) -> None:
        self._init_existing()
        hook = self._write(".git/hooks/pre-push", b"private custom hook")
        refs = self._git("for-each-ref")
        empty = self.root / "empty"
        empty.mkdir()
        product = self._write("local/product.txt", b"customer data")
        for child in (empty, product.parent):
            with self.subTest(child=child.name):
                plan = rtree_plan(child)
                result = rtree_apply(
                    child,
                    init_git=False,
                    confirmed=True,
                    expected_fingerprint=plan["fingerprint"],
                )
                self.assertTrue(result["ok"], result)
                self.assertTrue((child / "AGENTS.md").is_file())
                self.assertTrue((child / MANIFEST_PATH).is_file())
                self.assertFalse((child / ".git").exists())
                self.assertEqual(result["manifest"]["hooks_sha256"], {})
                self.assertFalse(
                    any(name.startswith("git:") for name in result["changed"])
                )
        self.assertEqual(product.read_bytes(), b"customer data")
        self.assertEqual(hook.read_bytes(), b"private custom hook")
        self.assertFalse((hook.parent / "pre-merge-commit").exists())
        self.assertEqual(self._git("for-each-ref"), refs)

    def test_inspect_and_plan_report_bare_git_ancestor(self) -> None:
        self._require_git()
        self._git("init", "--bare", "--template=")
        child = self.root / "nested"
        child.mkdir()
        self._assert_nested_git_plan(child, "Empty")
        result = rtree_apply(child, init_git=True, confirmed=True)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"], "目标位于已有 Git 仓库，拒绝嵌套建仓。")
        self.assertEqual(result["changed"], [])

    def test_skip_git_still_works_when_git_executable_is_missing(self) -> None:
        with patch(
            "rtree_workflow.git_ops.subprocess.run",
            side_effect=FileNotFoundError("git"),
        ):
            status = rtree_inspect(self.root)
            self.assertTrue(status["ok"], status)
            self.assertIsNone(status["git"]["ancestor_root"])
            plan = rtree_plan(self.root)
            self.assertTrue(plan["ok"], plan)
            self.assertEqual(plan["git_init"], "empty_v2")
            rejected = rtree_apply(self.root, init_git=True)
            self.assertFalse(rejected["ok"], rejected)
            self.assertIn("无法运行 Git", rejected["error"])
            self.assertEqual(rejected["changed"], [])
            result = rtree_apply(self.root, init_git=False)
            self.assertTrue(result["ok"], result)

    def test_empty_bootstrap_and_idempotency(self) -> None:
        self._require_git()
        self._write(".DS_Store", b"ignored")
        self._write("Thumbs.db", b"ignored too")
        result = rtree_inspect(self.root)
        self.assertEqual(result["state"], "Empty")
        self.assertIsNone(result["git"]["ancestor_root"])
        plan = rtree_plan(self.root)
        self.assertEqual(plan["git_init"], "empty_v2")
        self.assertFalse(plan["needs_confirmation"])
        self.assertIn("AGENTS.md", plan["create"])
        self.assertFalse((self.root / ".git").exists())
        result = rtree_apply(self.root)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self._git("ls-tree", "-r", "repo-publish"), b"")
        self.assertEqual(self._git("log", "-1", "--format=%s").strip(),
                         b"chore: initial empty commit")
        self.assertEqual(self._git("branch", "--show-current").strip(),
                         b"rtree-workflow")
        branches = self._git("for-each-ref", "--format=%(refname:short)",
                             "refs/heads").splitlines()
        self.assertEqual(set(branches), {b"rtree-workflow", b"repo-publish"})
        self.assertTrue((self.root / ".rtree/.scratch/.gitignore").is_file())
        for name in HOOK_NAMES:
            installed = self.root / ".git/hooks" / name
            canonical = _REPO / "templates/git/hooks" / name
            self.assertEqual(installed.read_bytes(), canonical.read_bytes())
        entry = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(self.root.name, entry)
        self.assertIn("TBD", entry)
        self.assertNotIn("{{", entry)
        actual = rtree_validate(self.root)
        self.assertTrue(actual["ok"], actual)
        self.assertEqual(actual["info"], [])
        self.assertTrue((self.root / WORKFLOW_SKILL).is_file())
        repeated = rtree_apply(self.root)
        self.assertTrue(repeated["ok"], repeated)
        self.assertEqual(repeated["changed"], [])

    def test_local_takeover_preserves_raw_bytes_and_customer_files(
        self) -> None:
        sources = {name: index.to_bytes(1, "big") + b"\r\n" + b"\xff"
                   for index, name in enumerate(RULE_FILES)}
        for name, data in sources.items():
            self._write(name, data)
        self._write("README.md", "保留现有说明\n")
        self._write(".rtree/STATE.md", "# 保留现有状态\n")
        self._write("pyproject.toml", '[project]\nname = "sample"\n'
                    "[tool.pytest.ini_options]\n[tool.ruff]\n")
        facts = rtree_inspect(self.root)
        self.assertEqual(facts["state"], "LocalCodeNoGit")
        self.assertEqual(facts["project_name"], "sample")
        self.assertEqual({rule["status"] for rule in facts["rules"]},
                         {"untracked"})
        blocked = rtree_apply(self.root)
        self.assertTrue(blocked["needs_confirmation"], blocked)
        self.assertEqual(blocked["plan"], rtree_plan(self.root))
        self.assertEqual(blocked["changed"], [])
        self.assertFalse((self.root / ".git").exists())
        self.assertFalse((self.root / ".rtree/.manifest.json").exists())
        result = rtree_apply(self.root, confirmed=True, init_git=False)
        self.assertTrue(result["ok"], result)
        for name, content in sources.items():
            archive = self.root / ".rtree/.misc/.skill" / name
            self.assertEqual(archive.read_bytes(), content)
            if name != "AGENTS.md":
                self.assertEqual((self.root / name).read_bytes(), content)
        self.assertEqual((self.root / "README.md").read_bytes(),
                         "保留现有说明\n".encode("utf-8"))
        self.assertEqual((self.root / ".rtree/STATE.md").read_bytes(),
                         "# 保留现有状态\n".encode("utf-8"))
        entry = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("`python -m pytest`", entry)
        self.assertIn("`ruff check .`", entry)
        self.assertEqual(len(result["manifest"]["migrated_rules"]), 5)
        repeated = rtree_apply(self.root, init_git=False)
        self.assertTrue(repeated["ok"], repeated)
        self.assertEqual(repeated["changed"], [])

    def test_existing_git_rules_tracked_without_modifying_index_or_head(
        self) -> None:
        self._init_existing()
        self._write("AGENTS.md", "tracked original")
        self._write("CLAUDE.md", "tracked original 2")
        self._write("business.txt", "shipping content")
        self._git("add", "CLAUDE.md", "business.txt")
        self._git("commit", "-m", "product baseline")
        self._write(".cursorrules", "untracked original")
        self._write("staged.txt", "staged business")
        self._git("add", "staged.txt")
        head = self._git("rev-parse", "HEAD")
        index = (self.root / ".git/index").read_bytes()
        facts = rtree_inspect(self.root)
        self.assertEqual(facts["state"], "GitRepo")
        self.assertIsNone(facts["git"]["ancestor_root"])
        self.assertEqual({rule["path"]: rule[
            "status"] for rule in facts["rules"]},
                         {"AGENTS.md": "untracked", "CLAUDE.md": "tracked",
                          ".cursorrules": "untracked"})
        self.assertTrue(rtree_apply(self.root)["needs_confirmation"])
        self.assertFalse((self.root / ".rtree").exists())
        result = rtree_apply(self.root, confirmed=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self._git("rev-parse", "HEAD"), head)
        self.assertEqual((self.root / ".git/index").read_bytes(), index)
        self.assertEqual(self._git("show", "main:CLAUDE.md"),
                         b"tracked original 2")
        self.assertEqual((
            self.root / ".rtree/.misc/.skill/AGENTS.md").read_bytes(),
                         b"tracked original")

    def test_non_invasive_plan_keeps_all_rules(self) -> None:
        self._write("AGENTS.md", "keep exact bytes")
        self._write("GEMINI.md", "keep these too")
        plan = rtree_plan(self.root, "non_invasive")
        self.assertEqual(plan["migrations"], [])
        self.assertIn("AGENTS.md", plan["retain"])
        self.assertTrue(rtree_apply(self.root,
            "non_invasive")["needs_confirmation"])
        result = rtree_apply(self.root, "non_invasive", False, True)
        self.assertTrue(result["ok"], result)
        self.assertEqual((self.root / "AGENTS.md").read_bytes(),
            b"keep exact bytes")
        self.assertEqual((self.root / "GEMINI.md").read_bytes(),
            b"keep these too")
        self.assertEqual(result["manifest"]["migrated_rules"], [])
        self.assertFalse((self.root / ".rtree/.misc/.skill/AGENTS.md").exists())
        self.assertTrue((self.root / WORKFLOW_SKILL).is_file())

    def test_confirmed_fingerprint_rejects_stale_plan(self) -> None:
        self._write("AGENTS.md", "original evidence")
        plan = rtree_plan(self.root)
        self._write("AGENTS.md", "updated after confirmation")
        applied = rtree_apply(
            self.root, init_git=False, confirmed=True,
            expected_fingerprint=plan["fingerprint"],
        )
        self.assertTrue(applied["needs_confirmation"], applied)
        self.assertEqual(applied["changed"], [])
        self.assertFalse((self.root / ".rtree").exists())

    def test_archive_collision_stops_all_writes(self) -> None:
        self._write("AGENTS.md", "project original")
        self._write(".rtree/.misc/.skill/AGENTS.md", "different archive")
        result = rtree_apply(self.root, confirmed=True)
        self.assertFalse(result["ok"])
        self.assertTrue(result["plan"]["conflicts"])
        self.assertEqual(result["changed"], [])
        self.assertFalse((self.root / ".git").exists())

    def test_package_cargo_make_go_and_python_310_detection(self) -> None:
        self._write("package.json", json.dumps({
            "name": "sample-js", "scripts": {"build": "next build",
                "test": "vitest"},
        }))
        self._write("pnpm-lock.yaml", "lockfileVersion: 9")
        self.assertEqual(rtree_inspect(self.root)["commands"]["build"],
                         "pnpm run build")
        (self.root / "package.json").unlink()
        self._write("Cargo.toml", '[package]\nname = "sample-rust"\n')
        self.assertEqual(rtree_inspect(self.root)["commands"]["lint"],
            "cargo clippy")
        (self.root / "Cargo.toml").unlink()
        self._write("go.mod", "module example.org/sample-go\n")
        self.assertEqual(rtree_inspect(self.root)["commands"]["test"],
            "go test ./...")
        self._write("Makefile",
            ".PHONY: build check lint\nbuild:\ncheck:\nlint:\n")
        self.assertEqual(rtree_inspect(self.root)["commands"]["test"],
            "make check")
        self._write("pyproject.toml",
            '[project]\nname = "sample-py"\n[tool.ruff]\n')
        with patch.object(detector, "tomllib", None):
            self.assertEqual(rtree_inspect(self.root)["project_name"],
                "sample-py")

    def test_validate_reports_spec_repository_exception_as_info(self) -> None:
        self._require_git()
        applied = rtree_apply(self.root)
        self.assertTrue(applied["ok"], applied)
        agents = self.root / "AGENTS.md"
        self._write(
            "AGENTS.md",
            agents.read_text(encoding="utf-8") + "\n这里是规范母库。\n",
        )
        template = "templates/root/AGENTS.md.tpl"
        self._write(template, (_REPO / template).read_bytes())
        self._git("add", "--force", "AGENTS.md")

        actual = rtree_validate(self.root)

        self.assertTrue(actual["ok"], actual)
        self.assertEqual(actual["errors"], [])
        self.assertEqual(actual["warnings"], [])
        self.assertEqual(
            actual["info"],
            ["规范母库例外：允许追踪元数据，仍检查钩子和模板漂移。"],
        )

    def test_validate_reports_drift_without_rewriting_anything(self) -> None:
        self._require_git()
        self.assertTrue(rtree_apply(self.root)["ok"])
        text = ("# Entry\n\n## 二、R-Tree 核心工作流铁律\n"
                "\n## Git `workflow` 分支\n- `workflow` 分支。\n"
                "[坏链接](missing.md)\n`{{BUILD_CMD}}`\n" + "超行\n" * 86)
        sentinels = [self._write("AGENTS.md", text),
                     self._write(".rtree/STATE.md", "state\n" * 91),
                     self._write(".rtree/DECISION.md", "decision\n" * 101),
                     self._write(".git/hooks/pre-push", "#!/bin/sh\nexit 0\n")]
        (self.root / ".rtree/.manifest.json").unlink()
        expected = [path.read_bytes() for path in sentinels]
        actual = rtree_validate(self.root)
        self.assertFalse(actual["ok"])
        errors = "\n".join(actual["errors"])
        for marker in ("铁律", "旧 workflow", ".rtree/.misc/", "断链", "占位符",
                       "pre-push", "指纹清单", "85", "90", "100"):
            self.assertIn(marker, errors)
        self.assertEqual([path.read_bytes() for path in sentinels], expected)

    def test_upgrade_is_targeted_dry_run_and_idempotent(self) -> None:
        self._require_git()
        self.assertTrue(rtree_apply(self.root)["ok"])
        agents = self._write(
            "AGENTS.md",
            "# 规范母库入口\r\n\r\n## 路由\r\n"
            "| 临时 | [.scratch/](<.rtree/.scratch/>) |\r\n"
            "\r\n## 二、R-Tree 核心工作流铁律\r\n废弃内容\r\n"
            "### 下级标题\r\n也应删除\r\n\r\n## Git `workflow` 分支隔离\r\n"
            "- **规范母库例外**：保留此行。\r\n"
            "- 不得推送 `workflow` 分支。\r\n\r\n"
            "## 项目自定义命令\r\n- `task workflow`\r\n",
        )
        state = self._write(".rtree/STATE.md", "# 业务状态\n")
        overview = self._write(".rtree/OVERVIEW.md", "# 业务架构\n")
        hook = self.root / ".git/hooks/pre-push"
        original = hook.read_bytes().replace(b"rtree-workflow", b"workflow")
        hook.write_bytes(original)
        manifest = self.root / ".rtree/.manifest.json"
        manifest.unlink()
        before = agents.read_bytes()
        dry = rtree_upgrade(self.root, dry_run=True, upgrade_root_agents=True)
        self.assertTrue(dry["ok"], dry)
        self.assertIn("AGENTS.md", dry["proposed"])
        self.assertEqual(agents.read_bytes(), before)
        self.assertEqual(hook.read_bytes(), original)
        self.assertFalse(manifest.exists())
        result = rtree_upgrade(self.root, upgrade_root_agents=True)
        self.assertTrue(result["ok"], result)
        text = agents.read_text(encoding="utf-8")
        self.assertIn("`rtree-workflow` 分支", text)
        self.assertNotIn("铁律", text)
        self.assertNotIn("下级标题", text)
        self.assertEqual(text.count("](.rtree/.misc/)"), 1)
        self.assertIn("**规范母库例外**：保留此行", text)
        self.assertIn("`task workflow`", text)
        self.assertEqual(state.read_bytes(), "# 业务状态\n".encode())
        self.assertEqual(overview.read_bytes(), "# 业务架构\n".encode())
        self.assertTrue(manifest.exists())
        self.assertIn(b"\r\n", agents.read_bytes())
        self.assertEqual(rtree_upgrade(self.root,
            upgrade_root_agents=True)["changed"], [])

    def test_unknown_customer_hook_is_preserved(self) -> None:
        self._init_existing()
        hook = self._write(".git/hooks/pre-push", "private custom hook")
        for result in (rtree_apply(self.root), rtree_upgrade(self.root)):
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["changed"], [])
        self.assertEqual(hook.read_bytes(), b"private custom hook")
        self.assertFalse((self.root / ".rtree").exists())

    def test_snapshot_excludes_scratch_and_preserves_index_and_main(
        self) -> None:
        self._init_existing()
        self._write("product.txt", "customer files")
        self._git("add", "product.txt")
        self._git("commit", "-m", "product baseline")
        self.assertTrue(rtree_apply(self.root)["ok"])
        manifest_path = self.root / MANIFEST_PATH
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.pop("git_model")
        manifest.pop("publish_branch")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self._git("branch", "-D", "repo-publish")
        self._write(".rtree/.scratch/debug.md", "do not snapshot")
        self._write(".rtree/.misc/业务 空格.md", "keep")
        self._write("staged.txt", "staged unrelated")
        self._git("add", "staged.txt")
        before = {"head": self._git("rev-parse", "main"),
                  "index": (self.root / ".git/index").read_bytes()}
        result = rtree_snapshot(self.root, "记录状态")
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["changed"])
        self.assertEqual(self._git("branch",
            "--show-current").strip(), b"main")
        self.assertEqual(self._git("rev-parse", "main"), before["head"])
        self.assertEqual((self.root / ".git/index").read_bytes(),
            before["index"])
        tree = self._git("ls-tree", "-r", "-z", "--name-only",
            "rtree-workflow")
        self.assertIn(b"AGENTS.md\0", tree)
        self.assertIn(b".rtree/STATE.md\0", tree)
        self.assertIn(".rtree/.misc/业务 空格.md\0".encode(), tree)
        self.assertIn(b"product.txt\0", tree)
        self.assertNotIn(b".scratch/", tree)
        self.assertNotIn(b"staged.txt", tree)
        self.assertTrue((self.root / ".rtree/.scratch/debug.md").exists())
        repeated = rtree_snapshot(self.root)
        self.assertFalse(repeated["changed"])
        self.assertEqual(repeated["commit"], result["commit"])


if __name__ == "__main__":
    unittest.main()
