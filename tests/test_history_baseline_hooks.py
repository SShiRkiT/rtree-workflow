"""Check M06 publication history through real Git hooks and bare CI."""

import os
import subprocess
import sys
import venv
from pathlib import Path

import pytest

from test_m05_gate import TRUSTED_SRC, audit_repo, check, commit, git, manifest


HOOKS = TRUSTED_SRC.parent / "templates/git/hooks"


def removed_path(repo, path):
    dirty = commit(repo, path)
    git(repo, "rm", "--", path)
    git(repo, "commit", "-m", f"Remove {path}")
    return dirty, git(repo, "rev-parse", "HEAD")


def set_policy(repo, baseline):
    branch = git(repo, "branch", "--show-current")
    git(repo, "switch", "-c", "rtree-workflow")
    commit(repo, ".rtree/.manifest.json", manifest(history_baseline=baseline))
    git(repo, "switch", branch)


@pytest.fixture(scope="module")
def python_bin(tmp_path_factory):
    runtime = tmp_path_factory.mktemp("hook runtime")
    venv.EnvBuilder(with_pip=False).create(runtime)
    directory = runtime / ("Scripts" if os.name == "nt" else "bin")
    name = "python.exe" if os.name == "nt" else "python"
    python = directory / name
    result = subprocess.run(
        [str(python), "-I", "-c", "import site; print(site.getsitepackages()[-1])"],
        check=True, capture_output=True, encoding="utf-8", timeout=20,
    )
    config = Path(result.stdout.strip()) / "rtree-auditor.pth"
    config.write_text(str(TRUSTED_SRC) + "\n", encoding="utf-8")
    return directory


@pytest.fixture
def hooked(audit_repo, python_bin, tmp_path, monkeypatch):
    monkeypatch.setenv(
        "PATH", os.pathsep.join((str(python_bin), os.environ["PATH"])),
    )
    for name in ("pre-push", "pre-merge-commit"):
        path = audit_repo / ".git/hooks" / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes((HOOKS / name).read_bytes())
        path.chmod(0o755)
    bare = tmp_path / "public remote.git"
    bare.mkdir()
    git(bare, "init", "--bare", "-b", "main", "--template=")
    git(audit_repo, "remote", "add", "public", bare.as_posix())
    return audit_repo, bare


def reject_git(repo, *args, reason):
    result = subprocess.run(
        ["git", "-C", str(repo), *args], check=False, capture_output=True,
        encoding="utf-8", errors="replace", timeout=40,
    )
    assert result.returncode != 0, result.stdout
    assert reason in result.stderr, result.stderr
    return result.stderr


def test_multi_ref_push_and_bare_ci_respect_baseline(hooked):
    repo, bare = hooked
    original = git(repo, "rev-parse", "HEAD")
    _, baseline = removed_path(repo, "docs/zh/legacy.md")
    set_policy(repo, baseline)
    tip = commit(repo, "public.txt")
    git(repo, "tag", "v-light")
    git(repo, "tag", "-am", "Publish", "v-annotated")
    git(repo, "push", "public", "main", "v-light", "v-annotated")
    policy = manifest(history_baseline=baseline)
    for ref in ("refs/heads/main", "refs/tags/v-light", "refs/tags/v-annotated"):
        oid = git(bare, "rev-parse", ref)
        assert git(bare, "rev-parse", f"{ref}^{{commit}}") == tip
        result = check(bare, oid, policy=policy)
        assert result.returncode == 0, result.stderr
    before = git(bare, "for-each-ref")
    git(repo, "tag", "too-old", original)
    commit(repo, "next.txt")
    reject_git(
        repo, "push", "public", "main", "too-old", reason="history_baseline",
    )
    assert git(bare, "for-each-ref") == before


