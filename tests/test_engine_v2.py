"""Exercise the v2 engine against isolated Git worktrees."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from rtree_workflow.engine import (
    archive_branch,
    publish,
    rtree_apply,
    rtree_inspect,
    rtree_snapshot,
    rtree_upgrade,
    rtree_validate,
)
from rtree_workflow.models import HOOK_NAMES, MANIFEST_PATH, TEMPLATE_VERSION

_SCRATCH = ".rtree/.scratch/.gitignore"
_TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


@unittest.skipUnless(shutil.which("git"), "Git executable not available")
class EngineV2Tests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="rtree v2 ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def _git(self, *args: str) -> bytes:
        result = subprocess.run(
            [
                "git", "-C", str(self.root),
                "-c", "user.name=Rtree Test",
                "-c", "user.email=test@localhost",
                "-c", "commit.gpgsign=false",
                *args,
            ],
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def _oid(self, ref: str) -> str:
        return self._git("rev-parse", ref).decode("ascii").strip()

    def _write(self, name: str, contents: bytes) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)

    def _init(self) -> None:
        applied = rtree_apply(self.root)
        self.assertTrue(applied["ok"], applied)
        self._git("config", "core.hooksPath", ".git/hooks")

    def _legacy_manifest(self) -> None:
        path = self.root / MANIFEST_PATH
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest.pop("git_model")
        manifest.pop("publish_branch")
        path.write_text(json.dumps(manifest), encoding="utf-8")

    def test_empty_repo_has_two_permanent_branches_and_assets(self) -> None:
        self.assertIsNone(rtree_inspect(self.root)["git_model"])
        self._init()
        branches = self._git(
            "for-each-ref", "--format=%(refname:short)", "refs/heads"
        ).splitlines()
        self.assertEqual(set(branches), {b"rtree-workflow", b"repo-publish"})
        head = self._oid("HEAD")
        self.assertEqual(head, self._oid("repo-publish"))
        self.assertEqual(head, self._oid("rtree-workflow"))
        self.assertEqual(self._git("ls-tree", "HEAD"), b"")
        self.assertEqual(self._git("branch", "--show-current").strip(),
                         b"rtree-workflow")
        manifest = json.loads((self.root / MANIFEST_PATH).read_bytes())
        self.assertEqual(manifest["git_model"], "v2")
        self.assertEqual(manifest["publish_branch"], "repo-publish")
        self.assertEqual(manifest["template_version"], TEMPLATE_VERSION)
        self.assertIn(_SCRATCH, manifest["templates_sha256"])
        self.assertTrue((self.root / _SCRATCH).is_file())
        for name in HOOK_NAMES:
            installed = self.root / ".git/hooks" / name
            self.assertEqual(installed.read_bytes(),
                             (_TEMPLATES / "git/hooks" / name).read_bytes())
            if os.name != "nt":
                self.assertTrue(os.access(installed, os.X_OK))
        self._git("config", "--add", "rtree.privateBackupRemote", "backup")
        inspected = rtree_inspect(self.root)
        self.assertEqual(inspected["git_model"], "v2")
        self.assertEqual(inspected["publish_branch"], {
            "name": "repo-publish", "exists": True, "oid": head,
        })
        self.assertEqual(inspected["private_backup_remotes"], ["backup"])
        self.assertTrue(inspected["manifest"]["current"], inspected)

    def test_apply_and_upgrade_manage_local_model_exclude(self) -> None:
        applied = rtree_apply(self.root)
        self.assertTrue(applied["ok"], applied)
        self.assertEqual(applied["local_exclude"], {
            "ok": True, "rule": "/dsh-orchestrator-model.md",
            "present": True, "added": True,
        })
        marker = "git:info/exclude"
        self.assertIn(marker, applied["changed"])
        self.assertNotIn(".gitignore", applied["changed"])
        self.assertNotIn(marker, applied["manifest"]["templates_sha256"])
        exclude = self.root / ".git/info/exclude"
        self.assertEqual(exclude.read_bytes(), b"/dsh-orchestrator-model.md\n")
        user_rules = b"/user-private\n"
        exclude.write_bytes(user_rules)
        self.assertTrue(rtree_validate(self.root)["ok"])
        preview = rtree_upgrade(self.root, dry_run=True)
        self.assertTrue(preview["ok"], preview)
        self.assertIn(marker, preview["proposed"])
        self.assertEqual(preview["changed"], [])
        self.assertFalse(preview["local_exclude"]["present"])
        self.assertFalse(preview["local_exclude"]["added"])
        self.assertEqual(exclude.read_bytes(), user_rules)

        upgraded = rtree_upgrade(self.root)
        self.assertTrue(upgraded["ok"], upgraded)
        self.assertEqual(upgraded["changed"], [marker])
        self.assertEqual(upgraded["local_exclude"], applied["local_exclude"])
        self.assertEqual(exclude.read_bytes(),
                         user_rules + b"/dsh-orchestrator-model.md\n")
        repeated = rtree_upgrade(self.root, dry_run=True)
        self.assertTrue(repeated["local_exclude"]["present"])
        self.assertFalse(repeated["local_exclude"]["added"])
        self.assertNotIn(marker, repeated["proposed"])

    def test_local_exclude_is_skipped_without_repository(self) -> None:
        applied = rtree_apply(self.root, init_git=False)
        self.assertTrue(applied["ok"], applied)
        self.assertIsNone(applied["local_exclude"])
        upgraded = rtree_upgrade(self.root)
        self.assertTrue(upgraded["ok"], upgraded)
        self.assertIsNone(upgraded["local_exclude"])
        self.assertFalse((self.root / ".git").exists())

    def test_takeover_anchors_to_main_without_moving_head_or_index(self) -> None:
        self._git("init", "-b", "main", "--template=")
        self._write("product.txt", b"business baseline\n")
        self._git("add", "product.txt")
        self._git("commit", "-m", "baseline")
        main = self._oid("main")
        self._git("switch", "-c", "feat/in-progress")
        self._git("commit", "--allow-empty", "-m", "ongoing work")
        checkout = self._oid("HEAD")
        before = (self.root / ".git/index").read_bytes()
        self._write(".git/info/exclude", b"/user-specific\n")
        self._init()
        self.assertEqual((self.root / ".git/info/exclude").read_bytes(),
                         b"/user-specific\n/dsh-orchestrator-model.md\n")
        self.assertEqual(self._oid("main"), main)
        self.assertEqual(self._oid("HEAD"), checkout)
        self.assertEqual(self._oid("repo-publish"), main)
        self.assertEqual(self._oid("rtree-workflow"), main)
        self.assertEqual((self.root / ".git/index").read_bytes(), before)

    def test_takeover_rejects_metadata_even_if_removed_from_baseline_tip(self) -> None:
        self._git("init", "-b", "main", "--template=")
        self._write("AGENTS.md", b"previous workflow file\n")
        self._git("add", "AGENTS.md")
        self._git("commit", "-m", "polluted history")
        self._git("rm", "AGENTS.md")
        self._git("commit", "-m", "clean tip")
        refs = self._git("for-each-ref")
        result = rtree_apply(self.root, confirmed=True)
        self.assertFalse(result["ok"], result)
        self.assertIn("AGENTS.md", result["error"])
        self.assertEqual(result["changed"], [])
        self.assertEqual(self._git("for-each-ref"), refs)
        self.assertFalse((self.root / MANIFEST_PATH).exists())

    def test_publish_filters_metadata_and_keeps_index_and_refs_in_dry_run(self) -> None:
        self._init()
        self._write("product.txt", b"shipping content\n")
        filename = "dsh-orchestrator-model.md"
        nested = f"docs/{filename}"
        self._write(filename, b"local configuration\n")
        self._write(nested, b"public document\n")
        self._git("add", "--all")
        self.assertEqual(
            self._git("ls-files", "--", filename, nested).splitlines(),
            [nested.encode("ascii")],
        )
        self._git("commit", "-m", "work and workflow")
        source = self._oid("HEAD")
        self._write("product.txt", b"staged change not yet shipping\n")
        self._git("add", "product.txt")
        before = self._git("for-each-ref")
        index = (self.root / ".git/index").read_bytes()
        dry = publish(self.root, version="v1.2.3", dry_run=True)
        self.assertTrue(dry["ok"], dry)
        self.assertTrue(dry["changed"], dry)
        self.assertEqual(dry["tags"], ["v1.2.3", "release-base/v1.2.3"])
        self.assertEqual(self._git("for-each-ref"), before)
        result = publish(self.root, version="v1.2.3")
        self.assertTrue(result["ok"], result)
        published = self._oid("repo-publish")
        self.assertEqual(published, result["publish_commit"])
        self.assertEqual(self._oid("HEAD"), source)
        self.assertEqual((self.root / ".git/index").read_bytes(), index)
        self.assertEqual(
            self._git("ls-tree", "-r", "--name-only", "repo-publish").splitlines(),
            [b"README.md", nested.encode("ascii"), b"product.txt"],
        )
        self.assertEqual(self._git("show", "repo-publish:product.txt"),
                         b"shipping content\n")
        self.assertIn(f"Rtree-Source: {source}".encode("ascii"), self._git(
            "log", "-1", "--format=%B", "repo-publish"
        ))
        self.assertEqual(self._oid("v1.2.3"), published)
        self.assertEqual(self._oid("release-base/v1.2.3"), source)
        again = publish(self.root)
        self.assertTrue(again["ok"], again)
        self.assertFalse(again["changed"], again)
        self.assertEqual(again["publish_commit"], published)

    def _assert_takeover_with_legacy_model(self, *, removed_at_tip: bool) -> None:
        self._git("init", "-b", "main", "--template=")
        filename = "dsh-orchestrator-model.md"
        model = b"legacy workstation configuration\n"
        self._write(filename, model)
        self._write("product.txt", b"business baseline\n")
        self._git("add", "--all")
        self._git("commit", "-m", "baseline with a tracked model")
        original = self._oid("main")
        if removed_at_tip:
            self._git("rm", "--", filename)
            self._git("commit", "-m", "remove the tracked model")
        baseline = self._oid("main")
        self._write("product.txt", b"staged change\n")
        self._git("add", "--", "product.txt")
        index = self.root / ".git/index"
        index_before = index.read_bytes()

        applied = rtree_apply(self.root)
        self.assertTrue(applied["ok"], applied)
        self.assertTrue(applied["local_exclude"]["present"])
        self.assertEqual(index.read_bytes(), index_before)
        for ref in ("HEAD", "main", "rtree-workflow", "repo-publish"):
            self.assertEqual(self._oid(ref), baseline, ref)
        self.assertEqual(self._git("show", f"{original}:{filename}"), model)
        self.assertEqual(
            self._git("ls-files", "--", filename),
            b"" if removed_at_tip else (filename + "\n").encode("ascii"),
        )

        self.assertFalse(publish(self.root, dry_run=True)["ok"])
        self.assertEqual(index.read_bytes(), index_before)
        self._git("checkout", "rtree-workflow")
        self._git("add", "--", MANIFEST_PATH)
        self._git("commit", "--only", "-m", "commit policy", "--", MANIFEST_PATH)
        refs = self._git("for-each-ref")
        index_before = index.read_bytes()
        preview = publish(self.root, dry_run=True)
        self.assertTrue(preview["ok"], preview)
        self.assertEqual(preview["tree"], self._oid("main^{tree}"))
        self.assertEqual(self._git("for-each-ref"), refs)
        self.assertEqual(index.read_bytes(), index_before)

    def test_takeover_allows_legacy_model_tracked_at_tip(self) -> None:
        self._assert_takeover_with_legacy_model(removed_at_tip=False)

    def test_takeover_allows_legacy_model_removed_at_tip(self) -> None:
        self._assert_takeover_with_legacy_model(removed_at_tip=True)

    def test_allow_clean_merge_requires_upstream_in_development_source(self) -> None:
        self._init()
        base = self._oid("repo-publish")
        self._write("product.txt", b"first release\n")
        self._git("add", "--all")
        self._git("commit", "-m", "work and workflow")
        initial = publish(self.root)
        self.assertTrue(initial["ok"], initial)
        published = self._oid("repo-publish")
        upstream = self._git("commit-tree", f"{base}^{{tree}}", "-p", base,
                             "-m", "upstream").decode("ascii").strip()
        blocked = publish(self.root, upstream_commit=upstream)
        self.assertFalse(blocked["ok"], blocked)
        self.assertIn("ff_only", blocked["error"])
        unmerged = publish(self.root, upstream_commit=upstream,
                           strategy="allow_clean_merge")
        self.assertFalse(unmerged["ok"], unmerged)
        self.assertEqual(self._oid("repo-publish"), published)
        self._git("merge", "--no-edit", upstream)
        merged = publish(self.root, upstream_commit=upstream,
                         strategy="allow_clean_merge")
        self.assertTrue(merged["ok"], merged)
        self.assertEqual(merged["parents"], [published, upstream])
        self.assertTrue(rtree_validate(self.root)["ok"])

    def test_archive_requires_confirmation_and_is_atomic_on_tag_conflict(self) -> None:
        self._init()
        self._git("add", "--", MANIFEST_PATH)
        self._git("commit", "-m", "commit publication policy")
        self._git("switch", "-c", "feat/sample")
        self._write("feature.txt", b"new behavior\n")
        self._git("add", "feature.txt")
        self._git("commit", "-m", "feature")
        self._git("switch", "rtree-workflow")
        self._git("merge", "--no-ff", "--no-edit", "feat/sample")
        merge = self._oid("HEAD")
        refs = self._git("for-each-ref")
        result = archive_branch(self.root, branch="feat/sample", merge_commit=merge)
        self.assertFalse(result["ok"], result)
        self.assertTrue(result["needs_confirmation"], result)
        self.assertEqual(self._git("for-each-ref"), refs)
        self._git("tag", "archive/feat/sample", "repo-publish")
        conflict = archive_branch(self.root, branch="feat/sample",
                                  merge_commit=merge, confirmed=True)
        self.assertFalse(conflict["ok"], conflict)
        self.assertTrue(self._git("branch", "--list", "feat/sample"))
        self._git("tag", "-d", "archive/feat/sample")
        archived = archive_branch(self.root, branch="feat/sample",
                                  merge_commit=merge, confirmed=True)
        self.assertTrue(archived["ok"], archived)
        self.assertEqual(self._oid("archive/feat/sample"), merge)
        self.assertEqual(self._git("branch", "--list", "feat/sample"), b"")

    def test_validate_separately_reports_tip_and_history_pollution(self) -> None:
        self._init()
        valid = rtree_validate(self.root)
        self.assertTrue(valid["ok"], valid)
        base = self._oid("repo-publish")
        self._git("add", "AGENTS.md")
        tree = self._git("write-tree").decode("ascii").strip()
        polluted = self._git("commit-tree", tree, "-p", base, "-m", "polluted")
        polluted_oid = polluted.decode("ascii").strip()
        self._git("update-ref", "refs/heads/repo-publish", polluted_oid)
        rejected = rtree_validate(self.root)
        self.assertFalse(rejected["ok"], rejected)
        self.assertIn("repo-publish 尖端文件树含工作流元数据：AGENTS.md",
                      rejected["errors"])
        self.assertIn("repo-publish 提交历史含工作流元数据：AGENTS.md",
                      rejected["errors"])
        clean = self._git("commit-tree", f"{base}^{{tree}}", "-p", polluted_oid,
                          "-m", "clean tip").decode("ascii").strip()
        self._git("update-ref", "refs/heads/repo-publish", clean)
        self.assertEqual(rtree_validate(self.root)["errors"], [
            "repo-publish 提交历史含工作流元数据：AGENTS.md",
        ])

    def test_validate_v2_missing_branches_hooks_and_scratch_are_errors(self) -> None:
        self._init()
        self._git("switch", "-c", "main")
        self._git("branch", "-D", "repo-publish", "rtree-workflow")
        (self.root / _SCRATCH).unlink()
        (self.root / ".git/hooks/pre-push").unlink()
        rejected = rtree_validate(self.root)
        self.assertFalse(rejected["ok"], rejected)
        errors = "\n".join(rejected["errors"])
        for marker in ("repo-publish", "rtree-workflow", "pre-push", _SCRATCH):
            self.assertIn(marker, errors)
        self.assertIn("升级至 v2", publish(self.root)["error"])

    def test_legacy_manifest_passes_and_default_upgrade_does_not_migrate(self) -> None:
        self._git("init", "-b", "main", "--template=")
        self._git("commit", "--allow-empty", "-m", "business baseline")
        self._init()
        self._legacy_manifest()
        self._git("branch", "-D", "repo-publish")
        (self.root / _SCRATCH).unlink()
        legacy = rtree_validate(self.root)
        self.assertTrue(legacy["ok"], legacy)
        self.assertIn("升级至 v2", "\n".join(legacy["info"]))
        self.assertEqual(legacy["warnings"], [])
        self.assertEqual(rtree_inspect(self.root)["git_model"], "v1")
        self.assertIn("升级至 v2", publish(self.root)["error"])
        before = self._git("for-each-ref")
        refreshed = rtree_upgrade(self.root)
        self.assertTrue(refreshed["ok"], refreshed)
        self.assertEqual(refreshed["manifest"]["git_model"], "v1")
        self.assertEqual(self._git("for-each-ref"), before)
        preview = rtree_upgrade(self.root, dry_run=True, migrate_to_v2=True)
        self.assertTrue(preview["ok"], preview)
        self.assertIn("git:branch:repo-publish", preview["proposed"])
        self.assertEqual(self._git("for-each-ref"), before)
        migrated = rtree_upgrade(self.root, migrate_to_v2=True)
        self.assertTrue(migrated["ok"], migrated)
        self.assertEqual(migrated["manifest"]["git_model"], "v2")
        self.assertEqual(self._oid("repo-publish"), self._oid("main"))
        self.assertTrue(rtree_validate(self.root)["ok"])

    def test_upgrade_repairs_managed_assets_and_preserves_custom_commands(self) -> None:
        self._init()
        (self.root / _SCRATCH).unlink()
        (self.root / ".git/hooks/pre-merge-commit").unlink()
        hook = self.root / ".git/hooks/pre-push"
        older = hook.read_bytes().replace(b"rtree-workflow", b"workflow")
        hook.write_bytes(older)
        agents = self.root / "AGENTS.md"
        before = agents.read_bytes().replace(
            b"`TBD", b"`task custom # TBD", 1
        ) + b"\n## Project commands\n\n- `task workflow`\n"
        agents.write_bytes(before.replace(
            "Git 分支与纯净发布".encode(), "Git 客户主线隔离".encode()
        ))
        preview = rtree_upgrade(self.root, True, True)
        self.assertTrue(preview["ok"], preview)
        self.assertIn(_SCRATCH, preview["proposed"])
        self.assertEqual(hook.read_bytes(), older)
        self.assertFalse((self.root / _SCRATCH).exists())
        result = rtree_upgrade(self.root, upgrade_root_agents=True)
        self.assertTrue(result["ok"], result)
        self.assertIn("Git 分支与纯净发布", agents.read_text(encoding="utf-8"))
        self.assertIn(b"`task workflow`", agents.read_bytes())
        self.assertIn(b"task custom", agents.read_bytes())
        for name in HOOK_NAMES:
            self.assertEqual((self.root / ".git/hooks" / name).read_bytes(),
                             (_TEMPLATES / "git/hooks" / name).read_bytes())
        self.assertEqual(rtree_upgrade(self.root, False, True)["changed"], [])

    def test_snapshot_keeps_unrelated_staging_and_blocks_protected_branches(self) -> None:
        self._init()
        self._write(".rtree/.scratch/notes.md", b"trackable notes\n")
        self._write(".rtree/.scratch/debug.log", b"ignored log\n")
        self._write("staged.txt", b"unrelated work\n")
        self._git("add", "staged.txt")
        first = rtree_snapshot(self.root)
        self.assertTrue(first["ok"], first)
        self.assertIn(_SCRATCH, first["files"])
        self.assertIn(".rtree/.scratch/notes.md", first["files"])
        self.assertNotIn(".rtree/.scratch/debug.log", first["files"])
        self.assertEqual(self._git("diff", "--cached", "--name-only"), b"staged.txt\n")
        self.assertFalse(rtree_snapshot(self.root)["changed"])
        self._git("switch", "-c", "feat/snapshot")
        self._write(".rtree/.scratch/notes.md", b"topic notes\n")
        topic = rtree_snapshot(self.root)
        self.assertTrue(topic["ok"], topic)
        self.assertEqual(topic["branch"], "feat/snapshot")
        for branch in ("main", "master"):
            with self.subTest(branch=branch):
                self._git("switch", "-c", branch)
                before = self._oid("HEAD")
                rejected = rtree_snapshot(self.root)
                self.assertFalse(rejected["ok"], rejected)
                self.assertIn(branch, rejected["error"])
                self.assertEqual(self._oid("HEAD"), before)
        self._git("switch", "repo-publish")
        self.assertFalse((self.root / MANIFEST_PATH).exists())
        before = self._oid("HEAD")
        rejected = rtree_snapshot(self.root)
        self.assertFalse(rejected["ok"], rejected)
        self.assertIn("repo-publish", rejected["error"])
        self.assertEqual(self._oid("HEAD"), before)
