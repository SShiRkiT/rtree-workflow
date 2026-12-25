"""Exercise M04 validation, read-only diagnostics, and Skill distribution."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from rtree_workflow import cli, git_ops
from rtree_workflow.engine import (
    rtree_apply,
    rtree_sync_check,
    rtree_upgrade,
    rtree_validate,
)
from rtree_workflow.models import MANIFEST_PATH, WORKFLOW_SKILL

_TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
_SOURCE = "src/demo.py"
_STAGE = ".rtree/.state-files/M04-demo/_stage.md"
_DETAIL = ".rtree/.state-files/M04-demo/01-demo.md"
_INDEX = ".rtree/DECISION.md"
_ADR = ".rtree/.decisions-files/0001-demo.md"
_STATE_CONFLICT = (
    f"状态冲突：STATE.md:3 为 active，详档 {_DETAIL}:3 为 completed"
)


def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _git(root: Path, *args: str) -> str:
    return git_ops.git(root, *args).decode("utf-8").strip()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Create an isolated Git project with a clean workflow baseline."""
    if shutil.which("git") is None:
        pytest.skip("Git executable not available")
    applied = rtree_apply(tmp_path)
    assert applied["ok"], applied
    _write(tmp_path, _SOURCE, "VALUE = 1\n")
    _git(tmp_path, "add", "--all")
    tree = _git(tmp_path, "write-tree")
    baseline = _git(
        tmp_path, "-c", "user.name=M04 Test", "-c", "user.email=test@localhost",
        "-c", "commit.gpgsign=false",
        "commit-tree", tree, "-p", "HEAD", "-m", "M04 test baseline",
    )
    _git(tmp_path, "update-ref", "refs/heads/rtree-workflow", baseline)
    return tmp_path


def _index_state(root: Path, detail: str) -> None:
    _write(root, ".rtree/STATE.md", (
        "# 研发状态\n\n"
        f"- `[>]` [功能节点](<{_DETAIL.removeprefix('.rtree/')}>)\n"
        f"- `[x]` [阶段节点](<{_STAGE.removeprefix('.rtree/')}>)\n"
        "- `[x]` [模板阶段](<.state-files/M01-foundation/_stage.md>)\n"
        "- `[ ]` [模板功能](<.state-files/M01-foundation/01-feature-template.md>)\n"
    ))
    _write(root, _DETAIL, detail)
    _write(root, _STAGE, "# 历史阶段\n\n仅记录目标，没有状态字段。\n")


@pytest.mark.parametrize("branch", ["rtree-workflow", "feat/demo"])
def test_validate_classifies_state_conflict_by_branch(
    project: Path, branch: str,
) -> None:
    if branch != "rtree-workflow":
        _git(project, "switch", "-c", branch)
    _index_state(project, "# 功能详档\n\n**状态：** `[x]` 已完成。\n")

    result = rtree_validate(project)

    if branch == "rtree-workflow":
        assert result["ok"] is False
        assert result["errors"] == [_STATE_CONFLICT]
        assert result["warnings"] == []
    else:
        assert result["ok"] is True
        assert result["errors"] == []
        assert result["warnings"] == [
            f"{_STATE_CONFLICT}；特性分支暂缓更新总索引",
        ]


def test_validate_ignores_legacy_and_template_details_without_state(
    project: Path,
) -> None:
    _index_state(project, "# 历史功能详档\n\n仅记录验收结果，没有状态字段。\n")

    result = rtree_validate(project)

    assert result["ok"] is True
    assert result["errors"] == result["warnings"] == []


def _index_adr(root: Path, status: str) -> None:
    _write(root, _INDEX, (
        "# 决策索引\n\n"
        "| 编号 | 状态 |\n"
        "| --- | --- |\n"
        f"| [ADR-0001](<{_ADR.removeprefix('.rtree/')}>) | {status} |\n"
    ))


def _write_adr(root: Path, name: str, status: str) -> None:
    _write(root, name, f"# ADR 测试详档\n\n**状态：** {status}\n")


def test_validate_normalizes_equivalent_adr_statuses(project: Path) -> None:
    _index_adr(project, "Accepted")
    _write_adr(project, _ADR, "Accepted & Implemented")

    result = rtree_validate(project)

    assert result["ok"] is True
    assert result["errors"] == result["warnings"] == []


def test_validate_rejects_indexed_adr_when_file_is_missing(project: Path) -> None:
    _index_adr(project, "Accepted")

    result = rtree_validate(project)

    assert result["ok"] is False
    target = _ADR.removeprefix(".rtree/")
    assert f"DECISION.md:5 指向缺失 ADR：{target}" in result["errors"]
    assert result["warnings"] == []


def test_validate_rejects_unindexed_accepted_adr(project: Path) -> None:
    _write_adr(project, _ADR, "Accepted")

    result = rtree_validate(project)

    assert result["ok"] is False
    assert result["errors"] == [f"ADR 未登记：{_ADR}:3"]
    assert result["warnings"] == []


