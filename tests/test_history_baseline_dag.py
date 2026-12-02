"""Verify that public history exemptions follow Git reachability."""

import json
from pathlib import Path

import pytest

from rtree_workflow.git_ops import audit_history
from test_m05_gate import audit_repo as audit_repo
from test_m05_gate import commit, git, manifest


_LEGACY_PATH = "docs/zh/retired.md"


def _commit_tree(
    repo: Path,
    tree: str,
    *parents: str,
    message: str,
    date: str,
    monkeypatch: pytest.MonkeyPatch,
) -> str:
    with monkeypatch.context() as env:
        env.setenv("GIT_AUTHOR_DATE", date)
        env.setenv("GIT_COMMITTER_DATE", date)
        parent_args = [arg for parent in parents for arg in ("-p", parent)]
        return git(repo, "commit-tree", tree, *parent_args, "-m", message)


def test_history_uses_reachability_with_reversed_commit_dates(
    audit_repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = git(audit_repo, "rev-parse", "HEAD")
    clean_tree = git(audit_repo, "rev-parse", f"{base}^{{tree}}")
    with monkeypatch.context() as env:
        date = "2012-01-01T00:00:00+00:00"
        env.setenv("GIT_AUTHOR_DATE", date)
        env.setenv("GIT_COMMITTER_DATE", date)
        legacy = commit(audit_repo, _LEGACY_PATH)
    legacy_tree = git(audit_repo, "rev-parse", f"{legacy}^{{tree}}")
    mainline = _commit_tree(
        audit_repo, clean_tree, base, message="Advance the public branch",
        date="2008-01-01T00:00:00+00:00", monkeypatch=monkeypatch,
    )
    baseline = _commit_tree(
        audit_repo, clean_tree, mainline, legacy,
        message="Accept the side branch and remove the retired file",
        date="2009-01-01T00:00:00+00:00", monkeypatch=monkeypatch,
    )
    assert legacy in git(audit_repo, "rev-list", baseline).splitlines()
    first_parents = git(audit_repo, "rev-list", "--first-parent", baseline)
    assert legacy not in first_parents.splitlines()

    strict = json.loads(manifest(deny_paths=["docs/zh/**"]))
    violations = audit_history(audit_repo, strict, baseline)
    assert {item["path"] for item in violations} == {_LEGACY_PATH}

    policy = json.loads(manifest(
        deny_paths=["docs/zh/**"], history_baseline=baseline,
    ))
    assert audit_history(audit_repo, policy, baseline) == []

    repeated = _commit_tree(
        audit_repo, legacy_tree, baseline, message="Restore the legacy tree",
        date="2001-01-01T00:00:00+00:00", monkeypatch=monkeypatch,
    )
    tip = _commit_tree(
        audit_repo, clean_tree, repeated, message="Remove the same file again",
        date="2010-01-01T00:00:00+00:00", monkeypatch=monkeypatch,
    )
    timestamps = [
        int(git(audit_repo, "show", "-s", "--format=%ct", oid))
        for oid in (repeated, baseline, legacy)
    ]
    assert timestamps[0] < timestamps[1] < timestamps[2]
    assert git(audit_repo, "rev-parse", f"{repeated}^{{tree}}") == legacy_tree
    assert git(audit_repo, "rev-parse", f"{tip}^{{tree}}") == clean_tree
    assert set(git(audit_repo, "rev-list", f"{baseline}..{tip}").splitlines()) == {
        repeated, tip,
    }
    violations = audit_history(audit_repo, policy, tip)
    assert {item["path"] for item in violations} == {_LEGACY_PATH}
