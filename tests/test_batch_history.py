"""Batch history tree reads against real Git object graphs and the single-tree reference."""

import subprocess
import zlib
from pathlib import Path

import pytest

from rtree_workflow import git_ops
from rtree_workflow.models import WorkflowError
from rtree_workflow.policy import POLICY_TEMPLATE_VERSION, default_sections


def _manifest(**policy):
    manifest = {"template_version": POLICY_TEMPLATE_VERSION, **default_sections()}
    manifest["publish_policy"].update(policy)
    return manifest


class _Git:
    """Real Git plumbing plus deliberately damaged loose objects where needed."""

    def __init__(self, repo: Path, *, sha256: bool = False) -> None:
        self.repo = repo
        repo.mkdir(parents=True, exist_ok=True)
        args = ["init", "--bare", "-b", "main", "--template="]
        if sha256:
            args.insert(2, "--object-format=sha256")
        self.run(*args)
        self.blob = self.run("hash-object", "-w", "--stdin", data=b"contents\n").strip()
        self.other = self.run("hash-object", "-w", "--stdin", data=b"other\n").strip()
        self.empty = self.tree([])

    def run(self, *args: str, data: bytes | None = None) -> bytes:
        return subprocess.run(
            ["git", "-C", str(self.repo), *args], input=data, check=True,
            capture_output=True, timeout=20,
        ).stdout.strip()

    def tree(self, records: list[tuple[str, str, bytes, bytes]]) -> bytes:
        data = b"".join(
            b"%s %s %s\t%s\0" % (mode.encode(), kind.encode(), oid, name)
            for mode, kind, oid, name in records
        )
        return self.run("mktree", "-z", "--missing", data=data)

    def commit(self, tree: bytes, *parents: bytes) -> bytes:
        args = ["commit-tree", tree.decode(), "-m", "fixture"]
        for parent in parents:
            args.extend(["-p", parent.decode()])
        return self.run(*args)

    def replace_loose(self, oid: bytes, kind: str, body: bytes) -> None:
        path = self.repo / "objects" / oid[:2].decode() / oid[2:].decode()
        path.chmod(0o644)
        path.write_bytes(zlib.compress(f"{kind} {len(body)}".encode() + b"\0" + body))

    def remove_loose(self, oid: bytes) -> None:
        path = self.repo / "objects" / oid[:2].decode() / oid[2:].decode()
        path.chmod(0o644)
        path.unlink()


def _graph(repo: Path):
    """Nested roots, empty roots, metadata, gitlink, symlink and hostile names."""
    git = _Git(repo)
    blob, other, empty = git.blob, git.other, git.empty
    gitlink = b"1" * 40
    missing_leaves = b"f" * 40
    special = git.tree([
        ("100644", "blob", blob, b"tab\tname"),
        ("100644", "blob", blob, b"line\nbreak"),
        ("100644", "blob", blob, b" leading "),
        ("100644", "blob", blob, "中文 空格".encode()),
        ("100644", "blob", missing_leaves, b"missing blob"),
    ])
    forbidden_dir = git.tree([
        ("100644", "blob", other, b"child"),
        ("100755", "blob", blob, b"run me"),
        ("120000", "blob", blob, b"dirlink"),
    ])
    deep = git.tree([
        ("040000", "tree", special, b"with space"),
        ("040000", "tree", forbidden_dir, b".decisions-files"),
        ("160000", "commit", gitlink, b"nested gitlink"),
        ("100644", "blob", missing_leaves, b"missing nested"),
    ])
    middle = git.tree([
        ("040000", "tree", deep, b"deep"),
        ("040000", "tree", empty, b"empty"),
        ("040000", "tree", empty, b"occupied"),
        ("160000", "commit", gitlink, b"root gitlink"),
        ("120000", "blob", blob, b"root symlink"),
        ("100644", "blob", missing_leaves, b"missing root"),
        ("100644", "blob", blob, b"docs"),
    ])
    forbidden = git.tree([
        ("040000", "tree", middle, b"pkg"),
        ("040000", "tree", empty, b".scratch"),
        ("040000", "tree", empty, b".state-files"),
        ("040000", "tree", empty, b".decisions-files"),
        ("040000", "tree", empty, b".rtree"),
        ("100644", "blob", blob, b"AGENTS.md"),
        ("100644", "blob", blob, b"README.md"),
    ])
    leaked = git.tree([
        ("100644", "blob", blob, b"docs"),
        ("040000", "tree", empty, b".misc"),
        ("100644", "blob", blob, b"README.md"),
    ])
    clean = git.tree([
        ("040000", "tree", deep, b"deep"),
        ("040000", "tree", empty, b"empty"),
        ("160000", "commit", gitlink, b"submodule"),
        ("120000", "blob", blob, b"shortcut"),
        ("100644", "blob", blob, b"README.md"),
    ])
    trees = {"clean": clean, "special": special, "forbidden_dir": forbidden_dir,
             "deep": deep, "middle": middle, "empty": empty,
             "forbidden": forbidden, "leaked": leaked}
    commits = {name: git.commit(tree) for name, tree in trees.items()}
    return git, trees, commits


