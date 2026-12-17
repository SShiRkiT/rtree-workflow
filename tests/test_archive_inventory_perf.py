"""Process-count and mixed-inventory regressions for archive inspection."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from rtree_workflow import git_ops
from rtree_workflow.branch_archive import inspect_archives
from rtree_workflow.models import WorkflowError

_ARCHIVES = "refs/tags/archive/"


def _git(root: Path, *args: str, data: bytes | None = None) -> str:
    return git_ops.git(root, *args, data=data).decode("utf-8").strip()


def _init_repo(root: Path) -> tuple[str, str, str]:
    """Create a real repository with a strict ancestor, tip and topic commit."""
    root.mkdir(parents=True)
    _git(root, "init", "--template=", "-b", "rtree-workflow")
    _git(root, "config", "user.name", "Archive Inventory Test")
    _git(root, "config", "user.email", "archive-inventory@test.invalid")
    _git(root, "config", "commit.gpgsign", "false")
    _git(root, "config", "tag.gpgsign", "false")
    _git(root, "commit", "--allow-empty", "-m", "base")
    base = _git(root, "rev-parse", "HEAD")
    _git(root, "commit", "--allow-empty", "-m", "workflow tip")
    workflow = _git(root, "rev-parse", "HEAD")
    topic = _git(
        root, "commit-tree", f"{base}^{{tree}}", "-p", base,
        "-m", "unmerged topic",
    )
    return base, workflow, topic


def _update_refs(root: Path, commands: list[str]) -> None:
    data = "".join(f"{command}\n" for command in commands).encode("utf-8")
    _git(root, "update-ref", "--stdin", data=data)


def _create_refs(root: Path, refs: list[tuple[str, str]]) -> None:
    _update_refs(root, [
        f"create {ref} {oid}" for ref, oid in refs
    ])


def _count_processes(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    calls: list[tuple[str, ...]] = []
    original = subprocess.run

    def counted(*args: Any, **kwargs: Any) -> Any:
        calls.append(tuple(str(part) for part in args[0]))
        return original(*args, **kwargs)

    monkeypatch.setattr(git_ops.subprocess, "run", counted)
    return calls


def _populate_mixed(root: Path, base: str, workflow: str, topic: str) -> dict[str, str]:
    refs = {
        "merged": f"{_ARCHIVES}legacy/a-merged",
        "unmerged": f"{_ARCHIVES}legacy/b-unmerged",
        "annotated_merged": f"{_ARCHIVES}legacy/c-annotated-merged",
        "annotated_unmerged": f"{_ARCHIVES}legacy/d-annotated-unmerged",
        "symbolic": f"{_ARCHIVES}legacy/e-symbolic",
        "marked": f"{_ARCHIVES}legacy/f-marked",
        "reserved": f"{_ARCHIVES}abandoned/feat/topic/{topic}",
        "tree": f"{_ARCHIVES}legacy/g-tree",
    }
    _create_refs(root, [
        (refs["merged"], base),
        (refs["unmerged"], topic),
        (refs["reserved"], topic),
        (refs["tree"], _git(root, "rev-parse", f"{base}^{{tree}}")),
    ])
    _git(
        root, "tag", "-a", refs["annotated_merged"].removeprefix("refs/tags/"),
        base, "-m", "old manual archive",
    )
    _git(
        root, "tag", "-a", refs["annotated_unmerged"].removeprefix("refs/tags/"),
        topic, "-m", "old manual archive",
    )
    _git(root, "symbolic-ref", refs["symbolic"], "refs/heads/rtree-workflow")
    _git(
        root, "tag", "-a", refs["marked"].removeprefix("refs/tags/"),
        workflow, "-m", '{"kind": "rtree.branch-archive"}',
    )
    return refs


def test_many_lightweight_archives_do_not_spawn_per_ref_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "repo"
    base, _workflow, topic = _init_repo(root)
    total = 120
    expected: dict[str, tuple[str, str]] = {}
    refs: list[tuple[str, str]] = []
    for index in range(total):
        merged = index % 2 == 0
        state = "merged" if merged else "unclassified"
        ref = f"{_ARCHIVES}legacy/{state}-{index:03d}"
        oid = base if merged else topic
        refs.append((ref, oid))
        expected[ref] = (state, oid)
    _create_refs(root, refs)

    calls = _count_processes(monkeypatch)
    inspected = inspect_archives(root)

    assert inspected["errors"] == [], inspected["errors"]
    assert len(inspected["records"]) == total
    for record in inspected["records"]:
        status, tip_oid = expected[str(record["archive_ref"])]
        assert record["format"] == "legacy"
        assert record["status"] == status
        assert record["archive_oid"] == tip_oid
        assert record["tip_oid"] == tip_oid
        assert record["branch"] == str(record["archive_ref"]).removeprefix(_ARCHIVES)
    assert len(calls) <= 12, calls


def test_mixed_inventory_keeps_legacy_and_strict_diagnostics(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    base, workflow, topic = _init_repo(root)
    refs = _populate_mixed(root, base, workflow, topic)

    inspected = inspect_archives(root)

    records = {record["archive_ref"]: record for record in inspected["records"]}
    assert list(records) == [
        refs["merged"], refs["unmerged"],
        refs["annotated_merged"], refs["annotated_unmerged"], refs["tree"],
    ]
    assert all(record["format"] == "legacy" for record in records.values())
    assert records[refs["merged"]]["status"] == "merged"
    assert records[refs["merged"]]["archive_oid"] == base
    assert records[refs["merged"]]["tip_oid"] == base
    assert records[refs["annotated_merged"]]["status"] == "merged"
    assert records[refs["annotated_merged"]]["archive_oid"] != base
    assert records[refs["annotated_merged"]]["tip_oid"] == base
    assert records[refs["unmerged"]]["status"] == "unclassified"
    assert records[refs["unmerged"]]["archive_oid"] == topic
    assert records[refs["unmerged"]]["tip_oid"] == topic
    assert records[refs["annotated_unmerged"]]["status"] == "unclassified"
    assert records[refs["annotated_unmerged"]]["tip_oid"] == topic
    assert records[refs["tree"]]["status"] == "unclassified"
    assert records[refs["tree"]]["tip_oid"] is None

    assert inspected["errors"] == [
        f"{refs['reserved']}：新版归档必须为附注 Tag。",
        f"{refs['symbolic']}：拒绝修改或信任符号引用：{refs['symbolic']}",
        f"{refs['marked']}：新版归档引用命名无效。",
    ]
    assert inspected["info"] == [
        f"{refs['unmerged']}：legacy 归档未分类，未假定已合并。",
        f"{refs['annotated_unmerged']}：legacy 归档未分类，未假定已合并。",
        f"{refs['tree']}：legacy 归档未分类，未假定已合并。",
    ]


@pytest.mark.parametrize("failure", [
    "enumeration-exit",
    "types-exit",
    "types-malformed",
    "types-raises",
    "merged-exit",
    "merged-malformed",
])
def test_batch_failures_fall_back_to_original_per_ref_judgement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str,
) -> None:
    root = tmp_path / "repo"
    base, workflow, topic = _init_repo(root)
    _populate_mixed(root, base, workflow, topic)
    expected = inspect_archives(root)
    assert expected["errors"] and expected["info"]

    original = git_ops.git_result
    calls: list[tuple[str, ...]] = []

    def intercept(
        target: Path, *args: str, data: bytes | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        is_enumeration = (
            "for-each-ref" in args
            and any("%(symref)" in argument for argument in args)
            and not any(argument.startswith("--merged=") for argument in args)
        )
        is_types = (
            "cat-file" in args
            and any(argument.startswith("--batch-check=") for argument in args)
        )
        is_merged = (
            "for-each-ref" in args
            and any(argument.startswith("--merged=") for argument in args)
        )
        if failure == "enumeration-exit" and is_enumeration:
            return subprocess.CompletedProcess(args, 128, b"", b"fatal: unsupported")
        if failure == "types-exit" and is_types:
            return subprocess.CompletedProcess(args, 128, b"", b"fatal: unsupported")
        if failure == "types-malformed" and is_types:
            return subprocess.CompletedProcess(args, 0, b"truncated output\n", b"")
        if failure == "types-raises" and is_types:
            raise WorkflowError("injected batch type failure")
        if failure == "merged-exit" and is_merged:
            return subprocess.CompletedProcess(args, 129, b"", b"fatal: unknown option")
        if failure == "merged-malformed" and is_merged:
            return subprocess.CompletedProcess(args, 0, b"broken\n", b"")
        return original(target, *args, data=data)

    monkeypatch.setattr(git_ops, "git_result", intercept)
    actual = inspect_archives(root)

    assert actual == expected
    ancestry = [
        args for args in calls
        if "merge-base" in args and "--is-ancestor" in args
    ]
    # Two lightweight and two annotated legacy refs need the original
    # per-ref ancestry check after the whole batch is rejected.
    assert len(ancestry) == 4
    batch_types = [
        args for args in calls
        if "cat-file" in args
        and any(argument.startswith("--batch-check=") for argument in args)
    ]
    if failure == "enumeration-exit":
        assert batch_types == []
    else:
        assert batch_types, calls


def test_merged_ref_oid_mismatch_falls_back_only_that_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "repo"
    base, _workflow, topic = _init_repo(root)
    merged_ref = f"{_ARCHIVES}legacy/merged"
    unmerged_ref = f"{_ARCHIVES}legacy/unmerged"
    _create_refs(root, [(merged_ref, base), (unmerged_ref, topic)])
    expected = inspect_archives(root)
    assert [record["status"] for record in expected["records"]] == [
        "merged", "unclassified",
    ]

    original = git_ops.git_result
    calls: list[tuple[str, ...]] = []

    def mismatch(
        target: Path, *args: str, data: bytes | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        calls.append(args)
        result = original(target, *args, data=data)
        if (
            "for-each-ref" in args
            and any(argument.startswith("--merged=") for argument in args)
        ):
            lines = result.stdout.splitlines()
            assert any(line.startswith(merged_ref.encode() + b"\0") for line in lines)
            rewritten = []
            for line in lines:
                fields = line.split(b"\0")
                if fields[0] == merged_ref.encode():
                    assert fields[1] == base.encode()
                    fields[1] = b"0" * len(base)
                rewritten.append(b"\0".join(fields))
            return subprocess.CompletedProcess(
                result.args, result.returncode,
                b"\n".join(rewritten) + b"\n", result.stderr,
            )
        return result

    monkeypatch.setattr(git_ops, "git_result", mismatch)
    actual = inspect_archives(root)

    assert actual == expected
    ancestry = [
        args for args in calls
        if "merge-base" in args and "--is-ancestor" in args
    ]
    assert len(ancestry) == 1, calls
    assert base in ancestry[0]


def test_missing_workflow_keeps_lightweight_tips_unclassified(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    base, _workflow, topic = _init_repo(root)
    merged_ref = f"{_ARCHIVES}legacy/merged"
    unmerged_ref = f"{_ARCHIVES}legacy/unmerged"
    annotated = f"{_ARCHIVES}legacy/annotated"
    _create_refs(root, [(merged_ref, base), (unmerged_ref, topic)])
    _git(root, "tag", "-a", annotated.removeprefix("refs/tags/"), topic, "-m", "old")
    _git(root, "branch", "-m", "rtree-workflow", "other")

    inspected = inspect_archives(root)

    assert inspected["errors"] == []
    records = {record["archive_ref"]: record for record in inspected["records"]}
    assert list(records) == [annotated, merged_ref, unmerged_ref]
    for ref, oid in ((annotated, topic), (merged_ref, base), (unmerged_ref, topic)):
        assert records[ref]["format"] == "legacy"
        assert records[ref]["status"] == "unclassified"
        assert records[ref]["tip_oid"] == oid
    assert inspected["info"] == [
        f"{annotated}：legacy 归档未分类，未假定已合并。",
        f"{merged_ref}：legacy 归档未分类，未假定已合并。",
        f"{unmerged_ref}：legacy 归档未分类，未假定已合并。",
    ]
