"""Exercise the M05 engine and Git publication gates in temporary repositories."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rtree_workflow.engine import (
    publish,
    rtree_apply,
    rtree_sync_check,
    rtree_upgrade,
    rtree_validate,
)
from rtree_workflow.git_ops import publish_clean_tree
from rtree_workflow.models import MANIFEST_PATH, TEMPLATE_VERSION


@unittest.skipUnless(shutil.which("git"), "Git executable not available")
class PublishPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="rtree policy ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest_path = self.root / MANIFEST_PATH
        result = rtree_apply(self.root)
        self.assertTrue(result["ok"], result)

    def git(self, *args: str) -> str:
        result = subprocess.run(
            [
                "git", "-C", str(self.root), "-c", "user.name=Rtree Test",
                "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false",
                *args,
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode("utf-8").strip()

    def write(self, name: str, text: str = "sample\n") -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def manifest(self) -> dict:
        return json.loads(self.manifest_path.read_bytes())

    def write_manifest(self, data: dict) -> None:
        self.write(MANIFEST_PATH, json.dumps(data))

    def commit(self, *paths: str) -> str:
        self.git("add", "--", *paths)
        self.git("commit", "-m", "test policy")
        return self.git("rev-parse", "HEAD")

    def test_preview_and_publication_audit_full_tree_and_delta(self) -> None:
        self.write("lib/some/deep/new.py")
        self.write("lib/some/deep/delete.py")
        self.write("lib/some/deep/mode.py")
        data = self.manifest()
        data["publish_policy"]["allow_paths"] = ["README.md", "lib/some/deep/**"]
        self.write_manifest(data)
        self.commit(MANIFEST_PATH, "README.md", "lib")
        checked = rtree_validate(self.root)
        self.assertTrue(checked["ok"], checked)
        first = publish(self.root)
        self.assertTrue(first["ok"], first)
        self.git("rm", "--", "lib/some/deep/delete.py")
        self.git("update-index", "--chmod=+x", "lib/some/deep/mode.py")
        self.write("lib/some/deep/add.py")
        source = self.commit("lib/some/deep/add.py")
        refs = self.git("for-each-ref")
        index = (self.root / ".git/index").read_bytes()
        preview = publish(self.root, dry_run=True, version="v1.1.0")
        self.assertTrue(preview["ok"], preview)
        self.assertEqual(self.git("for-each-ref"), refs)
        self.assertEqual((self.root / ".git/index").read_bytes(), index)
        result = publish(self.root, version="v1.1.0")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["audit"], {
            "policy_commit": source,
            "paths": [
                "README.md",
                "lib/some/deep/add.py",
                "lib/some/deep/mode.py",
                "lib/some/deep/new.py",
            ],
            "file_count": 4,
            "diff": {
                "added": ["lib/some/deep/add.py"],
                "deleted": ["lib/some/deep/delete.py"],
                "modified": ["lib/some/deep/mode.py"],
            },
            "violations": [],
        })
        self.assertEqual(result["audit"], preview["audit"])

    def test_two_accidents_block_both_entry_points_without_changing_refs(self) -> None:
        self.write("docs/zh/internal.md")
        self.write("docs/zh/issue.md")
        self.commit(MANIFEST_PATH, "docs")
        self.write(".git/info/exclude", "/.scratch/\n")
        self.write(".scratch/internal.md")
        self.assertEqual(self.git("check-ignore", ".scratch/internal.md"),
                         ".scratch/internal.md")
        refs = self.git("for-each-ref")
        for entry in (publish, publish_clean_tree):
            for dry_run in (True, False):
                with self.subTest(entry=entry.__name__, dry_run=dry_run):
                    blocked = entry(self.root, version="v1.1.0", dry_run=dry_run)
                    self.assertFalse(blocked["ok"], blocked)
                    self.assertEqual(blocked["changed"], False)
                    self.assertEqual(self.git("for-each-ref"), refs)
                    self.assertEqual(
                        {(v["scope"], v["path"]) for v in blocked["audit"]["violations"]},
                        {("source", "docs/zh/internal.md"),
                         ("source", "docs/zh/issue.md"),
                         ("workspace_root", ".scratch")},
                    )
        for diagnostic in (rtree_validate, rtree_sync_check):
            reported = diagnostic(self.root)
            self.assertFalse(reported["ok"], reported)
            self.assertIn(".scratch", "\n".join(reported["errors"]))
            self.assertIn("docs/zh/internal.md", "\n".join(reported["errors"]))

    def test_staged_and_untracked_paths_are_diagnostic_errors(self) -> None:
        self.commit(MANIFEST_PATH)
        self.write("docs/zh/staged.md")
        self.write("docs/zh/untracked.md")
        self.git("add", "docs/zh/staged.md")
        for diagnostic in (rtree_validate, rtree_sync_check):
            result = diagnostic(self.root)
            self.assertFalse(result["ok"], result)
            self.assertEqual(
                {(item["scope"], item["path"]) for item in result["violations"]},
                {("staged", "docs/zh/staged.md"),
                 ("untracked", "docs/zh/untracked.md")},
            )
        self.assertTrue(publish(self.root, dry_run=True)["ok"])

    def test_checkout_and_explicit_hotfix_cannot_replace_trusted_policy(self) -> None:
        policy_oid = self.commit(MANIFEST_PATH)
        self.git("switch", "-c", "hotfix/sample")
        data = self.manifest()
        data["publish_policy"]["deny_paths"] = []
        self.write_manifest(data)
        self.write("docs/zh/internal.md")
        self.commit(MANIFEST_PATH, "docs")
        expected_default = publish(self.root, dry_run=True)
        self.assertTrue(expected_default["ok"], expected_default)
        self.assertEqual(expected_default["source_commit"], policy_oid)
        for source in ("HEAD", "hotfix/sample"):
            result = publish(self.root, source=source, dry_run=True)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["audit"]["policy_commit"], policy_oid)
            self.assertIn("docs/zh/internal.md", result["error"])
        self.write(MANIFEST_PATH, "malformed working copy")
        self.assertTrue(publish(self.root, dry_run=True)["ok"])

    def test_older_public_history_blocks_after_policy_changes(self) -> None:
        policy = self.manifest()
        policy["publish_policy"]["deny_paths"] = []
        self.write_manifest(policy)
        self.write("docs/zh/older.md")
        self.commit(MANIFEST_PATH, "docs")
        self.assertTrue(publish(self.root)["ok"])
        self.git("rm", "docs/zh/older.md")
        self.git("commit", "-m", "remove previously public path")
        self.assertTrue(publish(self.root)["ok"])
        policy["publish_policy"]["deny_paths"] = ["docs/zh/**"]
        self.write_manifest(policy)
        self.commit(MANIFEST_PATH)
        refs = self.git("for-each-ref")
        result = publish(self.root, version="v1.2.3")
        self.assertFalse(result["ok"], result)
        self.assertEqual(self.git("for-each-ref"), refs)
        self.assertEqual(
            [(v["scope"], v["path"]) for v in result["audit"]["violations"]],
            [("public_history", "docs/zh/older.md")],
        )
        checked = rtree_validate(self.root)
        self.assertFalse(checked["ok"], checked)
        self.assertIn("publish_history", "\n".join(checked["errors"]))

    def test_missing_legacy_and_corrupt_committed_policy_fail_closed(self) -> None:
        cases = (
            None,
            '{"git_model":"v2","template_version":"2.0.0"}',
            '{"git_model":"v2","template_version":"2.1.0"}',
            '{"template_version":"2.0.0","template_version":"2.1.0"}',
            "broken json",
        )
        for contents in cases:
            with self.subTest(contents=contents):
                if contents is not None:
                    self.write(MANIFEST_PATH, contents)
                    self.commit(MANIFEST_PATH)
                refs = self.git("for-each-ref")
                for entry in (publish, publish_clean_tree):
                    for dry_run in (True, False):
                        result = entry(self.root, version="v1.0.0", dry_run=dry_run)
                        self.assertFalse(result["ok"], result)
                        self.assertEqual(self.git("for-each-ref"), refs)

    def test_upgrade_preserves_valid_policy_and_recognizes_legacy_hooks(self) -> None:
        original = self.manifest()
        original["template_version"] = "2.0.0"
        original["publish_policy"] = {"deny_paths": ["confidential/**"]}
        del original["workspace_hygiene"]
        self.write_manifest(original)
        old_hook = b"#!/bin/sh\nexit 0\n"
        hook = self.root / ".git/hooks/pre-push"
        hook.write_bytes(old_hook)
        legacy = {
            "pre-push": hashlib.sha256(old_hook).hexdigest(),
            "pre-merge-commit": "unused",
        }
        initial = self.manifest_path.read_bytes()
        with patch("rtree_workflow.engine._V2_LEGACY_HOOK_HASHES", legacy):
            preview = rtree_upgrade(self.root, dry_run=True)
            self.assertTrue(preview["ok"], preview)
            self.assertIn("git:hook:pre-push", preview["proposed"])
            self.assertIn(MANIFEST_PATH, preview["proposed"])
            self.assertEqual(preview["manifest"]["template_version"], TEMPLATE_VERSION)
            self.assertEqual(preview["manifest"]["publish_policy"], original["publish_policy"])
            self.assertIn("workspace_hygiene", preview["manifest"])
            self.assertEqual(self.manifest_path.read_bytes(), initial)
            self.assertEqual(hook.read_bytes(), old_hook)
            upgraded = rtree_upgrade(self.root)
        self.assertTrue(upgraded["ok"], upgraded)
        self.assertEqual(self.manifest(), preview["manifest"])
        self.assertEqual(rtree_upgrade(self.root)["changed"], [])

    def test_upgrade_refuses_damaged_or_future_manifest_and_custom_hook(self) -> None:
        original = self.manifest()
        bad_manifests = (
            {**original, "template_version": "9.0.0"},
            {**original, "publish_policy": {}},
            {**original, "template_version": "2.0.0", "publish_policy": None},
        )
        for contents in bad_manifests:
            with self.subTest(contents=contents):
                self.write_manifest(contents)
                initial = self.manifest_path.read_bytes()
                self.assertFalse(rtree_upgrade(self.root)["ok"])
                self.assertEqual(self.manifest_path.read_bytes(), initial)
        self.write_manifest(original)
        custom = b"#!/bin/sh\necho custom\n"
        hook = self.root / ".git/hooks/pre-push"
        hook.write_bytes(custom)
        result = rtree_upgrade(self.root)
        self.assertFalse(result["ok"], result)
        self.assertEqual(hook.read_bytes(), custom)
