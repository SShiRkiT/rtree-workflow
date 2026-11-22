"""Tests for v2 Git initialization, publication, and archival primitives."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtree_workflow.git_ops import (  # noqa: E402
    archive_branch,
    init_v2_repo,
    publish_clean_tree,
)
from rtree_workflow.models import PUBLISH_BRANCH, WORKFLOW_BRANCH  # noqa: E402


class GitV2Tests(unittest.TestCase):
    """Run Git operations in isolated temporary repositories."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="rtree-v2-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def git(self, *args: str, cwd: Path | None = None) -> str:
        result = subprocess.run(
            ["git", "-C", str(cwd or self.root), *args],
            capture_output=True,
            check=True,
        )
        return result.stdout.decode("utf-8").strip()

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self, message: str, *paths: str) -> str:
        self.git("add", "--", *paths)
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def init_repo(self, metadata: bool = False) -> str:
        self.git("init", "-b", "main", "--template=")
        self.git("config", "user.name", "Rtree Test")
        self.git("config", "user.email", "tests@localhost")
        self.git("config", "commit.gpgsign", "false")
        self.write("product.txt", "product\n")
        paths = ["product.txt"]
        if metadata:
            self.write("AGENTS.md", "rules\n")
            self.write(".rtree/STATE.md", "state\n")
            paths += ["AGENTS.md", ".rtree/STATE.md"]
        return self.commit("baseline", *paths)

    def init_v2_existing(self) -> str:
        base = self.init_repo()
        result = init_v2_repo(self.root)
        self.assertTrue(result["ok"], result)
        return base

    def add_workflow_commit(self, message: str = "workflow update") -> str:
        self.git("checkout", WORKFLOW_BRANCH)
        self.write("AGENTS.md", "rules\n")
        self.write(".rtree/STATE.md", "state\n")
        self.write("product.txt", "updated\n")
        return self.commit(message, "AGENTS.md", ".rtree/STATE.md", "product.txt")

    def test_empty_init_has_shared_root_and_no_main(self) -> None:
        result = init_v2_repo(self.root)
        self.assertTrue(result["ok"], result)
        workflow = self.git("rev-parse", WORKFLOW_BRANCH)
        self.assertEqual(workflow, self.git("rev-parse", PUBLISH_BRANCH))
        self.assertEqual(self.git("symbolic-ref", "--short", "HEAD"), WORKFLOW_BRANCH)
        self.assertEqual(
            set(self.git("branch", "--format=%(refname:short)").splitlines()),
            {WORKFLOW_BRANCH, PUBLISH_BRANCH},
        )
        self.assertNotIn("main", self.git("branch", "--format=%(refname:short)"))

    def test_takeover_preserves_main_and_rejects_metadata_baseline(self) -> None:
        base = self.init_repo()
        main_before = self.git("rev-parse", "main")
        result = init_v2_repo(self.root)
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.git("rev-parse", "main"), main_before)
        self.assertEqual(self.git("rev-parse", PUBLISH_BRANCH), base)
        self.assertEqual(self.git("merge-base", WORKFLOW_BRANCH, "main"), base)

        other = self.root.parent / f"{self.root.name}-metadata"
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        other.mkdir()
        self.root = other
        self.init_repo(metadata=True)
        rejected = init_v2_repo(self.root)
        self.assertFalse(rejected["ok"], rejected)
        self.assertIn("AGENTS.md", rejected["error"])

    def test_publish_filters_metadata_preserves_index_and_is_idempotent(self) -> None:
        self.init_v2_existing()
        source = self.add_workflow_commit()
        index = self.root / ".git" / "index"
        index_before = index.read_bytes()
        status_before = self.git("status", "--porcelain=v1", "-z")
        result = publish_clean_tree(self.root)
        self.assertTrue(result["ok"], result)
        files = self.git("ls-tree", "-r", "--name-only", result["publish_commit"])
        self.assertIn("product.txt", files)
        self.assertNotIn("AGENTS.md", files)
        self.assertNotIn(".rtree/", files)
        self.assertIn(f"Rtree-Source: {source}", self.git("show", "-s", "--format=%B", result["publish_commit"]))
        self.assertEqual(index.read_bytes(), index_before)
        self.assertEqual(self.git("status", "--porcelain=v1", "-z"), status_before)
        repeated = publish_clean_tree(self.root)
        self.assertTrue(repeated["ok"], repeated)
        self.assertFalse(repeated["changed"])
        self.assertEqual(repeated["publish_commit"], result["publish_commit"])

        before = self.git("rev-parse", PUBLISH_BRANCH)
        dry = publish_clean_tree(self.root, source=source, dry_run=True)
        self.assertTrue(dry["ok"], dry)
        self.assertEqual(self.git("rev-parse", PUBLISH_BRANCH), before)

    def test_version_tags_are_paired_and_collision_is_rejected(self) -> None:
        self.init_v2_existing()
        self.add_workflow_commit()
        result = publish_clean_tree(self.root, version="v1.0.0")
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.git("rev-parse", "v1.0.0"), result["publish_commit"])
        self.assertEqual(
            self.git("rev-parse", "release-base/v1.0.0"), result["source_commit"],
        )
        rejected = publish_clean_tree(self.root, version="v1.0.0")
        self.assertFalse(rejected["ok"], rejected)

    def test_allow_clean_merge_has_two_parents_and_rejects_unabsorbed(self) -> None:
        base = self.init_v2_existing()
        self.git("checkout", WORKFLOW_BRANCH)
        self.git("checkout", "-b", "upstream", base)
        self.write("upstream.txt", "upstream\n")
        upstream = self.commit("upstream", "upstream.txt")
        self.git("checkout", WORKFLOW_BRANCH)
        self.add_workflow_commit()
        self.git("merge", "--no-ff", "upstream", "-m", "absorb upstream")
        source = self.git("rev-parse", WORKFLOW_BRANCH)
        result = publish_clean_tree(
            self.root,
            source=source,
            upstream_commit=upstream,
            strategy="allow_clean_merge",
        )
        self.assertTrue(result["ok"], result)
        parents = self.git("rev-list", "--parents", "-n", "1", result["publish_commit"]).split()
        self.assertEqual(parents[1:], [base, upstream])

        self.git("checkout", "-b", "other", base)
        self.write("other.txt", "other\n")
        other = self.commit("other", "other.txt")
        self.git("checkout", WORKFLOW_BRANCH)
        rejected = publish_clean_tree(
            self.root,
            source=source,
            upstream_commit=other,
            strategy="allow_clean_merge",
        )
        self.assertFalse(rejected["ok"], rejected)

    def test_archive_confirmation_merge_checks_and_tag_collision(self) -> None:
        self.init_v2_existing()
        self.git("checkout", WORKFLOW_BRANCH)
        self.git("checkout", "-b", "feature/demo")
        self.write("feature.txt", "feature\n")
        branch_commit = self.commit("feature", "feature.txt")
        pending = archive_branch(
            self.root, branch="feature/demo", merge_commit=branch_commit,
        )
        self.assertFalse(pending["ok"])
        self.assertTrue(pending["needs_confirmation"])
        self.git("checkout", WORKFLOW_BRANCH)
        self.git("merge", "--no-ff", "feature/demo", "-m", "merge feature")
        merge = self.git("rev-parse", "HEAD")
        archived = archive_branch(
            self.root, branch="feature/demo", merge_commit=merge, confirmed=True,
        )
        self.assertTrue(archived["ok"], archived)
        self.assertEqual(self.git("rev-parse", "archive/feature/demo"), merge)
        self.assertNotEqual(
            subprocess.run(
                ["git", "-C", str(self.root), "show-ref", "--verify", "--quiet", "refs/heads/feature/demo"],
                capture_output=True,
            ).returncode,
            0,
        )
        protected = archive_branch(self.root, branch="main", merge_commit=merge, confirmed=True)
        self.assertFalse(protected["ok"], protected)

        self.git("checkout", "-b", "feature/unmerged", WORKFLOW_BRANCH)
        self.write("unmerged.txt", "unmerged\n")
        unmerged = self.commit("unmerged", "unmerged.txt")
        rejected = archive_branch(
            self.root, branch="feature/unmerged", merge_commit=merge, confirmed=True,
        )
        self.assertFalse(rejected["ok"], rejected)
        self.assertEqual(self.git("rev-parse", "feature/unmerged"), unmerged)

    def test_allow_clean_merge_rejects_upstream_metadata_history(self) -> None:
        base = self.init_v2_existing()
        self.git("checkout", "-b", "upstream", base)
        self.write(".rtree/STATE.md", "workflow state\n")
        upstream = self.commit("upstream metadata", ".rtree/STATE.md")
        self.git("checkout", WORKFLOW_BRANCH)
        self.add_workflow_commit()
        self.git("merge", "--no-ff", "-s", "ours", "upstream", "-m", "absorb upstream")
        source = self.git("rev-parse", WORKFLOW_BRANCH)
        rejected = publish_clean_tree(
            self.root,
            source=source,
            upstream_commit=upstream,
            strategy="allow_clean_merge",
        )
        self.assertFalse(rejected["ok"], rejected)
        self.assertIn("元数据", rejected["error"])

    def test_archive_tag_conflict_keeps_branch(self) -> None:
        self.init_v2_existing()
        self.git("checkout", "-b", "feature/collision", WORKFLOW_BRANCH)
        self.write("feature.txt", "feature\n")
        branch_commit = self.commit("feature", "feature.txt")
        self.git("checkout", WORKFLOW_BRANCH)
        self.git("merge", "--no-ff", "feature/collision", "-m", "merge feature")
        merge = self.git("rev-parse", "HEAD")
        self.git("tag", "archive/feature/collision", branch_commit)
        rejected = archive_branch(
            self.root,
            branch="feature/collision",
            merge_commit=merge,
            confirmed=True,
        )
        self.assertFalse(rejected["ok"], rejected)
        self.assertEqual(self.git("rev-parse", "feature/collision"), branch_commit)
        self.assertEqual(self.git("rev-parse", "archive/feature/collision"), branch_commit)

    def test_publish_rejects_second_worktree_checkout(self) -> None:
        self.init_v2_existing()
        second = self.root.parent / f"{self.root.name}-worktree"
        self.addCleanup(shutil.rmtree, second, ignore_errors=True)
        self.git("worktree", "add", str(second), PUBLISH_BRANCH)
        rejected = publish_clean_tree(self.root)
        self.assertFalse(rejected["ok"], rejected)
        self.assertIn("工作树检出", rejected["error"])


if __name__ == "__main__":
    unittest.main()
