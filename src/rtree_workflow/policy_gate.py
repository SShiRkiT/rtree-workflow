"""Local Git hook gates for rtree-workflow remote and branch safety.

The module implements the two commands invoked by the managed Git hooks:

* ``pre-push`` allows remotes registered in ``rtree.privateBackupRemote``
  without any content audit. Every other remote is treated as public and
  audited for workflow metadata, managed ``AGENTS.md`` blocks, publication
  deny rules, and internal archive refs or annotated archive tags.
* ``pre-merge-commit`` refuses to merge workflow metadata into a protected
  publish branch while leaving development-branch merges untouched.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from ._markdown import has_rtree_block
from .history_policy import checked_history_baseline
from .models import (
    ARCHIVE_TAG_PREFIX,
    DEFAULT_PUBLISH_BRANCH,
    GIT_MODEL_V3,
    MANIFEST_PATH,
    PRIVATE_BACKUP_REMOTE_CONFIG,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    WorkflowError,
)
from .policy import (
    POLICY_TEMPLATE_VERSION,
    audit_paths,
    is_legacy_v2_manifest,
    validate_manifest,
)

_OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_OID_BYTES = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_ARCHIVE_MARKER = re.compile(rb'"kind"\s*:\s*"rtree\.branch-archive"')
_INTERNAL_REF_PREFIXES = (
    f"refs/tags/{ARCHIVE_TAG_PREFIX}",
    "refs/archive/",
)
_PROTECTED_BRANCH_NAMES = frozenset({"main", "master"})
_CORE_FORBIDDEN_ROOT_ENTRIES = (
    ".scratch",
    ".state-files",
    ".decisions-files",
    ".misc",
    ".tmp",
)


def _text(raw: bytes | None) -> str:
    return (raw or b"").decode("utf-8", errors="surrogateescape")


def _nul_items(raw: bytes | None) -> list[str]:
    if not raw:
        return []
    if not raw.endswith(b"\0"):
        raise WorkflowError("Git returned an incomplete NUL-delimited record.")
    return _text(raw[:-1]).split("\0")


def _git_env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_OPTIONAL_LOCKS="0",
        LC_ALL="C",
    )
    return env


@functools.lru_cache(maxsize=None)
def _git_executable(root: str) -> str:
    """Return a Git executable from PATH outside the audited repository."""
    root_path = Path(root)
    for entry in os.get_exec_path():
        directory = Path(entry)
        if not directory.is_absolute():
            continue
        try:
            resolved_dir = directory.resolve()
        except OSError:
            continue
        if resolved_dir.is_relative_to(root_path):
            continue
        executable = shutil.which("git", path=str(resolved_dir))
        if executable:
            return executable
    raise WorkflowError(
        "Git executable not found in a trusted PATH; install Git or fix "
        "PATH and retry."
    )


def _run_git(
    root: Path,
    args: Sequence[str],
    *,
    input_text: str | None = None,
    missing_ok: bool = False,
) -> bytes | None:
    """Run a read-only Git command in root and return its stdout bytes."""
    resolved = root.resolve()
    command = [
        _git_executable(str(resolved)),
        "-C",
        str(resolved),
        "-c",
        "core.fsmonitor=false",
        *args,
    ]
    env = _git_env()
    try:
        if input_text is None:
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                env=env,
                check=False,
            )
        else:
            result = subprocess.run(
                command,
                input=input_text.encode("utf-8"),
                capture_output=True,
                env=env,
                check=False,
            )
    except OSError as exc:
        raise WorkflowError(f"Could not run Git ({args[0]}): {exc}") from None
    if result.returncode == 0:
        return result.stdout
    if missing_ok and result.returncode == 1:
        return None
    detail = " ".join(_text(result.stderr).split())
    suffix = f": {detail}" if detail else ""
    raise WorkflowError(
        f"Git {' '.join(args[:2])} failed with exit code "
        f"{result.returncode}{suffix}"
    )


def _resolve_commit(root: Path, ref: str) -> str | None:
    raw = _run_git(
        root,
        [
            "rev-parse",
            "--quiet",
            "--verify",
            "--end-of-options",
            f"{ref}^{{commit}}",
        ],
        missing_ok=True,
    )
    if not raw:
        return None
    return _text(raw).strip() or None


def _object_type(root: Path, oid: str) -> str | None:
    exists = _run_git(
        root,
        [
            "rev-parse",
            "--quiet",
            "--verify",
            "--end-of-options",
            f"{oid}^{{object}}",
        ],
        missing_ok=True,
    )
    if exists is None:
        return None
    return _text(_run_git(root, ["cat-file", "-t", oid])).strip() or None


def _is_ancestor(root: Path, base: str, tip: str) -> bool:
    return (
        _run_git(
            root,
            ["merge-base", "--is-ancestor", base, tip],
            missing_ok=True,
        )
        is not None
    )


def _git_path(root: Path, name: str) -> Path:
    raw = _run_git(root, ["rev-parse", "--git-path", name])
    return root / Path(_text(raw).rstrip("\r\n"))


def _require_complete_history(root: Path) -> None:
    shallow = _text(
        _run_git(root, ["rev-parse", "--is-shallow-repository"])
    ).strip()
    if shallow != "false":
        raise WorkflowError(
            "Shallow clones cannot be audited; fetch the complete history "
            "and retry."
        )
    grafts = _git_path(root, "info/grafts")
    if os.environ.get("GIT_GRAFT_FILE") or os.path.lexists(grafts):
        raise WorkflowError(
            "History overrides (grafts) are not supported by the policy gate."
        )


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON key")
        result[name] = value
    return result


def _normalize_legacy_manifest(data: dict[str, object]) -> dict[str, object]:
    """Adapt legacy v2 manifest fields to the v3 validation structure."""
    raw_policy = data.get("publish_policy")
    publish_policy: dict[str, object] = {}
    if isinstance(raw_policy, dict):
        for key in ("deny_paths", "allow_paths", "history_baseline"):
            if key in raw_policy:
                publish_policy[key] = raw_policy[key]
    if "deny_paths" not in publish_policy:
        publish_policy["deny_paths"] = []
    raw_hygiene = data.get("workspace_hygiene")
    forbidden: list[object] = []
    exempt: list[object] = []
    if isinstance(raw_hygiene, dict):
        raw_forbidden = raw_hygiene.get("forbidden_root_entries")
        if isinstance(raw_forbidden, list):
            forbidden = list(raw_forbidden)
        raw_exempt = raw_hygiene.get("exempt_root_entries")
        if isinstance(raw_exempt, list):
            exempt = list(raw_exempt)
    for name in _CORE_FORBIDDEN_ROOT_ENTRIES:
        if name not in forbidden:
            forbidden.append(name)
    normalized = dict(data)
    normalized.update(
        {
            "template_version": POLICY_TEMPLATE_VERSION,
            "git_model": GIT_MODEL_V3,
            "publish_policy": publish_policy,
            "workspace_hygiene": {
                "forbidden_root_entries": forbidden,
                "exempt_root_entries": exempt,
            },
        }
    )
    return normalized


def _parse_manifest(raw: bytes | None) -> dict[str, object]:
    if not raw:
        raise WorkflowError(f"The workflow manifest {MANIFEST_PATH} is empty.")
    try:
        data = json.loads(raw, object_pairs_hook=_unique_keys)
    except (ValueError, UnicodeError, RecursionError):
        raise WorkflowError(
            f"The workflow manifest {MANIFEST_PATH} is not valid JSON."
        ) from None
    if not isinstance(data, dict):
        raise WorkflowError(
            f"The workflow manifest {MANIFEST_PATH} must be a JSON object."
        )
    if is_legacy_v2_manifest(data):
        manifest = _normalize_legacy_manifest(data)
    else:
        manifest = data
    try:
        validate_manifest(manifest)
    except (WorkflowError, RecursionError) as exc:
        raise WorkflowError(
            f"The workflow manifest {MANIFEST_PATH} is invalid: {exc}"
        ) from None
    return manifest


def _manifest_setting(
    manifest: dict[str, object], key: str, default: str
) -> str:
    value = manifest.get(key, default)
    if not isinstance(value, str) or not value.strip():
        return default
    return value.strip()


def _read_workflow_manifest(root: Path) -> dict[str, object]:
    tip = _resolve_commit(root, WORKFLOW_REF)
    if tip is None:
        raise WorkflowError(
            f"Cannot load the workflow manifest: ref {WORKFLOW_REF!r} is "
            "missing. Run 'rtree setup' to install the workflow branches."
        )
    entry = _run_git(
        root,
        ["ls-tree", "--full-tree", "-z", tip, "--", MANIFEST_PATH],
    )
    if not entry or not entry.startswith((b"100644 blob ", b"100755 blob ")):
        raise WorkflowError(
            f"Ref {WORKFLOW_REF!r} has no regular file at "
            f"{MANIFEST_PATH!r}; commit the workflow manifest and retry."
        )
    raw = _run_git(root, ["cat-file", "blob", f"{tip}:{MANIFEST_PATH}"])
    return _parse_manifest(raw)


def _rtree_metadata(path: str) -> bool:
    return path.split("/", 1)[0].casefold() == ".rtree"


def _agents_has_managed_block(root: Path, blob_oid: str) -> bool:
    raw = _run_git(root, ["cat-file", "blob", blob_oid])
    return has_rtree_block(_text(raw))


def _tree_entries(root: Path, commit: str) -> list[tuple[str, str, str]]:
    raw = _run_git(root, ["ls-tree", "-r", "-z", "--full-tree", commit])
    entries: list[tuple[str, str, str]] = []
    for item in _nul_items(raw):
        attributes, separator, path = item.partition("\t")
        fields = attributes.split(" ")
        if not separator or not path or len(fields) != 3:
            raise WorkflowError(
                f"Unexpected git ls-tree output for commit {commit}."
            )
        _mode, kind, oid = fields
        entries.append((path, oid, kind))
    return entries


def _tree_has_rtree_metadata(root: Path, commit: str) -> bool:
    return any(
        _rtree_metadata(path)
        for path, _oid_value, _kind in _tree_entries(root, commit)
    )


def _policy_problems(
    manifest: dict[str, object],
    paths: list[str],
    *,
    historical_exemption: bool,
    context: str,
) -> list[str]:
    if not paths:
        return []
    try:
        violations = audit_paths(
            manifest,
            paths,
            historical_exemption=historical_exemption,
        )
    except (WorkflowError, RecursionError):
        raise WorkflowError(
            f"{context}: paths cannot be audited against the workflow policy."
        ) from None
    return [
        f"{violation['reason']} ({violation['path']!r})"
        for violation in violations
    ]


def _audit_tree(
    root: Path,
    manifest: dict[str, object],
    commit: str,
    *,
    historical_exemption: bool,
) -> None:
    """Audit a commit tree; raise WorkflowError listing every violation."""
    context = f"Commit {commit}"
    problems: list[str] = []
    public_paths: list[str] = []
    agents_oid: str | None = None
    for path, oid, kind in _tree_entries(root, commit):
        if _rtree_metadata(path):
            problems.append(f"contains workflow metadata path {path!r}")
            continue
        public_paths.append(path)
        if path == "AGENTS.md" and kind == "blob":
            agents_oid = oid
    if agents_oid is not None and _agents_has_managed_block(root, agents_oid):
        problems.append("AGENTS.md still contains managed rtree block markers")
    problems.extend(
        _policy_problems(
            manifest,
            public_paths,
            historical_exemption=historical_exemption,
            context=context,
        )
    )
    if problems:
        raise WorkflowError(f"{context}: {'; '.join(problems)}.")


def _staged_paths(root: Path) -> list[str]:
    raw = _run_git(root, ["ls-files", "--cached", "--full-name", "-z"])
    return _nul_items(raw)


def _staged_agents_blob(root: Path) -> str | None:
    raw = _run_git(root, ["ls-files", "--stage", "-z", "--", "AGENTS.md"])
    for item in _nul_items(raw):
        attributes, separator, path = item.partition("\t")
        fields = attributes.split(" ")
        if (
            separator
            and path == "AGENTS.md"
            and len(fields) == 3
            and fields[2] == "0"
        ):
            return fields[1]
    return None


def _audit_staged_tree(
    root: Path, manifest: dict[str, object], context: str
) -> None:
    problems: list[str] = []
    public_paths: list[str] = []
    for path in _staged_paths(root):
        if _rtree_metadata(path):
            problems.append(f"contains workflow metadata path {path!r}")
        else:
            public_paths.append(path)
    agents_oid = _staged_agents_blob(root)
    if agents_oid is not None and _agents_has_managed_block(root, agents_oid):
        problems.append("AGENTS.md still contains managed rtree block markers")
    problems.extend(
        _policy_problems(
            manifest,
            public_paths,
            historical_exemption=False,
            context=context,
        )
    )
    if problems:
        raise WorkflowError(f"{context}: {'; '.join(problems)}.")


def _zero_oid(oid: str) -> bool:
    return not oid.strip("0")


def _read_push_updates(text: str) -> list[tuple[str, str, str, str]]:
    """Parse the ref update lines that Git writes to pre-push stdin."""
    updates: list[tuple[str, str, str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        fields = line.split()
        if len(fields) != 4:
            raise WorkflowError(
                "Unrecognized ref update on standard input; push aborted."
            )
        local_ref, local_oid, remote_ref, remote_oid = fields
        if (
            not local_ref
            or not remote_ref
            or not _OID.fullmatch(local_oid)
            or not _OID.fullmatch(remote_oid)
            or len(local_oid) != len(remote_oid)
        ):
            raise WorkflowError(
                "Unrecognized ref update on standard input; push aborted."
            )
        updates.append((local_ref, local_oid, remote_ref, remote_oid))
    return updates


def _is_private_backup_remote(
    root: Path, remote_name: str, remote_url: str
) -> bool:
    raw = _run_git(
        root,
        [
            "config",
            "--local",
            "--null",
            "--get-all",
            PRIVATE_BACKUP_REMOTE_CONFIG,
        ],
        missing_ok=True,
    )
    entries = _nul_items(raw)
    return any(
        entry and entry in (remote_name, remote_url) for entry in entries
    )


def _is_internal_ref(ref: str, workflow_branch: str) -> bool:
    if ref in (WORKFLOW_REF, f"refs/heads/{workflow_branch}"):
        return True
    return ref.startswith(_INTERNAL_REF_PREFIXES)


def _check_internal_refs(
    local_ref: str, remote_ref: str, workflow_branch: str
) -> None:
    for role, ref in (("Source", local_ref), ("Target", remote_ref)):
        if _is_internal_ref(ref, workflow_branch):
            raise WorkflowError(
                f"{role} ref {ref!r} is an internal workflow or archive ref "
                "and cannot be pushed to a public remote."
            )


def _archive_tag_object(root: Path, oid: str) -> bool:
    """Inspect the original object and nested tags for the archive marker."""
    seen: set[str] = set()
    while _object_type(root, oid) == "tag":
        if oid in seen:
            raise WorkflowError(
                "Annotated tag chain contains a cycle; cannot verify archive "
                "identity."
            )
        seen.add(oid)
        raw = _run_git(root, ["cat-file", "tag", oid]) or b""
        headers, separator, message = raw.partition(b"\n\n")
        if not separator:
            raise WorkflowError(
                "Annotated tag object is malformed; cannot verify archive "
                "identity."
            )
        try:
            marker, _ = json.JSONDecoder().raw_decode(
                _text(message).lstrip()
            )
        except (ValueError, RecursionError):
            if _ARCHIVE_MARKER.search(message):
                return True
            marker = None
        if (
            isinstance(marker, dict)
            and marker.get("kind") == "rtree.branch-archive"
        ):
            return True
        target = headers.split(b"\n", 1)[0].removeprefix(b"object ")
        if not _OID_BYTES.fullmatch(target):
            raise WorkflowError(
                "Annotated tag target is invalid; cannot verify archive "
                "identity."
            )
        oid = target.decode("ascii")
    return False


def _public_branch_baseline(
    root: Path, remote_name: str, manifest: dict[str, object]
) -> str | None:
    publish_branch = _manifest_setting(
        manifest, "publish_branch", DEFAULT_PUBLISH_BRANCH
    )
    for candidate in (
        f"refs/remotes/{remote_name}/{publish_branch}",
        f"refs/heads/{publish_branch}",
    ):
        tip = _resolve_commit(root, candidate)
        if tip is not None:
            return tip
    return None


def _checked_baseline(
    root: Path, manifest: dict[str, object], tip: str
) -> str | None:
    return checked_history_baseline(
        manifest,
        tip,
        object_type=lambda oid: _object_type(root, oid),
        is_ancestor=lambda base, descendant: _is_ancestor(
            root, base, descendant
        ),
    )


def _history(root: Path, tip: str, *excluded: str | None) -> list[str]:
    revisions = [f"^{oid}" for oid in excluded if oid is not None]
    raw = _run_git(root, ["rev-list", tip, *revisions])
    return _text(raw).splitlines()


def _audit_commit(
    root: Path,
    manifest: dict[str, object],
    commit: str,
    exempt: bool,
    checked: set[tuple[str, bool]],
) -> None:
    if (commit, False) in checked or (commit, exempt) in checked:
        return
    _audit_tree(
        root,
        manifest,
        commit,
        historical_exemption=exempt,
    )
    checked.add((commit, exempt))


def _audit_reference(
    root: Path,
    manifest: dict[str, object],
    tip: str,
    *,
    remote_base: str | None,
    public_base: str | None,
    checked: set[tuple[str, bool]],
) -> None:
    """Audit tip and its history for a push to a public remote."""
    baseline = _checked_baseline(root, manifest, tip)
    if remote_base is not None and not _is_ancestor(root, remote_base, tip):
        remote_base = None
    exclusions = [
        oid for oid in (baseline, remote_base, public_base) if oid is not None
    ]
    full_commits: set[str] | None = None
    if exclusions:
        full_commits = set(_history(root, tip, *exclusions))
    _audit_commit(root, manifest, tip, False, checked)
    for commit in _history(root, tip):
        if commit == tip:
            continue
        exempt = full_commits is not None and commit not in full_commits
        _audit_commit(root, manifest, commit, exempt, checked)


def _push(root: Path, remote_name: str, remote_url: str) -> None:
    """Audit ref updates on pre-push stdin against the public remote policy."""
    if _is_private_backup_remote(root, remote_name, remote_url):
        return
    updates = _read_push_updates(sys.stdin.read())
    pending = [update for update in updates if not _zero_oid(update[1])]
    if not pending:
        return
    _require_complete_history(root)
    manifest = _read_workflow_manifest(root)
    workflow_branch = _manifest_setting(manifest, "branch", WORKFLOW_BRANCH)
    checked: set[tuple[str, bool]] = set()
    for local_ref, local_oid, remote_ref, remote_oid in pending:
        _check_internal_refs(local_ref, remote_ref, workflow_branch)
        if _archive_tag_object(root, local_oid):
            raise WorkflowError(
                f"Ref {local_ref!r} points to an rtree branch-archive tag "
                "object; internal archive tags cannot be pushed to a public "
                "remote."
            )
        tip = _resolve_commit(root, local_oid)
        if tip is None:
            raise WorkflowError(
                f"Ref {local_ref!r} does not point to an auditable commit."
            )
        remote_base: str | None = None
        public_base: str | None = None
        if _zero_oid(remote_oid):
            public_base = _public_branch_baseline(root, remote_name, manifest)
        else:
            remote_base = _resolve_commit(root, remote_oid)
        _audit_reference(
            root,
            manifest,
            tip,
            remote_base=remote_base,
            public_base=public_base,
            checked=checked,
        )


def _current_branch(root: Path) -> str | None:
    raw = _run_git(
        root,
        ["symbolic-ref", "--quiet", "--short", "HEAD"],
        missing_ok=True,
    )
    if raw is None:
        return None
    name = _text(raw).strip()
    return name or None


def _is_protected_branch(branch: str, publish_branch: str) -> bool:
    return (
        branch == publish_branch
        or branch in _PROTECTED_BRANCH_NAMES
        or branch.startswith("release")
    )


def _resolve_merge_sources(root: Path) -> list[str]:
    """Return the commits being merged into HEAD for pre-merge-commit."""
    merge_head = _git_path(root, "MERGE_HEAD")
    sources: list[str] = []
    if merge_head.is_file():
        try:
            lines = merge_head.read_text(
                encoding="utf-8", errors="replace"
            ).splitlines()
        except OSError as exc:
            raise WorkflowError(f"Cannot read MERGE_HEAD: {exc}") from None
        for line in lines:
            oid = line.strip()
            if not oid:
                continue
            if not _OID.fullmatch(oid):
                raise WorkflowError(
                    "MERGE_HEAD contains an invalid commit ID."
                )
            tip = _resolve_commit(root, oid)
            if tip is None:
                raise WorkflowError(
                    f"Cannot resolve the merge source commit {oid}."
                )
            sources.append(tip)
        return list(dict.fromkeys(sources))
    action = os.environ.get("GIT_REFLOG_ACTION", "")
    if action.startswith("merge "):
        for word in action[len("merge "):].split():
            if word.startswith("-"):
                continue
            tip = _resolve_commit(root, word)
            if tip is not None:
                sources.append(tip)
    elif action == "pull" or action.startswith("pull "):
        fetch_head = _git_path(root, "FETCH_HEAD")
        if fetch_head.is_file():
            try:
                fetch_lines = fetch_head.read_text(
                    encoding="utf-8", errors="replace"
                ).splitlines()
            except OSError as exc:
                raise WorkflowError(
                    f"Cannot read FETCH_HEAD: {exc}"
                ) from None
            for line in fetch_lines:
                fields = line.split("\t")
                if len(fields) != 3 or fields[1]:
                    continue
                oid = fields[0]
                if not _OID.fullmatch(oid):
                    continue
                tip = _resolve_commit(root, oid)
                if tip is not None:
                    sources.append(tip)
    if not sources and action:
        raise WorkflowError(
            "Cannot determine the merge source; merge aborted."
        )
    return list(dict.fromkeys(sources))


def _merge(root: Path) -> None:
    """Block merges of workflow metadata into the protected publish branch."""
    branch = _current_branch(root)
    if branch is None:
        return
    manifest = _read_workflow_manifest(root)
    publish_branch = _manifest_setting(
        manifest, "publish_branch", DEFAULT_PUBLISH_BRANCH
    )
    if not _is_protected_branch(branch, publish_branch):
        return
    workflow_names = list(
        dict.fromkeys(
            (
                WORKFLOW_BRANCH,
                _manifest_setting(manifest, "branch", WORKFLOW_BRANCH),
            )
        )
    )
    workflow_tips: set[str] = set()
    for name in workflow_names:
        tip = _resolve_commit(root, f"refs/heads/{name}")
        if tip is not None:
            workflow_tips.add(tip)
    for source in _resolve_merge_sources(root):
        if source in workflow_tips:
            raise WorkflowError(
                f"Refusing to merge the development trunk {WORKFLOW_BRANCH!r} "
                f"into protected publish branch {branch!r}. Use 'rtree "
                "publish' to create clean public commits instead."
            )
        if _tree_has_rtree_metadata(root, source):
            raise WorkflowError(
                f"Refusing to merge commit {source[:12]} into protected "
                f"publish branch {branch!r}: the merge source tree contains "
                ".rtree/ workflow metadata."
            )
    _audit_staged_tree(root, manifest, f"Staged merge into {branch!r}")


def _report_failure(
    operation: str, remote_name: str, error: BaseException
) -> None:
    if operation == "pre-merge-commit":
        print(f"Merge blocked: {error}", file=sys.stderr)
        print(
            "To update the public branch with clean commits, run: rtree "
            "publish",
            file=sys.stderr,
        )
        return
    print(f"Push blocked: {error}", file=sys.stderr)
    print(
        f"If '{remote_name}' is a private backup remote, run: "
        f"git config --local --add {PRIVATE_BACKUP_REMOTE_CONFIG} "
        f"{remote_name}",
        file=sys.stderr,
    )
    print(
        "To publish cleanly to a public remote, run: "
        f"rtree publish && rtree push {remote_name}",
        file=sys.stderr,
    )


def main(argv: list[str] | None = None) -> int:
    """Run the local pre-push or pre-merge-commit policy gate."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv[:2] == ["pre-push", "--"]:
        del raw_argv[1]
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="operation", required=True)
    subcommands.add_parser(
        "pre-merge-commit",
        help="block merging workflow metadata into the publish branch.",
    )
    push_parser = subcommands.add_parser(
        "pre-push",
        help="block accidental pushes of workflow metadata to public remotes.",
    )
    push_parser.add_argument("remote_name", help="remote name being pushed to")
    push_parser.add_argument("remote_url", help="remote URL being pushed to")
    args = parser.parse_args(raw_argv)
    try:
        if args.operation == "pre-merge-commit":
            _merge(Path.cwd())
        else:
            _push(Path.cwd(), args.remote_name, args.remote_url)
    except (OSError, UnicodeError, WorkflowError) as exc:
        _report_failure(args.operation, getattr(args, "remote_name", ""), exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
