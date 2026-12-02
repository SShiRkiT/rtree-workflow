"""M06 coverage for fixed public-history cutoffs and repair publication."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from rtree_workflow.engine import (
    publish,
    rtree_apply,
    rtree_sync_check,
    rtree_upgrade,
    rtree_validate,
)
from rtree_workflow.git_ops import publish_clean_tree
from rtree_workflow.models import MANIFEST_PATH, PUBLISH_REF

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="需要 Git")


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.manifest_path = root / MANIFEST_PATH
        result = rtree_apply(root)
        assert result["ok"], result

    def git(self, *args: str) -> str:
        result = subprocess.run(
            [
                "git", "-C", str(self.root), "-c", "user.name=M06 Test",
                "-c", "user.email=m06@localhost", "-c", "commit.gpgsign=false",
                *args,
            ],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout.decode("utf-8").strip()

    def write(self, name: str, text: str = "sample\n") -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def manifest(self) -> dict:
        return json.loads(self.manifest_path.read_bytes())

    def write_manifest(self, manifest: dict) -> None:
        self.write(MANIFEST_PATH, json.dumps(manifest))

    def commit(self, *paths: str) -> str:
        self.git("add", "--", *paths)
        self.git("commit", "-m", "test policy")
        return self.git("rev-parse", "HEAD")

    def legacy_publication(self) -> str:
        manifest = self.manifest()
        manifest["publish_policy"]["deny_paths"] = []
        self.write_manifest(manifest)
        self.write("docs/zh/legacy.md")
        self.write("old-guide.txt")
        self.commit(MANIFEST_PATH, "README.md", "docs", "old-guide.txt")
        result = publish(self.root)
        assert result["ok"], result
        cutoff = result["publish_commit"]
        self.git("rm", "docs/zh/legacy.md", "old-guide.txt")
        self.git("commit", "-m", "remove formerly public materials")
        self.write("public.py")
        self.commit("public.py")
        manifest["publish_policy"] = {
            "deny_paths": ["docs/zh/**", "secret/**"],
            "allow_paths": ["README.md", "public.py"],
        }
        self.write_manifest(manifest)
        self.commit(MANIFEST_PATH)
        return cutoff

    def upgrade(self) -> dict:
        result = rtree_upgrade(self.root)
        assert result["ok"], result
        self.commit(MANIFEST_PATH)
        return result


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_current_version_upgrade_repairs_dirty_public_tip(repo: Repo) -> None:
    cutoff = repo.legacy_publication()
    refs = repo.git("for-each-ref")
    manifest_bytes = repo.manifest_path.read_bytes()
    index_bytes = (repo.root / ".git/index").read_bytes()
    blocked = publish(repo.root, dry_run=True)
    assert not blocked["ok"], blocked
    preview = rtree_upgrade(repo.root, dry_run=True)
    assert preview["ok"], preview
    assert preview["history_baseline"]["action"] == "proposed"
    assert preview["history_baseline"]["commit"] == cutoff
    assert {item["path"] for item in preview["history_baseline"]["violations"]} == {
        "docs/zh/legacy.md", "old-guide.txt",
    }
    assert repo.git("for-each-ref") == refs
    assert repo.manifest_path.read_bytes() == manifest_bytes
    assert (repo.root / ".git/index").read_bytes() == index_bytes

    applied = rtree_upgrade(repo.root)
    assert applied["ok"], applied
    assert applied["history_baseline"]["action"] == "added"
    assert applied["manifest"] == preview["manifest"]
    assert repo.manifest()["publish_policy"] == {
        "deny_paths": ["docs/zh/**", "secret/**"],
        "allow_paths": ["README.md", "public.py"],
        "history_baseline": cutoff,
    }
    assert not publish(repo.root, dry_run=True)["ok"]
    repo.commit(MANIFEST_PATH)
    for diagnostic in (rtree_validate, rtree_sync_check):
        checked = diagnostic(repo.root)
        assert checked["ok"], checked
        assert checked["history_baseline"]["commit"] == cutoff
        assert "docs/zh/legacy.md" in "\n".join(checked["warnings"])
        assert "old-guide.txt" in "\n".join(checked["warnings"])

    preview = publish(repo.root, dry_run=True, version="v6.0.0")
    result = publish(repo.root, version="v6.0.0")
    assert preview["ok"] and result["ok"], (preview, result)
    assert result["audit"] == preview["audit"]
    assert result["parents"] == [cutoff]
    assert result["audit"]["history_baseline"] == cutoff
    assert result["audit"]["paths"] == ["README.md", "public.py"]
    assert result["audit"]["diff"]["deleted"] == [
        "docs/zh/legacy.md", "old-guide.txt",
    ]
    for diagnostic in (rtree_validate, rtree_sync_check):
        checked = diagnostic(repo.root)
        assert checked["ok"], checked
        assert checked["history_baseline"]["violations"] == []
        assert not checked["warnings"], checked
    repeated = rtree_upgrade(repo.root)
    assert repeated["ok"] and repeated["changed"] == [], repeated
    assert repeated["history_baseline"]["commit"] == cutoff


def test_after_cutoff_side_history_rechecks_identical_legacy_tree(repo: Repo) -> None:
    cutoff = repo.legacy_publication()
    repo.upgrade()
    repaired = publish(repo.root)
    assert repaired["ok"], repaired
    clean_tip = repaired["publish_commit"]
    legacy_tree = repo.git("rev-parse", f"{cutoff}^{{tree}}")
    older = repo.git("rev-parse", f"{cutoff}^")
    side = repo.git("commit-tree", legacy_tree, "-p", older, "-m", "add again")
    merge = repo.git(
        "commit-tree", repaired["tree"], "-p", clean_tip, "-p", side,
        "-m", "merge with forbidden files deleted",
    )
    repo.git("update-ref", PUBLISH_REF, merge, clean_tip)
    refs = repo.git("for-each-ref")
    for diagnostic in (rtree_validate, rtree_sync_check):
        checked = diagnostic(repo.root)
        assert not checked["ok"], checked
        assert {item["path"] for item in checked["violations"]} == {
            "docs/zh/legacy.md", "old-guide.txt",
        }
    for runner in (publish, publish_clean_tree):
        for dry_run in (True, False):
            result = runner(repo.root, dry_run=dry_run, version="v6.0.1")
            assert not result["ok"], result
            assert repo.git("for-each-ref") == refs


def test_existing_cutoff_is_not_replaced_if_worktree_loses_it(repo: Repo) -> None:
    cutoff = repo.legacy_publication()
    repo.upgrade()
    assert publish(repo.root)["ok"]
    manifest = repo.manifest()
    del manifest["publish_policy"]["history_baseline"]
    repo.write_manifest(manifest)
    before = repo.manifest_path.read_bytes()
    blocked = rtree_upgrade(repo.root)
    assert not blocked["ok"], blocked
    assert cutoff in blocked["error"]
    assert repo.manifest_path.read_bytes() == before


@pytest.mark.parametrize("invalid", ["HEAD", "missing", "tree", "non_ancestor"])
def test_bad_cutoff_fails_closed(repo: Repo, invalid: str) -> None:
    repo.write("public.py")
    private_tip = repo.commit("public.py")
    baselines = {
        "HEAD": "HEAD",
        "missing": "a" * 40,
        "tree": repo.git("rev-parse", "HEAD^{tree}"),
        "non_ancestor": private_tip,
    }
    manifest = repo.manifest()
    manifest["publish_policy"]["history_baseline"] = baselines[invalid]
    repo.write_manifest(manifest)
    repo.commit(MANIFEST_PATH)
    refs = repo.git("for-each-ref")
    for diagnostic in (rtree_validate, rtree_sync_check, rtree_upgrade):
        checked = diagnostic(repo.root)
        assert not checked["ok"], checked
    result = publish(repo.root, version="v6.0.2")
    assert not result["ok"], result
    assert repo.git("for-each-ref") == refs


def test_hard_history_cannot_be_registered(repo: Repo) -> None:
    previous = repo.git("rev-parse", PUBLISH_REF)
    repo.write(".scratch/data.txt")
    repo.write("public.py")
    repo.commit(".scratch", "public.py", "AGENTS.md", MANIFEST_PATH)
    dirty = repo.git(
        "commit-tree", "HEAD^{tree}", "-p", previous, "-m", "old hard violation",
    )
    clean_tree = repo.git("rev-parse", f"{previous}^{{tree}}")
    tip = repo.git("commit-tree", clean_tree, "-p", dirty, "-m", "clean tip")
    repo.git("update-ref", PUBLISH_REF, tip, previous)
    initial = repo.manifest_path.read_bytes()
    for dry_run in (True, False):
        result = rtree_upgrade(repo.root, dry_run=dry_run)
        assert not result["ok"], result
        assert ".scratch/data.txt" in result["error"]
        assert "AGENTS.md" in result["error"]
        assert repo.manifest_path.read_bytes() == initial


def test_cutoff_requires_public_reference_and_git(repo: Repo, tmp_path: Path) -> None:
    manifest = repo.manifest()
    manifest["publish_policy"]["history_baseline"] = repo.git("rev-parse", PUBLISH_REF)
    repo.write_manifest(manifest)
    repo.git("update-ref", "-d", PUBLISH_REF)
    for diagnostic in (rtree_validate, rtree_sync_check, rtree_upgrade):
        assert not diagnostic(repo.root)["ok"]
    non_git = tmp_path / "non-git"
    non_git.mkdir()
    applied = rtree_apply(non_git, init_git=False)
    assert applied["ok"], applied
    (non_git / MANIFEST_PATH).write_text(json.dumps(manifest), encoding="utf-8")
    for diagnostic in (rtree_validate, rtree_sync_check, rtree_upgrade):
        assert not diagnostic(non_git)["ok"]


def test_clean_upgrade_does_not_add_history_cutoff(repo: Repo) -> None:
    assert "history_baseline" not in repo.manifest()["publish_policy"]
    result = rtree_upgrade(repo.root, dry_run=True)
    assert result["ok"], result
    assert result["history_baseline"] is None
    assert "history_baseline" not in result["manifest"]["publish_policy"]