@pytest.mark.parametrize("path", ["AGENTS.md", ".rtree/note", ".scratch/note"])
@pytest.mark.parametrize("within_baseline", [False, True])
def test_hard_paths_remain_blocked_in_existing_remote_history(
    hooked, path, within_baseline,
):
    repo, bare = hooked
    baseline = git(repo, "rev-parse", "HEAD")
    dirty, remote_tip = removed_path(repo, path)
    if within_baseline:
        baseline = remote_tip
    # Transfer a fixture to the bare repo before installing the trusted policy.
    git(repo, "-c", "core.hooksPath=.git/unused", "push", "public", "main")
    set_policy(repo, baseline)
    tip = commit(repo, "next.txt")
    stderr = reject_git(repo, "push", "public", "main", reason=path)
    assert dirty in stderr
    assert git(bare, "rev-parse", "main") == remote_tip
    result = check(repo, tip, remote_tip, manifest(history_baseline=baseline))
    assert result.returncode == 1
    assert path in result.stderr and dirty in result.stderr


def test_existing_ref_skips_only_remote_project_history(hooked):
    repo, bare = hooked
    baseline = git(repo, "rev-parse", "HEAD")
    dirty, remote_tip = removed_path(repo, "docs/zh/intermediate.md")
    git(repo, "-c", "core.hooksPath=.git/unused", "push", "public", "main")
    set_policy(repo, baseline)
    tip = commit(repo, "next.txt")
    git(repo, "tag", "-am", "Publish", "v1")
    stderr = reject_git(repo, "push", "public", "main", "v1", reason=dirty)
    assert "docs/zh/intermediate.md" in stderr
    assert git(bare, "rev-parse", "main") == remote_tip
    assert not git(bare, "tag", "--list")
    policy = manifest(history_baseline=baseline)
    result = check(repo, tip, policy=policy)
    assert result.returncode == 1
    assert dirty in result.stderr and "docs/zh/**" not in result.stderr
    git(repo, "push", "public", "main")
    assert git(bare, "rev-parse", "main") == tip
    result = check(bare, tip, remote_tip, policy)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("clean_tip", [False, True])
def test_existing_ref_checks_tip_and_post_remote_commits(hooked, clean_tip):
    repo, bare = hooked
    baseline = git(repo, "rev-parse", "HEAD")
    set_policy(repo, baseline)
    remote_tip = commit(repo, "published.txt")
    git(repo, "push", "public", "main")
    path = "docs/zh/unpublished.md"
    if clean_tip:
        dirty, tip = removed_path(repo, path)
    else:
        dirty = tip = commit(repo, path)
    reject_git(repo, "push", "public", "main", reason=dirty)
    assert git(bare, "rev-parse", "main") == remote_tip
    policy = manifest(history_baseline=baseline)
    result = check(repo, tip, remote_tip, policy)
    assert result.returncode == 1
    assert dirty in result.stderr and path in result.stderr


def test_ci_uses_full_range_if_previous_commit_is_not_an_ancestor(audit_repo):
    repo = audit_repo
    baseline = git(repo, "rev-parse", "HEAD")
    dirty, common = removed_path(repo, "docs/zh/common.md")
    git(repo, "switch", "-c", "previous")
    before = commit(repo, "previous.txt")
    git(repo, "switch", "main")
    tip = commit(repo, "candidate.txt")
    assert git(repo, "merge-base", before, tip) == common
    result = check(repo, tip, before, manifest(history_baseline=baseline))
    assert result.returncode == 1
    assert dirty in result.stderr


@pytest.mark.parametrize("kind", ["blob", "tag", "non-ancestor"])
def test_invalid_baselines_reject_hook_and_redact_ci(hooked, kind):
    repo, bare = hooked
    if kind == "blob":
        baseline = git(repo, "rev-parse", "HEAD:product.txt")
    elif kind == "tag":
        git(repo, "tag", "-am", "Object type test", "annotated")
        baseline = git(repo, "rev-parse", "refs/tags/annotated")
    else:
        git(repo, "switch", "-c", "other")
        baseline = commit(repo, "other.txt")
        git(repo, "switch", "main")
    set_policy(repo, baseline)
    tip = commit(repo, "next.txt")
    reject_git(repo, "push", "public", "main", reason="history_baseline")
    assert not git(bare, "for-each-ref")
    result = check(repo, tip, policy=manifest(history_baseline=baseline))
    assert result.returncode == 1
    assert "CI 发布历史基线无效" in result.stderr
    assert baseline not in result.stderr


