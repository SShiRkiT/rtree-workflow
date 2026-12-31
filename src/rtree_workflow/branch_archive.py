"""Minimal branch closing (merged / abandoned) via atomic ref transactions."""

from __future__ import annotations

from pathlib import Path

from .git_ops import (
    assert_git_root,
    committed_manifest,
    git,
    git_result,
    is_ancestor,
    merge_base,
    ref_transaction,
    resolve_commit,
    validate_branch_name,
)
from .models import DEFAULT_PUBLISH_BRANCH, WORKFLOW_BRANCH, WORKFLOW_REF, WorkflowError


def _protected_branches(root: Path) -> set[str]:
    protected = {WORKFLOW_BRANCH, "main", "master"}
    workflow_oid = resolve_commit(root, WORKFLOW_REF)
    manifest = committed_manifest(root, workflow_oid) if workflow_oid else None
    branch = (manifest or {}).get("publish_branch", DEFAULT_PUBLISH_BRANCH)
    if isinstance(branch, str) and branch:
        protected.add(branch)
    return protected


def _checked_out_refs(root: Path) -> set[str]:
    out = git(root, "worktree", "list", "--porcelain").decode(
        "utf-8", errors="replace"
    )
    return {
        line[len("branch "):].strip()
        for line in out.splitlines() if line.startswith("branch ")
    }


def _tagger_ident(root: Path) -> str:
    result = git_result(root, "var", "GIT_COMMITTER_IDENT")
    if result.returncode == 0:
        return result.stdout.decode("utf-8").strip()
    return "R-Tree Workflow <rtree-workflow@localhost>"


def _create_annotated_tag_object(
    root: Path, tag_name: str, tip: str, fields: dict[str, str],
) -> str:
    ident = _tagger_ident(root)
    header = (
        f"object {tip}\ntype commit\ntag {tag_name}\ntagger {ident}\n\n"
    )
    body = "".join(f"{key}: {value}\n" for key, value in fields.items())
    return git(
        root, "hash-object", "-t", "tag", "-w", "--stdin",
        data=(header + body).encode("utf-8"),
    ).decode("ascii").strip()


def close_branch(
    root: Path | str,
    branch: str,
    *,
    mode: str,
    reason: str | None = None,
    keep_tag: bool = False,
    yes: bool = False,
    dry_run: bool = False,
) -> dict[str, object]:
    """Close a merged or abandoned branch with an atomic ref transaction."""
    result: dict[str, object] = {
        "ok": False, "mode": mode, "branch": branch, "dry_run": dry_run,
        "executed": False, "deleted": False, "needs_confirmation": False,
    }
    try:
        root = Path(root).resolve()
        assert_git_root(root)
        if mode not in ("merged", "abandoned"):
            raise WorkflowError("mode must be 'merged' or 'abandoned'.")
        branch = validate_branch_name(branch)
        if branch in _protected_branches(root):
            raise WorkflowError(f"Refusing to close protected branch {branch!r}.")
        ref = f"refs/heads/{branch}"
        tip = resolve_commit(root, ref)
        if tip is None:
            raise WorkflowError(f"Branch not found: {branch!r}.")
        if git_result(root, "symbolic-ref", "--quiet", ref).returncode == 0:
            raise WorkflowError(f"Refusing to close symbolic branch ref {ref}.")
        if ref in _checked_out_refs(root):
            raise WorkflowError(f"Branch {branch!r} is checked out in a worktree.")
        workflow_oid = resolve_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            raise WorkflowError(f"Missing {WORKFLOW_REF}.")
        merged = is_ancestor(root, tip, workflow_oid)
        result.update(tip=tip, merged=merged)
        commands: list[str] = []
        if mode == "merged":
            if not merged:
                raise WorkflowError(
                    f"Branch {branch!r} is not merged into {WORKFLOW_BRANCH}; "
                    "use --mode abandoned with a reason."
                )
            tag_ref = f"refs/tags/archive/{branch}" if keep_tag else None
            result["tag"] = tag_ref
            if tag_ref:
                existing = git_result(
                    root, "rev-parse", "--verify", "--quiet", tag_ref,
                )
                if existing.returncode == 0:
                    raise WorkflowError(f"Tag already exists: {tag_ref}")
                commands.append(f"create {tag_ref} {tip}")
            commands.append(f"delete {ref} {tip}")
        else:
            clean_reason = (reason or "").strip()
            if not clean_reason:
                raise WorkflowError("--mode abandoned requires a non-empty reason.")
            if merged:
                raise WorkflowError(
                    f"Branch {branch!r} is already merged into {WORKFLOW_BRANCH}; "
                    "use --mode merged instead."
                )
            base = merge_base(root, tip, workflow_oid)
            base_tag = f"archive/abandoned/{branch}"
            tag_ref = f"refs/tags/{base_tag}"
            existing = git_result(root, "rev-parse", "--verify", "--quiet", tag_ref)
            if existing.returncode == 0:
                tag_ref = f"refs/tags/{base_tag}-{tip[:7]}"
                if git_result(root, "rev-parse", "--verify", "--quiet", tag_ref).returncode == 0:
                    tag_ref = f"refs/tags/{base_tag}-{tip[:12]}"
            result["tag"] = tag_ref
            result.update(reason=clean_reason, base=base)
            if not dry_run and not yes:
                result.update(ok=False, needs_confirmation=True)
                return result
            tag_oid = _create_annotated_tag_object(
                root, tag_ref.removeprefix("refs/tags/"), tip,
                {"Branch": branch, "Reason": clean_reason,
                 "Date": _utc_now(), "Base": base or "", "Tip": tip},
            )
            commands.append(f"create {tag_ref} {tag_oid}")
            commands.append(f"delete {ref} {tip}")
        result["planned_commands"] = commands
        if dry_run:
            result.update(ok=True, needs_confirmation=(mode == "abandoned"))
            return result
        ref_transaction(root, commands)
        result.update(ok=True, executed=True, deleted=True, needs_confirmation=False)
        return result
    except WorkflowError as exc:
        result["error"] = str(exc)
        return result


def _utc_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


__all__ = ["close_branch"]
