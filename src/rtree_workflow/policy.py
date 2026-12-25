"""发布路径与工作区卫生策略。

策略文件只使用标准库数据结构，供发布、初始化和同步入口共享。
"""

from __future__ import annotations

import fnmatch
import functools
import os
import re
import stat
import subprocess
from pathlib import Path
from typing import Iterable

from .models import WorkflowError

POLICY_TEMPLATE_VERSION = "2.1.0"
_HISTORY_BASELINE_PATTERN = re.compile(r"[0-9a-fA-F]{40}")

_DEFAULT_DENY_PATHS = ("docs/zh/**", ".codegraph/**")
_HARD_FORBIDDEN_ROOT_ENTRIES = (
    ".scratch",
    ".state-files",
    ".decisions-files",
    ".misc",
    ".tmp",
    ".dsh-isolated",
    ".agents",
)
_EXEMPT_ROOT_ENTRIES = frozenset({".codegraph", ".git", ".rtree"})


def default_sections() -> dict[str, dict[str, object]]:
    """返回新的默认策略节，调用之间互不共享可变对象。"""
    return {
        "publish_policy": {
            "deny_paths": list(_DEFAULT_DENY_PATHS),
        },
        "workspace_hygiene": {
            "forbidden_root_entries": list(_HARD_FORBIDDEN_ROOT_ENTRIES),
            "registered_root_entries": [],
        },
    }


def _fail(message: str) -> None:
    raise WorkflowError(message)


