"""存量公开历史基线的严格校验。"""

from __future__ import annotations

import re
from collections.abc import Callable

from .models import WorkflowError
from .policy import validate_manifest

_OBJECT_ID_PATTERN = re.compile(r"[0-9a-fA-F]{40}")


def _normalize_oid(value: object, field: str) -> str:
    if not isinstance(value, str) or not _OBJECT_ID_PATTERN.fullmatch(value):
        raise WorkflowError(
            f"{field} 必须是恰好 40 位 ASCII 十六进制提交 OID。"
        )
    return value.lower()


def _object_type(
    callback: Callable[[str], str | None], oid: str, field: str,
) -> str:
    try:
        result = callback(oid)
    except Exception as error:
        raise WorkflowError(f"无法验证 {field} 对象类型：{error}") from None
    if result != "commit":
        actual = result if result is not None else "缺失"
        raise WorkflowError(f"{field} 必须解析为 commit，实际为 {actual!r}。")
    return result


def checked_history_baseline(
    manifest: dict,
    tip: str | None,
    *,
    object_type: Callable[[str], str | None],
    is_ancestor: Callable[[str, str], bool],
) -> str | None:
    """校验并返回规范化的历史基线 OID，缺字段时返回 None。"""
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
        raise WorkflowError(f"无法验证 history_baseline 祖先关系：{error}") from None
    if ancestor is not True:
        raise WorkflowError("history_baseline 必须是 tip 的祖先提交（包含 tip 本身）。")
    return baseline


__all__ = ["checked_history_baseline"]
