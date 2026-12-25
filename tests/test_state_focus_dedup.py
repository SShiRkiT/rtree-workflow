"""Verify STATE.md Current Focus deduplication SOP, template, and warnings."""

import json
from pathlib import Path

import pytest

from rtree_workflow.engine import (
    rtree_apply,
    rtree_sync_check,
    rtree_upgrade,
    rtree_validate,
)
from rtree_workflow.models import MANIFEST_PATH, WORKFLOW_SKILL

_REPO = Path(__file__).resolve().parents[1]
_NO_GIT_WARNING = "非 Git 仓库，跳过双钩子校验。"
_STATE_TPL = _REPO / "templates/.rtree/STATE.md.tpl"
_SKILL_COPIES = (
    _REPO / "skills/rtree-workflow/SKILL.md",
    _REPO / "templates" / WORKFLOW_SKILL,
    _REPO / WORKFLOW_SKILL,
)


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Create a freshly initialized non-Git project from canonical templates."""
    applied = rtree_apply(tmp_path, init_git=False)
    assert applied["ok"], applied
    return tmp_path


def test_skill_copies_and_state_template_encode_focus_dedup_rules() -> None:
    """All three Skill copies and STATE.md.tpl match and retain LF bytes."""
    contents = [path.read_bytes() for path in _SKILL_COPIES]
    assert contents[0] == contents[1] == contents[2]
    assert b"\r\n" not in contents[0]
    skill_text = contents[0].decode("utf-8")
    assert "## 二、事件驱动写时机" in skill_text
    assert "## 三、主从职责与收尾核验（DoD）" in skill_text
    write_section = skill_text.split("## 二、事件驱动写时机", 1)[1].split(
        "## 三、主从职责与收尾核验（DoD）", 1
    )[0]
    dod_section = skill_text.split("## 三、主从职责与收尾核验（DoD）", 1)[1].split(
        "## 四、", 1
    )[0]
    for rule in (
        "## 1. 当前研发焦点（Current Focus）", "当前无进行中节点",
        "## 3. 阶段进度总览", "## 5. 最近更新", "当前焦点",
        "仅允许记录进行中", "阻塞中的活跃节点", "验收完成（`[x]`）",
        "发版完成", "已取消（`[-]`）", "移出",
    ):
        assert rule in write_section
    assert "第二节 `STATE.md` 去冗余规则" in dod_section
    assert "核验焦点" in dod_section
    assert "90 行上限" in write_section

    tpl_bytes = _STATE_TPL.read_bytes()
    assert b"\r\n" not in tpl_bytes
    tpl_text = tpl_bytes.decode("utf-8")
    assert "<!--" in tpl_text
    assert "当前无进行中节点" in tpl_text
    assert "## 5. 最近更新（Recent Updates）" in tpl_text
    assert len(tpl_text.splitlines()) <= 90
    for text in (write_section, tpl_text):
        assert "至少两期的已完成阶段" in text
        assert "每连续五个" in text
        assert "保留各阶段详档链接" in text


def test_fresh_apply_renders_state_template_with_zero_focus_warnings(
    project: Path,
) -> None:
    """Newly rendered STATE.md triggers no focus warnings or errors."""
    sync = rtree_sync_check(project)
    assert sync["ok"], sync
    assert sync["errors"] == []
    assert sync["warnings"] == []
    assert sync["suggestions"] == []

    validated = rtree_validate(project)
    assert validated["ok"], validated
    assert validated["errors"] == []
    assert validated["warnings"] == [_NO_GIT_WARNING]


def test_upgrade_refreshes_skill_and_hashes_without_overwriting_state(
    project: Path,
) -> None:
    """Upgrading refreshes Skill and manifest hashes while keeping STATE.md."""
    custom_state = (
        "# 存量项目状态\n\n"
        "## 1. 当前研发焦点（Current Focus）\n\n"
        "- 当前无进行中节点。\n"
    )
    _write(project, ".rtree/STATE.md", custom_state)
    _write(project, WORKFLOW_SKILL, "# old skill\n")
    manifest_path = project / MANIFEST_PATH
    manifest = json.loads(manifest_path.read_bytes())
    manifest["templates_sha256"][".rtree/STATE.md"] = "0" * 64
    manifest["templates_sha256"][WORKFLOW_SKILL] = "1" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    preview = rtree_upgrade(project, dry_run=True)
    assert preview["ok"], preview
    assert set(preview["proposed"]) == {WORKFLOW_SKILL, MANIFEST_PATH}
    assert preview["changed"] == []

    upgraded = rtree_upgrade(project)
    assert upgraded["ok"], upgraded
    assert set(upgraded["changed"]) == {WORKFLOW_SKILL, MANIFEST_PATH}
    assert (project / ".rtree/STATE.md").read_text(encoding="utf-8") == custom_state
    assert (project / WORKFLOW_SKILL).read_bytes() == _SKILL_COPIES[1].read_bytes()

    validated = rtree_validate(project)
    assert validated["ok"], validated
    assert validated["errors"] == []
    assert validated["warnings"] == [_NO_GIT_WARNING]


@pytest.mark.parametrize("focus_line", [
    "- `[x]` M08 累计复核已完成",
    "- [x] M08 累计复核",
    "- `[-]` 废弃方案",
    "- 节点 A：`[x]` 已完成",
    "| M08 | `[x]` 已完成 |",
    "- M08 发布（已完成）",
    "- M08 发布（已发版 v1.0.6）",
    "- 节点 B：已取消",
    "- 已发版：v2.3.0 公开树发布",
])
def test_focus_section_stale_entries_emit_gentle_warning_without_breaking_ok(
    project: Path, focus_line: str,
) -> None:
    """Stale Current Focus entries warn gently without failing validation."""
    _write(project, ".rtree/STATE.md", (
        "# 示例项目状态\n\n"
        "## 1. 当前研发焦点（Current Focus）\n\n"
        f"{focus_line}\n\n"
        "## 3. 阶段进度总览（Stages & Features Overview）\n\n"
        "- `[x]` M08 累计复核\n"
    ))

    sync = rtree_sync_check(project)
    assert sync["ok"] is True, sync
    assert sync["errors"] == []
    assert len(sync["warnings"]) == 1, sync
    assert "STATE.md:5 「当前研发焦点」" in sync["warnings"][0]
    assert sync["suggestions"] == [{
        "target": ".rtree/STATE.md",
        "reason": sync["warnings"][0],
        "triggers": [".rtree/STATE.md"],
        "priority": "low",
    }]

    validated = rtree_validate(project)
    assert validated["ok"] is True, validated
    assert validated["errors"] == []
    assert sync["warnings"][0] in validated["warnings"]


def test_focus_section_warns_when_linked_detail_is_completed_or_cancelled(
    project: Path,
) -> None:
    """A Current Focus link to a completed/cancelled detail warns gently."""
    _write(
        project,
        ".rtree/.state-files/M08/01-done.md",
        "# M08-01\n\n**状态：** `[x]` 已完成\n",
    )
    _write(
        project,
        ".rtree/.state-files/M08/02-drop.md",
        "# M08-02\n\n**状态：** `[-]` 已取消\n"
        "**取消原因：** 方向调整\n"
        f"**归档引用：** `refs/tags/archive/abandoned/feat/drop/{'a' * 40}`\n",
    )
    _write(project, ".rtree/STATE.md", (
        "# 示例项目状态\n\n"
        "## 1. 当前研发焦点（Current Focus）\n\n"
        "- 正在实施：[M08-01](.state-files/M08/01-done.md)\n"
        "- 关联节点：[M08-02](.state-files/M08/02-drop.md)\n"
    ))

    sync = rtree_sync_check(project)
    assert sync["ok"] is True, sync
    assert sync["errors"] == []
    assert len(sync["warnings"]) == 2, sync
    assert "STATE.md:5" in sync["warnings"][0] and "已完成" in sync["warnings"][0]
    assert "STATE.md:6" in sync["warnings"][1] and "已取消" in sync["warnings"][1]


def test_focus_section_avoids_false_positives_on_active_comments_and_other_sections(
    project: Path,
) -> None:
    """Active/blocked entries, comments, code blocks, and other sections stay clean."""
    _write(
        project,
        ".rtree/.state-files/M09/01-active.md",
        "# M09-01\n\n**状态：** `[>]` 进行中\n",
    )
    _write(
        project,
        ".rtree/.state-files/M08/01-done.md",
        "# M08-01\n\n**状态：** `[x]` 已完成\n",
    )
    _write(project, ".rtree/STATE.md", (
        "# 示例项目状态\n\n"
        "## 1. 当前研发焦点（Current Focus）\n\n"
        "<!-- 已完成 [x] 和已取消 [-] 必须移出本节 -->\n\n"
        "- `[>]` [M09-01](.state-files/M09/01-active.md)（已替代 `[-]` 旧方案）\n"
        "- 阻塞中：等待上游接口评审（M08 已完成）\n"
        "- 当前阶段：[M09-01](.state-files/M09/01-active.md)（承接 [M08-01](.state-files/M08/01-done.md)）\n"
        "- 当前无进行中节点；完成后立即移出。\n\n"
        "```markdown\n"
        "- [x] 示例中的已完成项不应误报\n"
        "```\n\n"
        "## 3. 阶段进度总览（Stages & Features Overview）\n\n"
        "- `[x]` [M08-01](.state-files/M08/01-done.md)\n\n"
        "## 5. 最近更新（Recent Updates）\n\n"
        "- M08-01 已完成并已发版。\n"
    ))

    sync = rtree_sync_check(project)
    assert sync["ok"] is True, sync
    assert sync["errors"] == []
    assert sync["warnings"] == []
    assert sync["suggestions"] == []

    validated = rtree_validate(project)
    assert validated["ok"] is True, validated
    assert validated["errors"] == []
    assert validated["warnings"] == [_NO_GIT_WARNING]
