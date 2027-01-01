"""Shared Git primitives for publishing, pushing, hooks, and branch safety."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path

from ._files import hook_templates, is_redirect, sha256, write_bytes
from ._markdown import has_rtree_block, public_broken_links, strip_rtree_block
from .models import (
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
    metadata_violations,
    validate_manifest,
)

_GIT_OVERRIDES = (
    "GIT_COMMON_DIR", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
    "GIT_NAMESPACE", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX", "GIT_CONFIG",
    "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
)
_BRANCH_INVALID = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]|\.\.|@{]")
_VERSION_PATTERN = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+([-.][0-9A-Za-z.]+)?")
_SOURCE_TRAILER_LINE = re.compile(
    r"(?m)^" + re.escape(RTREE_SOURCE_TRAILER) + r":\s*([0-9a-fA-F]{40,64})\s*$"
)
_MANAGED_BEGIN = "# rtree-managed-begin"
_MANAGED_END = "# rtree-managed-end"
_WORKFLOW_METADATA_ROOT = ".rtree"
_AGENTS_PATH = "AGENTS.md"


def run_git(
    root: Path,
    args: Sequence[str],
    *,
    data: bytes | None = None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run Git without shell or inherited repo overrides (stdin DEVNULL)."""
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


def _checked(result: subprocess.CompletedProcess[bytes]) -> bytes:
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise WorkflowError(detail or f"Git exited with code {result.returncode}.")
    return result.stdout


