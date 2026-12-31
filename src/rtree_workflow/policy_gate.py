"""Lightweight Git hook gates reusing shared git_ops primitives."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from ._markdown import has_rtree_block
from .git_ops import (
    audit_commits,
    committed_manifest,
    git_result,
    is_ancestor,
    is_private_backup_remote,
    resolve_commit,
    run_git,
)
from .models import WORKFLOW_BRANCH, WORKFLOW_REF, WorkflowError

_ZERO_OID = re.compile(r"^0+$")
_PROTECTED_BASE = frozenset({"main", "master"})


def _repo_root() -> Path:
    result = run_git(Path.cwd(), ["rev-parse", "--show-toplevel"])
    if result.returncode:
        raise WorkflowError("Hook must run inside a Git worktree.")
    return Path(result.stdout.decode("utf-8").strip()).resolve()


def _publish_branch(root: Path) -> str:
    workflow = resolve_commit(root, WORKFLOW_REF)
    manifest = committed_manifest(root, workflow) if workflow else None
    branch = (manifest or {}).get("publish_branch", "main")
    return branch if isinstance(branch, str) and branch else "main"


def _audit_push_commits(root: Path, local_oid: str, remote_oid: str, remote: str) -> list[str]:
    """Return error strings for commits being pushed to a public remote."""
    errors: list[str] = []
    workflow_oid = resolve_commit(root, WORKFLOW_REF)
    if workflow_oid and is_ancestor(root, workflow_oid, local_oid):
        errors.append(
            f"{local_oid[:12]} descends from {WORKFLOW_BRANCH}; push to the "
            "publish branch instead or use rtree push."
        )
    if not _ZERO_OID.match(remote_oid):
        result = git_result(root, "rev-list", local_oid, "--not", remote_oid)
        commits = result.stdout.decode("ascii").split() if result.returncode == 0 else [local_oid]
    else:
        has_remote = git_result(root, "config", "--get", f"remote.{remote}.url").returncode == 0
        result = (
            git_result(root, "rev-list", local_oid, "--not", f"--remotes={remote}")
            if has_remote else None
        )
        commits = result.stdout.decode("ascii").split() if result and result.returncode == 0 else [local_oid]
    violations = audit_commits(root, commits)
    if violations:
        detail = "; ".join(v["reason"] for v in violations[:5])
        errors.append(f"Push introduces workflow metadata: {detail}")
    return errors


def pre_push(argv: list[str], stdin_text: str) -> int:
    """Gate git push stdin ref pairs."""
    args = [a for a in argv if a != "--"]
    remote = args[0] if args else "origin"
    url = args[1] if len(args) > 1 else ""
    root = _repo_root()
    if is_private_backup_remote(root, remote) or (
        url and is_private_backup_remote(root, url)
    ):
        return 0
    errors: list[str] = []
    lines = [line.strip() for line in stdin_text.splitlines() if line.strip()]
    if not lines and len(args) >= 2 and not _ZERO_OID.match(args[1]):
        lines = [f"refs/heads/{remote} {args[1]} {remote} 0" + "0" * 39]
    for line in lines:
        parts = line.split()
        if len(parts) < 4:
            continue
        local_ref, local_oid, remote_ref, remote_oid = parts[:4]
        if _ZERO_OID.match(local_oid):
            continue
        if (
            local_ref == WORKFLOW_REF or remote_ref == WORKFLOW_REF
            or local_ref == f"refs/heads/{WORKFLOW_BRANCH}"
            or remote_ref.startswith("refs/tags/archive/")
            or local_ref.startswith("refs/tags/archive/")
        ):
            errors.append(
                f"Refusing to push internal ref {local_ref} -> {remote_ref} "
                f"to public remote '{remote}'."
            )
            continue
        errors.extend(_audit_push_commits(root, local_oid, remote_oid, remote))
    for error in dict.fromkeys(errors):
        print(f"rtree pre-push: {error}", file=sys.stderr)
    return 1 if errors else 0


def _is_protected_branch(branch: str, publish_branch: str) -> bool:
    return (
        branch in _PROTECTED_BASE
        or branch == publish_branch
        or branch.startswith("release/")
        and len(branch) > len("release/")
        and "/" not in branch[len("release/"):]
    )


def pre_merge_commit(argv: list[str]) -> int:
    """Gate merges into publish, main, master, or exact release/* branches."""
    root = _repo_root()
    result = git_result(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if result.returncode != 0:
        return 0
    branch = result.stdout.decode("utf-8").strip()
    publish_branch = _publish_branch(root)
    if not _is_protected_branch(branch, publish_branch):
        return 0
    errors: list[str] = []
    merge_heads: list[str] = []
    head_result = git_result(root, "rev-parse", "--verify", "--quiet", "MERGE_HEAD")
    if head_result.returncode == 0:
        merge_heads.extend(head_result.stdout.decode("ascii").split())
    merge_heads.extend(
        oid for arg in argv
        if (oid := resolve_commit(root, arg)) and oid not in merge_heads
    )
    workflow_oid = resolve_commit(root, WORKFLOW_REF)
    for head in merge_heads:
        if workflow_oid and head == workflow_oid:
            errors.append(f"Merging {WORKFLOW_BRANCH} into {branch!r} is forbidden.")
            break
    staged = git_result(
        root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z",
    )
    if staged.returncode == 0:
        staged_paths = [p for p in staged.stdout.decode("utf-8", errors="replace").split("\0") if p]
        if any(p == ".rtree" or p.startswith(".rtree/") for p in staged_paths):
            errors.append(f"Staging .rtree/ paths into protected branch {branch!r} is forbidden.")
        if "AGENTS.md" in staged_paths:
            blob = git_result(root, "show", ":AGENTS.md")
            if blob.returncode == 0 and has_rtree_block(blob.stdout.decode("utf-8", errors="replace")):
                errors.append("Staged AGENTS.md contains an rtree managed block.")
    for error in errors:
        print(f"rtree pre-merge-commit: {error}", file=sys.stderr)
    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry invoked by the managed Git hooks."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        return 0
    command = args[0]
    try:
        if command == "pre-push":
            stdin_text = sys.stdin.read()
            return pre_push(args[1:], stdin_text)
        if command == "pre-merge-commit":
            return pre_merge_commit(args[1:])
    except WorkflowError as exc:
        print(f"rtree hook error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
