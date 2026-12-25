"""Check the delivered continuity rules, not a simulated model's decisions."""

import re
from pathlib import Path

import pytest

from rtree_workflow import git_ops
from rtree_workflow.engine import rtree_apply, rtree_sync_check, rtree_validate
from rtree_workflow.models import WORKFLOW_SKILL


_ROOT = Path(__file__).resolve().parents[1]
_SKILL = _ROOT / "skills/rtree-workflow/SKILL.md"


@pytest.mark.parametrize(
    ("event", "actions", "invalid"),
    [
        ("新会话", ("STATE.md", "OVERVIEW.md", "叶子"), ("写权限", "验收")),
        ("普通折叠", ("无变化", "下一步", "不重读"), ("工具引用", "历史指令")),
        ("摘要残缺", ("只补缺项", "恢复"), ("验收条件", "不能自行补造")),
        ("服务重启", ("工作树", "未落盘", "实际状态"), ("租约", "后台任务")),
        ("Fork", ("目标工作区", "跨仓按首次接手"), ("审批", "压缩映射")),
        ("文件变更", ("HEAD", "未提交差异", "源码"), ("测试证据", "同 HEAD")),
        ("改方向", ("DECISION.md", "ADR", "授权", "验收"), ("下游结论",)),
        ("里程碑", ("加载", "同步", "验收", "审批"), ("不能替代",)),
    ],
)
def test_event_has_action_and_invalidation_in_same_row(
    event: str, actions: tuple[str, ...], invalid: tuple[str, ...],
) -> None:
    """An action elsewhere in the Skill cannot satisfy an event's contract."""
    rows = [
        line.strip("|").split("|")
        for line in _SKILL.read_text(encoding="utf-8").splitlines()
        if line.startswith("|")
    ]
    [(_, action, stale)] = [row for row in rows if event in row[0]]
    for term in actions:
        assert term in action
    for term in invalid:
        assert term in stale


def test_summary_is_a_pointer_not_authority() -> None:
    """Require evidence scope, an owner and a next action, not a YAML file."""
    text = _SKILL.read_text(encoding="utf-8")
    fields = dict(re.findall(r"^- `([a-z]+)`：(.*)$", text, re.MULTILINE))
    for key, terms in {
        "identity": ("工作树", "HEAD", "未提交"),
        "task": ("验收条件", "写入范围", "禁止项"),
        "decisions": ("用户约束", "ADR"),
        "progress": ("唯一负责人", "阻塞"),
        "evidence": ("适用版本", "未验证"),
        "resume": ("下一项", "重验"),
    }.items():
        for term in terms:
            assert term in fields[key]
    for rule in (
        "并集", "暂停该叶子并报告", "编辑前读取", "不因被摘要引用而自动恢复",
        "只更新变化项", "不强制 YAML", "不另建常驻状态文件", "不携带凭据",
        "调度关闭时由主代理", "rtree_publish(dry_run=true)",
    ):
        assert rule in text


def test_new_project_routes_to_its_own_skill_and_state(tmp_path: Path) -> None:
    """Render a standalone project without any host or compression service."""
    result = rtree_apply(tmp_path, init_git=False)
    assert result["ok"], result
    for root, skill in ((_ROOT, _SKILL), (tmp_path, tmp_path / WORKFLOW_SKILL)):
        entry = (root / "AGENTS.md").read_text(encoding="utf-8")
        [route] = [line for line in entry.splitlines() if "同任务续接" in line]
        targets = re.findall(r"\]\(<?([^>)]+)>?\)", route)
        if "[日常 Skill][daily-skill]" in route:
            [reference] = re.findall(r"^\[daily-skill\]: (\S+)$", entry, re.MULTILINE)
            targets.insert(0, reference)
        assert [root / target for target in targets] == [skill, root / ".rtree/STATE.md"]
        assert all((root / target).is_file() for target in targets)
        assert "恢复" in route and "跨会话交接" in route
        assert "普通折叠" not in entry
    assert (tmp_path / WORKFLOW_SKILL).read_bytes() == _SKILL.read_bytes()
    assert rtree_validate(tmp_path)["ok"]


def test_same_head_requires_current_evidence(tmp_path: Path) -> None:
    """An earlier green check is stale after an uncommitted detail edit."""
    applied = rtree_apply(tmp_path)
    assert applied["ok"], applied
    relative = ".state-files/M11-demo/01-inflight.md"
    detail = tmp_path / ".rtree" / relative
    detail.parent.mkdir(parents=True)
    detail.write_text("# Demo\n\n**状态：** `[>]` 进行中\n", encoding="utf-8")
    state = tmp_path / ".rtree/STATE.md"
    state.write_text(f"# Demo\n\n- `[>]` [Demo]({relative})\n", encoding="utf-8")
    git_ops.git(tmp_path, "add", "--all")
    git_ops.git(
        tmp_path, "-c", "user.name=M11 Test", "-c", "user.email=m11@localhost",
        "-c", "commit.gpgsign=false", "commit", "-m", "Active leaf",
    )
    head = git_ops.git(tmp_path, "rev-parse", "HEAD")
    assert rtree_validate(tmp_path)["ok"]
    detail.write_text("# Demo\n\n**状态：** `[x]` 已完成\n", encoding="utf-8")
    sync = rtree_sync_check(tmp_path)
    assert {item["path"] for item in sync["changes"]} == {f".rtree/{relative}"}
    checked = rtree_validate(tmp_path)
    assert not checked["ok"]
    assert any("状态冲突" in error and relative in error for error in checked["errors"])
    assert git_ops.git(tmp_path, "rev-parse", "HEAD") == head
