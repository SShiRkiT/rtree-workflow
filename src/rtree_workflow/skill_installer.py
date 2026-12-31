"""Install the bundled rtree-workflow Skill for supported coding agents."""

from __future__ import annotations

import hashlib
import os
import sys
import sysconfig
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ._files import canonical_skill_path as _canonical_skill_path
from ._files import is_redirect, write_bytes
from .models import WorkflowError

SUPPORTED_TARGETS = ("claude", "cursor", "codex", "gemini")

_HOST_DIRECTORIES = {
    "claude": ".claude",
    "cursor": ".cursor",
    "codex": ".agents",
    "gemini": ".gemini",
}
_SKILL_DIRECTORY = "rtree-workflow"
_SKILL_FILENAME = "SKILL.md"
_SHARED_SKILL_PATH = Path(
    "share/rtree-workflow/skills/rtree-workflow/SKILL.md"
)


def canonical_skill_path() -> Path:
    """Return the bundled Skill path from a source checkout or wheel."""
    try:
        return _canonical_skill_path()
    except WorkflowError:
        located = _fallback_skill_path()
        if located is not None:
            return located
        raise WorkflowError(
            "Could not locate the canonical rtree-workflow Skill; reinstall "
            "the package or run from a source checkout."
        ) from None


def _fallback_skill_path() -> Path | None:
    """Search common data prefixes when the shared resolver finds nothing."""
    package_root = Path(__file__).resolve()
    candidates = [
        Path(sysconfig.get_path("data")) / _SHARED_SKILL_PATH,
        Path(sys.prefix) / _SHARED_SKILL_PATH,
        package_root.parents[2]
        / "skills"
        / _SKILL_DIRECTORY
        / _SKILL_FILENAME,
        package_root.parents[1] / _SHARED_SKILL_PATH,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


@dataclass(frozen=True)
class _PlanEntry:
    """One Skill destination to inspect and optionally write."""

    target: str
    path: Path
    base: Path
    chain: tuple[Path, ...]
    allow_host_redirect: bool = False


def _normalize_targets(targets: Sequence[str]) -> list[str]:
    """Validate target names and expand "all" into built-in host names."""
    if isinstance(targets, str):
        entries: list[str] = [targets]
    elif targets is None:
        entries = []
    else:
        entries = list(targets)
    selected: list[str] = []
    for entry in entries:
        if not isinstance(entry, str):
            raise WorkflowError(
                "Skill targets must be strings; expected one of: "
                "claude, cursor, codex, gemini, or all."
            )
        for piece in entry.split(","):
            name = piece.strip().lower()
            if not name:
                continue
            if name == "all":
                choices: tuple[str, ...] = SUPPORTED_TARGETS
            elif name in SUPPORTED_TARGETS:
                choices = (name,)
            else:
                raise WorkflowError(
                    f"Unsupported skill target {name!r}; expected one of: "
                    "claude, cursor, codex, gemini, or all."
                )
            for choice in choices:
                if choice not in selected:
                    selected.append(choice)
    return selected


def _normalize_root(value: str | Path | None, name: str) -> Path | None:
    """Return an absolute directory path, or None for an unset option."""
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        expanded = os.path.expanduser(str(value))
        return Path(os.path.abspath(expanded))
    except (OSError, ValueError) as exc:
        raise WorkflowError(f"Invalid {name} path {value!r}: {exc}") from exc


def _home_directory() -> Path:
    """Return the user home directory used for user-level installs."""
    return Path.home()


def _path_chain(base: Path, parts: Sequence[str]) -> tuple[Path, ...]:
    """Return every destination component below base for safety checks."""
    current = base
    chain: list[Path] = []
    for part in parts:
        current = current / part
        chain.append(current)
    return tuple(chain)


def _build_plan(
    selected: Sequence[str],
    project_root: Path | None,
    custom_dir: Path | None,
) -> list[_PlanEntry]:
    """Resolve every destination path before any filesystem mutation."""
    entries: list[_PlanEntry] = []
    if selected:
        base = project_root if project_root is not None else _home_directory()
        allow_host_redirect = project_root is None
        for name in selected:
            host = _HOST_DIRECTORIES[name]
            chain = _path_chain(
                base,
                (host, "skills", _SKILL_DIRECTORY, _SKILL_FILENAME),
            )
            entries.append(
                _PlanEntry(
                    name,
                    chain[-1],
                    base,
                    chain,
                    allow_host_redirect=allow_host_redirect,
                )
            )
    if custom_dir is not None:
        chain = _path_chain(custom_dir, (_SKILL_DIRECTORY, _SKILL_FILENAME))
        entries.append(_PlanEntry("custom", chain[-1], custom_dir, chain))
    return entries


def _require_redirect_directory(component: Path) -> None:
    """Allow a user host root redirect only when it reaches a directory."""
    try:
        resolved = component.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise WorkflowError(
            "Refusing to install the Skill through a dangling or "
            f"unresolvable symlink or junction: {component}"
        ) from exc
    if not resolved.is_dir():
        raise WorkflowError(
            "Refusing to install the Skill through a symlink or junction "
            f"that does not point to a directory: {component}"
        )


def _validate_plan(entries: Sequence[_PlanEntry]) -> None:
    """Reject symlinked destinations and unusable parents before writing."""
    checked_bases: set[Path] = set()
    for entry in entries:
        if entry.base not in checked_bases:
            checked_bases.add(entry.base)
            if entry.base.exists() and not entry.base.is_dir():
                raise WorkflowError(
                    f"Skill destination root is not a directory: {entry.base}"
                )
        last = len(entry.chain) - 1
        for index, component in enumerate(entry.chain):
            if is_redirect(component):
                if index == 0 and entry.allow_host_redirect:
                    _require_redirect_directory(component)
                    continue
                raise WorkflowError(
                    "Refusing to install the Skill through a symlink or "
                    f"junction: {component}"
                )
            if index == last:
                if component.exists() and not component.is_file():
                    raise WorkflowError(
                        "Cannot overwrite a non-regular file at the Skill "
                        f"destination: {component}"
                    )
            elif component.exists() and not component.is_dir():
                raise WorkflowError(
                    f"Skill destination parent is not a directory: {component}"
                )


def _canonical_payload(source: Path) -> tuple[bytes, str]:
    """Return UTF-8 LF-normalized Skill bytes and their SHA-256 digest."""
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise WorkflowError(
            f"Could not read the canonical Skill {source}: {exc}"
        ) from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise WorkflowError(
            f"The canonical Skill is not valid UTF-8: {source}"
        ) from exc
    payload = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return payload, hashlib.sha256(payload).hexdigest()


def _existing_digest(path: Path) -> str | None:
    """Return the SHA-256 of an existing Skill file, or None when absent."""
    if not path.exists():
        return None
    if not path.is_file():
        raise WorkflowError(f"Cannot overwrite a non-regular file: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install_skills(
    *,
    targets: Sequence[str] = (),
    project_root: str | Path | None = None,
    custom_dir: str | Path | None = None,
    dry_run: bool = False,
) -> dict[str, object]:
    """Install the canonical Skill into selected agent host directories.

    Built-in targets (claude, cursor, codex, gemini, or all) are installed
    below ``project_root`` when provided, otherwise below the user home.
    At user level only, a host root such as ``~/.claude`` may be a symlink
    or junction to an existing directory; components below it stay strict.
    ``custom_dir`` additionally receives ``rtree-workflow/SKILL.md``. With
    neither targets nor a custom directory, all built-in hosts are used.
    Writes are atomic, UTF-8 with LF newlines, and idempotent; ``dry_run``
    reports the planned statuses without creating directories or files.
    Invalid arguments, missing sources, and symlinked destinations return
    ``{"ok": False, "error": ...}`` before any write occurs.
    """
    dry_run = bool(dry_run)
    try:
        selected = _normalize_targets(targets)
        project = _normalize_root(project_root, "project_root")
        custom = _normalize_root(custom_dir, "custom_dir")
        if not selected and custom is None:
            return {
                "ok": False,
                "needs_decision": True,
                "error": (
                    "Specify --target <claude|cursor|codex|gemini|all> or "
                    "--dir <path>."
                ),
                "installed": [],
                "skipped": [],
            }
        source = canonical_skill_path()
        payload, digest = _canonical_payload(source)
        plan = _build_plan(selected, project, custom)
        _validate_plan(plan)
    except (WorkflowError, OSError) as exc:
        return {"ok": False, "error": str(exc)}

    installed: list[dict[str, str]] = []
    errors: list[str] = []
    for entry in plan:
        try:
            current = _existing_digest(entry.path)
        except (WorkflowError, OSError) as exc:
            errors.append(f"{entry.path}: {exc}")
            continue
        if current is None:
            status = "would_create" if dry_run else "created"
        elif current == digest:
            status = "unchanged"
        else:
            status = "would_update" if dry_run else "updated"
        if not dry_run and status in ("created", "updated"):
            try:
                write_bytes(entry.path, payload)
            except (WorkflowError, OSError) as exc:
                errors.append(f"{entry.path}: {exc}")
                continue
        installed.append(
            {
                "target": entry.target,
                "path": str(entry.path),
                "status": status,
            }
        )
    result: dict[str, object] = {
        "ok": not errors,
        "dry_run": dry_run,
        "source": str(source),
        "source_sha256": digest,
        "installed": installed,
    }
    if errors:
        result["error"] = "; ".join(errors)
    return result


__all__ = [
    "SUPPORTED_TARGETS",
    "canonical_skill_path",
    "install_skills",
]
