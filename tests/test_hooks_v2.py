"""Exercise v2 hook policy through real Git merges and local pushes."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
import venv
from pathlib import Path

from rtree_workflow.models import MANIFEST_PATH
from rtree_workflow.policy import POLICY_TEMPLATE_VERSION, default_sections


PROJECT = Path(__file__).resolve().parents[1]
HOOK_TEMPLATES = PROJECT / "templates/git/hooks"
PRIVATE_REMOTE_KEY = "rtree.privateBackupRemote"


@unittest.skipUnless(shutil.which("git"), "Git executable not available")
class HookV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        directory = tempfile.TemporaryDirectory(prefix="rtree audit runtime ")
        cls.addClassCleanup(directory.cleanup)
        runtime = Path(directory.name)
        venv.EnvBuilder(with_pip=False).create(runtime)
        cls.python_bin = runtime / ("Scripts" if os.name == "nt" else "bin")
        executable = cls.python_bin / ("python.exe" if os.name == "nt" else "python")
        site_packages = subprocess.check_output(
            [str(executable), "-I", "-c", "import site; print(site.getsitepackages()[-1])"],
            encoding="utf-8",
        ).strip()
        (Path(site_packages) / "rtree-auditor.pth").write_text(
            str(PROJECT / "src") + "\n", encoding="utf-8",
        )

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="rtree 钩子 ")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.repo = self.directory / "work tree"
        self.repo.mkdir()
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.upper().startswith("GIT_")
        }
        self.env.update(
            GIT_ALLOW_PROTOCOL="file",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            LC_ALL="C",
            PATH=os.pathsep.join((str(self.python_bin), self.env["PATH"])),
        )
        self.git("init", "-b", "main", "--template=")
        self.git("config", "user.name", "Hook Test")
        self.git("config", "user.email", "hooks@localhost")
        self.install_hooks(self.repo)
        self.commit_file("project.txt")
        self.base = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("branch", "repo-publish")
        self.git("switch", "-c", "rtree-workflow")
        self.commit_policy()
        self.git("switch", "main")

    def commit_policy(self, **policy: list[str]) -> None:
        manifest = {"template_version": POLICY_TEMPLATE_VERSION, **default_sections()}
        manifest["publish_policy"].update(policy)
        path = self.repo / MANIFEST_PATH
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.git("add", "--", MANIFEST_PATH)
        self.git("commit", "-m", "Set publication policy")

    @staticmethod
    def install_hooks(repo: Path) -> None:
        directory = repo / ".git/hooks"
        directory.mkdir(exist_ok=True)
        for name in ("pre-merge-commit", "pre-push"):
            hook = directory / name
            hook.write_bytes((HOOK_TEMPLATES / name).read_bytes())
            hook.chmod(0o755)

    def git(
        self, *args: str, repo: Path | None = None,
        reject_with: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["git", "-C", str(repo or self.repo), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=self.env,
            check=False,
            timeout=30,
        )
        detail = f"git {args}:\n{result.stdout}\n{result.stderr}"
        if reject_with is None:
            self.assertEqual(result.returncode, 0, detail)
        else:
            self.assertNotEqual(result.returncode, 0, detail)
            self.assertIn(reject_with, result.stderr, detail)
        return result

    def commit_file(self, name: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"content for {name}\n", encoding="utf-8")
        self.git("add", "--", name)
        self.git("commit", "-m", f"Add {name}")

    def make_branch(self, name: str, path: str) -> None:
        if name == "rtree-workflow":
            self.git("switch", name)
        else:
            self.git("switch", "-c", name, self.base)
        self.commit_file(path)

    def add_remote(self, name: str) -> Path:
        remote = self.directory / f"{name} remote.git"
        remote.mkdir()
        self.git("init", "--bare", "-b", "main", "--template=", repo=remote)
        self.git("remote", "add", name, remote.as_posix())
        return remote

    def remote_refs(self, remote: Path) -> str:
        return self.git("for-each-ref", repo=remote).stdout

    def assert_remote_ref(self, remote: Path, ref: str, local: str) -> None:
        expected = self.git("rev-parse", "--verify", local).stdout
        actual = self.git("rev-parse", "--verify", ref, repo=remote).stdout
        self.assertEqual(actual, expected)

    def assert_push_rejected(
        self,
        remote: Path,
        *args: str,
        reason: str = "含根 AGENTS.md 或 .rtree/",
    ) -> str:
        before = self.remote_refs(remote)
        result = self.git("push", *args, reject_with=reason)
        self.assertEqual(self.remote_refs(remote), before)
        return result.stderr

    def assert_metadata_merge_rejected(self, source: str) -> None:
        before = self.git("rev-parse", "HEAD").stdout
        result = self.git(
            "merge", "--no-ff", "--no-edit", source,
            reject_with="暂存区含有根 AGENTS.md 或 .rtree/",
        )
        self.assertIn("rtree_publish", result.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD").stdout, before)

    def test_merge_workflow_accepts_feature_and_upstream(self) -> None:
        public = self.add_remote("origin")
        self.make_branch("rtree-workflow", ".rtree/state.md")
        self.git("switch", "-c", "feat/x")
        self.commit_file(".rtree/feature.md")
        self.git("switch", "rtree-workflow")
        self.git("merge", "--no-ff", "--no-edit", "feat/x")
        self.git("show", "HEAD:.rtree/feature.md")

        self.git("switch", "main")
        self.commit_file("upstream.txt")
        self.git("push", "origin", "main")
        self.assert_remote_ref(public, "refs/heads/main", "main")
        self.git("fetch", "origin")
        self.git("switch", "rtree-workflow")
        self.git("merge", "--no-ff", "--no-edit", "origin/main")
        self.git("show", "HEAD:upstream.txt")
        self.git("show", "HEAD:.rtree/state.md")

    def test_merge_short_lived_branches_accept_metadata(self) -> None:
        self.make_branch("incoming", ".rtree/state.md")
        for branch in ("feat/x", "fix/x", "refactor/x", "hotfix/x"):
            with self.subTest(branch=branch):
                self.git("switch", "-c", branch, self.base)
                self.git("merge", "--no-ff", "--no-edit", "incoming")
                self.git("show", "HEAD:.rtree/state.md")

    def test_merge_protected_and_detached_reject_metadata(self) -> None:
        self.make_branch("with-agents", "AGENTS.md")
        self.make_branch("with-state", ".rtree/docs/state.md")
        self.git("branch", "master", self.base)
        self.git("branch", "release/v1", self.base)
        self.git("tag", "main", self.base)
        for branch, source in (
            ("main", "with-agents"),
            ("repo-publish", "with-state"),
            ("master", "with-state"),
            ("release/v1", "with-agents"),
            (None, "with-state"),
        ):
            with self.subTest(branch=branch, source=source):
                if branch is None:
                    self.git("switch", "--detach", self.base)
                else:
                    self.git("switch", branch)
                self.assert_metadata_merge_rejected(source)
                self.git("merge", "--abort")

    def test_merge_main_accepts_product_and_non_root_names(self) -> None:
        self.make_branch("product", "src/AGENTS.md")
        self.commit_file("docs/.rtree/product.md")
        self.git("switch", "main")
        self.git("merge", "--no-ff", "--no-edit", "product")
        self.git("show", "HEAD:src/AGENTS.md")
        self.git("show", "HEAD:docs/.rtree/product.md")

    def test_merge_rejects_clean_workflow_source_by_ref_and_oid(self) -> None:
        self.git("switch", "-C", "rtree-workflow", self.base)
        self.commit_file("feature.txt")
        workflow = self.git("rev-parse", "rtree-workflow").stdout.strip()
        for branch, source in (("main", "rtree-workflow"),
                               ("repo-publish", workflow)):
            with self.subTest(branch=branch, source=source):
                self.git("switch", branch)
                result = self.git(
                    "merge", "--no-ff", "--no-edit", source,
                    reject_with="禁止将 rtree-workflow 分支合并",
                )
                self.assertIn("rtree_publish", result.stderr)
                self.assertEqual(self.git("rev-parse", "HEAD").stdout.strip(),
                                 self.base)
                self.git("merge", "--abort")

    def test_merge_rejects_workflow_oid_in_merge_head(self) -> None:
        self.make_branch("rtree-workflow", "feature.txt")
        self.git("switch", "repo-publish")
        self.git("merge", "--no-ff", "--no-commit", "rtree-workflow")
        self.git("hook", "run", "pre-merge-commit",
                 reject_with="禁止将 rtree-workflow 分支合并")

    def test_push_public_accepts_publish_branch_and_version_tag(self) -> None:
        public = self.add_remote("public")
        self.git("push", "public", "repo-publish:main")
        self.git("tag", "-am", "release", "v1.0.0", "repo-publish")
        self.git("push", "public", "refs/tags/v1.0.0")
        self.assert_remote_ref(public, "refs/heads/main", "repo-publish")
        self.assert_remote_ref(public, "refs/tags/v1.0.0", "v1.0.0")

    def test_push_unknown_remote_rejects_metadata_on_all_branch_targets(
        self,
    ) -> None:
        public = self.add_remote("public")
        self.git("config", "--add", PRIVATE_REMOTE_KEY, "public-suffix")
        self.git("config", "--add", PRIVATE_REMOTE_KEY,
                 f"{public.as_posix()}-suffix")
        self.make_branch("rtree-workflow", ".rtree/state.md")
        for refspec in ("rtree-workflow", "rtree-workflow:main",
                        "HEAD:refs/heads/topic"):
            with self.subTest(refspec=refspec):
                self.assert_push_rejected(public, "public", refspec)

    def test_push_public_all_tags_rejects_lightweight_and_annotated(
        self,
    ) -> None:
        public = self.add_remote("public")
        self.make_branch("rtree-workflow", ".rtree/state.md")
        self.git("tag", "v1.0.0", "repo-publish")
        for tag, options in (
            ("archive/feat-a", ()),
            ("release-base/v1.0.0", ("-am", "development baseline")),
        ):
            with self.subTest(tag=tag):
                self.git("tag", *options, tag, "rtree-workflow")
                stderr = self.assert_push_rejected(
                    public, "public", "--tags",
                    reason="内部归档或发布基线引用",
                )
                hint = "禁止对外部远端使用 git push --tags"
                self.assertIn(hint, stderr)
                self.assertIn("repo-publish:main", stderr)
                self.git("tag", "-d", tag)

    def test_push_rejects_internal_ref_names_even_on_clean_commits(self) -> None:
        public = self.add_remote("public")
        for name in ("archive/merged", "release-base/v1"):
            self.git("tag", name, "main")
            for refspec, reason in (
                (f"refs/tags/{name}:refs/tags/renamed", "来源引用"),
                (f"main:refs/tags/{name}", "目标引用"),
            ):
                with self.subTest(refspec=refspec):
                    stderr = self.assert_push_rejected(
                        public, "public", refspec, reason=reason,
                    )
                    self.assertIn("内部归档或发布基线引用", stderr)
                    self.assertNotIn("路径违反", stderr)
        self.git("update-ref", "refs/archive/legacy", "main")
        self.assert_push_rejected(
            public, "public", "refs/archive/legacy:refs/tags/legacy",
            reason="来源引用",
        )
        # Sharing a commit with a legacy archive does not taint ordinary tags.
        self.git("tag", "v1.0.0", "main")
        self.git("push", "public", "refs/tags/v1.0.0")
        self.assert_remote_ref(public, "refs/tags/v1.0.0", "v1.0.0")

    def test_push_rejects_archive_marker_alias_raw_and_nested(self) -> None:
        public = self.add_remote("public")
        marker = json.dumps({
            "kind": "rtree.branch-archive", "schema_version": 1,
            "status": "abandoned",
        })
        self.git("tag", "-am", marker, "archive/abandoned/feat/x", "main")
        oid = self.git("rev-parse", "archive/abandoned/feat/x").stdout.strip()
        self.git("update-ref", "refs/tags/v-alias", oid)
        self.git("tag", "-am", "wrapper", "v-nested", oid)
        self.git("tag", "-d", "archive/abandoned/feat/x")
        for refspec in (
            "refs/tags/v-alias", "refs/tags/v-nested",
            f"{oid}:refs/tags/v-raw",
        ):
            with self.subTest(refspec=refspec):
                self.assert_push_rejected(
                    public, "public", refspec, reason="废弃归档附注对象",
                )

    def test_push_private_archive_requires_exact_remote_and_backup_target(
        self,
    ) -> None:
        private = self.add_remote("private")
        self.git("config", "--add", PRIVATE_REMOTE_KEY, "private-suffix")
        marker = json.dumps({
            "kind": "rtree.branch-archive", "schema_version": 1,
            "status": "abandoned",
        })
        self.git("tag", "-am", marker, "archive/abandoned/feat/x", "main")
        source = "refs/tags/archive/abandoned/feat/x"
        self.assert_push_rejected(
            private, "private", source, reason="内部归档或发布基线引用",
        )
        self.git("config", "--add", PRIVATE_REMOTE_KEY, private.as_posix())
        self.git("push", "private", source)
        self.assert_remote_ref(private, source, source)
        for destination in ("refs/tags/v1", "refs/heads/main", "refs/archive/x"):
            with self.subTest(destination=destination):
                self.assert_push_rejected(
                    private, "private", f"{source}:{destination}",
                    reason="内部归档或发布基线引用",
                )
        oid = self.git("rev-parse", source).stdout.strip()
        self.assert_push_rejected(
            private, "private", f"{oid}:refs/tags/v-raw",
            reason="废弃归档附注对象",
        )

    def test_push_history_baseline_does_not_exempt_archive_identity(self) -> None:
        public = self.add_remote("public")
        self.git("switch", "rtree-workflow")
        self.commit_policy(history_baseline=self.base)
        self.git("switch", "main")
        self.git("tag", "archive/merged", "main")
        marker = json.dumps({
            "kind": "rtree.branch-archive", "schema_version": 1,
            "status": "abandoned",
        })
        self.git("tag", "-am", marker, "v-alias", "main")
        for refspec, reason in (
            ("refs/tags/archive/merged:refs/tags/renamed", "来源引用"),
            ("main:refs/tags/release-base/v1", "目标引用"),
            ("refs/tags/v-alias", "废弃归档附注对象"),
        ):
            with self.subTest(refspec=refspec):
                self.assert_push_rejected(public, "public", refspec, reason=reason)

    def test_push_allows_internal_ref_deletion(self) -> None:
        public = self.add_remote("public")
        refs = ("refs/tags/archive/old", "refs/tags/release-base/old")
        for ref in refs:
            self.git("update-ref", ref, "main")
        self.git("push", "--no-verify", "public", *refs)
        self.git("push", "public", *(f":{ref}" for ref in refs))
        self.assertEqual(self.remote_refs(public), "")

    def test_push_public_rejects_metadata_in_removed_ancestor(self) -> None:
        public = self.add_remote("public")
        self.git("push", "public", "repo-publish:main")
        self.make_branch("dirty-history", ".rtree/state.md")
        ancestor = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("rm", ".rtree/state.md")
        self.git("commit", "-m", "Remove workflow metadata")
        paths = self.git("ls-tree", "HEAD", "--", ".rtree").stdout
        self.assertEqual(paths, "")
        stderr = self.assert_push_rejected(
            public, "public", "dirty-history:main",
        )
        self.assertIn(ancestor, stderr)
        self.assert_remote_ref(public, "refs/heads/main", "repo-publish")

    def test_push_private_accepts_only_metadata_backup_refs(self) -> None:
        private = self.add_remote("private")
        self.git("config", "--add", PRIVATE_REMOTE_KEY, "unused")
        self.git("config", "--add", PRIVATE_REMOTE_KEY, "private")
        self.make_branch("rtree-workflow", "AGENTS.md")
        self.git("tag", "archive/feat-a", "rtree-workflow")
        self.git("tag", "-am", "baseline", "release-base/v1.0.0")
        self.git("tag", "v1.0.0", "rtree-workflow")
        refs = (
            ("refs/heads/rtree-workflow", "rtree-workflow"),
            ("refs/tags/archive/feat-a", "archive/feat-a"),
            ("refs/tags/release-base/v1.0.0", "release-base/v1.0.0"),
        )
        self.git("push", "private", *(ref for ref, _ in refs))
        for ref, local in refs:
            self.assert_remote_ref(private, ref, local)

        targets = ("main", "master", "release/v1", "repo-publish", "topic")
        for target in targets:
            with self.subTest(target=target):
                self.assert_push_rejected(
                    private, "private", f"rtree-workflow:{target}",
                )
        self.assert_push_rejected(private, "private", "refs/tags/v1.0.0")
        self.git("tag", "v2.0.0", "repo-publish")
        self.git("push", "private", "repo-publish:topic", "refs/tags/v2.0.0")
        self.assert_remote_ref(private, "refs/heads/topic", "repo-publish")
        self.assert_remote_ref(private, "refs/tags/v2.0.0", "v2.0.0")

    def test_push_private_matches_exact_url(self) -> None:
        private = self.add_remote("backup-alias")
        public = self.add_remote("public")
        self.git("config", "--add", PRIVATE_REMOTE_KEY, private.as_posix())
        self.make_branch("rtree-workflow", ".rtree/state.md")
        self.git("push", "backup-alias", "rtree-workflow")
        self.assert_remote_ref(
            private, "refs/heads/rtree-workflow", "rtree-workflow",
        )
        self.assert_push_rejected(public, "public", "rtree-workflow")

    def test_push_allows_deletion_and_empty_input(self) -> None:
        public = self.add_remote("public")
        self.make_branch("rtree-workflow", ".rtree/state.md")
        self.git("update-ref", "refs/heads/old-branch", "HEAD")
        self.git("push", "--no-verify", "public", "old-branch")
        self.assert_remote_ref(
            public, "refs/heads/old-branch", "rtree-workflow",
        )
        self.git("push", "public", ":old-branch")
        self.assertEqual(self.remote_refs(public), "")
        self.git("push", "public", "repo-publish:main")
        before = self.remote_refs(public)
        self.git("push", "public", "repo-publish:main")
        self.assertEqual(self.remote_refs(public), before)

    def test_push_rejects_shallow_history(self) -> None:
        public = self.add_remote("public")
        self.git("push", "public", "repo-publish:main")
        shallow = self.directory / "shallow clone"
        self.git("clone", "--depth=1", public.as_uri(), str(shallow))
        self.install_hooks(shallow)
        before = self.remote_refs(public)
        self.git("push", "origin", "main:topic", repo=shallow,
                 reject_with="浅克隆无法审查完整历史")
        self.assertEqual(self.remote_refs(public), before)

    def test_merge_development_rejects_deny_and_allow_miss(self) -> None:
        self.git("switch", "rtree-workflow")
        self.commit_policy(allow_paths=["project.txt", "src/**", "docs/**"])
        for name, path, reason in (
            ("denied", "docs/zh/internal.md", "发布禁止规则"),
            ("unlisted", "other.txt", "allow_paths"),
        ):
            with self.subTest(path=path):
                self.make_branch(name, path)
                self.git("switch", "rtree-workflow")
                before = self.git("rev-parse", "HEAD").stdout
                self.git("merge", "--no-ff", "--no-edit", name, reject_with=reason)
                self.assertEqual(self.git("rev-parse", "HEAD").stdout, before)
                self.git("merge", "--abort")
        self.make_branch("allowed", "src/a.py")
        self.commit_file(".rtree/private.md")
        self.git("switch", "rtree-workflow")
        self.git("merge", "--no-ff", "--no-edit", "allowed")

    def test_merge_ignores_uncommitted_and_candidate_weakening(self) -> None:
        self.git("switch", "rtree-workflow")
        self.commit_policy(deny_paths=["docs/zh/**", "private/**"])
        self.git("switch", "-c", "feat/candidate")
        self.commit_policy()
        self.commit_file("private/internal.md")
        self.git("switch", "rtree-workflow")
        self.git("merge", "--no-ff", "--no-edit", "feat/candidate",
                 reject_with="private/internal.md")
        self.git("merge", "--abort")
        path = self.repo / MANIFEST_PATH
        manifest = json.loads(path.read_bytes())
        manifest["publish_policy"]["deny_paths"] = ["docs/zh/**"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.commit_file("private/staged-check.md")
        self.git("hook", "run", "pre-merge-commit", reject_with="private/staged-check.md")

    def test_public_checkout_requires_committed_trusted_policy(self) -> None:
        public = self.add_remote("public")
        self.assertFalse((self.repo / MANIFEST_PATH).exists())
        self.git("push", "public", "main")
        self.commit_file("docs/zh/internal.md")
        self.assert_push_rejected(public, "public", "main", reason="发布禁止规则")
        self.git("branch", "-D", "rtree-workflow")
        self.assert_push_rejected(public, "public", "main", reason="缺少受信研发引用")

    def test_push_denied_removed_history_for_new_refs_and_tags(self) -> None:
        public = self.add_remote("public")
        self.git("push", "public", "main")
        self.make_branch("dirty", "docs/zh/曾存在.md")
        ancestor = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("rm", "docs/zh/曾存在.md")
        self.git("commit", "-m", "Remove forbidden path")
        self.git("tag", "lightweight")
        self.git("tag", "-am", "annotated", "annotated")
        for refs in (
            ("dirty:main",), ("dirty:topic",), ("refs/tags/lightweight",),
            ("main:clean", "refs/tags/annotated"),
        ):
            with self.subTest(refs=refs):
                stderr = self.assert_push_rejected(
                    public, "public", *refs, reason="发布禁止规则",
                )
                self.assertIn(ancestor, stderr)

    def test_push_uses_installed_checker_and_disables_replacements(self) -> None:
        public = self.add_remote("public")
        self.make_branch("dirty", "docs/zh/internal.md")
        self.git("replace", "HEAD", self.base)
        decoy = self.repo / "rtree_workflow"
        decoy.mkdir()
        (decoy / "__init__.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        self.env["PYTHONPATH"] = str(self.repo)
        self.assert_push_rejected(public, "public", "HEAD:main", reason="发布禁止规则")

    def test_push_rejects_graft_history(self) -> None:
        public = self.add_remote("public")
        grafts = self.repo / ".git/info/grafts"
        grafts.parent.mkdir(exist_ok=True)
        grafts.write_text(f"{self.base}\n", encoding="ascii")
        self.assert_push_rejected(public, "public", "repo-publish:main",
                                  reason="检测到 graft 历史覆盖")