def test_merge_checks_existing_public_history_from_development(hooked):
    repo, _ = hooked
    baseline = git(repo, "rev-parse", "HEAD")
    dirty, _ = removed_path(repo, "docs/zh/removed.md")
    git(repo, "branch", "repo-publish")
    set_policy(repo, baseline)
    git(repo, "switch", "rtree-workflow")
    reject_git(repo, "hook", "run", "pre-merge-commit", reason=dirty)


@pytest.mark.parametrize("mode", ["automatic", "recorded", "pull"])
def test_public_merge_checks_source_history_with_clean_index(hooked, mode):
    repo, _ = hooked
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "switch", "-c", "product-side")
    dirty, _ = removed_path(repo, "docs/zh/side.md")
    commit(repo, "side.txt")
    git(repo, "switch", "main")
    baseline = commit(repo, "baseline.txt")
    git(repo, "branch", "repo-publish")
    set_policy(repo, baseline)
    if mode == "recorded":
        git(repo, "merge", "--no-ff", "--no-commit", "product-side")
        assert (repo / ".git/MERGE_HEAD").is_file()
        reject_git(repo, "hook", "run", "pre-merge-commit", reason=dirty)
    elif mode == "pull":
        git(
            repo, "-c", "core.hooksPath=.git/unused", "push", "public",
            "product-side",
        )
        reject_git(
            repo, "pull", "--no-rebase", "--no-ff", "--no-edit", "public",
            "product-side", reason=dirty,
        )
    else:
        reject_git(
            repo, "merge", "--no-ff", "--no-edit", "product-side", reason=dirty,
        )
    assert git(repo, "rev-parse", "HEAD") == baseline
    assert git(repo, "merge-base", baseline, "product-side") == base


def test_development_merge_preserves_metadata_and_ignores_old_dev_history(hooked):
    repo, _ = hooked
    baseline = git(repo, "rev-parse", "HEAD")
    git(repo, "branch", "repo-publish")
    set_policy(repo, baseline)
    git(repo, "switch", "rtree-workflow")
    removed_path(repo, "docs/zh/dev-legacy.md")
    git(repo, "switch", "-c", "feat/private-docs")
    commit(repo, ".rtree/private.md")
    git(repo, "switch", "rtree-workflow")
    git(repo, "merge", "--no-ff", "--no-edit", "feat/private-docs")
    assert git(repo, "show", "HEAD:.rtree/private.md") == "example"


def test_development_merge_can_clean_old_public_tip(hooked):
    repo, _ = hooked
    path = "docs/zh/legacy-at-tip.md"
    baseline = commit(repo, path)
    git(repo, "branch", "repo-publish")
    set_policy(repo, baseline)
    git(repo, "switch", "rtree-workflow")
    reject_git(repo, "hook", "run", "pre-merge-commit", reason=path)
    git(repo, "switch", "-c", "fix/cleanup")
    git(repo, "rm", "--", path)
    git(repo, "commit", "-m", "Remove legacy project path")
    completed = git(repo, "rev-parse", "HEAD")
    git(repo, "switch", "rtree-workflow")
    git(repo, "merge", "--no-ff", "--no-edit", "fix/cleanup")
    assert git(repo, "rev-parse", "HEAD^2") == completed
    assert not git(repo, "ls-tree", "HEAD", "--", path)
    assert git(repo, "rev-parse", "repo-publish") == baseline


def test_tip_equal_to_baseline_still_uses_full_policy(audit_repo):
    tip = commit(audit_repo, "docs/zh/legacy-at-tip.md")
    result = check(audit_repo, tip, policy=manifest(history_baseline=tip))
    assert result.returncode == 1
    assert "docs/zh/legacy-at-tip.md" in result.stderr
