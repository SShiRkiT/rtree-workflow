"""Publication path policy for the v4 R-Tree manifest."""

from __future__ import annotations

import fnmatch
import functools
from typing import Iterable

from .models import SUPPORTED_TEMPLATE_VERSIONS, TEMPLATE_VERSION, WorkflowError

POLICY_TEMPLATE_VERSION = TEMPLATE_VERSION


def default_sections() -> dict[str, dict[str, object]]:
    """Return the default publish_policy section."""
    return {"publish_policy": {"deny_paths": []}}


def _fail(message: str) -> None:
    raise WorkflowError(message)


def _validate_relative_pattern(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{field} must be a non-empty repository-relative POSIX glob.")
    if "\\" in value or "\x00" in value:
        _fail(f"{field} must not contain backslashes or NUL: {value!r}")
    if value.startswith("/") or (len(value) >= 2 and value[1] == ":"):
        _fail(f"{field} must not be an absolute path: {value!r}")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        _fail(f"{field} must not contain empty, '.' or '..' segments: {value!r}")
    return value


def validate_manifest(manifest: dict) -> None:
    """Validate a manifest, tolerating legacy v3 fields silently."""
    if not isinstance(manifest, dict):
        _fail("Manifest policy must be a JSON object.")
    version = manifest.get("template_version")
    if version not in SUPPORTED_TEMPLATE_VERSIONS:
        _fail(
            "Manifest template_version must be one of "
            f"{SUPPORTED_TEMPLATE_VERSIONS}; got {version!r}."
        )
    publish_policy = manifest.get("publish_policy", {"deny_paths": []})
    if not isinstance(publish_policy, dict):
        _fail("Manifest publish_policy must be an object.")
    deny_paths = publish_policy.get("deny_paths", [])
    if not isinstance(deny_paths, list):
        _fail("publish_policy.deny_paths must be a list of strings.")
    for index, value in enumerate(deny_paths):
        _validate_relative_pattern(value, f"publish_policy.deny_paths[{index}]")
    for key in ("publish_branch", "publish_remote_branch"):
        if key in manifest and (
            not isinstance(manifest[key], str) or not manifest[key].strip()
        ):
            _fail(f"Manifest {key} must be a non-empty string.")
    if "publish_auto_push" in manifest and not isinstance(
        manifest["publish_auto_push"], bool
    ):
        _fail("Manifest publish_auto_push must be a boolean.")


def _match_glob(pattern: str, path: str) -> bool:
    pattern_parts = pattern.split("/")
    path_parts = path.split("/")

    @functools.lru_cache(maxsize=None)
    def match(pattern_index: int, path_index: int) -> bool:
        if pattern_index == len(pattern_parts):
            return path_index == len(path_parts)
        part = pattern_parts[pattern_index]
        if part == "**":
            return match(pattern_index + 1, path_index) or (
                path_index < len(path_parts)
                and match(pattern_index, path_index + 1)
            )
        return path_index < len(path_parts) and fnmatch.fnmatchcase(
            path_parts[path_index], part
        ) and match(pattern_index + 1, path_index + 1)

    return match(0, 0)


def matches_deny_paths(manifest: dict, path: str) -> bool:
    """Return whether *path* matches any publish_policy.deny_paths glob."""
    publish_policy = manifest.get("publish_policy")
    if not isinstance(publish_policy, dict):
        return False
    deny_paths = publish_policy.get("deny_paths")
    if not isinstance(deny_paths, list):
        return False
    return any(
        isinstance(rule, str) and _match_glob(rule, path)
        for rule in deny_paths
    )


def metadata_violations(paths: Iterable[str]) -> list[dict]:
    """Build policy violations for leaked workflow metadata paths."""
    return [
        {
            "path": path,
            "rule": "workflow_metadata",
            "reason": "Contains workflow metadata",
            "kind": "metadata",
        }
        for path in sorted(set(paths))
    ]


def audit_paths(manifest: dict, paths: Iterable[str]) -> list[dict]:
    """Audit public paths against deny_paths only (plus manifest validity)."""
    validate_manifest(manifest)
    violations: list[dict] = []
    for path_value in paths:
        path = _validate_relative_pattern(path_value, "public path")
        publish_policy = manifest.get("publish_policy") or {}
        for rule in publish_policy.get("deny_paths", []):
            if _match_glob(rule, path):
                violations.append({
                    "path": path,
                    "rule": rule,
                    "reason": f"Path matches publication deny rule: {rule}",
                })
    return violations


__all__ = [
    "POLICY_TEMPLATE_VERSION",
    "audit_paths",
    "default_sections",
    "matches_deny_paths",
    "metadata_violations",
    "validate_manifest",
]
