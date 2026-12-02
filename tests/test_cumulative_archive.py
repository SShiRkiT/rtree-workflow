"""Cumulative archive classification regressions using real Git references."""

import subprocess
from pathlib import Path

import pytest

from rtree_workflow import git_ops

from rtree_workflow.branch_archive import abandon_branch, inspect_archives
from rtree_workflow.engine import rtree_inspect, rtree_validate
from rtree_workflow.git_ops import archive_branch, ref_commit
from rtree_workflow.models import MANIFEST_PATH, WORKFLOW_REF

from test_history_baseline_engine import Repo


@pytest.fixture
def archive_repo(tmp_path: Path) -> Repo:
    """Reuse the initialized M06 repository and its committed policy helpers."""
    repo = Repo(tmp_path)
    repo.commit(MANIFEST_PATH, "README.md")
    return repo


def new_archive(repo: Repo) -> dict[str, object]:
    """Create an ordinary healthy archive through the public abandoned API."""
    workflow = repo.git("rev-parse", WORKFLOW_REF)
    tip = repo.git(
        "commit-tree", f"{workflow}^{{tree}}", "-p", workflow,
        "-m", "unmerged work",
    )
    repo.git("branch", "feat/discard", tip)
    plan = abandon_branch(repo.root, branch="feat/discard", reason="superseded")
    assert plan["ok"], plan
    result = abandon_branch(
        repo.root, branch="feat/discard", reason="superseded", confirmed=True,
        confirm_token=plan["confirm_token"],
    )
    assert result["ok"], result
    return result


@pytest.mark.parametrize("branch", [
    "abandoned/legacy",
    "abandoned/nested/ordinary/legacy",
    "abandoned/feat/ordinary/not-an-oid",
    "abandoned/fix/nested/deadbeef",
    "abandoned/refactor/ordinary/" + "A" * 40,
    "abandoned/hotfix/ordinary/" + "a" * 40,
    "feat/ordinary",
])
def test_old_api_legacy_paths_coexist_with_new_archive_and_validate(
    archive_repo: Repo, branch: str,
) -> None:
    repo = archive_repo
    workflow = repo.git("rev-parse", WORKFLOW_REF)
    repo.git("branch", branch, workflow)
    archived = archive_branch(
        repo.root, branch=branch, merge_commit=workflow, confirmed=True,
    )
    assert archived["ok"], archived
    assert archived["tag"] == f"archive/{branch}"
    assert ref_commit(repo.root, f"refs/heads/{branch}") is None
    assert ref_commit(repo.root, f"refs/tags/archive/{branch}") == workflow
    created = new_archive(repo)
    repo.git("tag", "-a", "archive/manual/nested", workflow, "-m", "old archive")
    before = repo.git("for-each-ref")
    inspected = rtree_inspect(repo.root)
    assert inspected["ok"], inspected
    assert inspected["branch_archive_diagnostics"]["errors"] == []
    records = {item["archive_ref"]: item for item in inspected["branch_archives"]}
    for ref in (f"refs/tags/archive/{branch}", "refs/tags/archive/manual/nested"):
        assert records[ref]["format"] == "legacy"
        assert records[ref]["status"] == "merged"
    assert records[created["archive_ref"]]["format"] == "annotated"
    assert records[created["archive_ref"]]["status"] == "abandoned"
    validated = rtree_validate(repo.root)
    assert validated["ok"], validated
    assert repo.git("for-each-ref") == before


@pytest.mark.parametrize("oid_length", [40, 64])
def test_canonical_lightweight_tag_remains_corrupt(
    archive_repo: Repo, oid_length: int,
) -> None:
    repo = archive_repo
    workflow = repo.git("rev-parse", WORKFLOW_REF)
    ref = "refs/tags/archive/abandoned/fix/nested/topic/" + "a" * oid_length
    repo.git("update-ref", ref, workflow)
    before = repo.git("for-each-ref")
    inspected = inspect_archives(repo.root)
    assert inspected["records"] == []
    assert len(inspected["errors"]) == 1
    assert ref in inspected["errors"][0]
    assert "新版归档必须为附注 Tag" in inspected["errors"][0]
    validated = rtree_validate(repo.root)
    assert not validated["ok"], validated
    assert any(ref in message for message in validated["errors"])
    assert repo.git("for-each-ref") == before


def test_renamed_new_archive_marker_is_not_downgraded_to_legacy(
    archive_repo: Repo,
) -> None:
    repo = archive_repo
    archived = new_archive(repo)
    renamed = "refs/tags/archive/abandoned/legacy-renamed"
    repo.git("update-ref", renamed, str(archived["archive_oid"]))
    repo.git("update-ref", "-d", str(archived["archive_ref"]))
    before = repo.git("for-each-ref")
    inspected = inspect_archives(repo.root)
    assert inspected["records"] == []
    assert len(inspected["errors"]) == 1
    assert renamed in inspected["errors"][0]
    assert "新版归档引用命名无效" in inspected["errors"][0]
    validated = rtree_validate(repo.root)
    assert not validated["ok"], validated
    assert any(renamed in message for message in validated["errors"])
    assert repo.git("for-each-ref") == before


