"""Integration tests for merged and abandoned branch closure."""

from __future__ import annotations

import json
from pathlib import Path

from rtree_workflow import engine
from helpers import commit_all, git_text, run_git, write_file


def _branch_at_workflow(root: Path, branch: str) -> str:
    run_git(root, "branch", branch, "rtree-workflow")
    return git_text(root, "rev-parse", "rtree-workflow")


def _unmerged_branch(root: Path, branch: str, filename: str) -> str:
    run_git(root, "checkout", "-q", "-b", branch, "rtree-workflow")
    write_file(root, filename, "pending work\n")
    oid = commit_all(root, f"feat: {filename}")
    run_git(root, "checkout", "-q", "rtree-workflow")
    return oid


def _exists(root: Path, ref: str) -> bool:
    return (
        run_git(root, "rev-parse", "--verify", "--quiet", ref, check=False)
        .returncode
        == 0
    )


def test_protected_branches_and_free_prefixes(clean_repo: Path) -> None:
    root = clean_repo
    for branch in ("main", "master", "rtree-workflow"):
        result = engine.rtree_close_branch(root, branch=branch, mode="merged")
        assert result["ok"] is False
        assert "protected branch" in result["error"]
        assert _exists(root, f"refs/heads/{branch}") == (branch != "master")

    manifest_path = root / ".rtree" / ".manifest.json"
    original = manifest_path.read_text(encoding="utf-8")
    manifest = json.loads(original)
    manifest["publish_branch"] = "repo-publish"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    try:
        protected = engine.rtree_close_branch(
            root, branch="repo-publish", mode="merged"
        )
    finally:
        manifest_path.write_text(original, encoding="utf-8")
    assert protected["ok"] is False and "protected branch" in protected["error"]

    for branch, keep_tag in (
        ("chore/cleanup", True), ("hotfix/spin", False), ("docs/update", False),
    ):
        workflow_oid = _branch_at_workflow(root, branch)
        result = engine.rtree_close_branch(
            root, branch=branch, mode="merged", keep_tag=keep_tag
        )
        assert result["ok"] is True, result
        assert result["executed"] is True and result["deleted"] is True
        assert result["tip_oid"] == workflow_oid
        assert result["keep_tag"] is keep_tag
        if keep_tag:
            assert result["tag"] == f"refs/tags/archive/{branch}"
            assert result["tag_oid"] == workflow_oid
            assert (
                git_text(root, "rev-parse", f"refs/tags/archive/{branch}")
                == workflow_oid
            )
        else:
            assert result["tag"] is None
            assert not _exists(root, f"refs/tags/archive/{branch}")
        assert not _exists(root, f"refs/heads/{branch}")


def test_abandoned_close_requires_reason_token_and_archives_tag(
    clean_repo: Path,
) -> None:
    root = clean_repo
    workflow_oid = git_text(root, "rev-parse", "rtree-workflow")
    tip_oid = _unmerged_branch(root, "feature/old-idea", "OLD.md")

    no_reason = engine.rtree_close_branch(
        root, branch="feature/old-idea", mode="abandoned"
    )
    assert no_reason["ok"] is False
    assert "reason is required" in no_reason["error"]

    preview = engine.rtree_close_branch(
        root,
        branch="feature/old-idea",
        mode="abandoned",
        reason="Superseded by a simpler design",
        dry_run=True,
    )
    assert preview["ok"] is True and preview["dry_run"] is True
    assert preview["needs_confirmation"] is True
    assert preview["executed"] is False and preview["deleted"] is False
    assert preview["tip_oid"] == tip_oid and preview["workflow_oid"] == workflow_oid
    assert preview["base_oid"] == workflow_oid
    assert preview["unique_commit_count"] == 1
    assert preview["unique_commits"] == [tip_oid]
    assert [entry["path"] for entry in preview["changed_files"]] == ["OLD.md"]
    assert preview["archive_ref"] == (
        f"refs/tags/archive/abandoned/feature/old-idea/{tip_oid}"
    )
    assert preview["reason"] == "Superseded by a simpler design"
    token = preview["confirm_token"]
    assert len(token) == 64
    assert _exists(root, "refs/heads/feature/old-idea")
    assert not _exists(root, preview["archive_ref"])

    closed = engine.rtree_close_branch(
        root,
        branch="feature/old-idea",
        mode="abandoned",
        reason="Superseded by a simpler design",
        confirmed=True,
        confirm_token=token,
    )
    assert closed["ok"] is True and closed["executed"] is True
    assert closed["deleted"] is True and closed["already_completed"] is False
    assert not _exists(root, "refs/heads/feature/old-idea")
    archive_ref = f"refs/tags/archive/abandoned/feature/old-idea/{tip_oid}"
    assert closed["archive_ref"] == archive_ref
    assert git_text(root, "cat-file", "-t", archive_ref) == "tag"
    assert git_text(root, "rev-parse", f"{archive_ref}^{{commit}}") == tip_oid
    body = git_text(root, "for-each-ref", "--format=%(contents)", archive_ref)
    payload = json.loads(body)
    assert payload["kind"] == "rtree.branch-archive"
    assert payload["status"] == "abandoned"
    assert payload["branch"] == "feature/old-idea"
    assert payload["tip_oid"] == tip_oid
    assert payload["workflow_oid"] == workflow_oid
    assert payload["plan_fingerprint"] == token
    assert payload["reason"] == "Superseded by a simpler design"
