"""Unified branch closing with atomic archive tag handling."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, cast

from .models import (
    ARCHIVE_TAG_PREFIX,
    DEFAULT_PUBLISH_BRANCH,
    MANIFEST_PATH,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    Manifest,
    ManifestData,
    WorkflowError,
)

_ARCHIVE_TAG_ROOT = f"refs/tags/{ARCHIVE_TAG_PREFIX}"
_ABANDONED_PREFIX = f"{_ARCHIVE_TAG_ROOT}abandoned/"
_ARCHIVE_KIND = "rtree.branch-archive"
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")
_OID_PATTERN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_TAG_HEADER_FIELDS = frozenset({"object", "type", "tag", "tagger"})
_FIELDS = frozenset({
    "kind",
    "schema_version",
    "status",
    "branch",
    "tip_oid",
    "base_oid",
    "workflow_oid",
    "reason",
    "superseded_by",
    "created_at",
    "plan_fingerprint",
})


def _run_git(
    root: Path,
    *args: str,
    data: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run Git in root, binding stdin to DEVNULL for no-input commands."""
    command = ["git", "-C", str(root), *args]
    try:
        if data is None:
            return subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
        with subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as process:
            stdout, stderr = process.communicate(data)
        return subprocess.CompletedProcess(
            command, process.returncode, stdout, stderr,
        )
    except OSError as exc:
        raise WorkflowError(f"Failed to run Git: {exc}") from exc


def _raise_git_error(result: subprocess.CompletedProcess[bytes]) -> None:
    detail = result.stderr.decode("utf-8", errors="replace").strip()
    raise WorkflowError(
        detail or f"Git exited with status {result.returncode}."
    )


def _git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    """Run Git in root and return stdout, raising on failure."""
    result = _run_git(root, *args, data=data)
    if result.returncode:
        _raise_git_error(result)
    return result.stdout


def _git_text(root: Path, *args: str) -> str:
    return _git(root, *args).decode("utf-8", errors="replace").rstrip("\r\n")


def _assert_git_root(root: Path) -> None:
    """Require root to be the top-level worktree of a Git repository."""
    result = _run_git(root, "rev-parse", "--show-toplevel")
    if result.returncode:
        _raise_git_error(result)
    top = Path(
        result.stdout.decode("utf-8", errors="replace").rstrip("\r\n")
    ).resolve()
    if top != root:
        raise WorkflowError(f"Target is not a Git worktree root: {root}.")


def _manifest_publish_branch(root: Path) -> str:
    """Read publish_branch from the manifest with tolerant fallback."""
    path = root / MANIFEST_PATH
    try:
        if not path.is_file():
            return DEFAULT_PUBLISH_BRANCH
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return DEFAULT_PUBLISH_BRANCH
    if not isinstance(raw, dict):
        return DEFAULT_PUBLISH_BRANCH
    try:
        publish: object = Manifest.from_dict(
            cast(ManifestData, raw)
        ).publish_branch
    except (TypeError, ValueError, AttributeError, RecursionError):
        publish = raw.get("publish_branch")
    if not isinstance(publish, str) or not publish.strip():
        return DEFAULT_PUBLISH_BRANCH
    return publish.strip()


def _protected_branches(root: Path) -> set[str]:
    """Return the core branches that close_branch must never remove."""
    return {
        WORKFLOW_BRANCH,
        DEFAULT_PUBLISH_BRANCH,
        "master",
        _manifest_publish_branch(root),
    }


def _validate_branch_name(root: Path, branch: str) -> str:
    """Validate a local branch name and return its full refs/heads ref."""
    if (
        not isinstance(branch, str)
        or not branch
        or "\x00" in branch
        or branch == "@"
        or branch.startswith("-")
        or branch.startswith("/")
        or branch.endswith("/")
    ):
        raise WorkflowError(f"Invalid branch name: {branch!r}.")
    ref = f"refs/heads/{branch}"
    if _run_git(root, "check-ref-format", ref).returncode:
        raise WorkflowError(f"Invalid branch name: {branch!r}.")
    return ref