def test_validate_ignores_unindexed_proposed_adr_and_adr_template(
    project: Path,
) -> None:
    _write_adr(project, _ADR, "Proposed")
    _write_adr(project, ".rtree/.decisions-files/0000-adr-template.md", "Accepted")

    result = rtree_validate(project)

    assert result["ok"] is True
    assert result["errors"] == result["warnings"] == []


def test_sync_check_has_no_suggestions_for_clean_worktree(project: Path) -> None:
    result = rtree_sync_check(project)

    assert result["ok"] is True
    assert result["branch"] == "rtree-workflow"
    assert result["changes"] == result["suggestions"] == []


def test_sync_check_suggests_detail_for_source_without_state_change(
    project: Path,
) -> None:
    _write(project, _SOURCE, "VALUE = 2\n")

    result = rtree_sync_check(project)

    assert result["ok"] is True
    assert result["changes"] == [{
        "path": _SOURCE, "scope": "unstaged", "status": "M",
    }]
    suggestions = {item["target"]: item for item in result["suggestions"]}
    detail = suggestions[".rtree/.state-files/"]
    assert detail["triggers"] == [_SOURCE]
    assert "未更新功能详档" in detail["reason"]


def test_sync_check_suggests_index_for_new_adr(project: Path) -> None:
    _write_adr(project, _ADR, "Accepted")

    result = rtree_sync_check(project)

    assert result["ok"] is True
    assert result["changes"] == [{
        "path": _ADR, "scope": "untracked", "status": "?",
    }]
    assert result["suggestions"] == [{
        "target": _INDEX,
        "reason": "ADR 文件已变更但决策索引未同步。",
        "triggers": [_ADR],
        "priority": "high",
    }]