def _reference_for(git: _Git, tree: bytes, manifest: dict, **options) -> list[dict]:
    names = {name.decode() for name in
             git.run("ls-tree", "-z", "--name-only", tree.decode(), "--").split(b"\0") if name}
    return git_ops._audit_tree_entries(
        git_ops.tree_entries(git.repo, tree.decode()), names, manifest, **options,
    )


def _calls(monkeypatch):
    calls = []
    original = git_ops.git_result
    def observe(root, *args, data=None):
        calls.append((args, data))
        return original(root, *args, data=data)
    monkeypatch.setattr(git_ops, "git_result", observe)
    return calls


def _full_policy() -> dict:
    return _manifest(
        deny_paths=["docs", "pkg/docs", "pkg/deep/with space/tab\tname", "pkg/deep/.decisions-files/child"],
        allow_paths=["README.md", "pkg/**", "deep/**", "empty/**", "shortcut",
                     "submodule", "中文 空格", " leading ", "line\nbreak",
                     ".scratch/**", ".state-files/**", ".misc/**",
                     ".decisions-files/**", ".rtree/**", "AGENTS.md", "docs"],
    )


@pytest.mark.parametrize("historical, project", [
    (False, False), (True, False), (False, True), (True, True),
])
def test_batched_trees_match_single_tree_audit(
    tmp_path: Path, historical: bool, project: bool,
) -> None:
    git, trees, _ = _graph(tmp_path / "objects")
    manifest = _full_policy()
    expected_all = []
    for name, tree in trees.items():
        expected = _reference_for(
            git, tree, manifest, historical_exemption=historical, project_tree=project,
        )
        assert git_ops._TreeBatch(git.repo).audit_trees(
            [tree.decode()] * 2, manifest, historical_exemption=historical,
            project_tree=project,
        ) == expected, name
        if not project:
            assert expected == git_ops.audit_tree(
                git.repo, manifest, tree.decode(), historical_exemption=historical,
            ), name
        expected_all.extend(item for item in expected if item not in expected_all)
    got = git_ops._TreeBatch(git.repo).audit_trees(
        [tree.decode() for tree in trees.values()], manifest,
        historical_exemption=historical, project_tree=project,
    )
    assert got == [item for expected in (_reference_for(git, tree, manifest, historical_exemption=historical, project_tree=project) for tree in trees.values()) for item in expected]
    if not historical and not project:
        assert any(item.get("kind") == "metadata" for item in got)
    if not historical:
        assert any(item["rule"] == "pkg/docs" for item in got)