def _is_symbolic_ref(root: Path, ref: str) -> bool:
    result = _run_git(root, "symbolic-ref", "--quiet", "--no-recurse", ref)
    if result.returncode == 1:
        return False
    if result.returncode:
        _raise_git_error(result)
    return True


def _ref_oid(root: Path, ref: str) -> str | None:
    """Return the object ID of a direct ref, or None when it is missing."""
    if _is_symbolic_ref(root, ref):
        raise WorkflowError(f"Refusing to trust symbolic ref: {ref}.")
    result = _run_git(
        root,
        "rev-parse",
        "--verify",
        "--quiet",
        "--end-of-options",
        ref,
    )
    if result.returncode == 1:
        return None
    if result.returncode:
        _raise_git_error(result)
    return result.stdout.decode("ascii").strip()


def _commit_ref(root: Path, ref: str) -> str | None:
    oid = _ref_oid(root, ref)
    if oid is not None and _git_text(root, "cat-file", "-t", oid) != "commit":
        raise WorkflowError(f"Ref does not point directly to a commit: {ref}.")
    return oid


def _resolve_commit(root: Path, rev: str) -> str | None:
    if not rev:
        return None
    result = _run_git(
        root,
        "rev-parse",
        "--verify",
        "--quiet",
        "--end-of-options",
        f"{rev}^{{commit}}",
    )
    if result.returncode == 1:
        return None
    if result.returncode:
        _raise_git_error(result)
    return result.stdout.decode("ascii").strip()


def _is_ancestor(root: Path, ancestor: str, descendant: str) -> bool:
    """Return True when ancestor is reachable from descendant."""
    result = _run_git(
        root, "merge-base", "--is-ancestor", ancestor, descendant,
    )
    if result.returncode == 1:
        return False
    if result.returncode:
        _raise_git_error(result)
    return True


def _merge_base(root: Path, tip: str, workflow: str) -> str:
    """Return the single common ancestor of tip and workflow."""
    result = _run_git(root, "merge-base", "--all", tip, workflow)
    if result.returncode == 1:
        raise WorkflowError(
            f"Branch tip {tip} and {WORKFLOW_REF} have no common ancestor."
        )
    if result.returncode:
        _raise_git_error(result)
    bases = result.stdout.decode("ascii").splitlines()
    if not bases:
        raise WorkflowError(
            f"Branch tip {tip} and {WORKFLOW_REF} have no common ancestor."
        )
    if len(bases) != 1:
        raise WorkflowError(
            f"Branch tip {tip} and {WORKFLOW_REF} have multiple merge bases; "
            "cannot archive safely."
        )
    return bases[0]


def _check_not_checked_out(root: Path, ref: str) -> None:
    """Reject refs currently checked out in any registered worktree."""
    fields = _git(root, "worktree", "list", "--porcelain", "-z").split(b"\0")
    if f"branch {ref}".encode("utf-8") in fields:
        raise WorkflowError(
            f"Ref {ref} is checked out in a worktree (including stale "
            "registrations); refusing to close it."
        )


def _normalize_reason(value: object) -> str:
    """Return a stripped non-empty abandonment reason."""
    if not isinstance(value, str) or not value.strip():
        raise WorkflowError(
            "reason is required for mode=abandoned and must be a non-empty "
            "string."
        )
    return value.strip()


