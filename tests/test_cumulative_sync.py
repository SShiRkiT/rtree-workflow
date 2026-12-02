"""Regress cumulative state diagnostics through real Markdown and public APIs."""

import shutil
from pathlib import Path

import pytest

from rtree_workflow import git_ops
from rtree_workflow.engine import rtree_apply, rtree_sync_check, rtree_validate

_DETAIL = ".rtree/.state-files/M08-parser/01-state.md"
_NO_GIT_WARNING = "非 Git 仓库，跳过双钩子校验。"
_ARCHIVE = f"refs/tags/archive/abandoned/feat/parser/{'a' * 40}"
_TEMPLATE = (
    Path(__file__).resolve().parents[1]
    / "templates/.rtree/.state-files/M01-foundation/01-feature-template.md.tpl"
)


def _write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _document(root: Path, marker: str, text: str) -> None:
    _write(root, ".rtree/STATE.md", (
        "# 状态索引\n\n"
        f"- `{marker}` [功能详档](<{_DETAIL.removeprefix('.rtree/')}>)\n"
    ))
    _write(root, _DETAIL, f"# 状态解析回归\n\n{text}\n")


def _cancellation_fields(prefix: str = "") -> str:
    return (
        f"{prefix}**取消原因：** 方案改由后续工作承接\n"
        f"{prefix}**归档引用：** 拟归档 `{_ARCHIVE}`\n"
        f"{prefix}**替代依据：** 无\n"
    )


