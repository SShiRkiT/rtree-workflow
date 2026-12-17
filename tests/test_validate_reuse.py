"""Verify validate(diff=True) reuses one request's Git audit for sync reminders."""

import json
import shutil
from pathlib import Path

import pytest

from rtree_workflow import engine, git_ops
from rtree_workflow.models import MANIFEST_PATH, WorkflowError

_SOURCE = "src/demo.py"
_LEGACY_PUBLIC = "docs/zh/legacy.md"
_IDENTITY = (
    "-c", "user.name=Reuse Test", "-c", "user.email=test@localhost",
    "-c", "commit.gpgsign=false",
)


def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _git(root: Path, *args: str) -> str:
    return git_ops.git(root, *_IDENTITY, *args).decode("utf-8").strip()


def _manifest(root: Path) -> tuple[Path, dict]:
    path = root / MANIFEST_PATH
    return path, json.loads(path.read_bytes())


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Create a clean Git v2 project with one committed source file."""
    if shutil.which("git") is None:
        pytest.skip("Git executable not available")
    applied = engine.rtree_apply(tmp_path)
    assert applied["ok"], applied
    _write(tmp_path, _SOURCE, "VALUE = 1\n")
    _git(tmp_path, "add", "--all")
    tree = _git(tmp_path, "write-tree")
    baseline = _git(
        tmp_path, "commit-tree", tree, "-p", "HEAD", "-m", "reuse baseline",
    )
    _git(tmp_path, "update-ref", "refs/heads/rtree-workflow", baseline)
    return tmp_path


def test_diff_reuses_git_audit_and_matches_independent_sync(
    project: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write(project, _SOURCE, "VALUE = 2\n")
    _write(project, ".rtree/.decisions-files/0001-demo.md",
           "# ADR\n\n**状态：** Proposed\n")
    calls: dict[str, int] = {}

    def counted(owner: object, name: str, original: object) -> None:
        def wrapper(*args: object, **kwargs: object) -> object:
            calls[name] = calls.get(name, 0) + 1
            return original(*args, **kwargs)  # type: ignore[operator]
        monkeypatch.setattr(owner, name, wrapper)

    counted(engine.git_ops, "worktree_changes", engine.git_ops.worktree_changes)
    for name in (
        "_committed_policy_audit", "_workspace_policy_audit",
        "_state_cross_checks", "_state_focus_warnings", "_publish_gate_errors",
    ):
        counted(engine, name, getattr(engine, name))
    original_sync = engine.rtree_sync_check

    def forbidden_sync(path: str | Path) -> dict:
        raise AssertionError("valid v2 Git path must not rerun rtree_sync_check")

    with monkeypatch.context() as scoped:
        scoped.setattr(engine, "rtree_sync_check", forbidden_sync)
        validated = engine.rtree_validate(project, diff=True)
    assert calls == {
        "worktree_changes": 1, "_committed_policy_audit": 1,
        "_workspace_policy_audit": 1, "_state_cross_checks": 1,
        "_state_focus_warnings": 1, "_publish_gate_errors": 1,
    }
    independent = original_sync(project)
    assert calls["worktree_changes"] == 2
    assert calls["_committed_policy_audit"] == 2
    assert calls["_workspace_policy_audit"] == 2
    assert calls["_state_cross_checks"] == 2
    assert calls["_state_focus_warnings"] == 2
    assert calls["_publish_gate_errors"] == 1
    assert independent["ok"] is True
    assert validated["ok"] is True
    assert validated["errors"] == []
    assert validated["violations"] == []
    assert validated["info"]["sync_check"] == independent
    assert validated["warnings"] == [
        f"同步提醒：{item['target']}：{item['reason']}"
        for item in independent["suggestions"]
    ]
    assert any(_SOURCE in item["triggers"] for item in independent["suggestions"])
    assert any(item["target"] == ".rtree/DECISION.md"
               for item in independent["suggestions"])
    plain = engine.rtree_validate(project)
    assert plain["ok"] is True and plain["warnings"] == []


def test_diff_violation_matches_sync_and_keeps_results_independent(
    project: Path,
) -> None:
    _write(project, "docs/zh/internal.md", "# 内部文档\n")
    validated = engine.rtree_validate(project, diff=True)
    sync = engine.rtree_sync_check(project)
    assert sync["ok"] is False
    assert validated["ok"] is False
    assert validated["violations"] == sync["violations"] == [{
        "path": "docs/zh/internal.md", "rule": "docs/zh/**",
        "reason": "路径命中发布禁止规则：docs/zh/**", "scope": "untracked",
    }]
    assert validated["errors"] == [
        "发布策略违规（untracked）docs/zh/internal.md：路径命中发布禁止规则：docs/zh/**",
    ]
    assert validated["warnings"] == [f"同步诊断未完成：{sync['error']}"]
    assert validated["info"]["sync_check"] == sync
    report = validated["info"]["sync_check"]
    assert report["changes"] == [{
        "path": "docs/zh/internal.md", "status": "?", "scope": "untracked",
    }]
    validated["violations"].append({"path": "main-only"})
    validated["warnings"].append("main-only")
    report["violations"].clear()
    report["changes"].append({"path": "report-only"})
    report["suggestions"].clear()
    report["warnings"].clear()
    assert validated["violations"] == [{
        "path": "docs/zh/internal.md", "rule": "docs/zh/**",
        "reason": "路径命中发布禁止规则：docs/zh/**", "scope": "untracked",
    }, {"path": "main-only"}]
    assert validated["warnings"] == [
        f"同步诊断未完成：{sync['error']}", "main-only",
    ]
    assert engine.rtree_sync_check(project) == sync


def test_diff_sees_cross_request_changes_without_caching(project: Path) -> None:
    first = engine.rtree_validate(project, diff=True)
    assert first["ok"] is True and first["warnings"] == []
    assert first["info"]["sync_check"]["changes"] == []
    _write(project, _SOURCE, "VALUE = 3\n")
    second = engine.rtree_validate(project, diff=True)
    assert second["ok"] is True
    assert second["info"]["sync_check"] == engine.rtree_sync_check(project)
    assert second["info"]["sync_check"]["changes"] == [{
        "path": _SOURCE, "scope": "unstaged", "status": "M",
    }]
    assert second["warnings"] == [
        f"同步提醒：{item['target']}：{item['reason']}"
        for item in second["info"]["sync_check"]["suggestions"]
    ]
    assert first["info"]["sync_check"]["changes"] == []
    assert first["warnings"] == []
    _write(project, "docs/zh/bad.md", "# 禁止公开\n")
    third = engine.rtree_validate(project, diff=True)
    assert third["ok"] is False
    assert third["info"]["sync_check"] == engine.rtree_sync_check(project)
    assert {item["path"] for item in third["violations"]} == {"docs/zh/bad.md"}
    assert second["ok"] is True
    assert second["info"]["sync_check"]["changes"] == [{
        "path": _SOURCE, "scope": "unstaged", "status": "M",
    }]
    (project / "docs/zh/bad.md").unlink()
    fourth = engine.rtree_validate(project, diff=True)
    assert fourth["ok"] is True
    assert fourth["violations"] == []
    assert fourth["warnings"] == [
        f"同步提醒：{item['target']}：{item['reason']}"
        for item in fourth["info"]["sync_check"]["suggestions"]
    ]
    assert fourth["info"]["sync_check"] == engine.rtree_sync_check(project)
    assert fourth["info"]["sync_check"] != third["info"]["sync_check"]


def test_diff_non_git_falls_back_to_standalone_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    applied = engine.rtree_apply(tmp_path, init_git=False)
    assert applied["ok"], applied
    original_sync = engine.rtree_sync_check
    calls: list[Path] = []

    def counted_sync(path: str | Path) -> dict:
        calls.append(Path(path))
        return original_sync(path)

    def unexpected_changes(root: Path) -> list[dict[str, str]]:
        raise AssertionError("non-Git validation must not read Git changes")

    monkeypatch.setattr(engine, "rtree_sync_check", counted_sync)
    monkeypatch.setattr(engine.git_ops, "worktree_changes", unexpected_changes)
    validated = engine.rtree_validate(tmp_path, diff=True)
    independent = original_sync(tmp_path)
    assert len(calls) == 1 and calls[0] == Path(tmp_path)
    assert validated["info"]["sync_check"] == independent
    assert validated["ok"] is True
    assert validated["warnings"] == ["非 Git 仓库，跳过双钩子校验。"]
    assert independent["branch"] is None and independent["changes"] == []
    assert engine.rtree_validate(tmp_path)["ok"] is True


def test_diff_legacy_manifest_falls_back_to_standalone_sync(
    project: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    path, manifest = _manifest(project)
    manifest.pop("git_model")
    manifest.pop("publish_branch")
    path.write_text(json.dumps(manifest), encoding="utf-8")
    original_sync = engine.rtree_sync_check
    calls: list[Path] = []

    def counted_sync(path: str | Path) -> dict:
        calls.append(Path(path))
        return original_sync(path)

    monkeypatch.setattr(engine, "rtree_sync_check", counted_sync)
    validated = engine.rtree_validate(project, diff=True)
    independent = original_sync(project)
    assert len(calls) == 1 and calls[0] == Path(project)
    assert validated["ok"] is True, validated
    assert validated["errors"] == []
    assert validated["info"]["sync_check"] == independent
    assert independent["ok"] is True
    assert "升级至 v2" in "\n".join(validated["info"]["messages"])


def test_diff_incomplete_validation_falls_back_to_standalone_sync(
    project: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_focus = engine._state_focus_warnings
    checks = 0

    def flaky_focus(root: Path) -> list[str]:
        nonlocal checks
        checks += 1
        if checks == 1:
            raise WorkflowError("状态焦点检查中断")
        return original_focus(root)

    monkeypatch.setattr(engine, "_state_focus_warnings", flaky_focus)
    validated = engine.rtree_validate(project, diff=True)
    assert checks == 2
    independent = engine.rtree_sync_check(project)
    assert validated["ok"] is False
    assert validated["errors"] == ["状态焦点检查中断"]
    assert validated["warnings"] == []
    assert checks == 3
    assert validated["info"]["sync_check"] == independent
    assert independent["ok"] is True


def test_diff_report_failure_falls_back_to_standalone_sync(
    project: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write(project, _SOURCE, "VALUE = 4\n")
    original_report = engine._sync_report
    reports = 0

    def flaky_report(*args: object, **kwargs: object) -> dict:
        nonlocal reports
        reports += 1
        if reports == 1:
            raise WorkflowError("同步报告组装中断")
        return original_report(*args, **kwargs)

    monkeypatch.setattr(engine, "_sync_report", flaky_report)
    validated = engine.rtree_validate(project, diff=True)
    independent = engine.rtree_sync_check(project)
    assert reports == 3
    assert validated["ok"] is True
    assert validated["errors"] == []
    assert validated["info"]["sync_check"] == independent
    assert validated["warnings"] == [
        f"同步提醒：{item['target']}：{item['reason']}"
        for item in independent["suggestions"]
    ]


def test_diff_reuses_history_baseline_without_sharing_mutable_values(
    tmp_path: Path,
) -> None:
    if shutil.which("git") is None:
        pytest.skip("Git executable not available")
    applied = engine.rtree_apply(tmp_path)
    assert applied["ok"], applied
    path, manifest = _manifest(tmp_path)
    manifest["publish_policy"]["deny_paths"] = []
    path.write_text(json.dumps(manifest), encoding="utf-8")
    _write(tmp_path, _LEGACY_PUBLIC, "# 旧公开文档\n")
    _git(tmp_path, "add", "--all")
    _git(tmp_path, "commit", "-m", "legacy public material")
    published = engine.publish(tmp_path)
    assert published["ok"], published
    cutoff = published["publish_commit"]
    _git(tmp_path, "rm", "--", _LEGACY_PUBLIC)
    _git(tmp_path, "commit", "-m", "withdraw legacy material")
    _write(tmp_path, "public.py", "PUBLIC = True\n")
    _git(tmp_path, "add", "--all")
    _git(tmp_path, "commit", "-m", "public source")
    manifest["publish_policy"] = {
        "deny_paths": ["docs/zh/**"],
        "allow_paths": ["README.md", "public.py"],
        "history_baseline": cutoff,
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    _git(tmp_path, "add", MANIFEST_PATH)
    _git(tmp_path, "commit", "-m", "pin legacy publication baseline")
    validated = engine.rtree_validate(tmp_path, diff=True)
    independent = engine.rtree_sync_check(tmp_path)
    assert validated["ok"] is True, validated
    assert independent["ok"] is True, independent
    assert validated["errors"] == []
    assert independent["errors"] == []
    assert validated["history_baseline"] == independent["history_baseline"] == {
        "commit": cutoff,
        "violations": [{
            "path": _LEGACY_PUBLIC, "rule": "docs/zh/**",
            "reason": "路径命中发布禁止规则：docs/zh/**", "scope": "publish_tip",
        }],
    }
    expected_warning = (
        f"公开尖端仍为历史基线 {cutoff}，待清理：{_LEGACY_PUBLIC} "
        "(路径命中发布禁止规则：docs/zh/**)"
    )
    assert validated["warnings"] == independent["warnings"] == [expected_warning]
    assert validated["info"]["sync_check"] == independent
    report = validated["info"]["sync_check"]
    assert report["history_baseline"] is not validated["history_baseline"]
    assert report["violations"] is not validated["violations"]
    validated["history_baseline"]["violations"].append({"path": "main-only"})
    report["history_baseline"]["violations"].clear()
    report["warnings"].clear()
    report["suggestions"].append({"target": "report-only"})
    assert validated["history_baseline"]["violations"] == [{
        "path": _LEGACY_PUBLIC, "rule": "docs/zh/**",
        "reason": "路径命中发布禁止规则：docs/zh/**", "scope": "publish_tip",
    }, {"path": "main-only"}]
    assert validated["warnings"] == [expected_warning]
    assert independent["history_baseline"]["violations"] == [{
        "path": _LEGACY_PUBLIC, "rule": "docs/zh/**",
        "reason": "路径命中发布禁止规则：docs/zh/**", "scope": "publish_tip",
    }]
    assert independent["warnings"] == [expected_warning]
    assert independent["suggestions"] == []
    fresh = engine.rtree_validate(tmp_path, diff=True)
    assert fresh["ok"] is True
    assert fresh["info"]["sync_check"] == independent
    assert fresh["history_baseline"]["violations"] == [{
        "path": _LEGACY_PUBLIC, "rule": "docs/zh/**",
        "reason": "路径命中发布禁止规则：docs/zh/**", "scope": "publish_tip",
    }]
