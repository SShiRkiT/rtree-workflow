"""Exercise abandoned archives against real, isolated Git repositories."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rtree_workflow import branch_archive as archive
from rtree_workflow import git_ops
from rtree_workflow.models import WorkflowError


class BranchAbandonTests(unittest.TestCase):
    """Keep every destructive Git operation inside a disposable repository."""

    def setUp(self) -> None:
        native_temp = Path(tempfile.gettempdir()).resolve()
        self.temporary = tempfile.TemporaryDirectory(
            prefix="rtree-abandon-", dir=str(native_temp),
        )
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "repository with spaces"
        self.root.mkdir()
        self.git("init", "--template=", "-b", "rtree-workflow")
        self.git("config", "user.name", "Archive Test")
        self.git("config", "user.email", "archive@test.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "tag.gpgsign", "false")
        self.write("keep.txt", "original\n")
        self.write("remove.txt", "remove\n")
        self.write("old name.txt", "rename me exactly\n")
        self.write(".rtree/DECISION.md", (
            "[ADR-0009](.decisions-files/0009-test.md): accepted\n"
        ))
        self.write(".rtree/.decisions-files/0009-test.md", "# ADR-0009\n")
        self.base = self.commit("baseline")
        self.git("checkout", "-b", "feat/discard")
        self.write("keep.txt", "modified\n")
        self.write("new.txt", "added\n")
        self.git("rm", "remove.txt")
        self.git("mv", "old name.txt", "new name.txt")
        self.tip = self.commit("discarded implementation")
        self.git("checkout", "rtree-workflow")
        self.lock = self.root / ".git" / archive._LOCK_NAME

    def git(self, *args: str, root: Path | None = None) -> str:
        return git_ops.git(root or self.root, *args).decode("utf-8").strip()

    def write(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def preview(self, **kwargs: object) -> dict[str, object]:
        values = {"branch": "feat/discard", "reason": "design superseded"}
        values.update(kwargs)
        return archive.abandon_branch(self.root, **values)

    def confirm(
        self, plan: dict[str, object], **kwargs: object,
    ) -> dict[str, object]:
        values = {
            "confirmed": True, "confirm_token": plan["confirm_token"],
        }
        values.update(kwargs)
        return self.preview(**values)

    def execute(self, **kwargs: object) -> dict[str, object]:
        plan = self.preview(**kwargs)
        self.assertTrue(plan["ok"], plan)
        return self.confirm(plan, **kwargs)

    def preserved(self) -> None:
        self.assertEqual(
            self.git("rev-parse", "refs/heads/feat/discard"), self.tip,
        )
        self.assertFalse(self.lock.exists())

    def snapshot(self) -> dict[str, bytes]:
        return {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in self.root.rglob("*") if path.is_file()
        }

    def tag_with_metadata(self, changes: dict[str, object]) -> str:
        plan = self.preview()
        self.assertTrue(plan["ok"], plan)
        oid, _ = archive._create_tag(self.root, plan)
        data = git_ops.git(self.root, "cat-file", "tag", oid)
        header, body = data.split(b"\n\n", 1)
        metadata = json.loads(body)
        metadata.update(changes)
        data = header + b"\n\n" + json.dumps(metadata).encode("utf-8") + b"\n"
        malformed = git_ops.git(
            self.root, "hash-object", "-t", "tag", "-w", "--stdin", data=data,
        ).decode("ascii").strip()
        self.git("update-ref", str(plan["archive_ref"]), malformed)
        return str(plan["archive_ref"])

    def test_preview_changes_no_files_refs_objects_or_locks(self) -> None:
        self.write("untracked.txt", "keep local work\n")
        before = self.snapshot()
        result = self.preview()
        self.assertTrue(result["ok"], result)
        self.assertFalse(result["executed"])
        self.assertTrue(result["needs_confirmation"])
        self.assertEqual(before, self.snapshot())
        self.assertEqual(result["base_oid"], self.base)
        self.assertEqual(result["tip_oid"], self.tip)
        self.assertEqual(result["workflow_oid"], self.base)
        self.assertEqual(result["unique_commit_count"], 1)
        self.assertEqual(result["unique_commits"], [self.tip])
        self.assertEqual(result["changed_files"], [
            {"status": "M", "path": "keep.txt"},
            {
                "status": "R100", "old_path": "old name.txt",
                "path": "new name.txt",
            },
            {"status": "A", "path": "new.txt"},
            {"status": "D", "path": "remove.txt"},
        ])

    def test_success_keeps_annotated_archive_and_reachable_tip(self) -> None:
        before_index = (self.root / ".git/index").read_bytes()
        result = self.execute()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["executed"])
        self.assertTrue(result["deleted"])
        self.assertEqual(
            self.git("cat-file", "-t", str(result["archive_oid"])), "tag",
        )
        self.assertEqual(
            self.git("rev-parse", f"{result['archive_ref']}^{{commit}}"),
            self.tip,
        )
        self.assertEqual(git_ops.git_result(
            self.root, "show-ref", "--verify", "--quiet",
            "refs/heads/feat/discard",
        ).returncode, 1)
        self.assertIn(self.tip, self.git("rev-list", "--all").splitlines())
        self.assertEqual((self.root / ".git/index").read_bytes(), before_index)
        self.assertFalse(self.lock.exists())
        inspected = archive.inspect_archives(self.root)
        self.assertEqual(
            set(inspected), {"records", "errors", "warnings", "info"},
        )
        self.assertEqual(inspected["errors"], [])
        record = inspected["records"][0]
        self.assertEqual(record["status"], "abandoned")
        self.assertEqual(record["plan_fingerprint"], result["confirm_token"])
        self.assertEqual(record["tip_oid"], self.tip)
        self.assertTrue(str(result["archive_ref"]).endswith("/" + self.tip))
        self.assertEqual(record["kind"], "rtree.branch-archive")

    def test_empty_reason_missing_token_and_protected_names(self) -> None:
        for reason in ("", " \t\r\n"):
            with self.subTest(reason=reason):
                self.assertFalse(self.preview(reason=reason)["ok"])
        self.assertIn("confirm_token", self.preview(confirmed=True)["error"])
        self.assertFalse(self.preview(confirmed="false")["ok"])
        for branch in (
            "main", "master", "repo-publish", "rtree-workflow", "hotfix/x",
            "refs/heads/feat/discard", "feat/", "feat/x..y", "feat/x\nother",
            "feat/x.lock", "feat/-x/../y", "feat/x@{1}",
        ):
            with self.subTest(branch=branch):
                self.assertFalse(self.preview(branch=branch)["ok"])
        self.preserved()

    def test_symbolic_topic_and_workflow_refs_are_rejected(self) -> None:
        self.git(
            "symbolic-ref", "refs/heads/feat/alias", "refs/heads/feat/discard",
        )
        self.assertIn("符号引用", self.preview(branch="feat/alias")["error"])
        self.git("branch", "workflow-alias", self.base)
        self.git(
            "symbolic-ref", "refs/heads/rtree-workflow",
            "refs/heads/workflow-alias",
        )
        self.assertIn("符号引用", self.preview()["error"])
        self.preserved()

    def test_missing_workflow_or_already_integrated(self) -> None:
        self.git(
            "update-ref", "refs/heads/rtree-workflow", self.tip, self.base,
        )
        self.assertIn("独有提交", self.preview()["error"])
        self.git("checkout", "--detach", self.base)
        self.git("update-ref", "-d", "refs/heads/rtree-workflow")
        self.assertIn("缺少研发分支", self.preview()["error"])
        self.preserved()

    def test_superseded_commit_and_registered_adr_are_normalized(self) -> None:
        for value, expected in (
            (self.base[:12], self.base), (" adr-9 ", "ADR-0009"),
            (" ", None), (None, None),
        ):
            with self.subTest(value=value):
                result = self.preview(superseded_by=value)
                self.assertTrue(result["ok"], result)
                self.assertEqual(result["superseded_by"], expected)
        self.assertFalse(self.preview(superseded_by="ADR-9999")["ok"])
        self.assertFalse(self.preview(superseded_by="not-a-commit")["ok"])
        self.write(".rtree/.decisions-files/9999-local.md", "# ADR-9999\n")
        self.assertFalse(self.preview(superseded_by="ADR-9999")["ok"])
        self.preserved()

    def test_superseded_adr_needs_committed_index_and_document(self) -> None:
        self.write(".rtree/DECISION.md", "ADR-0009 without registered link\n")
        self.commit("remove registered ADR link")
        self.assertFalse(self.preview(superseded_by="ADR-0009")["ok"])
        self.write(
            ".rtree/DECISION.md",
            "[ADR-0009](.decisions-files/0009-test.md)\n",
        )
        self.git("rm", ".rtree/.decisions-files/0009-test.md")
        self.commit("remove ADR document")
        self.assertFalse(self.preview(superseded_by="ADR-0009")["ok"])
        self.preserved()

    def test_stale_token_binds_inputs_workflow_and_worktrees(self) -> None:
        plan = self.preview()
        for changes in (
            {"reason": "another reason"}, {"superseded_by": self.base},
        ):
            with self.subTest(changes=changes):
                result = self.confirm(plan, **changes)
                self.assertIn("过期", result["error"])
                self.preserved()
        self.write("workflow.txt", "advance\n")
        self.commit("advance development")
        self.assertIn("过期", self.confirm(plan)["error"])
        self.git("update-ref", "refs/heads/rtree-workflow", self.base)
        linked = Path(self.temporary.name) / "detached worktree"
        self.git("worktree", "add", "--detach", str(linked), self.base)
        self.assertIn("过期", self.confirm(plan)["error"])
        self.preserved()

    def test_stale_tip_token_preserves_new_branch_tip(self) -> None:
        plan = self.preview()
        self.git("checkout", "feat/discard")
        self.write("second.txt", "second\n")
        self.tip = self.commit("another unmerged commit")
        self.git("checkout", "rtree-workflow")
        self.assertIn("过期", self.confirm(plan)["error"])
        self.assertEqual(self.preview()["unique_commit_count"], 2)
        self.preserved()

    def test_occupied_worktree_and_stale_registration(self) -> None:
        linked = Path(self.temporary.name) / "occupied worktree"
        self.git("worktree", "add", str(linked), "feat/discard")
        self.assertIn("工作树", self.preview()["error"])
        shutil.rmtree(linked)
        self.assertIn("残留登记", self.preview()["error"])
        self.preserved()

    def test_current_worktree_occupancy_is_rejected(self) -> None:
        self.git("checkout", "feat/discard")
        self.assertIn("工作树", self.preview()["error"])
        self.preserved()

    def test_archive_conflict_does_not_overwrite_existing_tag(self) -> None:
        plan = self.preview()
        self.git("update-ref", str(plan["archive_ref"]), self.base)
        result = self.confirm(plan)
        self.assertFalse(result["ok"], result)
        self.assertEqual(
            self.git("rev-parse", str(plan["archive_ref"])), self.base,
        )
        self.preserved()

    def test_old_manual_archive_tag_coexists(self) -> None:
        self.git("tag", "archive/feat/discard", self.base)
        result = self.execute()
        self.assertTrue(result["ok"], result)
        inspected = archive.inspect_archives(self.root)
        self.assertEqual(inspected["errors"], [])
        self.assertEqual(len(inspected["records"]), 2)
        self.assertEqual(inspected["records"][1]["format"], "legacy")

    def test_mktag_failure_preserves_branch_and_releases_lock(self) -> None:
        original = git_ops.git

        def fail(root: Path, *args: str, data: bytes | None = None) -> bytes:
            if args[0] == "mktag":
                raise WorkflowError("injected object creation failure")
            return original(root, *args, data=data)

        plan = self.preview()
        with patch.object(git_ops, "git", side_effect=fail):
            result = self.confirm(plan)
        self.assertIn("injected object creation failure", result["error"])
        self.assertEqual(self.git("for-each-ref", "refs/tags/archive/"), "")
        self.preserved()

    def test_written_object_must_pass_cat_file_verification(self) -> None:
        original = git_ops.git

        def corrupt(
            root: Path, *args: str, data: bytes | None = None,
        ) -> bytes:
            if args[0] == "mktag":
                original(root, *args, data=data)
                return (self.tip + "\n").encode("ascii")
            return original(root, *args, data=data)

        plan = self.preview()
        with patch.object(git_ops, "git", side_effect=corrupt):
            result = self.confirm(plan)
        self.assertIn("附注 Tag", result["error"])
        self.preserved()

    def test_prepare_failure_keeps_branch_and_archive_absent(self) -> None:
        plan = self.preview()
        # A pre-existing lock makes real update-ref fail while preparing.
        blocking = self.root / ".git/refs/heads/feat/discard.lock"
        blocking.write_bytes(b"another git process\n")
        result = self.confirm(plan)
        self.assertFalse(result["ok"], result)
        self.assertIn("lock", result["error"])
        self.assertEqual(blocking.read_bytes(), b"another git process\n")
        self.assertIsNone(
            archive._ref_oid(self.root, str(plan["archive_ref"])),
        )
        self.preserved()

    def test_branch_cas_change_prevents_archive_and_delete(self) -> None:
        plan = self.preview()
        original = git_ops._ref_transaction

        def race(root: Path, commands: list[str]) -> None:
            self.git(
                "update-ref", "refs/heads/feat/discard", self.base, self.tip,
            )
            original(root, commands)

        with patch.object(git_ops, "_ref_transaction", side_effect=race):
            result = self.confirm(plan)
        self.assertFalse(result["ok"], result)
        self.assertEqual(
            self.git("rev-parse", "refs/heads/feat/discard"), self.base,
        )
        self.assertIsNone(
            archive._ref_oid(self.root, str(plan["archive_ref"])),
        )
        self.assertFalse(self.lock.exists())

    def test_workflow_cas_change_prevents_archive_and_delete(self) -> None:
        plan = self.preview()
        original = git_ops._ref_transaction

        def race(root: Path, commands: list[str]) -> None:
            self.git(
                "update-ref", "refs/heads/rtree-workflow", self.tip, self.base,
            )
            original(root, commands)

        with patch.object(git_ops, "_ref_transaction", side_effect=race):
            result = self.confirm(plan)
        self.assertFalse(result["ok"], result)
        self.assertIsNone(
            archive._ref_oid(self.root, str(plan["archive_ref"])),
        )
        self.preserved()

    def test_concurrent_archive_creation_preserves_existing_tag(self) -> None:
        plan = self.preview()
        original = git_ops._ref_transaction

        def race(root: Path, commands: list[str]) -> None:
            self.git("update-ref", str(plan["archive_ref"]), self.base)
            original(root, commands)

        with patch.object(git_ops, "_ref_transaction", side_effect=race):
            result = self.confirm(plan)
        self.assertFalse(result["ok"], result)
        self.assertEqual(
            self.git("rev-parse", str(plan["archive_ref"])), self.base,
        )
        self.preserved()

    def test_worktree_is_rechecked_after_creating_tag_object(self) -> None:
        plan = self.preview()
        original = archive._create_tag
        linked = Path(self.temporary.name) / "racing worktree"

        def race(
            root: Path, value: dict[str, object],
        ) -> tuple[str, dict[str, object]]:
            result = original(root, value)
            self.git("worktree", "add", str(linked), "feat/discard")
            return result

        with patch.object(archive, "_create_tag", side_effect=race):
            result = self.confirm(plan)
        self.assertIn("工作树", result["error"])
        self.assertIsNone(
            archive._ref_oid(self.root, str(plan["archive_ref"])),
        )
        self.preserved()

    def test_transaction_checks_three_refs_with_no_deref(self) -> None:
        original = git_ops.git
        transactions: list[str] = []

        def capture(
            root: Path, *args: str, data: bytes | None = None,
        ) -> bytes:
            if args[:2] == ("update-ref", "--stdin"):
                transactions.append(data.decode("utf-8"))
            return original(root, *args, data=data)

        with patch.object(git_ops, "git", side_effect=capture):
            result = self.execute()
        self.assertTrue(result["ok"], result)
        lines = transactions[0].splitlines()
        self.assertEqual(len(transactions), 1)
        self.assertEqual(lines[0], "start")
        self.assertEqual(lines[-2:], ["prepare", "commit"])
        self.assertEqual(lines.count("option no-deref"), 3)
        self.assertIn(f"verify refs/heads/rtree-workflow {self.base}", lines)
        self.assertIn(f"delete refs/heads/feat/discard {self.tip}", lines)
        self.assertIn(
            f"create {result['archive_ref']} {result['archive_oid']}", lines,
        )

    def test_retry_preserves_objects_and_recreated_branch(self) -> None:
        result = self.execute(superseded_by="ADR-9")
        self.assertTrue(result["ok"], result)
        before = self.snapshot()
        repeated = self.confirm(result, superseded_by="ADR-0009")
        self.assertTrue(repeated["ok"], repeated)
        self.assertTrue(repeated["already_completed"])
        self.assertFalse(repeated["executed"])
        self.assertEqual(before, self.snapshot())
        self.git("branch", "feat/discard", self.base)
        rejected = self.confirm(result, superseded_by="ADR-9")
        self.assertFalse(rejected["ok"], rejected)
        self.assertEqual(
            self.git("rev-parse", "refs/heads/feat/discard"), self.base,
        )

    def test_other_lock_is_preserved_and_preview_needs_no_lock(self) -> None:
        plan = self.preview()
        self.lock.write_bytes(b"other owner")
        self.assertTrue(self.preview()["ok"])
        result = self.confirm(plan)
        self.assertIn("工具锁已存在", result["error"])
        self.assertEqual(self.lock.read_bytes(), b"other owner")
        self.assertEqual(
            self.git("rev-parse", "refs/heads/feat/discard"), self.tip,
        )

    def test_linked_worktree_uses_common_lock_and_same_plan(self) -> None:
        linked = Path(self.temporary.name) / "caller worktree"
        self.git("worktree", "add", "--detach", str(linked), self.base)
        plan = self.preview()
        linked_plan = archive.abandon_branch(
            linked, branch="feat/discard", reason="design superseded",
        )
        self.assertEqual(linked_plan["confirm_token"], plan["confirm_token"])
        self.lock.write_bytes(b"common owner")
        rejected = archive.abandon_branch(
            linked, branch="feat/discard", reason="design superseded",
            confirmed=True, confirm_token=plan["confirm_token"],
        )
        self.assertIn("工具锁已存在", rejected["error"])
        self.assertEqual(self.lock.read_bytes(), b"common owner")

    def test_inspect_allows_branch_recreation_and_later_merge(self) -> None:
        result = self.execute()
        self.assertTrue(result["ok"], result)
        self.git("branch", "feat/discard", self.base)
        self.git("merge", "--ff-only", self.tip)
        before = self.snapshot()
        inspected = archive.inspect_archives(self.root)
        self.assertEqual(inspected["errors"], [])
        self.assertEqual(inspected["records"][0]["status"], "abandoned")
        self.assertEqual(before, self.snapshot())

    def test_legacy_lightweight_and_annotated_records(self) -> None:
        self.git("tag", "archive/feat/merged", self.base)
        self.git(
            "tag", "-a", "archive/fix/unmerged", self.tip,
            "-m", "old manual archive",
        )
        before = self.snapshot()
        inspected = archive.inspect_archives(self.root)
        self.assertEqual(inspected["errors"], [])
        self.assertEqual(
            [item["status"] for item in inspected["records"]],
            ["merged", "unclassified"],
        )
        self.assertTrue(all(
            item["format"] == "legacy" for item in inspected["records"]
        ))
        self.assertTrue(inspected["info"])
        self.assertEqual(before, self.snapshot())

    def test_corrupt_json_record_does_not_hide_healthy_legacy(self) -> None:
        ref = self.tag_with_metadata({"schema_version": 999})
        self.git("tag", "archive/feat/healthy", self.base)
        inspected = archive.inspect_archives(self.root)
        self.assertEqual(len(inspected["errors"]), 1)
        self.assertIn(ref, inspected["errors"][0])
        self.assertEqual(inspected["records"][0]["status"], "merged")

    def test_lightweight_new_namespace_is_corrupt(self) -> None:
        ref = str(self.preview()["archive_ref"])
        self.git("update-ref", ref, self.tip)
        self.assertIn(
            "附注 Tag", archive.inspect_archives(self.root)["errors"][0],
        )

    def test_metadata_identity_history_time_and_fingerprint_are_checked(
        self,
    ) -> None:
        for changes in (
            {"branch": "feat/other"}, {"tip_oid": self.base},
            {"base_oid": self.tip}, {"workflow_oid": self.tip},
            {"created_at": "2026-01-01T00:00:00"}, {"plan_fingerprint": "bad"},
            {"reason": " "}, {"superseded_by": "ADR-9999"},
            {"schema_version": True},
        ):
            with self.subTest(changes=changes):
                ref = self.tag_with_metadata(changes)
                self.assertTrue(archive.inspect_archives(self.root)["errors"])
                self.git("update-ref", "-d", ref)

    def test_unrelated_shallow_and_grafted_history_are_rejected(self) -> None:
        tree = self.git("rev-parse", f"{self.base}^{{tree}}")
        orphan = git_ops.git(
            self.root, "commit-tree", tree, data=b"unrelated root\n",
        ).decode("ascii").strip()
        self.git("update-ref", "refs/heads/feat/unrelated", orphan)
        self.assertIn("没有共同祖先", self.preview(branch="feat/unrelated")["error"])
        shallow = self.root / ".git/shallow"
        shallow.write_text(self.base + "\n", encoding="ascii")
        self.assertIn("浅克隆", self.preview()["error"])
        shallow.unlink()
        graft = self.root / ".git/info/grafts"
        graft.parent.mkdir(exist_ok=True)
        graft.write_text(self.tip + "\n", encoding="ascii")
        self.assertIn("grafts", self.preview()["error"])
        self.preserved()

    def test_multiple_merge_bases_are_rejected(self) -> None:
        tree = self.git("rev-parse", f"{self.base}^{{tree}}")

        def commit(parents: list[str], message: bytes) -> str:
            arguments = ["commit-tree", tree]
            for parent in parents:
                arguments.extend(("-p", parent))
            return git_ops.git(
                self.root, *arguments, data=message,
            ).decode("ascii").strip()

        left = commit([self.base], b"left\n")
        right = commit([self.base], b"right\n")
        one = commit([left, right], b"merge one\n")
        two = commit([right, left], b"merge two\n")
        self.git("update-ref", "refs/heads/rtree-workflow", one)
        self.git("update-ref", "refs/heads/feat/discard", two)
        self.assertIn("多个共同祖先", self.preview()["error"])

    def test_partial_clone_refusal_does_not_write_or_fetch(self) -> None:
        self.git("tag", "archive/feat/legacy", self.base)
        self.git("config", "remote.origin.promisor", "true")
        self.git("config", "remote.origin.url", "invalid://must-not-fetch")
        before = self.snapshot()
        result = self.preview()
        self.assertIn("部分克隆", result["error"])
        inspected = archive.inspect_archives(self.root)
        self.assertEqual(inspected["errors"], [])
        self.assertEqual(inspected["records"][0]["status"], "unclassified")
        self.assertTrue(inspected["info"])
        self.assertEqual(before, self.snapshot())
        self.preserved()

    def test_post_commit_read_failure_is_truthful_and_retryable(self) -> None:
        plan = self.preview()
        transaction = git_ops._ref_transaction
        read_record = archive._tag_record
        committed = False

        def commit(root: Path, commands: list[str]) -> None:
            nonlocal committed
            transaction(root, commands)
            committed = True

        def fail(root: Path, ref: str, oid: str) -> dict[str, object]:
            if committed:
                raise WorkflowError("injected post-commit read failure")
            return read_record(root, ref, oid)

        with (
            patch.object(git_ops, "_ref_transaction", side_effect=commit),
            patch.object(archive, "_tag_record", side_effect=fail),
        ):
            result = self.confirm(plan)
        self.assertFalse(result["ok"], result)
        self.assertTrue(result["executed"])
        self.assertTrue(result["deleted"])
        self.assertIn("injected post-commit read failure", result["error"])
        self.assertIsNone(
            archive._ref_oid(self.root, "refs/heads/feat/discard"),
        )
        self.assertFalse(self.lock.exists())
        before = self.snapshot()
        repeated = self.confirm(plan)
        self.assertTrue(repeated["ok"], repeated)
        self.assertTrue(repeated["already_completed"])
        self.assertEqual(before, self.snapshot())

    def test_replaced_tool_lock_is_never_removed(self) -> None:
        original = archive._create_tag

        def replace(
            root: Path, plan: dict[str, object],
        ) -> tuple[str, dict[str, object]]:
            result = original(root, plan)
            self.lock.write_bytes(b"replacement owner")
            return result

        with patch.object(archive, "_create_tag", side_effect=replace):
            result = self.execute()
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.lock.read_bytes(), b"replacement owner")

    def test_deep_json_does_not_hide_healthy_legacy(self) -> None:
        plan = self.preview()
        oid, _ = archive._create_tag(self.root, plan)
        data = git_ops.git(self.root, "cat-file", "tag", oid)
        header = data.split(b"\n\n")[0]
        data = header + b"\n\n" + b"[" * 2000 + b"0" + b"]" * 2000 + b"\n"
        malformed = git_ops.git(
            self.root, "hash-object", "-t", "tag", "-w", "--stdin", data=data,
        ).decode("ascii").strip()
        self.git("update-ref", str(plan["archive_ref"]), malformed)
        self.git("tag", "archive/feat/healthy", self.base)
        inspected = archive.inspect_archives(self.root)
        self.assertEqual(len(inspected["errors"]), 1)
        self.assertIn("JSON", inspected["errors"][0])
        self.assertEqual(inspected["records"][0]["status"], "merged")

    def test_sha256_repository_uses_complete_native_oid(self) -> None:
        other = Path(self.temporary.name) / "sha256 repo"
        other.mkdir()
        initialized = git_ops.git_result(
            other, "init", "--template=", "--object-format=sha256",
            "-b", "rtree-workflow",
        )
        if initialized.returncode:
            self.skipTest("Git does not support SHA-256 repositories")
        self.git("config", "user.name", "Archive Test", root=other)
        self.git("config", "user.email", "archive@test.invalid", root=other)
        self.git("config", "commit.gpgsign", "false", root=other)
        self.git("commit", "--allow-empty", "-m", "base", root=other)
        self.git("checkout", "-b", "fix/sha256", root=other)
        self.git("commit", "--allow-empty", "-m", "unmerged", root=other)
        self.git("checkout", "rtree-workflow", root=other)
        plan = archive.abandon_branch(
            other, branch="fix/sha256", reason="cancel",
        )
        self.assertTrue(plan["ok"], plan)
        self.assertEqual(len(plan["tip_oid"]), 64)
        result = archive.abandon_branch(
            other, branch="fix/sha256", reason="cancel", confirmed=True,
            confirm_token=plan["confirm_token"],
        )
        self.assertTrue(result["ok"], result)
        self.assertEqual(archive.inspect_archives(other)["errors"], [])


if __name__ == "__main__":
    unittest.main()
