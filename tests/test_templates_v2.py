"""Verify v2 managed templates, package assets, and targeted migrations."""

import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rtree_workflow import _files, _markdown, engine
from rtree_workflow.detector import tomllib
from rtree_workflow.models import HOOK_NAMES, WORKFLOW_SKILL, CommandMap

_REPO = Path(__file__).resolve().parents[1]
_SCRATCH_IGNORE = ".rtree/.scratch/.gitignore"
_LEGACY_GIT = (
    "- 仅在独立的 `rtree-workflow` 分支跟踪 `AGENTS.md` 与 `.rtree/` 内的工作流元数据，"
    "禁止混入产品分支或发布到客户远端。\n"
    "- 启用 `pre-merge-commit` 和 `pre-push` 硬拦截。前者拒绝包含工作流元数据改动的"
    "自动合并提交，并拦截 `rtree-workflow` 向 `main`、`master` 或 `release*` 的"
    "自动合并提交；后者拒绝推送 `rtree-workflow`，并检查待推送提交是否包含工作流元数据。\n"
    "- 本地钩子不是权限边界：快进合并及冲突后手动提交不会经过 `pre-merge-commit`。"
    "客户远端须另启分支保护和服务端路径校验。\n"
)
_LEGACY_SYNC = (
    "每完成或取消一个功能节点，都必须在阶段 Commit 前同步更新 "
    "[STATE.md](.rtree/STATE.md) 与对应的 "
    "`.rtree/.state-files/<stage>/<feature>.md`，"
    "确保状态一致。完成时记录验收结果；取消时记录原因、是否回退及回退基线，涉及方向"
    "变更时一并关联 ADR。\n"
)


