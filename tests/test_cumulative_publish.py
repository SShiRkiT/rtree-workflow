"""Cumulative publication regressions using real divergent Git histories."""

from pathlib import Path

import pytest

from rtree_workflow.git_ops import audit_history, publish_clean_tree, ref_commit
from rtree_workflow.models import PUBLISH_REF, WORKFLOW_REF, WorkflowError

from test_history_baseline_engine import Repo


def commit_tree(repo: Repo, tree: str, parents: list[str], message: str) -> str:
    """Create a real commit with the requested fixture graph and tree."""
    arguments = ["commit-tree", tree]
    for parent in parents:
        arguments.extend(("-p", parent))
    return repo.git(*arguments, "-m", message)


def absorb(repo: Repo, upstream: str) -> str:
    """Record upstream absorption while retaining the clean development tree."""
    workflow = repo.git("rev-parse", WORKFLOW_REF)
    source = commit_tree(
        repo, f"{workflow}^{{tree}}", [workflow, upstream], "absorb upstream",
    )
    repo.git("update-ref", WORKFLOW_REF, source, workflow)
    return source


@pytest.fixture(params=[False, True], ids=["clean-common", "legacy-common"])
def repaired_repo(
    tmp_path: Path, request: pytest.FixtureRequest,
) -> tuple[Repo, str, str, str]:
    """Reuse M06 repair with clean or policy-violating shared history."""
    repo = Repo(tmp_path)
    original = repo.legacy_publication()
    baseline = original
    fork = repo.git("rev-parse", f"{original}^")
    if request.param:
        fork = original
        baseline = commit_tree(
            repo, f"{original}^{{tree}}", [original], "fixed legacy boundary",
        )
        repo.git("update-ref", PUBLISH_REF, baseline, original)
    repo.upgrade()
    repaired = publish_clean_tree(repo.root)
    assert repaired["ok"], repaired
    previous = str(repaired["publish_commit"])
    assert repo.git("merge-base", baseline, previous) == baseline
    return repo, baseline, previous, fork


def removed_upstream_path(
    repo: Repo, previous: str, fork: str, path: str,
) -> str:
    """Commit then remove an upstream path without rewriting either ancestor."""
    start = commit_tree(
        repo, f"{previous}^{{tree}}", [fork], "clean upstream fork",
    )
    repo.git("checkout", "--detach", start)
    repo.write(path)
    repo.commit(path)
    repo.git("rm", "--", path)
    repo.git("commit", "-m", "remove upstream path")
    upstream = repo.git("rev-parse", "HEAD")
    repo.git("checkout", "rtree-workflow")
    absorb(repo, upstream)
    return upstream


def test_clean_fork_uses_verified_boundary_and_atomic_version_pair(
    repaired_repo: tuple[Repo, str, str, str],
) -> None:
    repo, baseline, previous, fork = repaired_repo
    upstream = commit_tree(
        repo, f"{previous}^{{tree}}", [fork], "clean divergent upstream",
    )
    assert baseline not in repo.git("rev-list", upstream).splitlines()
    source = absorb(repo, upstream)
    original_history = repo.git("rev-list", "--parents", previous)
    original_refs = repo.git("for-each-ref")
    original_index = (repo.root / ".git/index").read_bytes()
    # The public audit entry point must retain its strict ancestry contract.
    with pytest.raises(WorkflowError, match="祖先"):
        audit_history(repo.root, repo.manifest(), upstream)
    options = {
        "upstream_commit": upstream,
        "strategy": "allow_clean_merge",
        "version": "v8.0.0",
    }
    preview = publish_clean_tree(repo.root, dry_run=True, **options)
    assert preview["ok"], preview
    assert repo.git("for-each-ref") == original_refs
    assert (repo.root / ".git/index").read_bytes() == original_index
    published = publish_clean_tree(repo.root, **options)
    assert published["ok"], published
    assert preview["audit"] == published["audit"]
    assert published["audit"]["history_baseline"] == baseline
    assert published["audit"]["violations"] == []
    assert published["parents"] == [previous, upstream]
    assert repo.git("rev-parse", f"{PUBLISH_REF}^1") == previous
    assert repo.git("rev-parse", f"{PUBLISH_REF}^2") == upstream
    assert published["tags"] == ["v8.0.0", "release-base/v8.0.0"]
    assert ref_commit(repo.root, "refs/tags/v8.0.0") == published["publish_commit"]
    assert ref_commit(repo.root, "refs/tags/release-base/v8.0.0") == source
    assert repo.git("rev-list", "--parents", previous) == original_history
    assert (repo.root / ".git/index").read_bytes() == original_index