def _assert_clean(root: Path) -> None:
    for operation in (rtree_sync_check, rtree_validate):
        result = operation(root)
        assert result["ok"], result
        assert result["errors"] == [], result
        expected = [_NO_GIT_WARNING] if operation is rtree_validate else []
        assert result["warnings"] == expected, result


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Install real templates without Git for isolated document diagnostics."""
    applied = rtree_apply(tmp_path, init_git=False)
    assert applied["ok"], applied
    return tmp_path


@pytest.mark.parametrize("prefix", ["", "- "])
@pytest.mark.parametrize("quote", ["", "`"])
@pytest.mark.parametrize(("marker", "description"), [
    ("[-]", "已取消（说明曾完成原型）"),
    ("[x]", "已完成（以后可[-]取消）"),
    ("[ ]", "待办（评估是否取消）"),
    ("[>]", "进行中（已完成原型，评估[-]取消）"),
])
def test_leading_marker_controls_description(
    project: Path, marker: str, description: str, quote: str, prefix: str,
) -> None:
    text = f"{prefix}**状态：** {quote}{marker}{quote} {description}\n"
    if marker == "[-]":
        text += _cancellation_fields(prefix)
    _document(project, marker, text)

    _assert_clean(project)


@pytest.mark.parametrize(("marker", "status"), [
    ("[-]", "已取消（原型已完成）"),
    ("[-]", "取消（原型已完成）"),
    ("[-]", "CANCELLED (prototype implemented)"),
    ("[-]", "canceled (accepted prototype)"),
    ("[x]", "已完成"),
    ("[x]", "Implemented"),
    ("[>]", "进行中"),
    ("[>]", "in progress"),
    ("[ ]", "待办（评估是否取消）"),
    ("[ ]", "pending cancellation review"),
    ("[ ]", "cancelledness pending review"),
    ("[ ]", "canceledness pending review"),
    ("[ ]", "未开始"),
    ("[ ]", "[填写：进行中 / 已完成 / 已取消]"),
])
def test_text_status_keeps_prefix_and_legacy_semantics(
    project: Path, marker: str, status: str,
) -> None:
    text = f"**当前状态：** {status}\n"
    if marker == "[-]":
        text += _cancellation_fields()
    _document(project, marker, text)

    _assert_clean(project)


@pytest.mark.parametrize("body", [
    "正文讨论是否取消该方案。",
    "示例：**状态：** [-] 已取消",
    "- 示例：**状态：** [-] 已取消",
    "- - **状态：** [-] 已取消",
])
def test_body_and_inline_examples_do_not_become_state(
    project: Path, body: str,
) -> None:
    _document(project, "[ ]", body)

    _assert_clean(project)


@pytest.mark.parametrize("prefix", ["", "- ", "* ", "+ "])
def test_cancelled_metadata_accepts_one_optional_bullet(
    project: Path, prefix: str,
) -> None:
    _document(project, "[-]", (
        f"{prefix}**当前状态：** `[-]` 已取消\n"
        + _cancellation_fields(prefix)
    ))

    _assert_clean(project)


@pytest.mark.parametrize(("marker", "status"), [
    ("[ ]", "[ ] 待办（评估是否取消）"),
    ("[x]", "`[x]` 已完成（以后可[-]取消）"),
    ("[-]", "`[-]` 已取消（原型已完成）"),
])
def test_current_state_table_remains_supported(
    project: Path, marker: str, status: str,
) -> None:
    text = f"| 字段 | 值 |\n| --- | --- |\n| 当前状态 | {status} |\n"
    if marker == "[-]":
        text += _cancellation_fields("- ")
    _document(project, marker, text)

    _assert_clean(project)


@pytest.mark.parametrize("replacement", ["无", "ADR-0001"])
def test_filled_repository_template_has_no_missing_cancellation_fields(
    project: Path, replacement: str,
) -> None:
    text = _TEMPLATE.read_text(encoding="utf-8").replace(
        "| 当前状态 | [填写：进行中 / 已完成 / 已取消] |",
        "| 当前状态 | `[-]` 已取消（原型已完成） |",
    ).replace(
        "`feat/...`（填写实际短期分支名）", "`feat/parser`",
    ).replace(
        "- **取消原因：** 非空原因", "- **取消原因：** 方案改由后续工作承接",
    ).replace(
        "`refs/tags/archive/abandoned/<branch>/<完整tip_oid>`",
        f"`{_ARCHIVE}`",
    ).replace(
        "`ADR-xxxx`（可选；方向被替代时填写并链接对应 ADR）", replacement,
    )
    if replacement != "无":
        _write(project, ".rtree/.decisions-files/0001-parser.md", (
            "# ADR-0001\n\n**状态：** Accepted\n"
        ))
    _document(project, "[-]", text)

    result = rtree_sync_check(project)

    assert result["ok"], result
    assert result["errors"] == result["warnings"] == [], result
    assert result["suggestions"] == [], result


@pytest.mark.parametrize("missing", ["取消原因", "归档引用"])
def test_cancelled_bullet_metadata_still_reports_empty_fields(
    project: Path, missing: str,
) -> None:
    fields = _cancellation_fields("- ")
    fields = "\n".join(
        f"- **{missing}：** ``" if line.startswith(f"- **{missing}：**")
        else line for line in fields.splitlines()
    )
    _document(project, "[-]", "- **状态：** `[-]` 已取消\n" + fields)

    for operation in (rtree_sync_check, rtree_validate):
        result = operation(project)
        assert result["ok"], result
        assert result["errors"] == [], result
        warnings = result["warnings"]
        if operation is rtree_validate:
            assert warnings[-1] == _NO_GIT_WARNING, result
            warnings = warnings[:-1]
        assert len(warnings) == 1, result
        assert f"缺少{'非空' if missing == '取消原因' else ''}{missing}" in (
            warnings[0]
        ), result


def test_inline_cancellation_fields_do_not_satisfy_metadata(
    project: Path,
) -> None:
    fields = "\n".join(
        "正文示例：" + line for line in _cancellation_fields().splitlines()
    )
    _document(project, "[-]", "- **状态：** `[-]` 已取消\n" + fields)

    result = rtree_sync_check(project)

    assert result["ok"], result
    assert len(result["warnings"]) == 2, result
    assert any("缺少非空取消原因" in item for item in result["warnings"])
    assert any("缺少归档引用" in item for item in result["warnings"])


@pytest.mark.parametrize("branch", ["rtree-workflow", "feat/parser"])
def test_bullet_state_conflicts_keep_branch_severity(
    tmp_path: Path, branch: str,
) -> None:
    if shutil.which("git") is None:
        pytest.skip("Git executable not available")
    applied = rtree_apply(tmp_path)
    assert applied["ok"], applied
    if branch != "rtree-workflow":
        git_ops.git(tmp_path, "switch", "-c", branch)
    _document(tmp_path, "[x]", (
        "- **状态：** `[-]` 已取消（原型已完成）\n"
        + _cancellation_fields("- ")
    ))
    message = (
        f"状态冲突：STATE.md:3 为 completed，详档 {_DETAIL}:3 为 cancelled"
    )

    for operation in (rtree_sync_check, rtree_validate):
        result = operation(tmp_path)
        if branch == "rtree-workflow":
            assert result["ok"] is False, result
            assert result["errors"] == [message], result
            assert result["warnings"] == [], result
        else:
            assert result["ok"], result
            assert result["errors"] == [], result
            assert result["warnings"] == [
                message + "；特性分支暂缓更新总索引",
            ], result
