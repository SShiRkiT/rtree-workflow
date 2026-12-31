"""Tests for lightweight branch close and pre-push/pre-merge-commit gates."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rtree_workflow import engine, policy_gate
from helpers import commit_all, git_text, run_cli, run_git, write_file


def _branch_with_commit(
    root: Path, branch: str, filename: str, content: str = "x\n",
) -> str:
    run_git(root, "branch", branch, "rtree-workflow")
    run_git(root, "checkout", "-q", branch)
    write_file(root, filename, content)
    oid = commit_all(root, f"feat: work on {branch}")
    run_git(root, "checkout", "-q", "rtree-workflow")
    return oid


def _ref_exists(root: Path, ref: str) -> bool:
    return run_git(root, "rev-parse", "--verify", "--quiet", ref, check=False).returncode == 0


def test_branch_close_merged_and_keep_tag(published_repo: Path) -> None:
    """Merged branches are verified, optionally tagged, and deleted."""
    root = published_repo
    _branch_with_commit(root, "feat/no-tag", "a.py")
    run_git(root, "merge", "-q", "--no-ff", "-m", "merge feat/no-tag", "feat/no-tag")
    closed = engine.rtree_close_branch(root, branch="feat/no-tag", mode="merged")
    assert closed["ok"] is True and closed["deleted"] is True
    assert closed["tag"] is None
    assert not _ref_exists(root, "refs/heads/feat/no-tag")
    assert not _ref_exists(root, "refs/tags/archive/feat/no-tag")

    tip_keep = _branch_with_commit(root, "feat/keep", "b.py")
    run_git(root, "merge", "-q", "--no-ff", "-m", "merge feat/keep", "feat/keep")
    dry = engine.rtree_close_branch(
        root, branch="feat/keep", mode="merged", keep_tag=True, dry_run=True,
    )
    assert dry["ok"] is True and dry["deleted"] is False
    assert _ref_exists(root, "refs/heads/feat/keep")

    closed_keep = engine.rtree_close_branch(
        root, branch="feat/keep", mode="merged", keep_tag=True,
    )
    assert closed_keep["ok"] is True and closed_keep["deleted"] is True
    assert closed_keep["tag"] == "refs/tags/archive/feat/keep"
    assert git_text(root, "rev-parse", "refs/tags/archive/feat/keep") == tip_keep
    assert not _ref_exists(root, "refs/heads/feat/keep")


def test_branch_close_merged_rejects_unmerged_and_protected(
    published_repo: Path,
) -> None:
    """Unmerged branch is not deleted; protected branches are refused."""
    root = published_repo
    _branch_with_commit(root, "feat/unmerged", "c.py")
    unmerged = engine.rtree_close_branch(root, branch="feat/unmerged", mode="merged")
    assert unmerged["ok"] is False
    assert "is not merged into rtree-workflow" in unmerged["error"]
    assert _ref_exists(root, "refs/heads/feat/unmerged")

    for branch in ("main", "rtree-workflow"):
        protected = engine.rtree_close_branch(root, branch=branch, mode="merged")
        assert protected["ok"] is False and "protected branch" in protected["error"]


def test_branch_close_abandoned_matrix_and_collision(
    published_repo: Path,
) -> None:
    """Abandoned flow: reason check, exit codes, tag body, and name collision."""
    root = published_repo
    tip = _branch_with_commit(root, "exp/poc", "poc.py")

    no_reason = engine.rtree_close_branch(
        root, branch="exp/poc", mode="abandoned", yes=True,
    )
    assert no_reason["ok"] is False and "requires a non-empty reason" in no_reason["error"]

    dry = run_cli([
        "branch", "close", str(root), "--branch", "exp/poc",
        "--mode", "abandoned", "--reason", "direction dropped", "--dry-run", "--json",
    ])
    assert dry.returncode == 0, dry.stderr.decode()
    dry_data = json.loads(dry.stdout.decode("utf-8"))
    assert dry_data["ok"] is True and dry_data["needs_confirmation"] is True
    assert _ref_exists(root, "refs/heads/exp/poc")

    need_yes = run_cli([
        "branch", "close", str(root), "--branch", "exp/poc",
        "--mode", "abandoned", "--reason", "direction dropped", "--json",
    ])
    assert need_yes.returncode == 2
    need_data = json.loads(need_yes.stdout.decode("utf-8"))
    assert need_data["ok"] is False and need_data["needs_confirmation"] is True
    assert _ref_exists(root, "refs/heads/exp/poc")

    confirmed = run_cli([
        "branch", "close", str(root), "--branch", "exp/poc",
        "--mode", "abandoned", "--reason", "direction dropped", "--yes", "--json",
    ])
    assert confirmed.returncode == 0, confirmed.stderr.decode()
    conf_data = json.loads(confirmed.stdout.decode("utf-8"))
    tag_ref = "refs/tags/archive/abandoned/exp/poc"
    assert conf_data["tag"] == tag_ref and conf_data["deleted"] is True
    assert not _ref_exists(root, "refs/heads/exp/poc")
    assert git_text(root, "cat-file", "-t", tag_ref) == "tag"
    tag_body = git_text(root, "cat-file", "tag", tag_ref)
    assert "Branch: exp/poc" in tag_body
    assert "Reason: direction dropped" in tag_body

    tip2 = _branch_with_commit(root, "exp/poc", "poc2.py", "second attempt\n")
    assert tip2 != tip
    second = engine.rtree_close_branch(
        root, branch="exp/poc", mode="abandoned", reason="again", yes=True,
    )
    assert second["ok"] is True
    expected_ref = "refs/tags/archive/abandoned/exp/poc-" + tip2[:7]
    assert second["tag"] == expected_ref
    assert _ref_exists(root, expected_ref)


def test_branch_close_abandoned_already_merged_guides_to_merged(
    published_repo: Path,
) -> None:
    """Already-merged branches under abandoned mode are told to use merged."""
    root = published_repo
    tip = _branch_with_commit(root, "exp/merged", "m.py")
    run_git(root, "merge", "-q", "--no-ff", "-m", "merge exp/merged", "exp/merged")
    assert tip
    res = engine.rtree_close_branch(
        root, branch="exp/merged", mode="abandoned", reason="late", yes=True,
    )
    assert res["ok"] is False
    assert "already merged into rtree-workflow" in res["error"]
    assert "use --mode merged instead" in res["error"]
    assert _ref_exists(root, "refs/heads/exp/merged")


def test_pre_push_gate_private_backup_internal_refs_and_new_commits(
    published_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    """Private backup remotes bypass; internal refs and metadata blocked."""
    root = published_repo
    monkeypatch.chdir(root)
    main_oid = git_text(root, "rev-parse", "main")
    workflow_oid = git_text(root, "rev-parse", "rtree-workflow")
    zeros = "0" * 40
    workflow_line = (
        f"refs/heads/rtree-workflow {workflow_oid} "
        f"refs/heads/rtree-workflow {zeros}\n"
    )
    archive_line = (
        f"refs/tags/archive/exp {workflow_oid} "
        f"refs/tags/archive/exp {zeros}\n"
    )
    clean_line = f"refs/heads/main {main_oid} refs/heads/main {zeros}\n"

    run_git(root, "config", "--local", "--add", "rtree.privateBackupRemote", "backup")
    assert policy_gate.pre_push(["backup", "https://backup.invalid/x.git"], workflow_line + archive_line) == 0
    capsys.readouterr()
    assert policy_gate.pre_push(["origin"], workflow_line) == 1
    capsys.readouterr()

    assert policy_gate.pre_push(["public", "https://github.invalid/x.git"], clean_line) == 0
    assert capsys.readouterr().err == ""

    run_git(root, "checkout", "-q", "-b", "feat/dirty", "main")
    write_file(root, ".rtree/leak.md", "dirty\n")
    leak_oid = commit_all(root, "chore: leak")
    run_git(root, "checkout", "-q", "main")
    dirty_line = (
        f"refs/heads/feat/dirty {leak_oid} "
        f"refs/heads/feat/dirty {zeros}\n"
    )
    assert policy_gate.pre_push(["public"], dirty_line) == 1
    assert "Push introduces workflow metadata" in capsys.readouterr().err

    line_existing = f"refs/heads/feat/dirty {leak_oid} refs/heads/feat/dirty {main_oid}\n"
    assert policy_gate.pre_push(["origin"], line_existing) == 1
    capsys.readouterr()


def test_pre_merge_commit_protected_branches_and_release_docs(
    published_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    """Protect main/master/publish_branch/release/*, never release-docs."""
    root = published_repo
    monkeypatch.chdir(root)
    capsys.readouterr()

    for branch in ("main", "master", "release/4.1", "release-docs", "feature/x"):
        run_git(root, "checkout", "-q", "-B", branch, "main")
        blob = git_text(root, "hash-object", "-w", "--stdin", input_text="# State\n") if False else git_text(
            root, "hash-object", "-w", "--stdin", input_text="# State\n",
        )
        run_git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},.rtree/STATE.md")
        code = policy_gate.pre_merge_commit([])
        capsys.readouterr()
        if branch in ("release-docs", "feature/x"):
            assert code == 0, f"{branch} must not be protected"
        else:
            assert code == 1, f"{branch} must be protected"
        run_git(root, "reset", "--hard", "-q", "main")

    run_git(root, "checkout", "-q", "rtree-workflow")
    manifest = json.loads(_manifest_read(root))
    manifest["publish_branch"] = "public-trunk"
    _manifest_write(root, manifest)
    commit_all(root, "chore: custom publish branch")
    run_git(root, "reset", "--hard", "-q", "HEAD")
    run_git(root, "branch", "-q", "-f", "public-trunk", "main")
    run_git(root, "checkout", "-q", "public-trunk")
    blob = git_text(root, "hash-object", "-w", "--stdin", input_text="# State\n")
    run_git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},.rtree/STATE.md")
    assert policy_gate.pre_merge_commit([]) == 1
    capsys.readouterr()
    run_git(root, "reset", "--hard", "-q", "public-trunk")
    run_git(root, "checkout", "-q", "rtree-workflow")


def _manifest_read(root: Path) -> str:
    return (root / ".rtree" / ".manifest.json").read_text(encoding="utf-8")


def _manifest_write(root: Path, data: dict) -> None:
    (root / ".rtree" / ".manifest.json").write_text(
        json.dumps(data), encoding="utf-8", newline="\n",
    )


def test_hook_managed_section_preserves_user_tail_and_drift_warns(
    clean_repo: Path,
) -> None:
    """setup refreshes managed section while keeping user tail; drift is soft."""
    root = clean_repo
    manifest_path = root / ".rtree" / ".manifest.json"
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_data["hooks_enabled"] = True
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")
    assert engine.rtree_setup(root)["ok"] is True
    hook_path = root / ".git" / "hooks" / "pre-push"
    original = hook_path.read_text(encoding="utf-8")
    assert "# rtree-managed-begin" in original
    assert "# rtree-managed-end" in original
    user_tail = "echo user-custom-lint-step\nexit 0\n"
    customized = original.replace("exit 1\nfi\nexec", "exit 99\nfi\nexec", 1) + user_tail
    hook_path.write_text(customized, encoding="utf-8", newline="\n")

    refreshed = engine.rtree_setup(root)
    assert refreshed["ok"] is True
    after = hook_path.read_text(encoding="utf-8")
    assert "exit 99" not in after
    assert "exit 1" in after
    assert user_tail in after

    drifted_text = after.replace("PYTHONSAFEPATH=1", "PYTHONSAFEPATH=0", 1)
    hook_path.write_text(drifted_text, encoding="utf-8", newline="\n")
    hook_path.chmod(0o755)
    commit_all(root, "chore: commit clean state")
    validated = engine.rtree_validate(root)
    assert validated["ok"] is True, validated["errors"]
    assert validated["errors"] == []
    assert any("Git hook managed section drifted" in w for w in validated["warnings"])
    assert "pre-push" in validated["hooks"]["drifted"]