def test_removed_new_upstream_deny_path_reports_actual_violation(
    repaired_repo: tuple[Repo, str, str, str],
) -> None:
    repo, baseline, previous, fork = repaired_repo
    upstream = removed_upstream_path(repo, previous, fork, "secret/leak.txt")
    assert baseline not in repo.git("rev-list", upstream).splitlines()
    before = repo.git("for-each-ref")
    audits = []
    for dry_run in (True, False):
        result = publish_clean_tree(
            repo.root, upstream_commit=upstream, strategy="allow_clean_merge",
            version="v8.0.1", dry_run=dry_run,
        )
        assert not result["ok"], result
        assert "secret/leak.txt" in result["error"]
        assert "祖先" not in result["error"]
        assert result["publish_commit"] is None
        assert {
            (item["path"], item["scope"], item["parent"])
            for item in result["audit"]["violations"]
        } == {("secret/leak.txt", "public_history", upstream)}
        audits.append(result["audit"])
        assert repo.git("for-each-ref") == before
    assert audits[0] == audits[1]


def test_upstream_side_parent_reusing_legacy_tree_is_strictly_rechecked(
    repaired_repo: tuple[Repo, str, str, str],
) -> None:
    repo, baseline, previous, fork = repaired_repo
    side = commit_tree(
        repo, f"{baseline}^{{tree}}", [fork], "reintroduce legacy tree",
    )
    clean = commit_tree(
        repo, f"{previous}^{{tree}}", [fork], "clean upstream line",
    )
    upstream = commit_tree(
        repo, f"{previous}^{{tree}}", [clean, side], "remove side history paths",
    )
    absorb(repo, upstream)
    before = repo.git("for-each-ref")
    audits = []
    for dry_run in (True, False):
        result = publish_clean_tree(
            repo.root, upstream_commit=upstream, strategy="allow_clean_merge",
            version="v8.0.2", dry_run=dry_run,
        )
        assert not result["ok"], result
        assert "祖先" not in result["error"]
        assert {item["path"] for item in result["audit"]["violations"]} == {
            "docs/zh/legacy.md", "old-guide.txt",
        }
        assert all(
            item["scope"] == "public_history" and item["parent"] == upstream
            for item in result["audit"]["violations"]
        )
        audits.append(result["audit"])
        assert repo.git("for-each-ref") == before
    assert audits[0] == audits[1]


@pytest.mark.parametrize("path", [".rtree/leak.txt", ".scratch/leak.txt"])
def test_upstream_metadata_and_hard_paths_never_receive_exemption(
    repaired_repo: tuple[Repo, str, str, str], path: str,
) -> None:
    repo, _, previous, fork = repaired_repo
    upstream = removed_upstream_path(repo, previous, fork, path)
    before = repo.git("for-each-ref")
    audits = []
    for dry_run in (True, False):
        result = publish_clean_tree(
            repo.root, upstream_commit=upstream, strategy="allow_clean_merge",
            dry_run=dry_run,
        )
        assert not result["ok"], result
        expected = ".rtree" if path.startswith(".rtree/") else path
        assert expected in result["error"]
        assert any(
            item["path"] == expected and item["parent"] == upstream
            for item in result["audit"]["violations"]
        )
        assert "祖先" not in result["error"]
        audits.append(result["audit"])
        assert repo.git("for-each-ref") == before
    assert audits[0] == audits[1]


def test_real_publish_ref_lock_prevents_all_three_ref_updates(
    repaired_repo: tuple[Repo, str, str, str],
) -> None:
    repo, _, previous, fork = repaired_repo
    upstream = commit_tree(
        repo, f"{previous}^{{tree}}", [fork], "clean upstream before lock",
    )
    absorb(repo, upstream)
    options = {
        "upstream_commit": upstream,
        "strategy": "allow_clean_merge",
        "version": "v8.0.3",
    }
    preview = publish_clean_tree(repo.root, dry_run=True, **options)
    assert preview["ok"], preview
    before = repo.git("for-each-ref")
    blocking = repo.root / ".git/refs/heads/repo-publish.lock"
    blocking.write_bytes(b"another git process\n")
    result = publish_clean_tree(repo.root, **options)
    assert not result["ok"], result
    assert "cannot lock ref 'refs/heads/repo-publish'" in result["error"]
    assert result["audit"] == preview["audit"]
    assert repo.git("for-each-ref") == before
    assert ref_commit(repo.root, PUBLISH_REF) == previous
    assert ref_commit(repo.root, "refs/tags/v8.0.3") is None
    assert ref_commit(repo.root, "refs/tags/release-base/v8.0.3") is None
    assert blocking.read_bytes() == b"another git process\n"