def test_metadata_only_reads_roots_and_preserves_declared_order(tmp_path: Path, monkeypatch) -> None:
    git, trees, _ = _graph(tmp_path / "objects")
    agents = git.tree([("100644", "blob", git.blob, b"AGENTS.md")])
    rtree = git.tree([("040000", "tree", trees["empty"], b".rtree")])
    both = git.tree([("040000", "tree", trees["empty"], b".rtree"),
                     ("100644", "blob", git.blob, b"AGENTS.md")])
    calls = _calls(monkeypatch)
    for tree, expected in ((agents, ["AGENTS.md"]), (rtree, [".rtree"]),
                           (both, ["AGENTS.md", ".rtree"]), (trees["middle"], []),
                           (trees["empty"], [])):
        calls.clear()
        assert git_ops._TreeBatch(git.repo).history_metadata(
            [tree.decode()] * 200,
        ) == expected
        assert [args for args, _ in calls] == [("cat-file", "--batch")]
    # Tree bytes with a missing referenced subtree/blob are sufficient for this check.
    calls.clear()
    assert git_ops._TreeBatch(git.repo).history_metadata([trees["middle"].decode()]) == []
    assert len(calls) == 1
    # rev-list returns commit trees; history_contains_workflow_metadata is the public entry.
    git.run("update-ref", "refs/heads/main", git.commit(both).decode())
    calls.clear()
    assert git_ops.history_contains_workflow_metadata(git.repo, "main") == ["AGENTS.md", ".rtree"]
    assert [args for args, _ in calls if args[0] == "cat-file"] == [("cat-file", "--batch")]
    assert not any(args[0] == "ls-tree" for args, _ in calls)


def test_metadata_only_stops_when_both_found_and_does_not_cache(tmp_path: Path, monkeypatch) -> None:
    git, trees, _ = _graph(tmp_path / "objects")
    calls = _calls(monkeypatch)
    found = git_ops._TreeBatch(git.repo).history_metadata([trees["forbidden"].decode()])
    assert found == ["AGENTS.md", ".rtree"]
    assert len(calls) == 1
    # Once the local reader is gone, a removed object must be observed by Git again.
    git.remove_loose(trees["forbidden"])
    with pytest.raises(WorkflowError):
        git_ops._TreeBatch(git.repo).history_metadata([trees["forbidden"].decode()])


def test_sha256_binary_tree_and_corrupt_or_missing_object(tmp_path: Path) -> None:
    git = _Git(tmp_path / "sha256", sha256=True)
    leaf = git.tree([("100644", "blob", git.blob, "文件".encode())])
    root = git.tree([("040000", "tree", leaf, b"nested")])
    assert len(git.blob) == 64
    raw = git.run("cat-file", "tree", leaf.decode())
    assert len(git_ops._raw_tree_entries(git.repo, raw, 32)) == 1
    with pytest.raises(WorkflowError):
        git_ops._raw_tree_entries(git.repo, raw, 20)
    assert git_ops._TreeBatch(git.repo).audit_trees([root.decode()], _manifest()) == []
    assert git_ops._TreeBatch(git.repo).history_metadata([root.decode()]) == []
    git.remove_loose(leaf)
    with pytest.raises(WorkflowError):
        git_ops._TreeBatch(git.repo).audit_trees([root.decode()], _manifest())
    # A referenced missing blob is not read on either path; only the tree is needed.
    missing = bytes(git.run("hash-object", "--stdin", data=b"absent"))
    present_tree = git.tree([("100644", "blob", missing, b"file")])
    assert git_ops._TreeBatch(git.repo).audit_trees([present_tree.decode()], _manifest()) == []
    git.replace_loose(present_tree, "tree", b"100644 file\0" + git.blob)
    with pytest.raises(WorkflowError):
        git_ops._TreeBatch(git.repo).audit_trees([present_tree.decode()], _manifest())
    # A 31-byte suffix is not a complete SHA-256 binary OID; reject truncation.
    git.replace_loose(present_tree, "tree", b"100644 file\0" + b"z" * 31)
    with pytest.raises(WorkflowError):
        git_ops._TreeBatch(git.repo).audit_trees([present_tree.decode()], _manifest())