class TemplatesV2Tests(unittest.TestCase):
    """Exercise rendering, package assets, and managed migrations."""

    def setUp(self) -> None:
        self.commands: CommandMap = {
            "build": "python -m build",
            "test": "python -m unittest discover -s tests",
            "lint": "ruff check src tests",
        }
        self.canonical = _files.render(
            _files.documents()["AGENTS.md"], "示例项目", self.commands
        ).decode("utf-8")

    def test_documents_include_every_markdown_and_hidden_asset(self) -> None:
        source = _files.template_root()
        expected: dict[str, Path] = {}
        for folder in (source / "root", source / ".rtree"):
            for path in sorted(folder.rglob("*.md.tpl")):
                relative = path.relative_to(folder if folder.name == "root"
                                            else source)
                expected[relative.as_posix().removesuffix(".tpl")] = path
        markdown_names = list(expected)
        for name in (_SCRATCH_IGNORE, WORKFLOW_SKILL):
            expected[name] = source / name
        actual = engine._managed_documents()
        self.assertEqual(actual, expected)
        self.assertEqual(
            list(actual), markdown_names + [_SCRATCH_IGNORE, WORKFLOW_SKILL],
        )
        self.assertEqual(list(actual), list(engine._managed_documents()))
        for name, path in actual.items():
            with self.subTest(destination=name):
                rendered = _files.render(path, "示例项目", self.commands)
                self.assertIsInstance(rendered, bytes)
                self.assertNotIn(b"{{", rendered)
                self.assertFalse(name.endswith(".tpl"))
        for name in (_SCRATCH_IGNORE, WORKFLOW_SKILL):
            with self.subTest(asset=name):
                self.assertEqual(
                    _files.render(actual[name], "示例项目", self.commands),
                    actual[name].read_bytes(),
                )

    def test_hidden_assets_participate_in_manifest_hashes(self) -> None:
        source = _files.template_root()
        hashes = engine._manifest_data({}, {})["templates_sha256"]
        self.assertEqual(set(hashes), set(engine._managed_documents()))
        with tempfile.TemporaryDirectory(prefix="rtree-v2-") as directory:
            copied = Path(directory) / "templates"
            shutil.copytree(source, copied)
            assets = (_SCRATCH_IGNORE, WORKFLOW_SKILL)
            for name in assets:
                original = (source / name).read_bytes()
                self.assertEqual(hashes[name], hashlib.sha256(original).hexdigest())
                (copied / name).write_bytes(original + b"# changed\n")
            with (
                patch.object(_files, "template_root", return_value=copied),
                patch.object(engine, "template_root", return_value=copied),
            ):
                changed = engine._manifest_data({}, {})["templates_sha256"]
            self.assertEqual(
                {name for name in hashes if hashes[name] != changed[name]},
                set(assets),
            )

    def test_agents_render_contains_v2_branch_and_push_rules(self) -> None:
        for marker in (
            "`rtree-workflow`", "`repo-publish`", "全量研发主线", "纯净对外发布",
            "新建项目不建本地 `main`", "接管项目保留原 `main`",
            "`feat/*`", "`fix/*`", "`refactor/*`", "不改总索引 `STATE.md`",
            ".rtree/.state-files/<stage>/<feat>.md", "`rtree_publish`",
            "严禁将 `rtree-workflow` 直接合并", "`repo-publish:main`",
            "`git push --tags`", "`pre-merge-commit`", "`pre-push`",
            "`archive/<branch>`", "`release-base/vX.Y.Z`", "`vX.Y.Z`",
            "`hotfix/*`", "本地钩子非权限边界", "分支保护",
            "纯文本可跟踪入 `rtree-workflow`", ".scratch/.tmp/",
            ".scratch/.gitignore",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.canonical)
        self.assertNotIn("{{", self.canonical)
        self.assertNotIn("新会话", self.canonical)
        self.assertNotIn("会话收尾同步门禁", self.canonical)
        self.assertIn("主动调用 `skill` 工具加载 `rtree-workflow`", self.canonical)
        self.assertIn(f"`{WORKFLOW_SKILL}`", self.canonical)
        self.assertIn("## 四、持续同步与提交门禁", self.canonical)
        self.assertIn("提交前运行 `rtree_sync_check` 或 `rtree_validate`", self.canonical)
        self.assertNotIn("事件驱动写入时机", self.canonical)
        self.assertEqual(_markdown.placeholders(self.canonical), [])
        self.assertEqual(_markdown.agents_drift(self.canonical), [])
        self.assertLessEqual(len(self.canonical.splitlines()), 85)

    def test_upgrade_preserves_custom_commands_and_sections(self) -> None:
        custom_commands = (
            "## 三、常用工程命令速查\n\n"
            "| 用途 | 命令 |\n| --- | --- |\n"
            "| 构建 | `make product-build WORKFLOW=workflow` |\n"
            "| 测试 | `pytest -m customer --maxfail=1` |\n"
            "| 检查 | `ruff check business/` |\n\n"
            "```markdown\n## Git 客户主线隔离\n"
            "| 临时 | [.scratch/](.rtree/.scratch/) |\n```\n\n"
        )
        custom_child = (
            "### 项目部署约束\n\n"
            "部署前执行 `make customer-release`，保留客户审批记录。\n\n"
        )
        custom_tail = "## 五、自定义规范\n\n此段必须逐字保留。\n"
        for title in (
            "Git `rtree-workflow` 分支隔离", "Git 客户主线隔离",
            "Git `workflow` 分支隔离",
        ):
            for newline in ("\n", "\r\n"):
                with self.subTest(title=title, newline=repr(newline)):
                    legacy = (
                        "# 项目自定义入口\n\n## 一、路由\n\n"
                        "新会话先读当前进度，其余按任务需要逐层打开。\n\n"
                        "| 用途 | 入口 | 时机 | 项目约束 |\n"
                        "| --- | --- | --- | --- |\n"
                        "| 新会话必读 | [STATE.md](.rtree/STATE.md) | "
                        "任务启动 | 按项目准备输入 |\n"
                        "| 临时推演 | [.scratch/](<.rtree/.scratch/>) | "
                        "不提交草稿 | 客户资料先脱敏 |\n"
                        "\n## 二、" + title + "\n\n" + _LEGACY_GIT
                        + "\n- **规范母库例外**。此项必须保留。\n\n"
                        + custom_child + custom_commands
                        + "## 四、会话收尾同步门禁（Definition of Done）\n\n"
                        + _LEGACY_SYNC + "\n项目自定义收尾要求逐字保留。\n\n"
                        + custom_tail
                    ).replace("\n", newline)
                    self.assertIn(
                        "legacy_workflow_branch",
                        _markdown.agents_drift(legacy),
                    )
                    upgraded = _markdown.upgrade_agents(legacy, self.canonical)
                    for preserved in (
                        custom_commands, custom_child, custom_tail,
                        "- **规范母库例外**。此项必须保留。\n",
                        "项目自定义收尾要求逐字保留。\n",
                    ):
                        self.assertIn(
                            preserved.replace("\n", newline), upgraded
                        )
                    self.assertIn("`repo-publish`", upgraded)
                    self.assertIn("`rtree_publish`", upgraded)
                    self.assertIn(".scratch/.tmp/", upgraded)
                    self.assertIn("客户资料先脱敏", upgraded)
                    self.assertNotIn("禁止混入产品分支", upgraded)
                    self.assertNotIn("阶段 Commit 前同步更新", upgraded)
                    self.assertNotIn("新会话", upgraded)
                    self.assertNotIn("会话收尾同步门禁", upgraded)
                    self.assertIn("任务启动、恢复或切换前先读", upgraded)
                    self.assertIn("按项目准备输入", upgraded)
                    self.assertIn("持续同步与提交门禁", upgraded)
                    self.assertIn(f"`{WORKFLOW_SKILL}`", upgraded)
                    self.assertEqual(_markdown.agents_drift(upgraded), [])
                    self.assertEqual(
                        _markdown.upgrade_agents(upgraded, self.canonical),
                        upgraded,
                    )
                    if newline == "\r\n":
                        self.assertNotIn("\n", upgraded.replace("\r\n", ""))

    def test_upgrade_ignores_fenced_and_commented_legacy_content(self) -> None:
        custom = (
            "\n## 项目附录\n\n```markdown\n"
            "## Git 客户主线隔离\n" + _LEGACY_GIT + "```\n\n"
            "<!--\n## Git 客户主线隔离\n" + _LEGACY_GIT + "-->\n"
        )
        original = self.canonical + custom
        self.assertEqual(_markdown.agents_drift(original), [])
        self.assertEqual(
            _markdown.upgrade_agents(original, self.canonical), original
        )

    def test_scratch_gitignore_tracks_notes_and_ignores_outputs(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("Git executable not available")
        with tempfile.TemporaryDirectory(prefix="rtree-ignore-") as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--template="],
                capture_output=True, check=True,
            )
            scratch = root / ".rtree/.scratch"
            scratch.mkdir(parents=True)
            shutil.copyfile(_files.documents()[_SCRATCH_IGNORE],
                            scratch / ".gitignore")
            allowed = ("notes.md", "analysis.txt", "nested/research.md")
            ignored = (
                ".tmp/output.txt", "a.log", "a.dump", "a.zip", "a.tar",
                "a.tar.gz", "a.tgz", "a.7z", "a.env", "a.env.local",
                ".env", ".env.production", "a.pem", "a.key",
            )
            for name in allowed + ignored:
                result = subprocess.run(
                    ["git", "-C", str(root), "check-ignore", "--no-index",
                     "--quiet", f".rtree/.scratch/{name}"],
                    capture_output=True, check=False,
                )
                with self.subTest(name=name):
                    self.assertEqual(result.returncode, int(name in allowed))

    @unittest.skipIf(tomllib is None, "TOML parser requires Python 3.11+")
    def test_pyproject_packages_hidden_asset_and_hooks(self) -> None:
        assert tomllib is not None
        config = tomllib.loads((_REPO / "pyproject.toml").read_text("utf-8"))
        data_files = config["tool"]["setuptools"]["data-files"]
        self.assertIn(
            "templates/" + _SCRATCH_IGNORE,
            data_files["share/rtree-workflow/templates/.rtree/.scratch"],
        )
        self.assertEqual(
            set(data_files["share/rtree-workflow/templates/git/hooks"]),
            {f"templates/git/hooks/{name}" for name in HOOK_NAMES},
        )
        packaged: set[Path] = set()
        for patterns in data_files.values():
            for pattern in patterns:
                packaged.update(path.resolve() for path in _REPO.glob(pattern))
        templates = {path.resolve() for path in _files.documents().values()}
        self.assertTrue(templates <= packaged)


if __name__ == "__main__":
    unittest.main()