@pytest.mark.parametrize("message", [
    '{"kind": "rtree.branch-archive", "schema_version": 999}',
    '{"kind": "rtree.branch-archive"} trailing damaged JSON',
    '{"kind": "rtree.branch-archive", "status":',
])
@pytest.mark.parametrize("nested", [False, True], ids=["direct", "nested"])
def test_marker_with_bad_schema_or_json_keeps_new_format_diagnostics(
    archive_repo: Repo, message: str, nested: bool,
) -> None:
    repo = archive_repo
    repo.git("tag", "-a", "damaged-marker", WORKFLOW_REF, "-m", message)
    marker = repo.git("rev-parse", "refs/tags/damaged-marker")
    ref = "refs/tags/archive/manual-damaged"
    if nested:
        repo.git(
            "tag", "-a", ref.removeprefix("refs/tags/"), marker,
            "-m", "ordinary wrapper",
        )
    else:
        repo.git("update-ref", ref, marker)
    repo.git("update-ref", "-d", "refs/tags/damaged-marker")
    before = repo.git("for-each-ref")
    inspected = inspect_archives(repo.root)
    assert inspected["records"] == []
    assert len(inspected["errors"]) == 1
    assert ref in inspected["errors"][0]
    assert "新版归档引用命名无效" in inspected["errors"][0]
    validated = rtree_validate(repo.root)
    assert not validated["ok"], validated
    assert any(ref in message for message in validated["errors"])
    assert repo.git("for-each-ref") == before


@pytest.mark.parametrize("kind,oid_length", [
    ("feat", 40), ("fix", 64), ("refactor", 40),
])
@pytest.mark.parametrize("existing_tag", [False, True])
def test_old_api_rejects_reserved_path_before_any_ref_changes(
    archive_repo: Repo, kind: str, oid_length: int, existing_tag: bool,
) -> None:
    repo = archive_repo
    workflow = repo.git("rev-parse", WORKFLOW_REF)
    branch = f"abandoned/{kind}/nested/topic/" + "a" * oid_length
    branch_ref = f"refs/heads/{branch}"
    tag_ref = f"refs/tags/archive/{branch}"
    repo.git("branch", branch, workflow)
    if existing_tag:
        repo.git("update-ref", tag_ref, workflow)
    before = repo.git("for-each-ref")
    result = archive_branch(
        repo.root, branch=branch, merge_commit=workflow, confirmed=True,
    )
    assert not result["ok"], result
    assert "保留路径" in result["error"]
    assert "重命名" in result["error"]
    assert ref_commit(repo.root, branch_ref) == workflow
    assert repo.git("for-each-ref") == before
    if existing_tag:
        assert ref_commit(repo.root, tag_ref) == workflow
        inspected = inspect_archives(repo.root)
        assert inspected["records"] == []
        assert len(inspected["errors"]) == 1
        assert "附注 Tag" in inspected["errors"][0]
    else:
        assert ref_commit(repo.root, tag_ref) is None


@pytest.mark.parametrize("marked", [False, True], ids=["legacy", "marker"])
def test_partial_archive_skips_object_reads(
    archive_repo: Repo, monkeypatch: pytest.MonkeyPatch, marked: bool,
) -> None:
    """Reject real promisor history before inspecting any legacy tag object."""
    repo = archive_repo
    tag = "archive/noncanonical-promisor"
    message = '{"kind": "rtree.branch-archive"}' if marked else "legacy archive"
    repo.git("tag", "-a", tag, WORKFLOW_REF, "-m", message)
    repo.git("config", "remote.origin.promisor", "true")
    archive_oid = repo.git("rev-parse", f"refs/tags/{tag}")
    # Snapshot refs, objects, index, config, and the whole worktree.
    before = {
        file.relative_to(repo.root).as_posix(): file.read_bytes()
        for file in repo.root.rglob("*") if file.is_file()
    }
    calls: list[tuple[str, ...]] = []
    original = git_ops.git_result

    def reject_object_read(
        root: Path, *args: str, data: bytes | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        if "cat-file" in args:
            raise AssertionError(
                "cat-file reached before partial history rejection"
            )
        return original(root, *args, data=data)

    monkeypatch.setattr(git_ops, "git_result", reject_object_read)
    inspected = inspect_archives(repo.root)
    assert inspected["errors"] == []
    assert len(inspected["records"]) == 1
    record = inspected["records"][0]
    assert record["archive_ref"] == f"refs/tags/{tag}"
    assert record["archive_oid"] == archive_oid
    assert record["format"] == "legacy"
    assert record["status"] == "unclassified"
    assert record["tip_oid"] is None
    assert any(
        "部分克隆可能触发对象下载" in message for message in inspected["info"]
    )
    assert all("cat-file" not in command for command in calls)
    after = {
        file.relative_to(repo.root).as_posix(): file.read_bytes()
        for file in repo.root.rglob("*") if file.is_file()
    }
    assert after == before