def test_history_walk_layers_bounded_batches_and_no_ls_tree(tmp_path: Path, monkeypatch) -> None:
    git, trees, commits = _graph(tmp_path / "objects")
    manifest = _full_policy()
    # Compare against the original single-tree reference before counting the batch calls.
    expected = git_ops.audit_tree(git.repo, manifest, trees["forbidden"].decode())
    calls = _calls(monkeypatch)
    got = git_ops._audit_history_ranges(git.repo, manifest, [(False, [commits["forbidden"].decode()])])
    assert got == expected
    assert any(item["path"] == "AGENTS.md" for item in got)
    assert any(item["path"] == ".rtree" for item in got)
    assert any(item["path"] == ".scratch" for item in got)
    assert any(item["path"] == ".state-files" for item in got)
    assert any(item["path"] == "pkg/docs" for item in got)
    assert any(item["path"].endswith("tab\tname") for item in got)
    assert not any("shortcut/" in item["path"] for item in got)
    batches = [data for args, data in calls if args[:2] == ("cat-file", "--batch")]
    assert len(batches) == 4  # layer by layer, not one call per tree or per leaf
    assert [len(data.splitlines()) for data in batches] == [1, 2, 1, 2]
    assert all(data.count(b"\n") <= 128 for data in batches)
    assert not any(args[0] == "ls-tree" for args, _ in calls)
    # A gitlink is an opaque leaf whose target commit need not exist locally.
    assert not any(item["path"].startswith("submodule/") for item in got)
    # A second call must re-read rather than reuse the first request state.
    calls.clear()
    git_ops._audit_history_ranges(git.repo, manifest, [(False, [commits["forbidden"].decode()])])
    assert sum(args[:2] == ("cat-file", "--batch") for args, _ in calls) == len(batches)


def test_wide_history_batches_are_bounded_and_release_request_state(tmp_path: Path, monkeypatch) -> None:
    assert git_ops._TREE_BATCH_SIZE == 128
    monkeypatch.setattr(git_ops, "_TREE_BATCH_SIZE", 4)
    git = _Git(tmp_path / "objects")
    parent = None
    trees = []
    for i in range(16):
        leaf = git.tree([("100644", "blob", git.blob, f"file-{i:03}".encode())])
        trees.append(leaf)
        parent = git.commit(leaf, *([parent] if parent else []))
    git.run("update-ref", "refs/heads/main", parent.decode())
    calls = _calls(monkeypatch)
    manifest = _manifest(allow_paths=["file-*"])
    assert git_ops._audit_history_ranges(git.repo, manifest, [(False, ["main"])]) == []
    batches = [data.splitlines() for args, data in calls if args[:2] == ("cat-file", "--batch")]
    assert len(batches) == 4  # Four trees per batch in the same directory layer
    assert all(len(batch) == 4 for batch in batches)
    assert len(calls) < len(trees)
    assert not any(args[0] == "ls-tree" for args, _ in calls)


def test_ranges_dedup_inside_reaudit_between_and_keep_order(tmp_path: Path) -> None:
    git, trees, commits = _graph(tmp_path / "objects")
    manifest = _full_policy()
    range_specs = [(True, [commits["leaked"].decode()]),
                   (False, [commits["forbidden"].decode(), commits["leaked"].decode()]),
                   (True, [commits["leaked"].decode()])]
    got = git_ops._audit_history_ranges(git.repo, manifest, range_specs)
    expected = []
    for exempt, revisions in range_specs:
        output = git.run("rev-list", "--format=%T", "--no-commit-header", *revisions)
        for tree in dict.fromkeys(output.decode().splitlines()):
            for item in _reference_for(git, tree.encode(), manifest, historical_exemption=exempt):
                if item not in expected:
                    expected.append(item)
    assert got == expected
    # .misc is forbidden in both ranges; docs is only strict in the non-exempt range.
    assert sum(item["path"] == "docs" for item in got) == 1
    assert sum(item["path"] == ".misc" for item in got) == 1
    assert sum(item["path"] == ".scratch" for item in got) == 1
    # Baseline tip only uses historical exemption, distinct from the new side.
    assert git_ops._audit_history_ranges(
        git.repo, manifest, [(True, [commits["forbidden"].decode()])],
    ) == _reference_for(git, trees["forbidden"], manifest, historical_exemption=True)
    assert git_ops._audit_history_ranges(git.repo, manifest, []) == []
    assert git_ops._TreeBatch(git.repo).audit_trees([], manifest) == []
    assert git_ops._TreeBatch(git.repo).history_metadata([]) == []


