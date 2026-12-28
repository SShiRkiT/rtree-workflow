"""Strict validation of historical public baselines for v3."""

from __future__ import annotations

import re
from collections.abc import Callable

from .models import WorkflowError
from .policy import validate_manifest

_OBJECT_ID_PATTERN = re.compile(r"[0-9a-fA-F]{40}")


def _normalize_oid(value: object, field: str) -> str:
    if not isinstance(value, str) or not _OBJECT_ID_PATTERN.fullmatch(value):
        raise WorkflowError(
            f"{field} must be exactly 40 ASCII hexadecimal characters "
            "representing a commit OID."
        )
    return value.lower()


def _object_type(
    callback: Callable[[str], str | None], oid: str, field: str,
) -> str:
    try:
        result = callback(oid)
    except Exception as error:
        raise WorkflowError(
            f"Could not verify object type for {field}: {error}"
        ) from None
    if result != "commit":
        actual = result if result is not None else "missing"
        raise WorkflowError(
            f"{field} must resolve to a commit object, got {actual!r}."
        )
    return result


def checked_history_baseline(
    manifest: dict,
    tip: str | None,
    *,
    object_type: Callable[[str], str | None],
    is_ancestor: Callable[[str, str], bool],
) -> str | None:
    """Validate and return the normalized baseline OID, or None if absent."""
    validate_manifest(manifest)
    publish_policy = manifest["publish_policy"]
    if "history_baseline" not in publish_policy:
        return None

    baseline = _normalize_oid(
        publish_policy["history_baseline"],
        "publish_policy.history_baseline",
    )
    tip_oid = _normalize_oid(tip, "tip")
    _object_type(object_type, baseline, "history_baseline")
    _object_type(object_type, tip_oid, "tip")
    try:
        ancestor = is_ancestor(baseline, tip_oid)
    except Exception as error:
        raise WorkflowError(
            "Could not verify history_baseline ancestor relationship: "
            f"{error}"
        ) from None
    if ancestor is not True:
        raise WorkflowError(
            "history_baseline must be an ancestor of tip (tip itself is "
            "allowed)."
        )
    return baseline


__all__ = ["checked_history_baseline"]