def git_result(
    root: Path, *args: str, data: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run Git and return the completed process result."""
    return run_git(root, list(args), data=data)


def git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    """Run Git and return stdout, raising WorkflowError on failure."""
    return _checked(git_result(root, *args, data=data))


def _text(root: Path, *args: str) -> str:
    return git(root, *args).decode("utf-8", errors="replace").rstrip("\r\n")


def _git_with_index(
    root: Path, index: Path, *args: str, data: bytes | None = None,
) -> bytes:
    result = run_git(
        root, list(args), data=data, extra_env={"GIT_INDEX_FILE": str(index)},
    )
    return _checked(result)


def resolve_commit(root: Path, rev: str | None) -> str | None:
    """Resolve a revision to a commit ID, or None when unresolvable."""
    if not rev:
        return None
    result = git_result(
        root, "rev-parse", "--verify", "--quiet", "--end-of-options",
        f"{rev}^{{commit}}",
    )
    if result.returncode != 0:
        return None
    return result.stdout.decode("ascii", errors="replace").strip()


def ref_commit(root: Path, ref: str) -> str | None:
    """Return a reference's commit ID, or None when missing."""
    return resolve_commit(root, ref)


def _ref_object(root: Path, ref: str) -> str | None:
    result = git_result(
        root, "rev-parse", "--verify", "--quiet", "--end-of-options",
        f"{ref}^{{object}}",
    )
    if result.returncode != 0:
        return None
    return result.stdout.decode("ascii", errors="replace").strip()


def _is_symbolic_ref(root: Path, ref: str) -> bool:
    return git_result(
        root, "symbolic-ref", "--quiet", "--no-recurse", ref,
    ).returncode == 0


def _direct_branch_commit(root: Path, ref: str) -> str | None:
    if _is_symbolic_ref(root, ref):
        raise WorkflowError(f"Refusing to modify symbolic reference: {ref}")
    return resolve_commit(root, ref)


def current_branch(root: Path) -> str | None:
    """Return the current branch name, or None for a detached HEAD."""
    result = git_result(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if result.returncode == 1:
        return None
    return _checked(result).decode("utf-8", errors="replace").rstrip("\r\n")


def assert_git_root(root: Path) -> None:
    """Require that *root* is the top-level directory of a Git worktree."""
    top = Path(_text(root, "rev-parse", "--show-toplevel")).resolve()
    if top != root.resolve():
        raise WorkflowError(f"Target is not the root of a Git worktree: {root}")


def is_ancestor(root: Path, ancestor: str, tip: str) -> bool:
    """Return True when *ancestor* is an ancestor of *tip*."""
    result = git_result(root, "merge-base", "--is-ancestor", ancestor, tip)
    if result.returncode == 1:
        return False
    _checked(result)
    return True


def merge_base(root: Path, left: str, right: str) -> str | None:
    """Return the best common ancestor commit ID, or None if unrelated."""
    result = git_result(root, "merge-base", left, right)
    if result.returncode != 0:
        return None
    return result.stdout.decode("ascii", errors="replace").strip()


def ref_transaction(root: Path, commands: Sequence[str]) -> None:
    """Execute Git update-ref commands in one atomic transaction."""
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


def _validate_branch_name(name: str) -> str:
    if (
        not name or name.startswith("-") or name.startswith("/")
        or name.startswith("refs/") or name.endswith("/")
        or name.endswith(".") or "//" in name or name == "@"
        or _BRANCH_INVALID.search(name) is not None
    ):
        raise WorkflowError(f"Invalid branch name: {name!r}.")
    return name


def validate_branch_name(name: str) -> str:
    """Validate a short local branch name."""
    return _validate_branch_name(name)


def _validate_remote_name(name: str) -> str:
    if (
        not name or name.startswith("-") or name.startswith("/")
        or name.endswith("/") or "//" in name
        or _BRANCH_INVALID.search(name) is not None
    ):
        raise WorkflowError(f"Invalid remote name: {name!r}.")
    return name


def _identity_config(root: Path) -> list[str]:
    for kind in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if git_result(root, "var", kind).returncode:
            return [
                "-c", "user.name=R-Tree Workflow", "-c",
                "user.email=rtree-workflow@localhost",
            ]
    return []


def _commit_tree(
    root: Path, tree: str, parents: Sequence[str], message: str,
) -> str:
    args = ["commit-tree", tree]
    for parent in parents:
        args.extend(("-p", parent))
    return git(
        root, *_identity_config(root), "-c", "commit.gpgsign=false",
        *args, "-F", "-", data=message.encode("utf-8"),
    ).decode("ascii").strip()


def _name_status(data: bytes) -> list[dict[str, str]]:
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
        raise WorkflowError("Git returned incomplete name-status output.") from exc
    return changes


def worktree_changes(root: Path) -> list[dict[str, str]]:
    """Return staged, unstaged, and untracked worktree changes."""
    assert_git_root(root)
    flags = (
        "--name-status", "-z", "--find-renames", "--no-ext-diff",
        "--no-textconv", "--ignore-submodules=none",
    )
    groups = (
        ("staged", _name_status(git(root, "diff", "--cached", *flags, "--"))),
        ("unstaged", _name_status(git(root, "diff", *flags, "--"))),
    )
    changes = [
        {**change, "scope": scope}
        for scope, entries in groups for change in entries
    ]
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    changes.extend(
        {"scope": "untracked", "status": "?",
         "path": path.decode("utf-8", errors="surrogateescape")}
        for path in untracked.split(b"\0") if path
    )
    return changes


def find_ancestor_git_root(target: Path) -> Path | None:
    """Find an enclosing Git worktree root or git dir without modifying it."""
    if (target / ".git").exists():
        return None
    result = git_result(target, "rev-parse", "--git-dir")
    if result.returncode:
        return None
    git_dir = Path(
        result.stdout.decode("utf-8", errors="replace").strip()
    )
    if not git_dir.is_absolute():
        git_dir = (target / git_dir).resolve()
    top = git_result(target, "rev-parse", "--show-toplevel")
    if top.returncode:
        return git_dir
    return Path(top.stdout.decode("utf-8", errors="replace").strip()).resolve()


def tree_entries(root: Path, oid: str) -> dict[str, tuple[str, str, str]]:
    """Map each leaf path in a commit or tree to (mode, type, object_id)."""
    result: dict[str, tuple[str, str, str]] = {}
    for record in git(root, "ls-tree", "-r", "-z", oid, "--").split(b"\0"):
        if record:
            info, path = record.split(b"\t", 1)
            mode, kind, object_id = info.decode("ascii").split()
            result[path.decode("utf-8", errors="surrogateescape")] = (
                mode, kind, object_id
            )
    return result


def agents_state_from_blob(
    blob: bytes, *, project_tree: bool = True,
) -> tuple[str, bytes | None]:
    """Classify AGENTS.md and return stripped bytes for public trees."""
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


def _root_metadata_paths(
    root: Path, commit_or_tree: str, *, project_tree: bool = False,
) -> tuple[list[str], str]:
    """Check root entries of a commit/tree for .rtree and leaked AGENTS block."""
    raw = git(
        root, "ls-tree", "-z", commit_or_tree, "--", _AGENTS_PATH,
        _WORKFLOW_METADATA_ROOT,
    )
    found: list[str] = []
    agents_state = "absent"
    for record in raw.split(b"\0"):
        if not record:
            continue
        info, _, raw_path = record.partition(b"\t")
        parts = info.decode("ascii").split()
        name = raw_path.decode("utf-8", errors="replace")
        if name == _WORKFLOW_METADATA_ROOT:
            found.append(_WORKFLOW_METADATA_ROOT)
        elif name == _AGENTS_PATH and parts[1] == "blob":
            blob = git(root, "cat-file", "blob", parts[2])
            agents_state, _ = agents_state_from_blob(
                blob, project_tree=project_tree,
            )
            if agents_state == "leaked" or (
                project_tree and agents_state != "plain" and agents_state != "absent"
            ):
                if agents_state == "leaked":
                    found.append(_AGENTS_PATH)
    return found, agents_state


def audit_tree(
    root: Path, manifest: dict, oid: str, *, project_tree: bool = False,
) -> list[dict]:
    """Audit a commit or tree for policy denials and workflow metadata."""
    entries = tree_entries(root, oid)
    metadata, agents_state = _root_metadata_paths(
        root, oid, project_tree=project_tree,
    )
    if project_tree:
        paths = [
            path for path in entries
            if not path.startswith(_WORKFLOW_METADATA_ROOT + "/")
            and not (path == _AGENTS_PATH and agents_state == "omitted")
            and not matches_deny_paths(manifest, path)
        ]
        return audit_paths(manifest, sorted(paths))
    return metadata_violations(metadata) + audit_paths(
        manifest, sorted(entries)
    )


def audit_commits(root: Path, commits: Iterable[str]) -> list[dict]:
    """Audit the given commits' trees for .rtree or leaked AGENTS block."""
    violations: list[dict] = []
    for oid in dict.fromkeys(commits):
        for path in _root_metadata_paths(root, oid, project_tree=False)[0]:
            violations.append({
                "oid": oid,
                "path": path,
                "rule": "workflow_metadata",
                "reason": f"Commit {oid[:12]} contains {path} or its managed block",
            })
    return violations


def _absolute(root: Path, name: str) -> Path:
    path = Path(name)
    return path if path.is_absolute() else root / path


def hooks_directory(root: Path, *, for_write: bool = False) -> Path:
    """Resolve the repository's hooks directory, refusing custom write paths."""
    common = _absolute(
        root, _text(root, "rev-parse", "--git-common-dir")
    ).resolve()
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
            raise WorkflowError(f"Git hooks path is not a directory: {effective}")
    return effective


def managed_hook_section(text: str) -> str | None:
    """Extract the canonical managed block including markers, if present."""
    normalized = text.replace("\r\n", "\n")
    start = normalized.find(_MANAGED_BEGIN)
    end = normalized.find(_MANAGED_END)
    if start < 0 or end < start:
        return None
    end += len(_MANAGED_END)
    return normalized[start:end]


def merge_hook_content(existing: bytes | None, template: bytes) -> bytes:
    """Merge canonical managed section into a hook, preserving user tail."""
    expected = template.decode("utf-8")
    expected_section = managed_hook_section(expected)
    if expected_section is None:
        return template
    if existing is None:
        return expected.encode("utf-8")
    old_text = existing.decode("utf-8", errors="surrogateescape")
    old_section = managed_hook_section(old_text)
    if old_section is None:
        return expected.encode("utf-8")
    start = old_text.find(_MANAGED_BEGIN)
    end = old_text.find(_MANAGED_END, start) + len(_MANAGED_END)
    prefix = old_text[:start]
    suffix = old_text[end:]
    merged = prefix + expected_section + suffix
    return merged.encode("utf-8", errors="surrogateescape")


def hook_digests(root: Path) -> dict[str, str]:
    """Fingerprint installed hook files without following symlinks."""
    directory = hooks_directory(root)
    result: dict[str, str] = {}
    for name in HOOK_NAMES:
        path = directory / name
        if not is_redirect(path) and path.is_file():
            result[name] = sha256(path.read_bytes())
    return result


def plan_hooks(
    root: Path,
    previous: dict[str, str | Sequence[str]],
    *,
    upgrade: bool = False,
) -> tuple[Path, dict[str, bytes]]:
    """Plan managed-section updates for hooks, preserving user suffixes."""
    directory = hooks_directory(root, for_write=True)
    changes: dict[str, bytes] = {}
    for name, expected in hook_templates().items():
        target = directory / name
        if is_redirect(target) or (target.exists() and not target.is_file()):
            raise WorkflowError(f"Git hook path is not a regular file: {target}")
        old = target.read_bytes() if target.is_file() else None
        merged = merge_hook_content(old, expected)
        if old == merged and (
            os.name == "nt" or target.stat().st_mode & stat.S_IXUSR
        ):
            continue
        if (
            old is not None and old != merged
            and managed_hook_section(old.decode("utf-8", errors="ignore")) is None
        ):
            known = previous.get(name, ())
            if isinstance(known, str):
                known = (known,)
            old_digest = sha256(old)
            normalized_digest = sha256(old.replace(b"\r\n", b"\n"))
            if not (upgrade or old_digest in known or normalized_digest in known):
                raise WorkflowError(
                    f"Hook content conflict; resolve manually: {target}"
                )
        changes[name] = merged
    return directory, changes


def install_hooks(directory: Path, changes: dict[str, bytes]) -> list[str]:
    """Write preflighted hook changes and mark them executable."""
    return [
        name for name, content in changes.items()
        if write_bytes(directory / name, content, 0o755)
    ]


def get_private_backup_remotes(root: Path) -> list[str]:
    """Return remote names configured as private backup remotes."""
    result = git_result(
        root, "config", "--local", "--null", "--get-all",
        PRIVATE_BACKUP_REMOTE_CONFIG,
    )
    if result.returncode == 1:
        return []
    return _checked(result).decode("utf-8", errors="replace").split("\0")[:-1]


def is_private_backup_remote(root: Path, remote: str) -> bool:
    """Return True when a remote name or URL is registered as private backup."""
    remotes = get_private_backup_remotes(root)
    if remote in remotes:
        return True
    url_result = git_result(
        root, "config", "--get", f"remote.{remote}.url",
    )
    if url_result.returncode == 0:
        url = url_result.stdout.decode("utf-8", errors="replace").strip()
        for entry in remotes:
            check = git_result(root, "config", "--get", f"remote.{entry}.url")
            if check.returncode == 0 and url == check.stdout.decode(
                "utf-8", errors="replace"
            ).strip():
                return True
    return False


def publish_branch_name(manifest: dict) -> str:
    """Return the validated publish branch declared in the manifest."""
    branch = manifest.get("publish_branch", DEFAULT_PUBLISH_BRANCH)
    if not isinstance(branch, str):
        raise WorkflowError("Manifest field 'publish_branch' must be a string.")
    branch = _validate_branch_name(branch)
    if branch == WORKFLOW_BRANCH:
        raise WorkflowError("Publish branch cannot be rtree-workflow.")
    return branch


def publish_remote_branch_name(manifest: dict) -> str:
    """Return the remote target branch for publishing."""
    remote_branch = manifest.get("publish_remote_branch") or publish_branch_name(
        manifest
    )
    if not isinstance(remote_branch, str):
        raise WorkflowError("Manifest 'publish_remote_branch' must be a string.")
    return _validate_branch_name(remote_branch)


def publish_ref(manifest: dict) -> str:
    """Return the full publish branch ref."""
    return f"refs/heads/{publish_branch_name(manifest)}"


def _unique_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise WorkflowError(f"Manifest contains duplicate field: {key}")
        result[key] = value
    return result


def decode_manifest(data: bytes) -> dict:
    """Decode manifest JSON as an object with unique keys."""
    manifest = json.loads(
        data.decode("utf-8-sig"), object_pairs_hook=_unique_json_keys,
    )
    if not isinstance(manifest, dict):
        raise WorkflowError("Manifest must be a JSON object.")
    return manifest


def committed_manifest(root: Path, commit: str) -> dict | None:
    """Read the committed manifest at *commit*, or None when absent."""
    record = git(root, "ls-tree", "-z", commit, "--", MANIFEST_PATH)
    if not record:
        return None
    oid = record.split(b"\t", 1)[0].decode("ascii").split()[2]
    return decode_manifest(git(root, "cat-file", "blob", oid))


def publish_manifest(root: Path, workflow_oid: str) -> dict:
    """Load the publish policy committed on the workflow branch."""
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


def _detect_publish_branch(root: Path, current: str | None) -> str:
    workflow_oid = resolve_commit(root, WORKFLOW_REF)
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
                and resolve_commit(root, f"refs/heads/{declared}") is not None
            ):
                return declared
    current_candidate = current if current and current != WORKFLOW_BRANCH else None
    for name in ("main", "master", current_candidate, "repo-publish"):
        if not name or name == WORKFLOW_BRANCH:
            continue
        if resolve_commit(root, f"refs/heads/{name}") is not None:
            return name
    return current_candidate or DEFAULT_PUBLISH_BRANCH


def init_v3_repo(
    root: Path,
    *,
    publish_branch: str | None = None,
    base_commit: str | None = None,
) -> dict[str, object]:
    """Create or adopt the two-branch topology (rtree-workflow + publish)."""
    result: dict[str, object] = {
        "ok": False,
        "base_commit": None,
        "workflow_commit": None,
        "publish_commit": None,
        "publish_branch": None,
        "changed": False,
        "switched": False,
        "switched_to_workflow": False,
        "current_branch": None,
        "warning": None,
    }
    try:
        root = root.resolve()
        existing = git_result(root, "rev-parse", "--git-dir").returncode == 0
        if not existing:
            if base_commit is not None:
                raise WorkflowError(
                    "Cannot use a base commit when initializing a new repository."
                )
            branch = publish_branch_name(
                {"publish_branch": publish_branch or DEFAULT_PUBLISH_BRANCH}
            )
            result["publish_branch"] = branch
            _checked(git_result(
                root, "init", "--template=", "-b", WORKFLOW_BRANCH,
            ))
            assert_git_root(root)
            empty_tree = _text(root, "hash-object", "-t", "tree", "--stdin", data=b"").strip() if False else git(
                root, "mktree", data=b"",
            ).decode("ascii").strip()
            base = _commit_tree(
                root, empty_tree, [], "chore: initial empty commit\n",
            )
            ref_transaction(root, [
                f"create {WORKFLOW_REF} {base}",
                f"create refs/heads/{branch} {base}",
            ])
            git(root, "symbolic-ref", "HEAD", WORKFLOW_REF)
            result.update(
                ok=True, base_commit=base, workflow_commit=base,
                publish_commit=base, changed=True, switched=True,
                switched_to_workflow=True, current_branch=WORKFLOW_BRANCH,
            )
            return result
        assert_git_root(root)
        branch = _validate_branch_name(
            publish_branch if publish_branch is not None
            else _detect_publish_branch(root, current_branch(root))
        )
        if branch == WORKFLOW_BRANCH:
            raise WorkflowError("Publish branch cannot be rtree-workflow.")
        result["publish_branch"] = branch
        base = resolve_commit(root, base_commit) if base_commit else None
        if base_commit and base is None:
            raise WorkflowError(f"Cannot resolve base commit: {base_commit!r}.")
        if base is None:
            for ref in (
                f"refs/heads/{branch}", "refs/heads/main",
                "refs/heads/master", "HEAD",
            ):
                base = resolve_commit(root, ref)
                if base is not None:
                    break
        empty_base = base is None
        if empty_base:
            if _text(root, "rev-list", "--all", "--max-count=1"):
                raise WorkflowError(
                    "Repository has commits but no base commit could be resolved."
                )
            empty_tree = _text(root, "hash-object", "-t", "tree", "--stdin", data=b"").strip() if False else git(
                root, "mktree", data=b"",
            ).decode("ascii").strip()
            base = _commit_tree(
                root, empty_tree, [], "chore: initial empty commit\n",
            )
        assert base is not None
        commands: list[str] = []
        for ref in (WORKFLOW_REF, f"refs/heads/{branch}"):
            if resolve_commit(root, ref) is None:
                _worktree_check(root, ref)
                commands.append(f"create {ref} {base}")
        if commands:
            ref_transaction(root, commands)
            result["changed"] = True
        switched = False
        warning: str | None = None
        if current_branch(root) != WORKFLOW_BRANCH:
            if empty_base:
                git(root, "symbolic-ref", "HEAD", WORKFLOW_REF)
                switched = True
            elif worktree_changes(root):
                warning = (
                    "Working tree has uncommitted changes; could not switch to "
                    f"{WORKFLOW_BRANCH}. Commit or stash them, then run: "
                    f"git checkout {WORKFLOW_BRANCH}"
                )
            else:
                checkout = git_result(root, "checkout", "--quiet", WORKFLOW_BRANCH)
                if checkout.returncode == 0:
                    switched = True
                else:
                    warning = (
                        f"Could not switch to {WORKFLOW_BRANCH}; staying on the "
                        f"current branch. Run: git checkout {WORKFLOW_BRANCH}"
                    )
        elif not result["changed"] and empty_base:
            switched = True
        result.update(
            ok=True, base_commit=base,
            workflow_commit=resolve_commit(root, WORKFLOW_REF),
            publish_commit=resolve_commit(root, f"refs/heads/{branch}"),
            changed=bool(result["changed"] or switched),
            switched=switched, switched_to_workflow=(
                current_branch(root) == WORKFLOW_BRANCH
            ),
            current_branch=current_branch(root), warning=warning,
        )
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


def record_local_python(root: Path, executable: str | None = None) -> str:
    """Store Python executable path in local git config rtree.python."""
    assert_git_root(root)
    value = (executable if executable is not None else sys.executable).strip()
    if not value:
        raise WorkflowError("rtree.python path must not be empty.")
    if os.path.isabs(value):
        value = Path(value).as_posix()
    git(root, "config", "--local", PYTHON_CONFIG_KEY, value)
    return value


def _source_commit(root: Path, source: str | None, workflow: str) -> str:
    if source is None:
        return workflow
    resolved = resolve_commit(root, source)
    if resolved is None:
        raise WorkflowError(f"Cannot resolve publish source: {source!r}.")
    return resolved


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
    cleaned = message.replace("\r\n", "\n").replace("\r", "\n").strip()
    trailer = f"{RTREE_SOURCE_TRAILER}: {source_oid}"
    lines = [line for line in cleaned.split("\n") if line.strip()]
    if lines and lines[-1].strip() == trailer:
        return f"{cleaned}\n"
    return f"{cleaned}\n\n{trailer}\n"


def _publish_message_warnings(cleaned: str) -> list[str]:
    if "\n" not in cleaned.strip():
        return [
            "Message is a single line; consider '<type>(<scope>): <summary>', "
            "a blank line, and '- <change>' bullet lines for clarity."
        ]
    return []


def _public_agents_at(root: Path, commit: str) -> bytes | None:
    record = git(root, "ls-tree", "-z", commit, "--", _AGENTS_PATH)
    if not record:
        return None
    parts = record.split(b"\t", 1)[0].decode("ascii").split()
    if parts[1] != "blob":
        return None
    _, sanitized = agents_state_from_blob(
        git(root, "cat-file", "blob", parts[2]), project_tree=True,
    )
    return sanitized


def _pending_commits(
    root: Path, manifest: dict, previous: str, source_oid: str,
) -> list[dict[str, str]]:
    """List recent development commits carrying public (non-metadata) changes."""
    try:
        body = git(root, "log", "-1", "--format=%B", previous).decode(
            "utf-8", errors="replace"
        )
        trailers = _SOURCE_TRAILER_LINE.findall(body)
        if not trailers:
            return []
        last_source = trailers[-1].lower()
        if resolve_commit(root, last_source) is None:
            return []
        log_format = "--format=%H%x1f%s"
        output = git(
            root, "log", "--no-merges", "--max-count=50", log_format,
            f"{last_source}..{source_oid}", "--",
        )
        if not output.strip():
            return []
        pending: list[dict[str, str]] = []
        for line in output.decode("utf-8", errors="replace").splitlines():
            oid, sep, subject = line.partition("\x1f")
            if not sep:
                continue
            raw = git(
                root, "diff-tree", "--no-commit-id", "--name-only", "-r",
                "--root", "-z", oid,
            )
            changed = [
                item.decode("utf-8", errors="surrogateescape")
                for item in raw.split(b"\0") if item
            ]
            public = [
                p for p in changed
                if not p.startswith(_WORKFLOW_METADATA_ROOT + "/")
            ]
            public = [
                p for p in public if not matches_deny_paths(manifest, p)
            ]
            if not public:
                continue
            if set(public) == {_AGENTS_PATH}:
                parent = resolve_commit(root, f"{oid}^")
                before = _public_agents_at(root, parent) if parent else None
                if before == _public_agents_at(root, oid):
                    continue
            pending.append({"oid": oid, "subject": subject})
        return pending
    except (OSError, ValueError, WorkflowError):
        return []


def _project_public_tree(
    root: Path, entries: dict[str, tuple[str, str, str]], manifest: dict,
) -> tuple[dict[str, tuple[str, str, str]], str, list[str]]:
    """Filter workflow directory and deny_paths and sanitize AGENTS.md."""
    public = {
        path: entry for path, entry in entries.items()
        if path.split("/", 1)[0] != _WORKFLOW_METADATA_ROOT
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
    blob = git(root, "cat-file", "blob", agents[2])
    state, sanitized = agents_state_from_blob(blob, project_tree=True)
    if state == "omitted":
        del public[_AGENTS_PATH]
    elif state == "sanitized" and sanitized is not None:
        oid = git(
            root, "hash-object", "-w", "--stdin", data=sanitized,
        ).decode("ascii").strip()
        public[_AGENTS_PATH] = (agents[0], "blob", oid)
    return public, state, excluded_paths


def _normalize_pr_refs(
    merge_pr: str | Sequence[str] | None,
    merge_prs: Sequence[str] | str | None,
) -> list[str]:
    refs: list[str] = []
    for value in (merge_pr, merge_prs):
        if value is None:
            continue
        items = [value] if isinstance(value, str) else list(value)
        for item in items:
            if not isinstance(item, str) or not item.strip():
                raise WorkflowError("Each --merge-pr ref must be a non-empty string.")
            if item.strip() not in refs:
                refs.append(item.strip())
    return refs


def publish_clean_tree(
    root: Path,
    *,
    source: str | None = None,
    version: str | None = None,
    merge_pr: str | Sequence[str] | None = None,
    merge_prs: Sequence[str] | str | None = None,
    dry_run: bool = False,
    message: str | None = None,
    allow_dirty: bool = False,
) -> dict[str, object]:
    """Project a clean public commit from rtree-workflow, optionally merging PRs."""
    result: dict[str, object] = {
        "ok": False,
        "source_commit": "",
        "previous_publish": None,
        "publish_commit": None,
        "publish_branch": None,
        "tree": "",
        "parents": [],
        "merged_prs": [],
        "merged_pr": None,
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
        root = root.resolve()
        cleaned_message: str | None = None
        if message is not None:
            cleaned_message = message.replace("\r\n", "\n").replace("\r", "\n").strip()
            if not cleaned_message:
                raise WorkflowError("The publish commit message must not be empty.")
        elif not dry_run:
            raise WorkflowError(
                "A formal publish requires a non-empty message (-m/-F); "
                "use --dry-run to preview first."
            )
        assert_git_root(root)
        workflow_oid = _direct_branch_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            raise WorkflowError(
                f"Missing development branch {WORKFLOW_REF}; run 'rtree setup'."
            )
        manifest = publish_manifest(root, workflow_oid)
        branch = publish_branch_name(manifest)
        remote_branch = publish_remote_branch_name(manifest)
        publish_ref_name = f"refs/heads/{branch}"
        result["publish_branch"] = branch
        result["publish_auto_push"] = bool(
            manifest.get("publish_auto_push", False) is True
        )
        _worktree_check(root, publish_ref_name)
        dirty = sorted({c["path"] for c in worktree_changes(root)})
        result["dirty_files"] = dirty
        if dirty and not allow_dirty:
            raise WorkflowError(
                f"Working tree has {len(dirty)} uncommitted change(s) "
                f"({', '.join(dirty[:10])}). Commit them or pass allow_dirty=True."
            )
        if dirty:
            result["warnings"].append(
                f"allow_dirty=True: {len(dirty)} uncommitted change(s) ignored."
            )
        source_oid = _source_commit(root, source, workflow_oid)
        previous = _direct_branch_commit(root, publish_ref_name)
        if previous is None:
            raise WorkflowError(
                f"Publish branch '{branch}' does not exist; run 'rtree setup'."
            )
        result["source_commit"] = source_oid
        result["previous_publish"] = previous
        tags = _version_tags(root, version) if version else []
        pr_refs = _normalize_pr_refs(merge_pr, merge_prs)
        pr_oids: list[str] = []
        for ref in pr_refs:
            pr_oid = resolve_commit(root, ref)
            if pr_oid is None:
                raise WorkflowError(f"Cannot resolve --merge-pr ref: {ref!r}.")
            if is_ancestor(root, workflow_oid, pr_oid):
                raise WorkflowError(
                    f"Refusing --merge-pr {ref}: {pr_oid[:12]} is on "
                    f"{WORKFLOW_BRANCH}; publish from the clean projection instead."
                )
            if pr_oid == previous or pr_oid in pr_oids:
                if pr_oid == previous:
                    raise WorkflowError(
                        f"PR {ref!r} ({pr_oid[:12]}) is already on publish branch."
                    )
                continue
            rev_args = ["rev-list", pr_oid]
            if previous:
                rev_args += ["--not", previous]
            commits = git(root, *rev_args).decode("ascii").split()
            violations = audit_commits(root, commits or [pr_oid])
            if violations:
                detail = "; ".join(v["reason"] for v in violations[:5])
                raise WorkflowError(
                    f"PR {ref!r} contains workflow metadata commits: {detail}"
                )
            pr_oids.append(pr_oid)
        result["merged_prs"] = pr_oids
        result["merged_pr"] = pr_oids[0] if len(pr_oids) == 1 else None
        parents = ([previous] if previous else []) + pr_oids
        result["parents"] = parents
        candidate = tree_entries(root, source_oid)
        public, agents_state, excluded_paths = _project_public_tree(
            root, candidate, manifest,
        )
        public_paths = sorted(public)
        violations = list(audit_tree(root, manifest, source_oid, project_tree=True))
        md_files = {
            path: git(root, "cat-file", "blob", entry[2])
            for path, entry in public.items()
            if path.lower().endswith(".md") and entry[1] == "blob"
        }
        for source_path, line, target in public_broken_links(md_files, public_paths):
            violations.append({
                "path": source_path,
                "rule": "public_dead_link",
                "reason": f"Broken relative Markdown link at line {line}: {target}",
            })
        prior = tree_entries(root, previous)
        public_set = set(public_paths)
        result["audit"] = {
            "policy_commit": workflow_oid,
            "paths": public_paths,
            "file_count": len(public_paths),
            "excluded_paths": excluded_paths,
            "diff": {
                "added": sorted(public_set - prior.keys()),
                "deleted": sorted(prior.keys() - public_set),
                "modified": sorted(
                    p for p in public_set & prior.keys()
                    if public[p] != prior[p]
                ),
            },
            "violations": violations,
        }
        if violations:
            details = "; ".join(
                f"{v['path']}: {v['reason']}" for v in violations[:10]
            )
            raise WorkflowError(f"Publish admission failed: {details}")
        with tempfile.TemporaryDirectory(prefix="rtree-index-") as tmp:
            index = Path(tmp) / "index"
            _git_with_index(root, index, "read-tree", source_oid)
            _git_with_index(
                root, index, "rm", "--cached", "--force", "-r",
                "--ignore-unmatch", "--", _WORKFLOW_METADATA_ROOT,
            )
            if excluded_paths:
                _git_with_index(
                    root, index, "update-index", "--force-remove", "-z",
                    "--stdin",
                    data=b"".join(p.encode("utf-8") + b"\0" for p in excluded_paths),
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
            tree = _git_with_index(root, index, "write-tree").decode("ascii").strip()
        result["tree"] = tree
        result["pending_commits"] = _pending_commits(
            root, manifest, previous, source_oid,
        )
        remote_tracking = resolve_commit(
            root, f"refs/remotes/origin/{remote_branch}"
        )
        local_tip = resolve_commit(root, publish_ref_name)
        if (
            remote_tracking is not None and local_tip is not None
            and not is_ancestor(root, remote_tracking, local_tip)
        ):
            result["warnings"].append(
                f"origin/{remote_branch} has commits not in local {branch} "
                "(e.g. a GitHub web Merge PR). Run 'git fetch origin' and merge/"
                f"reverse-sync it into {WORKFLOW_BRANCH} before publishing."
            )
        unchanged = (
            previous is not None and _text(root, "rev-parse", f"{previous}^{{tree}}") == tree
            and version is None and not pr_oids
        )
        if cleaned_message is not None:
            result["message_warnings"] = _publish_message_warnings(cleaned_message)
            result["message"] = _format_publish_message(cleaned_message, source_oid)
        if unchanged:
            result.update(ok=True, publish_commit=previous, changed=False)
            return result
        if cleaned_message is None:
            result.update(ok=True, changed=True, tags=tags)
            return result
        commit = _commit_tree(root, tree, parents, result["message"])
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
            ref_transaction(root, commands)
        result["ok"] = True
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


def _resolve_version_tag(root: Path, version: str, publish_tip: str) -> str:
    if _VERSION_PATTERN.fullmatch(version) is None:
        raise WorkflowError(f"Invalid version tag: {version!r}.")
    tag_ref = f"refs/tags/{version}"
    if _ref_object(root, tag_ref) is None:
        raise WorkflowError(
            f"Version tag '{version}' does not exist; run "
            f"'rtree publish --version {version}' first."
        )
    tag_commit = resolve_commit(root, tag_ref)
    if tag_commit is None or not is_ancestor(root, tag_commit, publish_tip):
        raise WorkflowError(
            f"Version tag '{version}' does not point into publish history."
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
    """Push only publish_branch to its remote branch and an optional version tag."""
    result: dict[str, object] = {
        "ok": False, "remote": remote, "remote_branch": None,
        "publish_branch": None, "refspecs": [], "version": version,
        "dry_run": dry_run, "pushed": False, "output": "",
    }
    try:
        root = root.resolve()
        assert_git_root(root)
        _validate_remote_name(remote)
        if git_result(root, "remote", "get-url", remote).returncode:
            raise WorkflowError(f"Remote '{remote}' is not configured.")
        workflow_oid = resolve_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            raise WorkflowError(f"Missing {WORKFLOW_REF}; run 'rtree setup'.")
        manifest = publish_manifest(root, workflow_oid)
        branch = publish_branch_name(manifest)
        target = _validate_branch_name(
            remote_branch or publish_remote_branch_name(manifest)
        )
        result["publish_branch"] = branch
        result["remote_branch"] = target
        publish_ref_name = f"refs/heads/{branch}"
        publish_oid = resolve_commit(root, publish_ref_name)
        if publish_oid is None:
            raise WorkflowError(f"Publish branch '{branch}' does not exist.")
        if is_ancestor(root, workflow_oid, publish_oid):
            raise WorkflowError(
                f"Refusing to push '{branch}': {WORKFLOW_BRANCH} is an ancestor "
                "of the publish branch tip."
            )
        has_tracking = bool(_text(
            root, "for-each-ref", "--format=%(refname)", f"refs/remotes/{remote}/",
        ).strip())
        if has_tracking:
            raw = git(
                root, "rev-list", publish_oid, "--not", f"--remotes={remote}",
            ).decode("ascii").split()
        else:
            raw = [publish_oid]
        violations = audit_commits(root, raw)
        if violations:
            raise WorkflowError(
                "Refusing to push; new commits contain workflow metadata: "
                + "; ".join(v["reason"] for v in violations[:5])
            )
        refspecs = [f"{publish_ref_name}:refs/heads/{target}"]
        if version is not None:
            _resolve_version_tag(root, version, publish_oid)
            refspecs.append(f"refs/tags/{version}:refs/tags/{version}")
        result["refspecs"] = refspecs
        args = ["push"]
        if dry_run:
            args.append("--dry-run")
        pushed = git_result(root, *args, remote, *refspecs)
        output = (
            pushed.stdout.decode("utf-8", errors="replace")
            + pushed.stderr.decode("utf-8", errors="replace")
        ).strip()
        result["output"] = output
        if pushed.returncode:
            raise WorkflowError(f"Git push failed: {output or pushed.returncode}")
        result["ok"] = True
        result["pushed"] = not dry_run
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


__all__ = [
    "agents_state_from_blob", "assert_git_root", "audit_commits", "audit_tree",
    "committed_manifest", "current_branch", "decode_manifest",
    "find_ancestor_git_root", "get_private_backup_remotes", "git",
    "git_result", "hook_digests", "hooks_directory", "init_v3_repo",
    "install_hooks", "is_ancestor", "is_private_backup_remote",
    "managed_hook_section", "merge_base", "metadata_violations",
    "plan_hooks", "publish_branch_name", "publish_clean_tree",
    "publish_manifest", "publish_ref", "publish_remote_branch_name",
    "record_local_python", "ref_commit", "ref_transaction", "resolve_commit",
    "run_git", "safe_push", "tree_entries", "validate_branch_name",
    "worktree_changes",
]