@pytest.mark.parametrize("damage", [
    "missing", "short", "wrong-oid", "wrong-type", "size", "trailing",
    "garbage-tree", "bad-size", "negative-size", "leading-zero-size",
])
def test_bad_batch_response_is_an_error_not_a_skip(tmp_path: Path, monkeypatch, damage: str) -> None:
    git, trees, _ = _graph(tmp_path / "objects")
    tree = trees["clean"]
    data = git.run("cat-file", "tree", tree.decode())
    header = tree + b" tree " + str(len(data)).encode() + b"\n"
    replies = {
        "missing": tree + b" missing\n",
        "short": header + data[:-1] + b"\n",
        "wrong-oid": b"0" * 40 + header[len(tree):] + data + b"\n",
        "wrong-type": tree + b" blob " + str(len(data)).encode() + b"\n" + data + b"\n",
        "size": tree + b" tree " + str(len(data) + 1).encode() + b"\n" + data + b"\n",
        "trailing": header + data + b"\nextra\n",
        "garbage-tree": tree + b" tree 3\nbad\n",
        "bad-size": tree + b" tree nope\n" + data + b"\n",
        "negative-size": tree + b" tree -1\n" + data + b"\n",
        "leading-zero-size": tree + b" tree 0" + str(len(data)).encode() + b"\n" + data + b"\n",
    }
    original = git_ops.git_result
    def corrupt(root, *args, data=None):
        if args[:2] == ("cat-file", "--batch"):
            return subprocess.CompletedProcess(["git"], 0, replies[damage], b"")
        return original(root, *args, data=data)
    monkeypatch.setattr(git_ops, "git_result", corrupt)
    with pytest.raises(WorkflowError):
        git_ops._TreeBatch(git.repo).audit_trees([tree.decode()], _manifest())
    with pytest.raises(WorkflowError):
        git_ops._TreeBatch(git.repo).history_metadata([tree.decode()])
    with pytest.raises(WorkflowError):
        git_ops._TreeBatch(git.repo).audit_trees(["x" * 40, "x" * 64], _manifest())


@pytest.mark.parametrize("raw", [
    b"100666 name\0" + b"a" * 20,
    b"100644 bad/name\0" + b"a" * 20,
    b"100644 \0" + b"a" * 20,
    b"100644 z\0" + b"a" * 20 + b"100644 a\0" + b"a" * 20,
    b"100644 dup\0" + b"a" * 20 + b"100644 dup\0" + b"a" * 20,
    b"100644 cut\0" + b"a" * 19,
    b"100644 name\0" + b"a" * 10 + b"100644 other\0" + b"a" * 20,
])
def test_malformed_binary_tree_structure_rejected(raw: bytes) -> None:
    with pytest.raises(WorkflowError):
        git_ops._raw_tree_entries(Path("repo"), raw, 20)