def test_validate_diff_reports_suggestions_without_error_or_write(
    project: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    source = _write(project, _SOURCE, "VALUE = 3\n")
    _git(project, "add", _SOURCE)
    index = (project / ".git/index").read_bytes()
    refs = _git(project, "for-each-ref")
    state = (project / ".rtree/STATE.md").read_bytes()
    plain = rtree_validate(project)
    sync = rtree_sync_check(project)
    assert sync["changes"] == [{
        "path": _SOURCE, "scope": "staged", "status": "M",
    }]
    assert plain["ok"] is True
    assert plain["errors"] == plain["warnings"] == []

    assert cli.main(["validate", str(project), "--diff", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)

    assert result["ok"] is True
    assert result["errors"] == []
    assert result["info"]["sync_check"] == sync
    assert result["warnings"] == [
        f"同步提醒：{item['target']}：{item['reason']}"
        for item in sync["suggestions"]
    ]
    assert any(".rtree/.state-files/" in warning for warning in result["warnings"])
    assert (project / ".git/index").read_bytes() == index
    assert _git(project, "for-each-ref") == refs
    assert (project / ".rtree/STATE.md").read_bytes() == state
    assert source.read_bytes() == b"VALUE = 3\n"
    assert rtree_sync_check(project) == sync


def test_apply_installs_the_template_skill(tmp_path: Path) -> None:
    result = rtree_apply(tmp_path, init_git=False)

    assert result["ok"] is True, result
    assert WORKFLOW_SKILL in result["changed"]
    expected = (_TEMPLATES / WORKFLOW_SKILL).read_bytes()
    assert (tmp_path / WORKFLOW_SKILL).read_bytes() == expected
    assert result["manifest"]["templates_sha256"][WORKFLOW_SKILL] == (
        hashlib.sha256(expected).hexdigest()
    )
    validation = rtree_validate(tmp_path)
    assert validation["ok"] is True, validation


def test_upgrade_adds_missing_skill_and_preserves_custom_agents_section(
    tmp_path: Path,
) -> None:
    applied = rtree_apply(tmp_path, init_git=False)
    assert applied["ok"], applied
    skill = tmp_path / WORKFLOW_SKILL
    skill.unlink()
    manifest = tmp_path / MANIFEST_PATH
    old_manifest = json.loads(manifest.read_bytes())
    old_manifest["templates_sha256"].pop(WORKFLOW_SKILL)
    manifest.write_text(json.dumps(old_manifest), encoding="utf-8")
    custom = "## 自定义部署规范\n\n审批编号写入产品日志，不得移除。\n"
    agents = tmp_path / "AGENTS.md"
    entry = agents.read_text(encoding="utf-8")
    old_entry = "\n".join(
        line for line in entry.splitlines() if WORKFLOW_SKILL not in line
    ).replace(
        "任务启动、恢复或切换前先读", "新会话必读",
    ).replace(
        "持续同步与提交门禁", "会话收尾同步门禁",
    ).replace(
        "详则见 `rtree-workflow` Skill；提交前运行 `rtree_sync_check` 或 "
        "`rtree_validate` 核对 `.rtree/` 同步情况。",
        "每完成或取消一个功能节点，都必须在阶段 Commit 前同步更新 "
        "[STATE.md](.rtree/STATE.md) 与对应的 "
        "`.rtree/.state-files/<stage>/<feature>.md`，"
        "确保状态一致。完成时记录验收结果；取消时记录原因、是否回退及回退基线，涉及方向"
        "变更时一并关联 ADR。",
    )
    agents.write_bytes(f"{old_entry}\n\n{custom}".encode("utf-8"))
    original = agents.read_bytes()
    assert "新会话" in old_entry and "会话收尾同步门禁" in old_entry

    preview = rtree_upgrade(tmp_path, dry_run=True, upgrade_root_agents=True)
    assert preview["ok"] is True, preview
    assert set(preview["proposed"]) == {"AGENTS.md", MANIFEST_PATH, WORKFLOW_SKILL}
    assert preview["changed"] == []
    assert not skill.exists()
    assert agents.read_bytes() == original

    result = rtree_upgrade(tmp_path, upgrade_root_agents=True)

    assert result["ok"] is True, result
    assert result["changed"] == preview["proposed"]
    assert skill.read_bytes() == (_TEMPLATES / WORKFLOW_SKILL).read_bytes()
    upgraded = agents.read_text(encoding="utf-8")
    assert "新会话" not in upgraded
    assert "会话收尾同步门禁" not in upgraded
    assert "持续同步与提交门禁" in upgraded
    assert "主动调用 `skill` 工具加载 `rtree-workflow`" in upgraded
    assert WORKFLOW_SKILL in upgraded
    assert upgraded.endswith(custom)
    assert rtree_validate(tmp_path)["ok"]
    assert rtree_upgrade(tmp_path, upgrade_root_agents=True)["changed"] == []


def test_upgrade_adds_codegraph_block_to_existing_agents(tmp_path: Path) -> None:
    applied = rtree_apply(tmp_path, init_git=False)
    assert applied["ok"], applied
    agents = tmp_path / "AGENTS.md"
    current = agents.read_text(encoding="utf-8")
    marker = "<!-- codegraph-begin -->"
    old_text = current[:current.index(marker)].rstrip() + "\n"
    agents.write_text(old_text + "\n## Project rules\n\nKeep this.\n", encoding="utf-8")
    original = agents.read_bytes()

    preview = rtree_upgrade(tmp_path, dry_run=True, upgrade_root_agents=True)
    assert preview["ok"], preview
    assert "AGENTS.md" in preview["proposed"]
    assert agents.read_bytes() == original

    result = rtree_upgrade(tmp_path, upgrade_root_agents=True)
    assert result["ok"], result
    upgraded = agents.read_text(encoding="utf-8")
    assert upgraded.count(marker) == 1
    assert "`codegraph_explore`" in upgraded
    assert "Keep this." in upgraded
    assert rtree_upgrade(tmp_path, upgrade_root_agents=True)["changed"] == []


def test_upgrade_syncs_codegraph_block_crlf_fenced_and_unclosed(tmp_path: Path) -> None:
    from rtree_workflow import _markdown

    canonical = (_TEMPLATES / "root/AGENTS.md.tpl").read_text(encoding="utf-8")
    base = (
        "# Title\r\n\r\n"
        "| 项目专属 | [`.rtree/.misc/`](.rtree/.misc/) | 按需 |\r\n\r\n"
    )
    fenced_only = (
        base + "```markdown\r\n"
        "<!-- codegraph-begin -->\r\nexample\r\n<!-- codegraph-end -->\r\n"
        "```\r\n\r\n## Custom\r\nKeep.\r\n"
    )
    added = _markdown.upgrade_agents(fenced_only, canonical)
    assert "\n" not in added.replace("\r\n", "")
    assert added.count("```markdown\r\n<!-- codegraph-begin -->\r\nexample") == 1
    assert added.count("<!-- codegraph-begin -->") == 2
    assert "`codegraph_explore`" in added
    assert added.rstrip("\r\n").endswith("<!-- codegraph-end -->")
    assert _markdown.upgrade_agents(added, canonical) == added

    outdated = (
        base +
        "<!-- codegraph-begin -->\r\nold body\r\n<!-- codegraph-end -->\r\n\r\n"
        "## Custom\r\nKeep.\r\n"
    )
    updated = _markdown.upgrade_agents(outdated, canonical)
    assert "\n" not in updated.replace("\r\n", "")
    assert "old body" not in updated
    assert "`codegraph_explore`" in updated
    assert "## Custom\r\nKeep.\r\n" in updated
    assert _markdown.upgrade_agents(updated, canonical) == updated

    unclosed = base + "<!-- codegraph-begin -->\r\nuser text\r\n"
    assert _markdown.upgrade_agents(unclosed, canonical) == unclosed
