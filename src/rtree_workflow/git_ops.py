"""Git primitives for the two-branch model, clean publishing, and safe pushes."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path

from ._files import hook_templates, is_redirect, sha256, write_bytes
from ._markdown import has_rtree_block, public_broken_links, strip_rtree_block
from .history_policy import checked_history_baseline
from .models import (
    ARCHIVE_TAG_PREFIX,
    DEFAULT_PUBLISH_BRANCH,
    HOOK_NAMES,
    MANIFEST_PATH,
    PRIVATE_BACKUP_REMOTE_CONFIG,
    PYTHON_CONFIG_KEY,
    RTREE_SOURCE_TRAILER,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    WorkflowError,
)
from .policy import (
    audit_paths,
    matches_deny_paths,
    scan_root,
    validate_manifest,
)

_GIT_OVERRIDES = (
    "GIT_COMMON_DIR", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
    "GIT_NAMESPACE", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX", "GIT_CONFIG",
    "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
)
_TREE_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_TREE_BATCH_SIZE = 128
_TREE_MODES = {
    "40000": "tree", "100644": "blob", "100755": "blob",
    "120000": "blob", "160000": "commit",
}
_WORKFLOW_METADATA_ROOT = ".rtree"
_AGENTS_PATH = "AGENTS.md"
_METADATA_ORDER = ("AGENTS.md", ".rtree")
_BRANCH_INVALID = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]|\.\.|@\{")
_REMOTE_INVALID = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]|\.\.|@\{")
_VERSION_PATTERN = re.compile(
    r"v[0-9]+\.[0-9]+\.[0-9]+([-.][0-9A-Za-z.]+)?"
)
_CONVENTIONAL_SUBJECT = re.compile(
    r"^(feat|fix|bugfix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(\([A-Za-z0-9_./-]+\))?!?: \S+"
)
_SOURCE_TRAILER_LINE = re.compile(
    r"^Rtree-Source:\s*((?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64}))\s*$",
    re.MULTILINE,
)
_INTERNAL_MESSAGE_TERMS = (
    ".rtree",
    "AGENTS.md",
    "rtree-workflow",
    ".scratch",
    "archive/abandoned/",
    ".state-files",
    ".decisions-files",
    ".manifest.json",
)


def _raw_tree_entries(
    root: Path, data: bytes, width: int,
) -> list[tuple[str, str, str, bytes]]:
    """Validate one binary tree object without reading any referenced object."""
    entries: list[tuple[str, str, str, bytes]] = []
    seen_names: set[bytes] = set()
    position = 0
    previous_key: bytes | None = None
    while position < len(data):
        space = data.find(b" ", position)
        if space <= position:
            raise WorkflowError(
                f"Corrupt Git tree object (missing mode separator): {root}"
            )
        mode_bytes = data[position:space]
        try:
            mode = mode_bytes.decode("ascii")
        except UnicodeDecodeError as exc:
            raise WorkflowError(
                f"Corrupt Git tree object mode: {root}"
            ) from exc
        if mode not in _TREE_MODES:
            raise WorkflowError(
                f"Git tree object has invalid mode {mode!r}: {root}"
            )
        nul = data.find(b"\0", space + 1)
        if nul < 0:
            raise WorkflowError(
                f"Corrupt Git tree object (missing name separator): {root}"
            )
        name = data[space + 1:nul]
        if (
            not name or b"/" in name or name in (b".", b"..")
            or name in seen_names
        ):
            raise WorkflowError(
                f"Git tree object contains an invalid entry name: {root}"
            )
        seen_names.add(name)
        kind = _TREE_MODES[mode]
        key = name + (b"/" if kind == "tree" else b"")
        if previous_key is not None and key <= previous_key:
            raise WorkflowError(
                f"Git tree object entries are out of order: {root}"
            )
        previous_key = key
        start = nul + 1
        end = start + width
        if end > len(data):
            raise WorkflowError(
                f"Corrupt Git tree object (truncated object ID): {root}"
            )
        entries.append((mode, kind, data[start:end].hex(), name))
        position = end
    return entries


def _agents_state_from_blob(
    blob: bytes, *, project_tree: bool,
) -> tuple[str, bytes | None]:
    """Classify root AGENTS.md and return sanitized bytes when stripped."""
    if not has_rtree_block(blob.decode("utf-8", errors="replace")):
        return "plain", None
    if not project_tree:
        return "leaked", None
    try:
        text = blob.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WorkflowError(
            "AGENTS.md is not valid UTF-8; cannot strip the workflow block."
        ) from exc
    stripped = strip_rtree_block(text)
    if stripped is None:
        return "omitted", None
    return "sanitized", stripped.encode("utf-8")


def metadata_violations(paths: Iterable[str]) -> list[dict]:
    """Build policy violations for leaked workflow metadata paths."""
    return [
        {
            "path": path,
            "rule": "workflow_metadata",
            "reason": "Contains workflow metadata",
            "kind": "metadata",
        }
        for path in sorted(paths)
    ]


def _path_root(path: str) -> str:
    return path.split("/", 1)[0]


def _audit_tree_entries(
    entries: dict[str, tuple[str, str, str]],
    root_names: set[str],
    manifest: dict,
    *,
    historical_exemption: bool = False,
    project_tree: bool = False,
    agents_state: str = "absent",
) -> list[dict]:
    """Apply path, root-entry, and metadata rules to an audited tree."""
    if project_tree:
        paths = {
            path for path in entries
            if _path_root(path) != _WORKFLOW_METADATA_ROOT
            and not (path == _AGENTS_PATH and agents_state == "omitted")
            and not matches_deny_paths(manifest, path)
        }
    else:
        paths = set(entries)
    hygiene = manifest["workspace_hygiene"]
    forbidden = hygiene["forbidden_root_entries"]
    exempt = {
        str(name).casefold() for name in hygiene["exempt_root_entries"]
    }
    if forbidden:
        forbidden_folded = {str(name).casefold() for name in forbidden}
        occupied = {_path_root(path) for path in paths}
        paths.update(
            name for name in root_names
            if name.casefold() in forbidden_folded
            and name.casefold() not in exempt
            and name not in occupied
        )
    violations = audit_paths(
        manifest, sorted(paths), historical_exemption=historical_exemption,
    )
    if not project_tree:
        metadata: list[str] = []
        if _WORKFLOW_METADATA_ROOT in root_names:
            metadata.append(_WORKFLOW_METADATA_ROOT)
        if agents_state == "leaked":
            metadata.append(_AGENTS_PATH)
        violations.extend(metadata_violations(metadata))
    return violations


class _TreeBatch:
    """Read request-local trees and blobs through bounded cat-file batches."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._agents_blobs: dict[str, bytes] = {}

    @staticmethod
    def _width(objects: list[str]) -> int:
        if not objects:
            raise WorkflowError("Batch Git object read without object IDs.")
        widths = set()
        for value in objects:
            try:
                encoded = value.encode("ascii", errors="strict")
            except UnicodeEncodeError as exc:
                raise WorkflowError(
                    f"Invalid Git object ID: {value!r}"
                ) from exc
            if not _TREE_OID.fullmatch(encoded):
                raise WorkflowError(f"Invalid Git object ID: {value!r}")
            widths.add(len(encoded) // 2)
        if len(widths) != 1:
            raise WorkflowError(
                "Objects in one Git batch use different hash widths."
            )
        return widths.pop()

    def _read(
        self, objects: list[str], *, kind: bytes = b"tree",
    ) -> dict[str, bytes]:
        if not 1 <= len(objects) <= _TREE_BATCH_SIZE:
            raise WorkflowError("Git batch read size is out of range.")
        width = self._width(objects)
        payload = b"".join(value.encode("ascii") + b"\n" for value in objects)
        data = git(self.root, "cat-file", "--batch", data=payload)
        result: dict[str, bytes] = {}
        position = 0
        for value in objects:
            end = data.find(b"\n", position)
            if end < 0:
                raise WorkflowError(
                    f"Incomplete Git batch response for object: {value}"
                )
            header = data[position:end].split(b" ")
            position = end + 1
            if (
                len(header) != 3 or header[0] != value.encode("ascii")
                or header[1] != kind or not header[2].isdigit()
            ):
                raise WorkflowError(
                    f"Missing or invalid Git {kind.decode()} object: {value}"
                )
            size = int(header[2])
            if str(size).encode("ascii") != header[2]:
                raise WorkflowError(
                    f"Invalid Git object size in batch response: {value}"
                )
            end = position + size
            if end >= len(data) or data[end:end + 1] != b"\n":
                raise WorkflowError(
                    f"Invalid Git batch response length for object: {value}"
                )
            result[value] = data[position:end]
            position = end + 1
        if position != len(data):
            raise WorkflowError("Git batch response contains trailing data.")
        return result

    def blobs(self, oids: Iterable[str]) -> dict[str, bytes]:
        """Read blob contents in bounded batches."""
        unique = list(dict.fromkeys(oids))
        result: dict[str, bytes] = {}
        for start in range(0, len(unique), _TREE_BATCH_SIZE):
            chunk = unique[start:start + _TREE_BATCH_SIZE]
            result.update(self._read(chunk, kind=b"blob"))
        return result

    def _ensure_agent_blobs(self, oids: Iterable[str]) -> None:
        missing = [
            oid for oid in dict.fromkeys(oids)
            if oid not in self._agents_blobs
        ]
        if missing:
            self._agents_blobs.update(self.blobs(missing))

    def history_metadata(self, trees: Iterable[str]) -> list[str]:
        """Inspect root trees and find .rtree or a leaked AGENTS.md block."""
        roots = list(dict.fromkeys(trees))
        has_rtree = False
        has_block = False
        for start in range(0, len(roots), _TREE_BATCH_SIZE):
            chunk = roots[start:start + _TREE_BATCH_SIZE]
            objects = self._read(chunk)
            width = self._width([chunk[0]])
            agents_oids: list[str] = []
            for tree in chunk:
                entries = _raw_tree_entries(
                    self.root, objects[tree], width,
                )
                for _, kind, oid, name in entries:
                    if name == _WORKFLOW_METADATA_ROOT.encode("ascii"):
                        has_rtree = True
                    elif name == _AGENTS_PATH.encode("ascii") and kind == "blob":
                        agents_oids.append(oid)
            if agents_oids and not has_block:
                self._ensure_agent_blobs(agents_oids)
                has_block = any(
                    has_rtree_block(
                        self._agents_blobs[oid].decode(
                            "utf-8", errors="replace"
                        )
                    )
                    for oid in agents_oids
                )
            if has_rtree and has_block:
                break
        found: set[str] = set()
        if has_rtree:
            found.add(_WORKFLOW_METADATA_ROOT)
        if has_block:
            found.add(_AGENTS_PATH)
        return [name for name in _METADATA_ORDER if name in found]

    def _walk(
        self, roots: list[str],
    ) -> dict[str, list[tuple[str, str, str, bytes]]]:
        parsed: dict[str, list[tuple[str, str, str, bytes]]] = {}
        discovered = set(roots)
        pending = roots
        while pending:
            layer = list(dict.fromkeys(pending))
            following: list[str] = []
            for start in range(0, len(layer), _TREE_BATCH_SIZE):
                chunk = layer[start:start + _TREE_BATCH_SIZE]
                objects = self._read(chunk)
                width = self._width([chunk[0]])
                for tree in chunk:
                    entries = _raw_tree_entries(
                        self.root, objects[tree], width,
                    )
                    parsed[tree] = entries
                    for _, kind, child, _ in entries:
                        if kind == "tree" and child not in discovered:
                            discovered.add(child)
                            following.append(child)
                del objects
            pending = following
        return parsed

    @staticmethod
    def _entries_and_roots(
        root: str,
        parsed: dict[str, list[tuple[str, str, str, bytes]]],
    ) -> tuple[dict[str, tuple[str, str, str]], set[str]]:
        entries: dict[str, tuple[str, str, str]] = {}
        root_names: set[str] = set()
        pending = [("", root)]
        while pending:
            prefix, tree = pending.pop()
            for mode, kind, oid, raw_name in parsed[tree]:
                try:
                    name = raw_name.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise WorkflowError(
                        f"Git tree entry name is not valid UTF-8: {tree}"
                    ) from exc
                path = prefix + name
                if kind == "tree":
                    pending.append((path + "/", oid))
                else:
                    entries[path] = (mode, kind, oid)
                if not prefix:
                    root_names.add(name)
        return entries, root_names

    def audit_trees(
        self,
        trees: Iterable[str],
        manifest: dict,
        *,
        historical_exemption: bool = False,
        project_tree: bool = False,
    ) -> list[dict]:
        """Visit each request deduplicated tree and subtree layer by layer."""
        roots = list(dict.fromkeys(trees))
        violations: list[dict] = []
        agents_denied = project_tree and matches_deny_paths(
            manifest, _AGENTS_PATH
        )
        for start in range(0, len(roots), _TREE_BATCH_SIZE):
            chunk = roots[start:start + _TREE_BATCH_SIZE]
            parsed = self._walk(chunk)
            prepared: list[
                tuple[dict[str, tuple[str, str, str]], set[str], str]
            ] = []
            agents_oids: list[str] = []
            for tree in chunk:
                entries, root_names = self._entries_and_roots(tree, parsed)
                agents = entries.get(_AGENTS_PATH)
                if (
                    agents is not None and agents[1] == "blob"
                    and not agents_denied
                ):
                    agents_oids.append(agents[2])
                prepared.append((entries, root_names, tree))
            if agents_oids:
                self._ensure_agent_blobs(agents_oids)
            for entries, root_names, tree in prepared:
                state = "absent"
                agents = entries.get(_AGENTS_PATH)
                if agents is not None and agents[1] == "blob":
                    if agents_denied:
                        state = "omitted"
                    else:
                        state, _ = _agents_state_from_blob(
                            self._agents_blobs[agents[2]],
                            project_tree=project_tree,
                        )
                violations.extend(_audit_tree_entries(
                    entries, root_names, manifest,
                    historical_exemption=historical_exemption,
                    project_tree=project_tree,
                    agents_state=state,
                ))
            del parsed
        return violations


def _run_git(
    root: Path,
    args: list[str],
    *,
    data: bytes | None = None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run Git without a shell or inherited repository/index overrides."""
    env = os.environ.copy()
    for key in _GIT_OVERRIDES:
        env.pop(key, None)
    if extra_env:
        env.update(extra_env)
    env.update(LC_ALL="C", GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
    try:
        return subprocess.run(
            ["git", "-C", str(root), "-c", "core.fsmonitor=false", *args],
            input=data,
            stdin=subprocess.DEVNULL if data is None else None,
            capture_output=True,
            env=env,
            check=False,
        )
    except OSError as exc:
        raise WorkflowError(f"Failed to run Git: {exc}") from exc


def git_result(
    root: Path, *args: str, data: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run Git without a shell or inherited repository/index overrides."""
    return _run_git(root, list(args), data=data)


def _checked(result: subprocess.CompletedProcess[bytes]) -> bytes:
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise WorkflowError(detail or f"Git exited with code {result.returncode}.")
    return result.stdout


def git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    """Return raw stdout, reporting Git failures with context."""
    return _checked(git_result(root, *args, data=data))


def _text(root: Path, *args: str) -> str:
    return git(root, *args).decode("utf-8", errors="replace").rstrip("\r\n")


def _git_with_index(
    root: Path, index: Path, *args: str, data: bytes | None = None,
) -> bytes:
    result = _run_git(
        root, list(args), data=data,
        extra_env={"GIT_INDEX_FILE": str(index)},
    )
    return _checked(result)


def ref_commit(root: Path, ref: str) -> str | None:
    """Return the reference's commit ID, or None for a missing reference."""
    result = git_result(
        root, "rev-parse", "--quiet", "--verify", f"{ref}^{{commit}}",
    )
    if result.returncode == 1:
        return None
    return _checked(result).decode("ascii").strip()


def current_branch(root: Path) -> str | None:
    """Return the branch name, or None for a detached HEAD."""
    result = git_result(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if result.returncode == 1:
        return None
    return _checked(result).decode("utf-8", errors="replace").rstrip("\r\n")


def assert_git_root(root: Path) -> None:
    """Require a genuine Git worktree root before mutating anything."""
    top = Path(_text(root, "rev-parse", "--show-toplevel")).resolve()
    if top != root.resolve():
        raise WorkflowError(
            f"Target is not the root of a Git worktree: {root}"
        )


def _name_status(data: bytes) -> list[dict[str, str]]:
    """Parse Git's NUL-delimited name-status format, including rename pairs."""
    fields = iter(data.split(b"\0")[:-1])
    changes: list[dict[str, str]] = []
    try:
        for raw_status in fields:
            status = raw_status.decode("ascii")
            path = next(fields).decode("utf-8", errors="surrogateescape")
            change = {"status": status, "path": path}
            if status.startswith(("R", "C")):
                change["old_path"] = path
                change["path"] = next(fields).decode(
                    "utf-8", errors="surrogateescape"
                )
            changes.append(change)
    except StopIteration as exc:
        raise WorkflowError(
            "Git returned an incomplete worktree change record."
        ) from exc
    return changes


def worktree_changes(root: Path) -> list[dict[str, str]]:
    """Read staged, unstaged, and untracked changes, without writing the index."""
    assert_git_root(root)
    diff = (
        "--name-status", "-z", "--find-renames", "--no-ext-diff",
        "--no-textconv", "--ignore-submodules=none",
    )
    # --cached without an explicit revision compares against the empty tree
    # when HEAD is unborn; it does not need to create an empty-tree object.
    groups = (
        ("staged", _name_status(git(root, "diff", "--cached", *diff, "--"))),
        ("unstaged", _name_status(git(root, "diff", *diff, "--"))),
    )
    changes = [
        {**change, "scope": scope}
        for scope, entries in groups
        for change in entries
    ]
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    changes.extend(
        {"scope": "untracked", "status": "?",
         "path": path.decode("utf-8", errors="surrogateescape")}
        for path in untracked.split(b"\0") if path
    )
    return changes


def _identity_config(root: Path) -> list[str]:
    for kind in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if git_result(root, "var", kind).returncode:
            return ["-c", "user.name=R-Tree Workflow", "-c",
                    "user.email=rtree-workflow@localhost"]
    return []


def _discover_git_dir(target: Path) -> Path | None:
    result = git_result(target, "rev-parse", "--git-dir")
    if result.returncode:
        return None
    git_dir = result.stdout.decode("utf-8", errors="replace").rstrip("\r\n")
    return (target / git_dir).resolve()


def find_ancestor_git_root(target: Path) -> Path | None:
    """Find the enclosing worktree or Git directory without modifying it."""
    if (target / ".git").exists():
        return None
    try:
        git_dir = _discover_git_dir(target)
    except WorkflowError as exc:
        # Git-less inspection and --no-git must still work without Git.
        if isinstance(exc.__cause__, FileNotFoundError):
            return None
        raise
    if git_dir is None:
        return None
    result = git_result(target, "rev-parse", "--show-toplevel")
    if result.returncode:
        # Bare repositories and Git metadata directories have no worktree.
        return git_dir
    top = result.stdout.decode("utf-8", errors="replace").rstrip("\r\n")
    return Path(top).resolve()


def _absolute(root: Path, name: str) -> Path:
    path = Path(name)
    return path if path.is_absolute() else root / path


def hooks_directory(root: Path, *, for_write: bool = False) -> Path:
    """Resolve actual Git hook location; forbid shared custom write paths."""
    common = _absolute(root, _text(root, "rev-parse", "--git-common-dir"))
    default = common / "hooks"
    configured = git_result(
        root, "config", "--path", "--get", "core.hooksPath",
    )
    if configured.returncode == 1:
        effective = default
    else:
        value = _checked(configured).decode("utf-8").rstrip("\r\n")
        effective = _absolute(root, value)
    if for_write:
        if effective.resolve() != default.resolve() or not effective.is_absolute():
            raise WorkflowError(
                f"Refusing to overwrite a custom Git hooks directory: {effective}"
            )
        if is_redirect(common) or is_redirect(default) or is_redirect(effective):
            raise WorkflowError(
                f"Refusing to write to a redirected Git hooks directory: {effective}"
            )
        if effective.exists() and not effective.is_dir():
            raise WorkflowError(
                f"Git hooks path is not a directory: {effective}"
            )
    return effective


def hook_digests(root: Path) -> dict[str, str]:
    """Fingerprint the effective hook files without following hook symlinks."""
    directory = hooks_directory(root)
    result: dict[str, str] = {}
    for name in HOOK_NAMES:
        path = directory / name
        if not is_redirect(path) and path.is_file():
            result[name] = sha256(path.read_bytes())
    return result


def plan_hooks(
    root: Path,
    previous: dict[str, str | tuple[str, ...]],
    *,
    upgrade: bool = False,
) -> tuple[Path, dict[str, bytes]]:
    """Preflight hook files; only replace known managed hook content."""
    directory = hooks_directory(root, for_write=True)
    changes: dict[str, bytes] = {}
    for name, expected in hook_templates().items():
        target = directory / name
        if is_redirect(target) or (target.exists() and not target.is_file()):
            raise WorkflowError(
                f"Git hook path is not a regular file: {target}"
            )
        old = target.read_bytes() if target.is_file() else None
        if old == expected and (
            os.name == "nt" or target.stat().st_mode & stat.S_IXUSR
        ):
            continue
        if old is not None and old != expected:
            known = previous.get(name, ())
            if isinstance(known, str):
                known = (known,)
            managed = (
                sha256(old) in known
                or sha256(old.replace(b"\r\n", b"\n")) in known
            )
            if not upgrade or not managed:
                raise WorkflowError(
                    f"Hook content conflict; keep and resolve manually: {target}"
                )
        changes[name] = expected
    return directory, changes


def install_hooks(directory: Path, changes: dict[str, bytes]) -> list[str]:
    """Copy canonical bytes to preflighted locations and mark executable."""
    return [
        name for name, content in changes.items()
        if write_bytes(directory / name, content, 0o755)
    ]


def _tree(root: Path, records: list[bytes]) -> str:
    data = b"".join(record + b"\0" for record in records)
    return git(root, "mktree", "-z", data=data).decode("ascii").strip()


def _workflow_metadata_in_tree(root: Path, tree: str) -> list[str]:
    found: set[str] = set()
    records = git(
        root, "ls-tree", "-z", tree, "--",
        _AGENTS_PATH, _WORKFLOW_METADATA_ROOT,
    )
    for record in records.split(b"\0"):
        if not record:
            continue
        info, _, raw_path = record.partition(b"\t")
        _, kind, oid = info.decode("ascii").split()
        name = raw_path.decode("utf-8", errors="replace")
        if name == _WORKFLOW_METADATA_ROOT:
            found.add(_WORKFLOW_METADATA_ROOT)
        elif name == _AGENTS_PATH and kind == "blob":
            blob = git(root, "cat-file", "blob", oid)
            if has_rtree_block(blob.decode("utf-8", errors="replace")):
                found.add(_AGENTS_PATH)
    return [name for name in _METADATA_ORDER if name in found]


def tree_contains_workflow_metadata(root: Path, rev: str) -> list[str]:
    """Return workflow metadata at the root of the given commit or tree."""
    tree = _text(
        root, "rev-parse", "--verify", "--end-of-options", f"{rev}^{{tree}}",
    )
    return _workflow_metadata_in_tree(root, tree)


def _require_complete_history(root: Path) -> None:
    if _text(root, "rev-parse", "--is-shallow-repository") == "true":
        raise WorkflowError(
            "Cannot verify full history in a shallow clone; fetch full history first."
        )
    grafts = _absolute(
        root, _text(root, "rev-parse", "--git-path", "info/grafts"),
    )
    if grafts.exists() or os.environ.get("GIT_GRAFT_FILE"):
        raise WorkflowError(
            "Git grafts may hide ancestry; refusing to verify history."
        )


def history_contains_workflow_metadata(root: Path, rev_range: str) -> list[str]:
    """Return workflow metadata found at the root of commits in a range."""
    _require_complete_history(root)
    trees = _text(
        root, "rev-list", "--format=%T", "--no-commit-header",
        "--end-of-options", rev_range, "--",
    ).splitlines()
    return _TreeBatch(root).history_metadata(trees)


def get_private_backup_remotes(root: Path) -> list[str]:
    """Read private backup remote names from the repository's local config."""
    result = git_result(
        root, "config", "--local", "--null", "--get-all",
        PRIVATE_BACKUP_REMOTE_CONFIG,
    )
    if result.returncode == 1:
        return []
    return _checked(result).decode("utf-8").split("\0")[:-1]


def _resolve_commit(root: Path, rev: str) -> str | None:
    if not rev:
        return None
    result = git_result(
        root, "rev-parse", "--verify", "--quiet", "--end-of-options",
        f"{rev}^{{commit}}",
    )
    if result.returncode == 1:
        return None
    return _checked(result).decode("ascii").strip()


def _ref_object(root: Path, ref: str) -> str | None:
    result = git_result(
        root, "rev-parse", "--verify", "--quiet", "--end-of-options",
        f"{ref}^{{object}}",
    )
    if result.returncode == 1:
        return None
    return _checked(result).decode("ascii").strip()


def _is_symbolic_ref(root: Path, ref: str) -> bool:
    result = git_result(root, "symbolic-ref", "--quiet", "--no-recurse", ref)
    if result.returncode == 1:
        return False
    _checked(result)
    return True


def _direct_branch_commit(root: Path, ref: str) -> str | None:
    if _is_symbolic_ref(root, ref):
        raise WorkflowError(f"Refusing to modify symbolic reference: {ref}")
    return _resolve_commit(root, ref)


def _ref_transaction(root: Path, commands: list[str]) -> None:
    actions = ["start"]
    for command in commands:
        actions.extend(("option no-deref", command))
    actions.extend(("prepare", "commit", ""))
    git(root, "update-ref", "--stdin", data="\n".join(actions).encode("utf-8"))


def _worktree_check(root: Path, ref: str) -> None:
    fields = git(root, "worktree", "list", "--porcelain", "-z").split(b"\0")
    if f"branch {ref}".encode("utf-8") in fields:
        raise WorkflowError(
            f"{ref} is checked out in a worktree; refusing to modify it."
        )


def _commit_tree(
    root: Path, tree: str, parents: list[str], message: str,
) -> str:
    args = ["commit-tree", tree]
    for parent in parents:
        args.extend(("-p", parent))
    return git(
        root, *_identity_config(root), "-c", "commit.gpgsign=false",
        *args, "-F", "-", data=message.encode("utf-8"),
    ).decode("ascii").strip()


def _require_clean_history(root: Path, commit: str, label: str) -> None:
    paths = history_contains_workflow_metadata(root, commit)
    if paths:
        raise WorkflowError(
            f"{label} history contains workflow metadata: {', '.join(paths)}."
        )


def _validate_branch_name(name: str) -> str:
    """Validate a short branch name without touching Git."""
    if (
        not name
        or name.startswith("-")
        or name.startswith("/")
        or name.startswith("refs/")
        or name.endswith("/")
        or name.endswith(".")
        or "//" in name
        or name == "@"
        or _BRANCH_INVALID.search(name) is not None
    ):
        raise WorkflowError(f"Invalid branch name: {name!r}.")
    return name


def _validate_publish_branch(name: str) -> str:
    branch = _validate_branch_name(name)
    if branch == WORKFLOW_BRANCH:
        raise WorkflowError(
            f"The publish branch cannot be the development branch {WORKFLOW_BRANCH!r}."
        )
    return branch


def _validate_remote_name(name: str) -> str:
    if (
        not name
        or name.startswith("-")
        or name.startswith("/")
        or name.endswith("/")
        or "//" in name
        or _REMOTE_INVALID.search(name) is not None
    ):
        raise WorkflowError(f"Invalid remote name: {name!r}.")
    return name


def publish_branch_name(manifest: dict) -> str:
    """Return the validated publish branch name declared by a manifest."""
    branch = manifest.get("publish_branch", DEFAULT_PUBLISH_BRANCH)
    if not isinstance(branch, str):
        raise WorkflowError("Manifest field 'publish_branch' must be a string.")
    return _validate_publish_branch(branch)


def publish_ref(manifest: dict) -> str:
    """Return the full publish branch reference declared by a manifest."""
    return f"refs/heads/{publish_branch_name(manifest)}"


def _detect_publish_branch(root: Path, current: str | None) -> str:
    """Choose the publish branch for takeover or an existing v3 topology."""
    workflow_oid = _resolve_commit(root, WORKFLOW_REF)
    if workflow_oid is not None:
        try:
            manifest = committed_manifest(root, workflow_oid)
        except (ValueError, WorkflowError):
            manifest = None
        if isinstance(manifest, dict):
            declared = manifest.get("publish_branch")
            if (
                isinstance(declared, str) and declared
                and declared != WORKFLOW_BRANCH
                and _resolve_commit(root, f"refs/heads/{declared}") is not None
            ):
                return declared
    current_candidate = current if current and current != WORKFLOW_BRANCH else None
    for name in ("main", "master", current_candidate, "repo-publish"):
        if not name or name == WORKFLOW_BRANCH:
            continue
        if _resolve_commit(root, f"refs/heads/{name}") is not None:
            return name
    if current_candidate is not None:
        return current_candidate
    return DEFAULT_PUBLISH_BRANCH


def init_v3_repo(
    root: Path,
    *,
    publish_branch: str | None = None,
    base_commit: str | None = None,
) -> dict[str, object]:
    """Create or adopt the minimal two-branch topology (workflow + publish)."""
    result: dict[str, object] = {
        "ok": False,
        "base_commit": None,
        "workflow_commit": None,
        "publish_commit": None,
        "publish_branch": None,
        "changed": False,
        "switched": False,
        "current_branch": None,
        "warning": None,
    }
    try:
        root = root.resolve()
        existing = _discover_git_dir(root) is not None
        if not existing:
            if base_commit is not None:
                raise WorkflowError(
                    "Cannot use a base commit when initializing a new repository: "
                    f"{base_commit!r}."
                )
            branch = _validate_publish_branch(
                publish_branch if publish_branch is not None
                else DEFAULT_PUBLISH_BRANCH
            )
            result["publish_branch"] = branch
            _checked(git_result(
                root, "init", "--template=", "-b", WORKFLOW_BRANCH,
            ))
            assert_git_root(root)
            base = _commit_tree(
                root, _tree(root, []), [], "chore: initial empty commit\n",
            )
            _ref_transaction(root, [
                f"create {WORKFLOW_REF} {base}",
                f"create refs/heads/{branch} {base}",
            ])
            git(root, "symbolic-ref", "HEAD", WORKFLOW_REF)
            result.update(
                ok=True,
                base_commit=base,
                workflow_commit=base,
                publish_commit=base,
                changed=True,
                switched=True,
                current_branch=WORKFLOW_BRANCH,
            )
            return result
        assert_git_root(root)
        if publish_branch is None:
            branch = _detect_publish_branch(root, current_branch(root))
        else:
            branch = publish_branch
        branch = _validate_publish_branch(branch)
        result["publish_branch"] = branch
        if base_commit is not None:
            base = _resolve_commit(root, base_commit)
            if base is None:
                raise WorkflowError(
                    f"Cannot resolve takeover base commit: {base_commit!r}."
                )
        else:
            base = None
            for ref in (
                f"refs/heads/{branch}", "refs/heads/main",
                "refs/heads/master", "HEAD",
            ):
                base = _resolve_commit(root, ref)
                if base is not None:
                    break
        empty_base = base is None
        if empty_base:
            if _text(root, "rev-list", "--all", "--max-count=1"):
                raise WorkflowError(
                    "Repository has commits but no base commit could be "
                    "resolved; pass base_commit explicitly."
                )
            base = _commit_tree(
                root, _tree(root, []), [], "chore: initial empty commit\n",
            )
        assert base is not None
        _require_clean_history(root, base, "Takeover base")
        commands: list[str] = []
        changed = False
        for ref in (WORKFLOW_REF, f"refs/heads/{branch}"):
            current = _direct_branch_commit(root, ref)
            if current is None:
                _worktree_check(root, ref)
                commands.append(f"create {ref} {base}")
                changed = True
        if commands:
            _ref_transaction(root, commands)
        switched = False
        warning: str | None = None
        if empty_base:
            git(root, "symbolic-ref", "HEAD", WORKFLOW_REF)
            switched = True
            changed = True
        elif current_branch(root) != WORKFLOW_BRANCH:
            changes = worktree_changes(root)
            if changes:
                dirty = sorted({change["path"] for change in changes})
                shown = ", ".join(dirty[:5])
                warning = (
                    f"Working tree has {len(dirty)} uncommitted change(s) "
                    f"({shown}); staying on the current branch. Commit or stash "
                    "them, then switch with: "
                    f"git checkout {WORKFLOW_BRANCH}"
                )
            else:
                _checked(git_result(root, "checkout", "--quiet", WORKFLOW_BRANCH))
                switched = True
                changed = True
        result.update(
            ok=True,
            base_commit=base,
            workflow_commit=_resolve_commit(root, WORKFLOW_REF),
            publish_commit=_resolve_commit(root, f"refs/heads/{branch}"),
            changed=changed,
            switched=switched,
            current_branch=current_branch(root),
            warning=warning,
        )
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


def record_local_python(root: Path, executable: str | None = None) -> str:
    """Store the Python interpreter path in local Git config for hooks."""
    root = root.resolve()
    assert_git_root(root)
    value = (executable if executable is not None else sys.executable).strip()
    if not value:
        raise WorkflowError("Executable path for rtree.python must not be empty.")
    if os.path.isabs(value):
        value = Path(value).as_posix()
    git(root, "config", "--local", PYTHON_CONFIG_KEY, value)
    return value


def tree_entries(root: Path, oid: str) -> dict[str, tuple[str, str, str]]:
    """Map each Git leaf to its mode, type, and object ID."""
    result: dict[str, tuple[str, str, str]] = {}
    for record in git(root, "ls-tree", "-r", "-z", oid, "--").split(b"\0"):
        if record:
            info, path = record.split(b"\t", 1)
            mode, kind, object_id = info.decode("ascii").split()
            result[path.decode("utf-8")] = (mode, kind, object_id)
    return result


def _is_ancestor(root: Path, ancestor: str, tip: str) -> bool:
    result = git_result(root, "merge-base", "--is-ancestor", ancestor, tip)
    if result.returncode == 1:
        return False
    _checked(result)
    return True


def projected_paths(paths: Iterable[str]) -> list[str]:
    """Exclude only the .rtree/ workflow directory from public path lists."""
    return [
        path for path in paths
        if _path_root(path) != _WORKFLOW_METADATA_ROOT
    ]


def public_tip(root: Path, manifest: dict | None = None) -> str | None:
    """Resolve the publish branch tip for a manifest or the workflow tip."""
    if manifest is None:
        workflow_oid = _resolve_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            return None
        manifest = committed_manifest(root, workflow_oid)
        if manifest is None:
            return None
    return _direct_branch_commit(root, publish_ref(manifest))


def public_history_baseline(
    root: Path, manifest: dict, tip: str | None,
) -> str | None:
    """Verify the cutoff against the original Git object graph."""
    if tip is not None:
        _require_complete_history(root)
    return checked_history_baseline(
        manifest,
        tip,
        object_type=lambda oid: _text(root, "cat-file", "-t", oid),
        is_ancestor=lambda ancestor, descendant: _is_ancestor(
            root, ancestor, descendant,
        ),
    )


def audit_tree(
    root: Path, manifest: dict, oid: str, *, historical_exemption: bool = False,
    project_tree: bool = False,
) -> list[dict]:
    """Audit every leaf and detect forbidden or metadata root entries."""
    entries = tree_entries(root, oid)
    root_names = {
        name.decode("utf-8")
        for name in git(
            root, "ls-tree", "-z", "--name-only", oid, "--",
        ).split(b"\0")
        if name
    }
    agents_state = "absent"
    agents = entries.get(_AGENTS_PATH)
    if agents is not None and agents[1] == "blob":
        if project_tree and matches_deny_paths(manifest, _AGENTS_PATH):
            agents_state = "omitted"
        else:
            blob = git(root, "cat-file", "blob", agents[2])
            agents_state, _ = _agents_state_from_blob(
                blob, project_tree=project_tree,
            )
    return _audit_tree_entries(
        entries, root_names, manifest,
        historical_exemption=historical_exemption,
        project_tree=project_tree,
        agents_state=agents_state,
    )


def audit_history(root: Path, manifest: dict, oid: str) -> list[dict]:
    """Audit the full public DAG on both sides of its verified cutoff."""
    baseline = public_history_baseline(root, manifest, oid)
    ranges = [(False, [oid])]
    if baseline is not None:
        ranges = [(True, [baseline]), (False, [oid, f"^{baseline}"])]
    return _audit_history_ranges(root, manifest, ranges)


def _audit_history_ranges(
    root: Path, manifest: dict, ranges: Iterable[tuple[bool, list[str]]],
) -> list[dict]:
    """Audit caller-selected ranges with independent tree deduplication."""
    violations: list[dict] = []
    reader = _TreeBatch(root)
    for historical_exemption, revisions in ranges:
        trees = _text(
            root, "rev-list", "--format=%T", "--no-commit-header",
            "--end-of-options", *revisions, "--",
        ).splitlines()
        # Recheck trees shared by both ranges under the rules for each range.
        for item in reader.audit_trees(
            trees, manifest, historical_exemption=historical_exemption,
        ):
            if item not in violations:
                violations.append(item)
    return violations


def _unique_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise WorkflowError(f"Manifest contains duplicate field: {key}")
        result[key] = value
    return result


def decode_manifest(data: bytes) -> dict:
    """Read the same unambiguous JSON object from Git or disk."""
    manifest = json.loads(
        data.decode("utf-8-sig"), object_pairs_hook=_unique_json_keys,
    )
    if not isinstance(manifest, dict):
        raise WorkflowError("Manifest must be a JSON object.")
    return manifest


def committed_manifest(root: Path, commit: str) -> dict | None:
    """Read the manifest of one exact commit, preserving missing versus invalid."""
    record = git(root, "ls-tree", "-z", commit, "--", MANIFEST_PATH)
    if not record:
        return None
    if not record.startswith((b"100644 blob ", b"100755 blob ")):
        raise WorkflowError(
            f"Committed manifest is not a regular file: {MANIFEST_PATH}"
        )
    oid = record.split(b"\t", 1)[0].decode("ascii").split()[2]
    return decode_manifest(git(root, "cat-file", "blob", oid))


def publish_manifest(root: Path, workflow_oid: str) -> dict:
    """Load the trusted policy from the pinned development tip."""
    try:
        manifest = committed_manifest(root, workflow_oid)
        if manifest is None:
            raise WorkflowError(
                f"The development branch lacks a committed {MANIFEST_PATH}; "
                "run 'rtree setup' and commit .rtree/ first."
            )
        validate_manifest(manifest)
    except (ValueError, WorkflowError) as exc:
        raise WorkflowError(
            f"Invalid publish policy on the development branch: {exc}"
        ) from exc
    publish_branch_name(manifest)
    return manifest


def _is_abandoned_archive_ref(ref: str) -> bool:
    """Recognize the complete reserved path for a new abandoned archive."""
    return re.fullmatch(
        r"refs/tags/archive/abandoned/(?:feat|fix|refactor)/"
        r"[^/]+(?:/[^/]+)*/(?:[0-9a-f]{40}|[0-9a-f]{64})",
        ref,
    ) is not None


def _tag_chain_has_archive_marker(root: Path, oid: str) -> bool:
    """Find an archive kind marker in a tag chain without trusting its schema."""
    seen: set[str] = set()
    while _text(root, "cat-file", "-t", oid) == "tag":
        if oid in seen:
            raise WorkflowError(
                "Annotated tag chain contains a cycle; cannot verify "
                "publish provenance."
            )
        seen.add(oid)
        headers, separator, message = git(root, "cat-file", "tag", oid).partition(
            b"\n\n"
        )
        if not separator:
            raise WorkflowError(
                "Annotated tag object is incomplete; cannot verify publish provenance."
            )
        try:
            marker, _ = json.JSONDecoder().raw_decode(
                message.decode("utf-8", errors="replace").lstrip()
            )
        except (ValueError, RecursionError):
            # A damaged JSON document must not erase an explicit archive identity.
            if re.search(rb'"kind"\s*:\s*"rtree\.branch-archive"', message):
                return True
            marker = None
        if (
            isinstance(marker, dict)
            and marker.get("kind") == "rtree.branch-archive"
        ):
            return True
        target = headers.split(b"\n", 1)[0].removeprefix(b"object ")
        if re.fullmatch(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})", target) is None:
            raise WorkflowError(
                "Annotated tag target is invalid; cannot verify publish provenance."
            )
        oid = target.decode("ascii")
    return False


def _reject_abandoned_publish_input(
    root: Path, revision: str, label: str,
) -> None:
    """Reject archive provenance before peeling a publication input to a commit."""
    # Also inspect the original tag when callers explicitly request ^{commit}.
    anchor = re.split(r"[\^~:]", revision, maxsplit=1)[0]
    prefixes = (
        f"refs/tags/{ARCHIVE_TAG_PREFIX}abandoned/",
        f"{ARCHIVE_TAG_PREFIX}abandoned/",
        "refs/archive/abandoned/",
    )
    if anchor.startswith(prefixes):
        raise WorkflowError(
            f"{label} is an abandoned archive ref and cannot be used for "
            f"publishing: {revision}."
        )
    symbolic = git_result(
        root, "rev-parse", "--quiet", "--verify", "--symbolic-full-name",
        "--end-of-options", anchor,
    )
    if symbolic.returncode not in (0, 1):
        _checked(symbolic)
    if symbolic.stdout.decode("utf-8").strip().startswith(prefixes):
        raise WorkflowError(
            f"{label} is an abandoned archive ref and cannot be used for "
            f"publishing: {revision}."
        )
    original = git_result(
        root, "rev-parse", "--quiet", "--verify", "--end-of-options",
        f"{anchor}^{{object}}",
    )
    if original.returncode == 1:
        return
    oid = _checked(original).decode("ascii").strip()
    if _tag_chain_has_archive_marker(root, oid):
        raise WorkflowError(
            f"{label} contains an abandoned archive tag object and cannot be "
            "used for publishing."
        )


def _source_commit(root: Path, source: str | None, workflow: str) -> str:
    if source is None:
        return workflow
    _reject_abandoned_publish_input(root, source, "Publish source")
    resolved = _resolve_commit(root, source)
    if resolved is None:
        raise WorkflowError(f"Cannot resolve publish source: {source!r}.")
    if git_result(
        root, "merge-base", "--is-ancestor", resolved, workflow,
    ).returncode == 0:
        return resolved
    hotfix_refs = _text(
        root, "for-each-ref", "--format=%(refname)", "refs/heads/hotfix/",
    ).splitlines()
    for ref in hotfix_refs:
        tip = _resolve_commit(root, ref)
        if tip is not None and git_result(
            root, "merge-base", "--is-ancestor", resolved, tip,
        ).returncode == 0:
            return resolved
    raise WorkflowError(
        "Publish source must be an ancestor of rtree-workflow or a commit "
        "on a hotfix/* branch."
    )


def _tree_oid(root: Path, commit: str) -> str:
    return _text(root, "rev-parse", "--verify", f"{commit}^{{tree}}")


def _version_tags(root: Path, version: str) -> list[str]:
    if _VERSION_PATTERN.fullmatch(version) is None:
        raise WorkflowError(
            f"Invalid version tag: {version!r}; expected format vX.Y.Z."
        )
    if _ref_object(root, f"refs/tags/{version}") is not None:
        raise WorkflowError(
            f"Tag already exists; refusing to overwrite: {version}"
        )
    return [version]


def _format_publish_message(message: str, source_oid: str) -> str:
    """Normalize whitespace and append the Rtree-Source trailer once."""
    cleaned = message.replace("\r\n", "\n").replace("\r", "\n").strip()
    trailer = f"{RTREE_SOURCE_TRAILER}: {source_oid}"
    non_empty_lines = [line for line in cleaned.split("\n") if line.strip()]
    if non_empty_lines and non_empty_lines[-1].strip() == trailer:
        return f"{cleaned}\n"
    return f"{cleaned}\n\n{trailer}\n"


def _publish_message_warnings(cleaned: str) -> list[str]:
    """Warn about public commit message style and internal vocabulary."""
    warnings: list[str] = []
    first_line = cleaned.split("\n", 1)[0] if cleaned else ""
    if len(first_line) > 72:
        warnings.append(
            f"First line is {len(first_line)} characters long (> 72); it may "
            "wrap or be truncated in GitHub commit lists."
        )
    if _CONVENTIONAL_SUBJECT.match(first_line) is None:
        warnings.append(
            "First line does not follow Conventional Commits format; consider "
            "a semantic prefix such as feat:, fix:, bugfix:, or docs:."
        )
    lowered = cleaned.lower()
    matched = [
        word for word in _INTERNAL_MESSAGE_TERMS if word.lower() in lowered
    ]
    if matched:
        warnings.append(
            f"Message contains internal metadata terms ({", ".join(matched)}); "
            "avoid leaking internal development metadata in public commit messages."
        )
    return warnings


def _pending_commits(
    root: Path, manifest: dict, previous: str, source_oid: str,
) -> list[dict[str, str]]:
    """List development commits with public changes since the last publish."""
    try:
        body = git(
            root, "log", "-1", "--format=%B", previous,
        ).decode("utf-8", errors="replace")
        trailers = [
            match.group(1) for match in _SOURCE_TRAILER_LINE.finditer(body)
        ]
        if not trailers:
            return []
        last_source_oid = trailers[-1].lower()
        resolved = _resolve_commit(root, last_source_oid)
        if resolved is None or not _is_ancestor(root, resolved, source_oid):
            return []
        revision_range = f"{last_source_oid}..{source_oid}"
        log_format = "--format=%H%x1f%s"
        output = git(
            root, "log", "--no-merges", "--max-count=50", log_format,
            revision_range, "--",
        )
        if not output.strip():
            output = git(
                root, "log", "--first-parent", "--max-count=50", log_format,
                revision_range, "--",
            )
        pending: list[dict[str, str]] = []
        for line in output.decode("utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            oid, separator, subject = line.partition("\x1f")
            if not separator:
                continue
            changed_raw = git(
                root, "diff-tree", "--no-commit-id", "--name-only", "-r",
                "--root", "-z", oid,
            )
            changed = [
                item.decode("utf-8", errors="surrogateescape")
                for item in changed_raw.split(b"\0") if item
            ]
            public = projected_paths(changed)
            denied = {
                item["path"] for item in audit_paths(manifest, public)
            }
            if any(path not in denied for path in public):
                pending.append({"oid": oid, "subject": subject})
        return pending
    except (OSError, ValueError, WorkflowError):
        return []


def _project_public_tree(
    root: Path,
    entries: dict[str, tuple[str, str, str]],
    reader: _TreeBatch,
    manifest: dict,
) -> tuple[dict[str, tuple[str, str, str]], str, list[str]]:
    """Build the public projection, excluding metadata and denied paths."""
    public = {
        path: entry for path, entry in entries.items()
        if _path_root(path) != _WORKFLOW_METADATA_ROOT
    }
    excluded_paths = sorted(
        path for path in public if matches_deny_paths(manifest, path)
    )
    for path in excluded_paths:
        del public[path]
    if _AGENTS_PATH in excluded_paths:
        return public, "omitted", excluded_paths
    agents = public.get(_AGENTS_PATH)
    if agents is None or agents[1] != "blob":
        return public, "absent", excluded_paths
    blob = reader.blobs([agents[2]])[agents[2]]
    state, sanitized = _agents_state_from_blob(blob, project_tree=True)
    if state == "omitted":
        del public[_AGENTS_PATH]
    elif state == "sanitized":
        if sanitized is None:
            raise WorkflowError(
                "Sanitized AGENTS.md content is unexpectedly missing."
            )
        oid = git(
            root, "hash-object", "-w", "--stdin", data=sanitized,
        ).decode("ascii").strip()
        public[_AGENTS_PATH] = (agents[0], "blob", oid)
    return public, state, excluded_paths


def publish_clean_tree(
    root: Path,
    *,
    source: str | None = None,
    version: str | None = None,
    upstream_commit: str | None = None,
    strategy: str = "ff_only",
    dry_run: bool = False,
    message: str | None = None,
    allow_dirty: bool = False,
) -> dict[str, object]:
    """Publish a clean public commit from a development source commit."""
    result: dict[str, object] = {
        "ok": False,
        "source_commit": "",
        "previous_publish": None,
        "publish_commit": None,
        "publish_branch": None,
        "tree": "",
        "parents": [],
        "changed": False,
        "tags": [],
        "dry_run": dry_run,
        "audit": {"violations": []},
        "message": None,
        "message_warnings": [],
        "pending_commits": [],
        "dirty_files": [],
        "warnings": [],
        "tips": [],
    }
    try:
        cleaned_message: str | None = None
        if message is not None:
            cleaned_message = (
                message.replace("\r\n", "\n").replace("\r", "\n").strip()
            )
            if not cleaned_message:
                raise WorkflowError("The publish commit message must not be empty.")
        elif not dry_run:
            raise WorkflowError(
                "A formal publish requires a non-empty commit message (message); "
                "run with dry_run=True first to inspect pending changes."
            )
        if strategy not in ("ff_only", "allow_clean_merge"):
            raise WorkflowError(f"Unsupported publish strategy: {strategy!r}.")
        assert_git_root(root)
        workflow_oid = _direct_branch_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            raise WorkflowError(
                f"Missing development branch {WORKFLOW_REF}; run 'rtree setup'."
            )
        _require_complete_history(root)
        manifest = publish_manifest(root, workflow_oid)
        branch = publish_branch_name(manifest)
        publish_ref_name = f"refs/heads/{branch}"
        result["publish_branch"] = branch
        if not manifest["publish_policy"]["deny_paths"]:
            result["tips"].append(
                "publish_policy.deny_paths is empty; configure it in "
                ".rtree/.manifest.json if you want to exclude internal paths "
                "from public releases."
            )
        _worktree_check(root, publish_ref_name)
        changes = worktree_changes(root)
        dirty = sorted({change["path"] for change in changes})
        result["dirty_files"] = dirty
        if dirty and not allow_dirty:
            shown = ", ".join(dirty[:10])
            extra = f" (and {len(dirty) - 10} more)" if len(dirty) > 10 else ""
            raise WorkflowError(
                f"Working tree has uncommitted changes ({len(dirty)}): "
                f"{shown}{extra}. Commit them first, or pass allow_dirty=True "
                "to publish committed content anyway."
            )
        if dirty:
            result["warnings"].append(
                f"Working tree has {len(dirty)} uncommitted change(s); "
                "allow_dirty=True skipped them and only committed content was "
                "published."
            )
        source_oid = _source_commit(root, source, workflow_oid)
        previous = public_tip(root, manifest)
        if previous is None:
            raise WorkflowError(
                f"Publish branch '{branch}' does not exist; run 'rtree setup' "
                "to initialize the two-branch topology."
            )
        baseline = public_history_baseline(root, manifest, previous)
        result["source_commit"] = source_oid
        result["previous_publish"] = previous
        tags = _version_tags(root, version) if version else []
        if upstream_commit is not None:
            _reject_abandoned_publish_input(
                root, upstream_commit, "Upstream commit",
            )
            upstream_oid = _resolve_commit(root, upstream_commit)
            if upstream_oid is None:
                raise WorkflowError(
                    f"Cannot resolve upstream commit: {upstream_commit!r}."
                )
        else:
            upstream_oid = None
        if strategy == "ff_only" and upstream_oid is not None and previous is not None:
            if git_result(
                root, "merge-base", "--is-ancestor", previous, upstream_oid,
            ).returncode and git_result(
                root, "merge-base", "--is-ancestor", upstream_oid, previous,
            ).returncode:
                raise WorkflowError(
                    "Upstream commit diverged from the current publish branch; "
                    "ff_only refuses to publish."
                )
        parents: list[str] = [previous] if previous else []
        if strategy == "allow_clean_merge" and upstream_oid is not None:
            if git_result(
                root, "merge-base", "--is-ancestor", upstream_oid, source_oid,
            ).returncode:
                raise WorkflowError(
                    "Upstream commit is not absorbed by the development source; "
                    "refusing a clean merge."
                )
            if upstream_oid not in parents:
                parents.append(upstream_oid)
        result["parents"] = parents
        reader = _TreeBatch(root)
        candidate = tree_entries(root, source_oid)
        public, agents_state, excluded_paths = _project_public_tree(
            root, candidate, reader, manifest,
        )
        public_paths = sorted(public)
        violations = [
            {**item, "scope": "source"}
            for item in audit_tree(root, manifest, source_oid, project_tree=True)
        ]
        violations.extend(
            {**item, "scope": "workspace_root"}
            for item in scan_root(root, manifest)
        )
        for parent in parents:
            if baseline is not None and parent != previous:
                # The fixed cutoff was verified against previous, not this fork.
                history = _audit_history_ranges(root, manifest, [
                    (True, [parent]), (False, [parent, f"^{baseline}"]),
                ])
            else:
                history = audit_history(root, manifest, parent)
            violations.extend(
                {**item, "scope": "public_history", "parent": parent}
                for item in history
            )
        md_oids = {
            path: entry[2]
            for path, entry in public.items()
            if path.lower().endswith(".md") and entry[1] == "blob"
        }
        md_blobs = reader.blobs(md_oids.values())
        public_md_files = {
            path: md_blobs[oid] for path, oid in md_oids.items()
        }
        for source_path, line, target in public_broken_links(
            public_md_files, public_paths,
        ):
            violations.append({
                "path": source_path,
                "rule": "public_dead_link",
                "reason": (
                    f"Broken relative Markdown link at line {line}: {target}"
                ),
                "scope": "public_dead_link",
            })
        prior = tree_entries(root, previous)
        public_set = set(public_paths)
        delta = {
            "added": sorted(public_set - prior.keys()),
            "deleted": sorted(prior.keys() - public_set),
            "modified": sorted(
                path for path in public_set & prior.keys()
                if public[path] != prior[path]
            ),
        }
        result["audit"] = {
            "policy_commit": workflow_oid,
            "paths": public_paths,
            "file_count": len(public_paths),
            "excluded_paths": excluded_paths,
            "diff": delta,
            "violations": violations,
        }
        if baseline is not None:
            result["audit"]["history_baseline"] = baseline
        if violations:
            details = "; ".join(
                f"{item['scope']} {item['path']}: {item['reason']}"
                for item in violations
            )
            raise WorkflowError(f"Publish admission failed: {details}")
        with tempfile.TemporaryDirectory(prefix="rtree-index-") as temporary:
            index = Path(temporary) / "index"
            _git_with_index(root, index, "read-tree", source_oid)
            _git_with_index(
                root, index, "rm", "--cached", "--force", "-r",
                "--ignore-unmatch", "--", _WORKFLOW_METADATA_ROOT,
            )
            if excluded_paths:
                _git_with_index(
                    root, index, "update-index", "--force-remove", "-z",
                    "--stdin",
                    data=b"".join(
                        path.encode("utf-8") + b"\0"
                        for path in excluded_paths
                    ),
                )
            if agents_state == "omitted":
                _git_with_index(
                    root, index, "rm", "--cached", "--force",
                    "--ignore-unmatch", "--", _AGENTS_PATH,
                )
            elif agents_state == "sanitized":
                mode, _, agents_oid = public[_AGENTS_PATH]
                _git_with_index(
                    root, index, "update-index", "--add", "--cacheinfo",
                    f"{mode},{agents_oid},{_AGENTS_PATH}",
                )
            tree = _git_with_index(root, index, "write-tree").decode(
                "ascii"
            ).strip()
        result["tree"] = tree
        if tree_entries(root, tree) != public:
            raise WorkflowError(
                "Generated publish tree does not match the audited public projection."
            )
        leaked = _workflow_metadata_in_tree(root, tree)
        if leaked:
            raise WorkflowError(
                "Generated publish tree still contains workflow metadata: "
                f"{', '.join(leaked)}."
            )
        result["pending_commits"] = _pending_commits(
            root, manifest, previous, source_oid,
        )
        unchanged = (
            previous is not None
            and _tree_oid(root, previous) == tree
            and version is None
            and upstream_oid is None
        )
        if cleaned_message is None:
            if unchanged:
                result.update(
                    ok=True,
                    publish_commit=previous,
                    changed=False,
                    message=None,
                )
            else:
                result.update(
                    ok=True,
                    publish_commit=None,
                    changed=True,
                    tags=tags,
                    message=None,
                )
            return result
        warnings = _publish_message_warnings(cleaned_message)
        final_message = _format_publish_message(cleaned_message, source_oid)
        result["message"] = final_message
        result["message_warnings"] = warnings
        if unchanged:
            result.update(
                ok=True,
                publish_commit=previous,
                changed=False,
            )
            return result
        commit = _commit_tree(root, tree, parents, final_message)
        result["publish_commit"] = commit
        result["changed"] = True
        result["tags"] = tags
        if not dry_run:
            commands = [
                f"verify {WORKFLOW_REF} {workflow_oid}",
                f"update {publish_ref_name} {commit} {previous}",
            ]
            if version:
                commands.append(f"create refs/tags/{version} {commit}")
            _ref_transaction(root, commands)
        result["ok"] = True
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


def _resolve_version_tag(root: Path, version: str, publish_tip: str) -> str:
    """Verify a version tag exists and points into the publish history."""
    if _VERSION_PATTERN.fullmatch(version) is None:
        raise WorkflowError(
            f"Invalid version tag: {version!r}; expected format vX.Y.Z."
        )
    tag_ref = f"refs/tags/{version}"
    _reject_abandoned_publish_input(root, tag_ref, "Version tag")
    if _ref_object(root, tag_ref) is None:
        raise WorkflowError(
            f"Version tag '{version}' does not exist; run "
            f"'rtree publish --version {version}' first."
        )
    tag_commit = _resolve_commit(root, tag_ref)
    if tag_commit is None:
        raise WorkflowError(
            f"Version tag '{version}' does not resolve to a commit."
        )
    if not _is_ancestor(root, tag_commit, publish_tip):
        raise WorkflowError(
            f"Version tag '{version}' does not point into the history of "
            "the publish branch; refusing to push."
        )
    return tag_commit


def safe_push(
    root: Path,
    *,
    remote: str = "origin",
    remote_branch: str | None = None,
    version: str | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    """Push only the publish branch and an optional version tag to a remote."""
    result: dict[str, object] = {
        "ok": False,
        "remote": remote,
        "remote_branch": None,
        "publish_branch": None,
        "refspecs": [],
        "version": version,
        "dry_run": dry_run,
        "pushed": False,
        "output": "",
    }
    try:
        root = root.resolve()
        assert_git_root(root)
        _validate_remote_name(remote)
        configured = git_result(root, "remote", "get-url", remote)
        if configured.returncode:
            detail = configured.stderr.decode("utf-8", errors="replace").strip()
            suffix = f" ({detail})" if detail else ""
            raise WorkflowError(
                f"Remote '{remote}' is not configured in this repository"
                f"{suffix}. Add it first, for example: "
                f"git remote add {remote} <url>"
            )
        workflow_oid = _direct_branch_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            raise WorkflowError(
                f"Missing development branch {WORKFLOW_REF}; run 'rtree setup'."
            )
        _require_complete_history(root)
        manifest = publish_manifest(root, workflow_oid)
        branch = publish_branch_name(manifest)
        result["publish_branch"] = branch
        publish_ref_name = f"refs/heads/{branch}"
        publish_oid = _direct_branch_commit(root, publish_ref_name)
        if publish_oid is None:
            raise WorkflowError(
                f"Publish branch '{branch}' does not exist; run 'rtree publish' first."
            )
        target = remote_branch if remote_branch is not None else (
            "main" if branch == "repo-publish" else branch
        )
        target = _validate_branch_name(target)
        result["remote_branch"] = target
        refspecs = [f"{publish_ref_name}:refs/heads/{target}"]
        if version is not None:
            _resolve_version_tag(root, version, publish_oid)
            refspecs.append(f"refs/tags/{version}:refs/tags/{version}")
        result["refspecs"] = refspecs
        leaked_tree = tree_contains_workflow_metadata(root, publish_oid)
        if leaked_tree:
            raise WorkflowError(
                f"Refusing to push '{branch}': the branch tip contains workflow "
                f"metadata ({', '.join(leaked_tree)}). Run 'rtree publish' to "
                "regenerate a clean publish commit."
            )
        leaked_history = history_contains_workflow_metadata(root, publish_oid)
        if leaked_history:
            raise WorkflowError(
                f"Refusing to push '{branch}': its history contains workflow "
                f"metadata ({', '.join(leaked_history)})."
            )
        args = ["push"]
        if dry_run:
            args.append("--dry-run")
        args.extend([remote, *refspecs])
        pushed = git_result(root, *args)
        output = (
            pushed.stdout.decode("utf-8", errors="replace")
            + pushed.stderr.decode("utf-8", errors="replace")
        ).strip()
        result["output"] = output
        if pushed.returncode:
            detail = output or f"Git exited with code {pushed.returncode}."
            raise WorkflowError(f"Git push failed: {detail}")
        result["ok"] = True
        result["pushed"] = not dry_run
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


__all__ = [
    "assert_git_root",
    "audit_history",
    "audit_tree",
    "committed_manifest",
    "current_branch",
    "decode_manifest",
    "find_ancestor_git_root",
    "get_private_backup_remotes",
    "git",
    "git_result",
    "history_contains_workflow_metadata",
    "hook_digests",
    "hooks_directory",
    "init_v3_repo",
    "install_hooks",
    "metadata_violations",
    "plan_hooks",
    "projected_paths",
    "public_history_baseline",
    "public_tip",
    "publish_branch_name",
    "publish_clean_tree",
    "publish_manifest",
    "publish_ref",
    "record_local_python",
    "ref_commit",
    "safe_push",
    "tree_contains_workflow_metadata",
    "tree_entries",
    "worktree_changes",
]