def _normalize_superseded(value: object) -> str | None:
    """Normalize the optional superseded_by label to a stripped string."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise WorkflowError("superseded_by must be a string or null.")
    stripped = value.strip()
    return stripped or None


def _unique_commits(root: Path, tip: str, workflow: str) -> list[str]:
    """Return commits reachable from tip but not from workflow."""
    output = _git_text(
        root,
        "rev-list",
        "--reverse",
        "--topo-order",
        tip,
        f"^{workflow}",
        "--",
    )
    return [line for line in output.splitlines() if line]


def _name_status(data: bytes) -> list[dict[str, str]]:
    """Parse Git NUL-delimited name-status output with rename pairs."""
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
            "Git returned incomplete name-status output."
        ) from exc
    return changes


def _abandoned_summary(
    root: Path,
    tip: str,
    workflow: str,
    base: str,
) -> dict[str, object]:
    commits = _unique_commits(root, tip, workflow)
    changes = _name_status(
        _git(
            root,
            "diff",
            "--name-status",
            "-z",
            "--find-renames",
            "--no-ext-diff",
            "--no-textconv",
            base,
            tip,
            "--",
        )
    )
    return {
        "unique_commit_count": len(commits),
        "unique_commits": commits,
        "changed_files": changes,
    }


def _plan_fingerprint(
    branch: str,
    tip: str,
    workflow: str,
    reason: str,
    superseded_by: str | None,
) -> str:
    """Compute the confirmation token binding one abandonment plan."""
    bound = {
        "branch": branch,
        "tip_oid": tip,
        "workflow_oid": workflow,
        "reason": reason,
        "superseded_by": superseded_by,
    }
    payload = json.dumps(
        bound, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _ref_transaction(root: Path, commands: list[str]) -> None:
    """Apply update-ref commands as one atomic transaction."""
    actions = ["start"]
    for command in commands:
        actions.extend(("option no-deref", command))
    actions.extend(("prepare", "commit", ""))
    payload = "\n".join(actions).encode("utf-8")
    _git(root, "update-ref", "--stdin", data=payload)


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise WorkflowError(f"Duplicate field in archive JSON: {key!r}.")
        value[key] = item
    return value


def _is_abandoned_archive_ref(ref: str) -> bool:
    """Return True when ref uses the reserved abandoned archive shape."""
    if not ref.startswith(_ABANDONED_PREFIX):
        return False
    suffix = ref.removeprefix(_ABANDONED_PREFIX)
    branch, slash, tip = suffix.rpartition("/")
    return (
        bool(slash)
        and bool(branch)
        and _OID_PATTERN.fullmatch(tip) is not None
    )


def _tag_record(root: Path, ref: str, oid: str) -> dict[str, object]:
    """Validate one abandoned archive tag and return its parsed record."""
    if not _is_abandoned_archive_ref(ref):
        raise WorkflowError(f"Invalid abandoned archive ref name: {ref}.")
    if _is_symbolic_ref(root, ref):
        raise WorkflowError(f"Archive ref must not be symbolic: {ref}.")
    if _git_text(root, "cat-file", "-t", oid) != "tag":
        raise WorkflowError(
            f"Abandoned archive must be an annotated tag: {ref}."
        )
    data = _git(root, "cat-file", "tag", oid)
    header, separator, body = data.partition(b"\n\n")
    if not separator:
        raise WorkflowError(
            f"Archive tag is missing its annotation body: {ref}."
        )
    headers: dict[str, str] = {}
    try:
        header_text = header.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WorkflowError(
            f"Archive tag header is not valid UTF-8: {ref}."
        ) from exc
    for line in header_text.splitlines():
        key, space, value = line.partition(" ")
        if not space or key in headers:
            raise WorkflowError(f"Archive tag header field is invalid: {ref}.")
        headers[key] = value
    if set(headers) != _TAG_HEADER_FIELDS:
        raise WorkflowError(
            f"Archive tag header fields are incomplete: {ref}."
        )
    if headers["type"] != "commit" or headers["tag"] != ref.removeprefix(
        "refs/tags/"
    ):
        raise WorkflowError(
            f"Archive tag target type or name does not match ref: {ref}."
        )
    try:
        metadata = json.loads(
            body.decode("utf-8"), object_pairs_hook=_json_object,
        )
    except UnicodeDecodeError as exc:
        raise WorkflowError(
            f"Archive tag JSON payload is not UTF-8: {ref}."
        ) from exc
    except (ValueError, RecursionError) as exc:
        raise WorkflowError(
            f"Archive tag JSON payload is invalid: {ref}."
        ) from exc
    if not isinstance(metadata, dict) or set(metadata) != _FIELDS:
        raise WorkflowError(
            "Archive JSON fields do not match the schema_version=1 contract."
        )
    if (
        metadata["kind"] != _ARCHIVE_KIND
        or type(metadata["schema_version"]) is not int
        or metadata["schema_version"] != 1
        or metadata["status"] != "abandoned"
    ):
        raise WorkflowError(
            "Archive JSON identity, version, or status is invalid."
        )
    suffix = ref.removeprefix(_ABANDONED_PREFIX)
    branch, slash, tip = suffix.rpartition("/")
    if not slash:
        raise WorkflowError(f"Invalid abandoned archive ref name: {ref}.")
    _validate_branch_name(root, branch)
    if metadata["branch"] != branch or metadata["tip_oid"] != tip:
        raise WorkflowError(
            "Archive JSON branch or tip does not match the ref name."
        )
    if headers["object"] != tip:
        raise WorkflowError(
            "Archive tag does not point directly to the recorded tip."
        )
    for field in ("tip_oid", "base_oid", "workflow_oid"):
        value = metadata[field]
        if (
            not isinstance(value, str)
            or _OID_PATTERN.fullmatch(value) is None
            or _resolve_commit(root, value) != value
            or _git_text(root, "cat-file", "-t", value) != "commit"
        ):
            raise WorkflowError(
                f"Archive field {field} is not a full commit OID."
            )
    reason = metadata["reason"]
    if (
        not isinstance(reason, str)
        or not reason.strip()
        or reason != reason.strip()
    ):
        raise WorkflowError("Archive reason is missing or not normalized.")
    superseded = metadata["superseded_by"]
    if superseded is not None and (
        not isinstance(superseded, str)
        or _normalize_superseded(superseded) != superseded
    ):
        raise WorkflowError(
            "Archive superseded_by is not normalized."
        )
    fingerprint = metadata["plan_fingerprint"]
    if (
        not isinstance(fingerprint, str)
        or _FINGERPRINT.fullmatch(fingerprint) is None
    ):
        raise WorkflowError("Archive plan fingerprint is invalid.")
    created = metadata["created_at"]
    if not isinstance(created, str):
        raise WorkflowError("Archive creation timestamp is invalid.")
    try:
        timestamp = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError as exc:
        raise WorkflowError(
            f"Archive creation timestamp is invalid: {created!r}."
        ) from exc
    if timestamp.utcoffset() != timezone.utc.utcoffset(timestamp):
        raise WorkflowError(
            "Archive creation timestamp must use UTC."
        )
    workflow_oid = cast(str, metadata["workflow_oid"])
    base = _merge_base(root, tip, workflow_oid)
    if base != metadata["base_oid"]:
        raise WorkflowError(
            "Archived common ancestor does not match the recorded base_oid."
        )
    if _is_ancestor(root, tip, workflow_oid):
        raise WorkflowError(
            "Archived tip is already in the recorded workflow history; "
            "not an unmerged branch."
        )
    return {
        **metadata,
        "archive_ref": ref,
        "archive_oid": oid,
        "format": "annotated",
    }


def _identity_config(root: Path) -> list[str]:
    for kind in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if _run_git(root, "var", kind).returncode:
            return [
                "-c",
                "user.name=R-Tree Workflow",
                "-c",
                "user.email=rtree-workflow@localhost",
            ]
    return []


def _create_tag(
    root: Path,
    plan: dict[str, object],
) -> tuple[str, dict[str, object]]:
    """Create and self-check the annotated abandoned archive tag object."""
    metadata: dict[str, object] = {
        "kind": _ARCHIVE_KIND,
        "schema_version": 1,
        "status": "abandoned",
        "branch": plan["branch"],
        "tip_oid": plan["tip_oid"],
        "base_oid": plan["base_oid"],
        "workflow_oid": plan["workflow_oid"],
        "reason": plan["reason"],
        "superseded_by": plan["superseded_by"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "plan_fingerprint": plan["confirm_token"],
    }
    identity = _git_text(
        root, *_identity_config(root), "var", "GIT_COMMITTER_IDENT",
    )
    tag_name = str(plan["archive_ref"]).removeprefix("refs/tags/")
    content = (
        f"object {plan['tip_oid']}\ntype commit\ntag {tag_name}\n"
        f"tagger {identity}\n\n"
        + json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        + "\n"
    ).encode("utf-8")
    oid = _git(root, "mktag", data=content).decode("ascii").strip()
    record = _tag_record(root, str(plan["archive_ref"]), oid)
    for key, value in metadata.items():
        if record.get(key) != value:
            raise WorkflowError(
                "Created archive tag metadata differs from the plan at "
                f"{key!r}."
            )
    return oid, record


def _abandoned_plan(
    root: Path,
    *,
    branch: str,
    tip: str,
    workflow: str,
    reason: str,
    superseded_by: str | None,
) -> dict[str, object]:
    if _is_ancestor(root, tip, workflow):
        raise WorkflowError(
            f"Branch {branch!r} is already merged into {WORKFLOW_BRANCH}; "
            "use mode=merged to close it."
        )
    superseded = _normalize_superseded(superseded_by)
    base = _merge_base(root, tip, workflow)
    summary = _abandoned_summary(root, tip, workflow, base)
    if not summary["unique_commit_count"]:
        raise WorkflowError(
            f"Branch {branch!r} has no unmerged commits relative to "
            f"{WORKFLOW_BRANCH}; use mode=merged to close it."
        )
    archive_ref = f"{_ABANDONED_PREFIX}{branch}/{tip}"
    if _ref_oid(root, archive_ref) is not None:
        raise WorkflowError(
            f"Archive tag already exists; refusing to overwrite: "
            f"{archive_ref}."
        )
    token = _plan_fingerprint(branch, tip, workflow, reason, superseded)
    return {
        "branch": branch,
        "mode": "abandoned",
        "tip_oid": tip,
        "base_oid": base,
        "workflow_oid": workflow,
        **summary,
        "archive_ref": archive_ref,
        "reason": reason,
        "superseded_by": superseded,
        "confirm_token": token,
    }


def _completed_abandoned_retry(
    root: Path,
    branch: str,
    reason: str,
    superseded_by: str | None,
    token: str,
) -> dict[str, object] | None:
    """Return a completed archive when retrying a closed branch by token."""
    prefix = f"{_ABANDONED_PREFIX}{branch}/"
    refs = _git_text(root, "for-each-ref", "--format=%(refname)", prefix)
    for ref in sorted(refs.splitlines()):
        if not ref:
            continue
        oid = _ref_oid(root, ref)
        if oid is None:
            continue
        try:
            record = _tag_record(root, ref, oid)
        except (OSError, ValueError, WorkflowError):
            continue
        if (
            record["branch"] != branch
            or record["plan_fingerprint"] != token
            or record["reason"] != reason
            or record["superseded_by"] != _normalize_superseded(superseded_by)
        ):
            continue
        workflow = str(record["workflow_oid"])
        summary = _abandoned_summary(
            root, str(record["tip_oid"]), workflow, str(record["base_oid"]),
        )
        return {
            **record,
            **summary,
            "mode": "abandoned",
            "ok": True,
            "dry_run": False,
            "executed": False,
            "already_completed": True,
            "needs_confirmation": False,
            "deleted": True,
            "confirm_token": token,
        }
    return None


def _close_merged(
    root: Path,
    *,
    branch: str,
    ref: str,
    tip: str,
    workflow: str,
    keep_tag: bool,
    dry_run: bool,
) -> dict[str, object]:
    if not _is_ancestor(root, tip, workflow):
        raise WorkflowError(
            f"Branch {branch!r} has commits not merged into "
            f"{WORKFLOW_BRANCH}; use mode=abandoned to archive and delete it."
        )
    tag_ref = f"{_ARCHIVE_TAG_ROOT}{branch}" if keep_tag else None
    if tag_ref is not None:
        if _is_symbolic_ref(root, tag_ref):
            raise WorkflowError(
                f"Refusing to overwrite symbolic archive tag: {tag_ref}."
            )
        if _ref_oid(root, tag_ref) is not None:
            raise WorkflowError(
                "Archive tag already exists; refusing to overwrite: "
                f"{tag_ref}."
            )
    payload: dict[str, object] = {
        "branch": branch,
        "mode": "merged",
        "tip_oid": tip,
        "workflow_oid": workflow,
        "tag": tag_ref,
        "keep_tag": keep_tag,
        "needs_confirmation": False,
    }
    if dry_run:
        return {
            **payload,
            "ok": True,
            "dry_run": True,
            "executed": False,
            "deleted": False,
        }
    commands = [f"verify {WORKFLOW_REF} {workflow}"]
    if tag_ref is not None:
        commands.append(f"create {tag_ref} {tip}")
    commands.append(f"delete {ref} {tip}")
    _ref_transaction(root, commands)
    if _ref_oid(root, ref) is not None:
        raise WorkflowError(
            "Close transaction committed but branch ref still exists: "
            f"{ref}."
        )
    if tag_ref is not None and _ref_oid(root, tag_ref) != tip:
        raise WorkflowError(
            "Close transaction committed but archive tag read-back differs: "
            f"{tag_ref}."
        )
    return {
        **payload,
        "ok": True,
        "dry_run": False,
        "executed": True,
        "deleted": True,
        "tag_oid": tip if tag_ref is not None else None,
    }


def _close_abandoned(
    root: Path,
    *,
    branch: str,
    ref: str,
    tip: str,
    workflow: str,
    reason: str,
    superseded_by: str | None,
    dry_run: bool,
    confirmed: bool,
    confirm_token: str | None,
    result: dict[str, object],
) -> dict[str, object]:
    plan = _abandoned_plan(
        root,
        branch=branch,
        tip=tip,
        workflow=workflow,
        reason=reason,
        superseded_by=superseded_by,
    )
    result.update(plan)
    if dry_run:
        result.update(
            ok=True,
            dry_run=True,
            executed=False,
            deleted=False,
            needs_confirmation=True,
        )
        return result
    if not confirmed:
        result.update(
            ok=False,
            dry_run=False,
            executed=False,
            deleted=False,
            needs_confirmation=True,
            message=(
                "Review the archive plan, then re-run with confirmed=True "
                "and the matching confirm_token to create the archive tag "
                "and delete the branch."
            ),
        )
        return result
    if (
        not isinstance(confirm_token, str)
        or _FINGERPRINT.fullmatch(confirm_token) is None
    ):
        raise WorkflowError(
            "confirmed=True requires the confirm_token returned by a dry_run "
            "preview."
        )
    if plan["confirm_token"] != confirm_token:
        raise WorkflowError(
            "confirm_token is expired or does not match the current close "
            "plan; run dry_run=True again to obtain a new token."
        )
    tag_oid, record = _create_tag(root, plan)
    _check_not_checked_out(root, ref)
    archive_ref = str(plan["archive_ref"])
    _ref_transaction(
        root,
        [
            f"verify {WORKFLOW_REF} {workflow}",
            f"create {archive_ref} {tag_oid}",
            f"delete {ref} {tip}",
        ],
    )
    if (
        _ref_oid(root, archive_ref) != tag_oid
        or _ref_oid(root, ref) is not None
    ):
        raise WorkflowError(
            "Close transaction committed, but reference read-back changed "
            f"unexpectedly; inspect {archive_ref}."
        )
    verified = _tag_record(root, archive_ref, tag_oid)
    if verified != record:
        raise WorkflowError(
            "Close transaction committed, but the archive tag read-back "
            "differs from the created object."
        )
    result.update(
        ok=True,
        dry_run=False,
        executed=True,
        deleted=True,
        needs_confirmation=False,
        already_completed=False,
        archive_oid=tag_oid,
    )
    return result


def close_branch(
    root: Path,
    *,
    branch: str,
    mode: Literal["merged", "abandoned"],
    reason: str | None = None,
    superseded_by: str | None = None,
    keep_tag: bool = False,
    dry_run: bool = False,
    confirmed: bool = False,
    confirm_token: str | None = None,
) -> dict[str, object]:
    """Close one local development branch as merged or abandoned.

    mode="merged" requires the branch tip to be an ancestor of
    refs/heads/rtree-workflow and deletes the branch in one atomic Git
    reference transaction. keep_tag=False (default) creates no tag;
    keep_tag=True creates refs/tags/archive/<branch> at the old tip in the
    same transaction and refuses to overwrite an existing tag.

    mode="abandoned" requires a non-empty reason and a confirm_token matching
    the live plan, obtained from a dry_run=True preview. It creates an
    annotated tag at refs/tags/archive/abandoned/<branch>/<tip_oid> with a
    JSON payload (kind rtree.branch-archive) and deletes the branch in one
    atomic transaction; failures leave the branch intact.

    Protected branches (rtree-workflow, the manifest publish_branch, main,
    and master), invalid or missing branches, symbolic refs, and branches
    checked out in any worktree are always rejected. Errors are returned as
    ok=False with an error message rather than raised.
    """
    result: dict[str, object] = {
        "ok": False,
        "mode": mode,
        "branch": branch,
        "dry_run": dry_run,
        "executed": False,
        "deleted": False,
    }
    try:
        root = Path(root).resolve()
        _assert_git_root(root)
        if mode not in ("merged", "abandoned"):
            raise WorkflowError("mode must be merged or abandoned.")
        for name, flag in (
            ("keep_tag", keep_tag),
            ("dry_run", dry_run),
            ("confirmed", confirmed),
        ):
            if type(flag) is not bool:
                raise WorkflowError(f"{name} must be a boolean.")
        ref = _validate_branch_name(root, branch)
        protected = sorted(_protected_branches(root))
        if branch in protected:
            raise WorkflowError(
                f"Refusing to close protected branch {branch!r}. Protected "
                "branches: " + ", ".join(protected) + "."
            )
        normalized_reason = ""
        if mode == "abandoned":
            normalized_reason = _normalize_reason(reason)
        workflow = _commit_ref(root, WORKFLOW_REF)
        if workflow is None:
            raise WorkflowError(
                f"Required workflow branch is missing: {WORKFLOW_REF}."
            )
        tip = _commit_ref(root, ref)
        if tip is None:
            if mode == "abandoned" and confirmed and not dry_run:
                if (
                    not isinstance(confirm_token, str)
                    or _FINGERPRINT.fullmatch(confirm_token) is None
                ):
                    raise WorkflowError(
                        "confirmed=True requires the confirm_token returned "
                        "by a dry_run preview."
                    )
                completed = _completed_abandoned_retry(
                    root,
                    branch,
                    normalized_reason,
                    superseded_by,
                    confirm_token,
                )
                if completed is not None:
                    return completed
            raise WorkflowError(f"Branch does not exist: {branch}.")
        _check_not_checked_out(root, ref)
        if mode == "merged":
            return _close_merged(
                root,
                branch=branch,
                ref=ref,
                tip=tip,
                workflow=workflow,
                keep_tag=keep_tag,
                dry_run=dry_run,
            )
        return _close_abandoned(
            root,
            branch=branch,
            ref=ref,
            tip=tip,
            workflow=workflow,
            reason=normalized_reason,
            superseded_by=superseded_by,
            dry_run=dry_run,
            confirmed=confirmed,
            confirm_token=confirm_token,
            result=result,
        )
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


def inspect_abandoned_archives(root: Path) -> dict[str, object]:
    """Validate existing refs/tags/archive/abandoned/* annotated tags.

    Returns a deterministic inventory with records, errors, warnings, and
    info lists. Each malformed archive produces its own error entry without
    raising; valid legacy and current branch names are accepted.
    """
    records: list[dict[str, object]] = []
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    try:
        root = Path(root).resolve()
        _assert_git_root(root)
        refs = _git_text(
            root, "for-each-ref", "--format=%(refname)", _ABANDONED_PREFIX,
        )
        for ref in sorted(refs.splitlines()):
            if not ref:
                continue
            try:
                oid = _ref_oid(root, ref)
                if oid is None:
                    raise WorkflowError(
                        "Archive ref disappeared during enumeration."
                    )
                records.append(_tag_record(root, ref, oid))
            except (OSError, ValueError, WorkflowError) as exc:
                errors.append(f"{ref}: {exc}")
    except (OSError, ValueError, WorkflowError) as exc:
        errors.append(str(exc))
    return {
        "records": records,
        "errors": errors,
        "warnings": warnings,
        "info": info,
    }


__all__ = ["close_branch", "inspect_abandoned_archives"]