def test_binary_tree_boundaries_empty_and_gitlink_only(tmp_path: Path) -> None:
    git = _Git(tmp_path / "objects")
    special = git.tree([
        ("100644", "blob", git.blob, b"tab\tname"),
        ("100644", "blob", git.blob, b"line\nbreak"),
        ("100644", "blob", git.blob, b" leading "),
        ("100644", "blob", git.blob, "中文 空格".encode()),
    ])
    raw = git.run("cat-file", "tree", special.decode())
    entries = git_ops._raw_tree_entries(git.repo, raw, 20)
    assert [entry[3] for entry in entries] == [b" leading ", b"line\nbreak", b"tab\tname", "中文 空格".encode()]
    assert git_ops._raw_tree_entries(git.repo, b"", 20) == []
    link_only = git.tree([("160000", "commit", b"2" * 40, b"gitlink")])
    expected = {
        "path": "gitlink", "rule": "gitlink",
        "reason": "根条目命中 workspace_hygiene.forbidden_root_entries：gitlink",
    }
    manifest = _manifest()
    manifest["workspace_hygiene"]["forbidden_root_entries"].append("gitlink")
    assert git_ops._TreeBatch(git.repo).audit_trees([link_only.decode()], manifest) == [expected]
    assert git_ops.audit_tree(git.repo, manifest, link_only.decode()) == [expected]


def test_git_error_propagates(tmp_path: Path, monkeypatch) -> None:
    git, trees, _ = _graph(tmp_path / "objects")
    original = git_ops.git_result
    def fail(root, *args, data=None):
        if args[:2] == ("cat-file", "--batch"):
            return subprocess.CompletedProcess(["git"], 128, b"", b"fatal: missing object")
        return original(root, *args, data=data)
    monkeypatch.setattr(git_ops, "git_result", fail)
    with pytest.raises(WorkflowError, match="missing object"):
        git_ops._TreeBatch(git.repo).history_metadata([trees["clean"].decode()])


def test_metadata_history_counts_git_calls_not_per_tree(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(git_ops, "_TREE_BATCH_SIZE", 4)
    git, trees, commits = _graph(tmp_path / "objects")
    # 14 distinct newer trees; forbidden metadata is only in the oldest root.
    forbidden_root = git.tree([
        ("100644", "blob", git.blob, b"docs"),
        ("100644", "blob", git.blob, b"AGENTS.md"),
        ("040000", "tree", git.empty, b".rtree"),
    ])
    parent = git.commit(forbidden_root)
    for i in range(14):
        leaf = git.tree([("100644", "blob", git.blob, f"file-{i:03}".encode())])
        parent = git.commit(leaf, parent)
    git.run("update-ref", "refs/heads/main", parent.decode())
    calls = _calls(monkeypatch)
    assert git_ops.history_contains_workflow_metadata(git.repo, "main") == ["AGENTS.md", ".rtree"]
    batch_sizes = [data.count(b"\n") for args, data in calls if args[:2] == ("cat-file", "--batch")]
    assert batch_sizes == [4, 4, 4, 3]  # 14 newer trees plus the forbidden root
    assert len(calls) < 14
    assert not any(args[0] == "ls-tree" for args, _ in calls)


def test_large_audit_releases_memory_and_disables_cache(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(git_ops, "_TREE_BATCH_SIZE", 4)
    git, trees, _ = _graph(tmp_path / "objects")
    parent = None
    manifest = _manifest(
        deny_paths=["docs"],
        allow_paths=["pkg/**", "deep/**", "empty/**", "README.md", "docs"],
    )
    for i in range(20):
        parent = git.commit(trees["leaked"], *([parent] if parent else []))
    git.run("update-ref", "refs/heads/main", parent.decode())
    calls = _calls(monkeypatch)
    result = git_ops._audit_history_ranges(git.repo, manifest, [(False, ["main"])])
    assert any(item["path"] == "docs" for item in result)
    assert any(item["path"] == ".misc" for item in result)
    batches = [data.count(b"\n") for args, data in calls if args[:2] == ("cat-file", "--batch")]
    assert all(1 <= n <= 4 for n in batches)
    assert len(calls) < 20
    # The per-request reader is local and not retained on module state.
    assert not hasattr(git_ops, "_TREE_CACHE")
