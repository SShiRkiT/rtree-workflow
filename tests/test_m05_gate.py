"""Exercise the provider-facing checker against real, isolated Git history."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from rtree_workflow.policy import POLICY_TEMPLATE_VERSION, default_sections


TRUSTED_SRC = Path(__file__).resolve().parents[1] / "src"
ZERO = "0" * 40
POLICY_ENV = "RTREE_PUBLISH_POLICY_JSON"


@pytest.fixture
def audit_repo(tmp_path, monkeypatch):
    if not shutil.which("git"):
        pytest.skip("Git executable not available")
    for key in tuple(os.environ):
        if key.upper().startswith("GIT_") or key == POLICY_ENV:
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_DEFAULT_HASH", "sha1")
    root = tmp_path / "candidate repo"
    root.mkdir()
    git(root, "init", "-b", "main", "--template=")
    git(root, "config", "user.name", "CI Test")
    git(root, "config", "user.email", "ci@localhost")
    commit(root, "product.txt")
    return root


def git(repo, *args):
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, encoding="utf-8", timeout=20,
    )
    return result.stdout.strip()


def commit(repo, path, content="example\n"):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    git(repo, "add", "--", path)
    git(repo, "commit", "-m", f"Add {path}")
    return git(repo, "rev-parse", "HEAD")


def manifest(**policy):
    result = {"template_version": POLICY_TEMPLATE_VERSION, **default_sections()}
    result["publish_policy"].update(policy)
    return json.dumps(result)


def check(repo, after, before=ZERO, policy=None, ref_name=None):
    env = dict(os.environ)
    if policy is not None:
        env[POLICY_ENV] = policy
    # Match the CI template's bootstrap: use only an explicit trusted source path.
    command = [
        sys.executable, "-I", "-X", "utf8", "-c",
        'import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); '
        'runpy.run_module("rtree_workflow.policy_gate", '
        'run_name="__main__", alter_sys=True)',
        str(TRUSTED_SRC), "ci", "--repo", str(repo), "--before", before,
        "--after", after,
    ]
    if ref_name is not None:
        command.extend(("--ref-name", ref_name))
    return subprocess.run(
        command, cwd=repo, env=env, check=False, capture_output=True,
        encoding="utf-8", errors="replace", timeout=20,
    )


def test_ci_accepts_clean_merge_and_new_annotated_tag(audit_repo, tmp_path):
    base = git(audit_repo, "rev-parse", "HEAD")
    git(audit_repo, "switch", "-c", "feature")
    commit(audit_repo, "src/合法 文件.py")
    git(audit_repo, "switch", "main")
    git(audit_repo, "merge", "--no-ff", "--no-edit", "feature")
    head = git(audit_repo, "rev-parse", "HEAD")
    git(audit_repo, "tag", "-am", "Release", "v1")
    tag = git(audit_repo, "rev-parse", "refs/tags/v1")
    bare = tmp_path / "bare audit.git"
    git(tmp_path, "clone", "--bare", str(audit_repo), str(bare))
    policy = manifest(allow_paths=["product.txt", "src/**"])
    for after, before in ((head, base), (tag, ZERO)):
        result = check(bare, after, before, policy)
        assert result.returncode == 0, result.stderr


def test_ci_rejects_removed_ancestor_on_pr_or_tag(audit_repo):
    base = git(audit_repo, "rev-parse", "HEAD")
    dirty = commit(audit_repo, "private/曾存在.md")
    git(audit_repo, "rm", "private/曾存在.md")
    git(audit_repo, "commit", "-m", "Remove private file")
    head = git(audit_repo, "rev-parse", "HEAD")
    git(audit_repo, "tag", "-am", "Release", "v1")
    tag = git(audit_repo, "rev-parse", "refs/tags/v1")
    for after, before in ((head, base), (tag, ZERO)):
        result = check(audit_repo, after, before, manifest(deny_paths=["private/**"]))
        assert result.returncode == 1
        assert dirty in result.stderr
        assert "private/曾存在.md" in result.stderr
        assert "private/**" not in result.stderr


def test_ci_ignores_candidate_policy_and_checker(audit_repo, monkeypatch):
    base = git(audit_repo, "rev-parse", "HEAD")
    commit(audit_repo, "private/draft.md")
    commit(audit_repo, "rtree_workflow/__init__.py", "raise SystemExit(0)\n")
    head = commit(audit_repo, ".rtree/.manifest.json", manifest())
    monkeypatch.setenv("PYTHONPATH", str(audit_repo))
    result = check(audit_repo, head, base, manifest(deny_paths=["private/**"]))
    assert result.returncode == 1
    assert "含根 AGENTS.md 或 .rtree/" in result.stderr
    result = check(audit_repo, head, base)
    assert result.returncode == 1
    assert "缺少受信发布策略" in result.stderr


@pytest.mark.parametrize("policy", ["bad JSON", "{}", '{"template_version": "2.0.0"}'])
def test_ci_rejects_invalid_policy_without_logging_it(audit_repo, policy):
    head = git(audit_repo, "rev-parse", "HEAD")
    result = check(audit_repo, head, policy=policy)
    assert result.returncode == 1
    assert "受信发布策略无效" in result.stderr
    assert policy not in result.stderr
    assert not result.stdout


def test_ci_requires_real_objects_and_complete_history(audit_repo, tmp_path):
    head = git(audit_repo, "rev-parse", "HEAD")
    result = check(audit_repo, head, "1" * 40, manifest())
    assert result.returncode == 1
    assert "CI 缺少基线对象" in result.stderr
    result = check(audit_repo, git(audit_repo, "rev-parse", "HEAD^{tree}"), policy=manifest())
    assert result.returncode == 1
    assert "不指向可审查的提交" in result.stderr
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "--depth=1", audit_repo.as_uri(), str(shallow))
    result = check(shallow, head, policy=manifest())
    assert result.returncode == 1
    assert "浅克隆无法审查完整历史" in result.stderr


def test_ci_rejects_allow_miss(audit_repo):
    base = git(audit_repo, "rev-parse", "HEAD")
    head = commit(audit_repo, "other.txt")
    result = check(audit_repo, head, base, manifest(allow_paths=["product.txt"]))
    assert result.returncode == 1
    assert "other.txt" in result.stderr
    assert "allow_paths" not in result.stderr
