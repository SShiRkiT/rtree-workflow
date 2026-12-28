"""Publication path policy and reverse root-hygiene rules for v3."""

from __future__ import annotations

import fnmatch
import functools
import re
import stat
from pathlib import Path
from typing import Iterable

from .models import TEMPLATE_VERSION, WorkflowError

POLICY_TEMPLATE_VERSION = TEMPLATE_VERSION
_HISTORY_BASELINE_PATTERN = re.compile(r"[0-9a-fA-F]{40}")
_DEFAULT_DENY_PATHS: tuple[str, ...] = ()
_DEFAULT_FORBIDDEN_ROOT_ENTRIES = (
    ".scratch",
    ".state-files",
    ".decisions-files",
    ".misc",
    ".tmp",
)


def default_sections() -> dict[str, dict[str, object]]:
    """Return independent default v3 policy sections."""
    return {
        "publish_policy": {
            "deny_paths": list(_DEFAULT_DENY_PATHS),
        },
        "workspace_hygiene": {
            "forbidden_root_entries": list(_DEFAULT_FORBIDDEN_ROOT_ENTRIES),
            "exempt_root_entries": [],
        },
    }


def _fail(message: str) -> None:
    raise WorkflowError(message)


def _validate_relative_pattern(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{field} must be a non-empty repository-relative POSIX glob.")
    if "\\" in value or "\x00" in value:
        _fail(
            f"{field} must not contain backslashes or NUL characters: "
            f"{value!r}"
        )
    if value.startswith("/") or (len(value) >= 2 and value[1] == ":"):
        _fail(f"{field} must not be an absolute path: {value!r}")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        _fail(
            f"{field} must not contain empty, '.' or '..' segments: {value!r}"
        )
    return value


def _validate_root_entry(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{field} must be a non-empty root entry name.")
    if value in {".", ".."} or "/" in value or "\\" in value:
        _fail(f"{field} must be a single POSIX root entry name: {value!r}")
    if "\x00" in value or any(char in value for char in "*?[]"):
        _fail(f"{field} contains illegal root entry characters: {value!r}")
    if len(value) >= 2 and value[1] == ":":
        _fail(f"{field} must not be an absolute path: {value!r}")
    return value


def _validate_string_list(
    section: dict[str, object], key: str, field: str,
) -> list[str]:
    values = section.get(key)
    if not isinstance(values, list):
        _fail(f"{field} must be a list of strings.")
    result: list[str] = []
    for index, value in enumerate(values):
        result.append(_validate_relative_pattern(value, f"{field}[{index}]"))
    return result


def _validate_root_list(
    section: dict[str, object], key: str, field: str,
) -> list[str]:
    values = section.get(key)
    if not isinstance(values, list):
        _fail(f"{field} must be a list of root entry names.")
    result: list[str] = []
    for index, value in enumerate(values):
        result.append(_validate_root_entry(value, f"{field}[{index}]"))
    return result


def is_legacy_v2_manifest(data: object) -> bool:
    """Return True when data looks like a legacy v2 workflow manifest."""
    if not isinstance(data, dict):
        return False
    version = data.get("template_version")
    if isinstance(version, str):
        if version.startswith("2."):
            return True
        if version == POLICY_TEMPLATE_VERSION or version.startswith("3."):
            return False
    if data.get("git_model") == "v2":
        return True
    hygiene = data.get("workspace_hygiene")
    return isinstance(hygiene, dict) and "registered_root_entries" in hygiene


def validate_manifest(manifest: dict) -> None:
    """Validate a v3 manifest policy; never accept missing sections."""
    if not isinstance(manifest, dict):
        _fail("Manifest policy must be a JSON object.")
    version = manifest.get("template_version")
    if version != POLICY_TEMPLATE_VERSION:
        if is_legacy_v2_manifest(manifest):
            _fail(
                "Legacy v2 manifest detected; run 'rtree setup' to migrate "
                f"it to manifest template_version {POLICY_TEMPLATE_VERSION}."
            )
        _fail(
            "Manifest template_version must be "
            f"{POLICY_TEMPLATE_VERSION!r}; got {version!r}."
        )

    publish_policy = manifest.get("publish_policy")
    if not isinstance(publish_policy, dict):
        _fail("Manifest policy is missing the publish_policy section.")
    unknown_publish = set(publish_policy) - {
        "deny_paths", "allow_paths", "history_baseline",
    }
    if unknown_publish:
        _fail(
            "publish_policy contains unknown fields: "
            + ", ".join(sorted(unknown_publish))
        )
    _validate_string_list(
        publish_policy, "deny_paths", "publish_policy.deny_paths"
    )
    if "allow_paths" in publish_policy:
        allow_paths_value = publish_policy["allow_paths"]
        if not isinstance(allow_paths_value, list):
            _fail(
                "publish_policy.allow_paths must be a list of strings, "
                "not null."
            )
        for index, value in enumerate(allow_paths_value):
            _validate_relative_pattern(
                value, f"publish_policy.allow_paths[{index}]"
            )
    if "history_baseline" in publish_policy:
        baseline = publish_policy["history_baseline"]
        valid_baseline = isinstance(baseline, str) and bool(
            _HISTORY_BASELINE_PATTERN.fullmatch(baseline)
        )
        if not valid_baseline:
            _fail(
                "publish_policy.history_baseline must be exactly 40 ASCII "
                "hexadecimal characters representing a commit OID."
            )

    hygiene = manifest.get("workspace_hygiene")
    if not isinstance(hygiene, dict):
        _fail("Manifest policy is missing the workspace_hygiene section.")
    unknown_hygiene = set(hygiene) - {
        "forbidden_root_entries", "exempt_root_entries",
    }
    if unknown_hygiene:
        _fail(
            "workspace_hygiene contains unknown fields: "
            + ", ".join(sorted(unknown_hygiene))
        )
    forbidden = _validate_root_list(
        hygiene,
        "forbidden_root_entries",
        "workspace_hygiene.forbidden_root_entries",
    )
    _validate_root_list(
        hygiene,
        "exempt_root_entries",
        "workspace_hygiene.exempt_root_entries",
    )
    missing = [
        name for name in _DEFAULT_FORBIDDEN_ROOT_ENTRIES
        if name not in forbidden
    ]
    if missing:
        _fail(
            "workspace_hygiene.forbidden_root_entries must include all core "
            "root entries: " + ", ".join(missing)
        )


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


def _path_root(path: str) -> str:
    return path.split("/", 1)[0]


def audit_paths(
    manifest: dict,
    paths: Iterable[str],
    *,
    historical_exemption: bool = False,
) -> list[dict]:
    """Audit public paths; historical exemption skips project publish rules."""
    validate_manifest(manifest)
    publish_policy = manifest["publish_policy"]
    hygiene = manifest["workspace_hygiene"]
    deny_paths = tuple(publish_policy["deny_paths"])
    allow_paths = publish_policy.get("allow_paths")
    forbidden = {
        str(name).casefold(): str(name)
        for name in hygiene["forbidden_root_entries"]
    }
    exempt = {
        str(name).casefold() for name in hygiene["exempt_root_entries"]
    }
    violations: list[dict] = []

    for path_value in paths:
        path = _validate_relative_pattern(path_value, "public path")
        if not historical_exemption:
            denied = False
            for rule in deny_paths:
                if _match_glob(rule, path):
                    denied = True
                    violations.append(
                        {
                            "path": path,
                            "rule": rule,
                            "reason": (
                                "Path matches publication deny rule: "
                                f"{rule}"
                            ),
                        }
                    )
            if not denied and allow_paths is not None and not any(
                _match_glob(rule, path) for rule in allow_paths
            ):
                violations.append(
                    {
                        "path": path,
                        "rule": "allow_paths",
                        "reason": (
                            "Path does not match any "
                            "publish_policy.allow_paths rule."
                        ),
                    }
                )
        root_entry = _path_root(path)
        root_key = root_entry.casefold()
        if root_key in forbidden and root_key not in exempt:
            rule = forbidden[root_key]
            violations.append(
                {
                    "path": path,
                    "rule": rule,
                    "reason": (
                        "Root entry matches "
                        "workspace_hygiene.forbidden_root_entries: "
                        f"{rule}"
                    ),
                }
            )
    return violations


def _is_redirect(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _root_directory(root: Path) -> Path:
    root_path = Path(root)
    if _is_redirect(root_path) or not root_path.is_dir():
        _fail(f"Root scan target must be a real directory: {root_path}")
    return root_path


def scan_root(root: Path, manifest: dict) -> list[dict]:
    """Report unexempted forbidden root entries without following links."""
    validate_manifest(manifest)
    root_path = _root_directory(root)
    hygiene = manifest["workspace_hygiene"]
    forbidden = {
        str(name).casefold(): str(name)
        for name in hygiene["forbidden_root_entries"]
    }
    exempt = {
        str(name).casefold() for name in hygiene["exempt_root_entries"]
    }
    try:
        entries = sorted(
            root_path.iterdir(),
            key=lambda item: (
                item.name.casefold(),
                0 if item.name == forbidden.get(item.name.casefold()) else 1,
                item.name,
            ),
        )
    except OSError as error:
        _fail(f"Cannot enumerate directory {root_path}: {error}")
    violations: list[dict] = []
    seen: set[str] = set()
    for entry in entries:
        key = entry.name.casefold()
        if key not in forbidden or key in exempt or key in seen:
            continue
        seen.add(key)
        rule = forbidden[key]
        violations.append(
            {
                "path": entry.name,
                "rule": rule,
                "reason": (
                    "Root entry matches "
                    "workspace_hygiene.forbidden_root_entries: "
                    f"{rule}"
                ),
            }
        )
    return violations


def detect_confusing_root_entries(root: Path) -> list[str]:
    """Return existing root entries colliding with the core confusing set."""
    root_path = _root_directory(root)
    targets = {
        name.casefold() for name in _DEFAULT_FORBIDDEN_ROOT_ENTRIES
    }
    canonical = set(_DEFAULT_FORBIDDEN_ROOT_ENTRIES)
    try:
        entries = sorted(
            root_path.iterdir(),
            key=lambda item: (
                item.name.casefold(),
                0 if item.name in canonical else 1,
                item.name,
            ),
        )
    except OSError as error:
        _fail(f"Cannot enumerate directory {root_path}: {error}")
    found: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        key = entry.name.casefold()
        if key in targets and key not in seen:
            seen.add(key)
            found.append(entry.name)
    return found


__all__ = [
    "POLICY_TEMPLATE_VERSION",
    "audit_paths",
    "default_sections",
    "detect_confusing_root_entries",
    "is_legacy_v2_manifest",
    "scan_root",
    "validate_manifest",
]
