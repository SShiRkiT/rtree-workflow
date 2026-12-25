"""Deterministic R-Tree workflow automation."""

from pathlib import Path
from typing import Any

from . import engine
from .engine import (
    rtree_apply,
    rtree_inspect,
    rtree_plan,
    rtree_snapshot,
    rtree_sync_check,
    rtree_upgrade,
    rtree_validate,
)

__all__ = [
    "abandon_branch",
    "archive_branch",
    "publish",
    "rtree_apply",
    "rtree_inspect",
    "rtree_plan",
    "rtree_snapshot",
    "rtree_sync_check",
    "rtree_upgrade",
    "rtree_validate",
]


def publish(
    root: Path | str,
    *,
    source: str | None = None,
    version: str | None = None,
    upstream_commit: str | None = None,
    strategy: str = "ff_only",
    dry_run: bool = False,
    message: str | None = None,
) -> dict[str, Any]:
    """Generate a clean publication from a committed development source."""
    return engine.publish(
        root,
        source=source,
        version=version,
        upstream_commit=upstream_commit,
        strategy=strategy,
        dry_run=dry_run,
        message=message,
    )


def abandon_branch(
    root: Path | str,
    *,
    branch: str,
    reason: str,
    confirmed: bool = False,
    superseded_by: str | None = None,
    confirm_token: str | None = None,
) -> dict[str, Any]:
    """Preview or explicitly confirm archival of unmerged development."""
    return engine.abandon_branch(
        root,
        branch=branch,
        reason=reason,
        confirmed=confirmed,
        superseded_by=superseded_by,
        confirm_token=confirm_token,
    )


def archive_branch(
    root: Path | str,
    *,
    branch: str,
    merge_commit: str,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Archive a merged work branch after explicit confirmation."""
    return engine.archive_branch(
        root,
        branch=branch,
        merge_commit=merge_commit,
        confirmed=confirmed,
    )