def _validate_relative_pattern(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{field} 必须是非空的仓库相对 POSIX glob。")
    if "\\" in value or "\x00" in value:
        _fail(f"{field} 含非法反斜杠或 NUL 字符：{value!r}")
    if value.startswith("/") or (len(value) >= 2 and value[1] == ":"):
        _fail(f"{field} 不得使用绝对路径：{value!r}")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        _fail(f"{field} 含非法空段或路径回退段：{value!r}")
    return value


def _validate_root_entry(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{field} 必须是非空根条目名。")
    if value in {".", ".."} or "/" in value or "\\" in value:
        _fail(f"{field} 必须是单段 POSIX 根条目名：{value!r}")
    if "\x00" in value or any(char in value for char in "*?[]"):
        _fail(f"{field} 含非法根条目字符：{value!r}")
    if len(value) >= 2 and value[1] == ":":
        _fail(f"{field} 不得使用绝对路径：{value!r}")
    return value


def _validate_string_list(
    section: dict[str, object], key: str, field: str,
) -> list[str]:
    values = section.get(key)
    if not isinstance(values, list):
        _fail(f"策略字段 {field} 必须是字符串列表。")
    result: list[str] = []
    for index, value in enumerate(values):
        result.append(_validate_relative_pattern(value, f"{field}[{index}]"))
    return result


def _validate_root_list(
    section: dict[str, object], key: str, field: str,
) -> list[str]:
    values = section.get(key)
    if not isinstance(values, list):
        _fail(f"策略字段 {field} 必须是根条目名列表。")
    result: list[str] = []
    for index, value in enumerate(values):
        result.append(_validate_root_entry(value, f"{field}[{index}]"))
    return result


def _root_key(value: str) -> str:
    return value.casefold() if os.name == "nt" else value


def validate_manifest(manifest: dict) -> None:
    """严格校验 M05 策略清单，不会缺省放行。"""
    if not isinstance(manifest, dict):
        _fail("策略清单必须是对象，缺失策略时请运行 rtree_upgrade。")
    if manifest.get("template_version") != POLICY_TEMPLATE_VERSION:
        _fail(
            "策略清单缺失或版本过旧，请运行 rtree_upgrade 更新到 "
            f"{POLICY_TEMPLATE_VERSION}。"
        )

    publish_policy = manifest.get("publish_policy")
    if not isinstance(publish_policy, dict):
        _fail("策略清单缺少 publish_policy 节，请运行 rtree_upgrade。")
    unknown_publish = set(publish_policy) - {
        "deny_paths", "allow_paths", "history_baseline"
    }
    if unknown_publish:
        _fail(
            "publish_policy 含未知字段：" + ", ".join(sorted(unknown_publish))
        )
    _validate_string_list(
        publish_policy, "deny_paths", "publish_policy.deny_paths"
    )
    if "allow_paths" in publish_policy:
        allow_paths_value = publish_policy["allow_paths"]
        if not isinstance(allow_paths_value, list):
            _fail("publish_policy.allow_paths 必须是字符串列表，不能为 null。")
        for index, value in enumerate(allow_paths_value):
            _validate_relative_pattern(
                value, f"publish_policy.allow_paths[{index}]"
            )
    if "history_baseline" in publish_policy:
        baseline = publish_policy["history_baseline"]
        if not isinstance(baseline, str) or not _HISTORY_BASELINE_PATTERN.fullmatch(
            baseline
        ):
            _fail(
                "publish_policy.history_baseline 必须是恰好 40 位 ASCII 十六进制提交 OID。"
            )

    hygiene = manifest.get("workspace_hygiene")
    if not isinstance(hygiene, dict):
        _fail("策略清单缺少 workspace_hygiene 节，请运行 rtree_upgrade。")
    unknown_hygiene = set(hygiene) - {
        "forbidden_root_entries", "registered_root_entries"
    }
    if unknown_hygiene:
        _fail(
            "workspace_hygiene 含未知字段：" + ", ".join(sorted(unknown_hygiene))
        )
    forbidden = _validate_root_list(
        hygiene,
        "forbidden_root_entries",
        "workspace_hygiene.forbidden_root_entries",
    )
    registered = _validate_root_list(
        hygiene,
        "registered_root_entries",
        "workspace_hygiene.registered_root_entries",
    )
    missing = [name for name in _HARD_FORBIDDEN_ROOT_ENTRIES if name not in forbidden]
    if missing:
        _fail(
            "workspace_hygiene.forbidden_root_entries 只能加严，不能移除硬禁项："
            + ", ".join(missing)
        )
    overridden = sorted(set(registered) & set(_HARD_FORBIDDEN_ROOT_ENTRIES))
    if overridden:
        _fail(
            "registered_root_entries 不能豁免硬禁根条目：" + ", ".join(overridden)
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
    """审计公开路径，历史豁免只跳过项目发布规则。"""
    validate_manifest(manifest)
    publish_policy = manifest["publish_policy"]
    hygiene = manifest["workspace_hygiene"]
    deny_paths = (*publish_policy["deny_paths"], ".codegraph/**")
    allow_paths = publish_policy.get("allow_paths")
    forbidden = set(hygiene["forbidden_root_entries"])
    violations: list[dict] = []

    for path_value in paths:
        path = _validate_relative_pattern(path_value, "公开路径")
        if not historical_exemption:
            denied = False
            for rule in deny_paths:
                if _match_glob(rule, path):
                    denied = True
                    violations.append(
                        {
                            "path": path,
                            "rule": rule,
                            "reason": f"路径命中发布禁止规则：{rule}",
                        }
                    )
            if not denied and allow_paths is not None and not any(
                _match_glob(rule, path) for rule in allow_paths
            ):
                violations.append(
                    {
                        "path": path,
                        "rule": "allow_paths",
                        "reason": "路径未命中任何 publish_policy.allow_paths 规则",
                    }
                )
        root_entry = _path_root(path)
        if root_entry in forbidden:
            violations.append(
                {
                    "path": path,
                    "rule": root_entry,
                    "reason": (
                        "根条目命中 workspace_hygiene.forbidden_root_entries："
                        + root_entry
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


def _is_tracked_root_entry(root: Path, name: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--", name],
            check=False,
            capture_output=True,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and bool(result.stdout)


_RUNTIME_ROOT_ENTRIES = frozenset(
    {
        "build",
        "dist",
        "coverage",
        ".coverage",
        ".cache",
        "cache",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        "venv",
        ".venv",
        "target",
        "out",
        "tmp",
        "temp",
    }
)


def scan_root(root: Path, manifest: dict) -> list[dict]:
    """物理枚举根条目，不读取 Git 忽略状态，也不跟随链接。"""
    validate_manifest(manifest)
    root = Path(root)
    if _is_redirect(root) or not root.is_dir():
        _fail(f"扫描根目录必须是实体目录：{root}")

    hygiene = manifest["workspace_hygiene"]
    forbidden = {_root_key(name) for name in hygiene["forbidden_root_entries"]}
    registered = {_root_key(name) for name in hygiene["registered_root_entries"]}
    exempt = {_root_key(name) for name in _EXEMPT_ROOT_ENTRIES}
    runtime = {_root_key(name) for name in _RUNTIME_ROOT_ENTRIES}
    violations: list[dict] = []

    try:
        entries = sorted(root.iterdir(), key=lambda item: item.name.casefold())
    except OSError as error:
        _fail(f"无法枚举目录 {root}：{error}")

    for entry in entries:
        name = entry.name
        key = _root_key(name)
        if key in exempt:
            continue
        if key in forbidden:
            violations.append(
                {
                    "path": name,
                    "rule": name,
                    "reason": (
                        "根条目命中 workspace_hygiene.forbidden_root_entries："
                        + name
                    ),
                }
            )
            continue
        if key in registered or not entry.is_dir():
            continue
        if key in runtime:
            reason = "已知运行态根目录必须显式登记"
        elif name.startswith(".") and not _is_tracked_root_entry(root, name):
            reason = "未登记的隐藏根目录疑似运行态残留，必须显式登记"
        else:
            continue
        violations.append(
            {"path": name, "rule": "registered_root_entries", "reason": reason}
        )
    return violations


__all__ = [
    "POLICY_TEMPLATE_VERSION",
    "audit_paths",
    "default_sections",
    "scan_root",
    "validate_manifest",
]
