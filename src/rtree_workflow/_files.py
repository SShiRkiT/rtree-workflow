"""Resolve canonical v3 resources and enforce project-local file boundaries."""

import hashlib
import os
import stat
import sys
import sysconfig
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterator

from .models import HOOK_NAMES, WorkflowError

_SOURCE_ROOT = Path(__file__).resolve().parents[2]
_DATA_PREFIX = "share/rtree-workflow"
_LANGUAGE_NAMES = ("en", "zh")


def _distribution_resource(relative: str, marker: str) -> Path | None:
    """Locate a share/rtree-workflow resource directory from wheel metadata."""
    try:
        package = distribution("rtree-workflow")
    except PackageNotFoundError:
        return None
    suffix = f"{_DATA_PREFIX}/{relative}/{marker}"
    for entry in package.files or ():
        as_posix = entry.as_posix()
        if as_posix == suffix or as_posix.endswith("/" + suffix):
            located = package.locate_file(entry)
            if located.is_file():
                depth = len(Path(relative, marker).parts) - 1
                root = located.resolve()
                for _ in range(depth):
                    root = root.parent
                return root
    return None


def _resource_dir(relative: str, marker: str) -> Path | None:
    """Find a resource directory in source checkout, wheel, or data path."""
    source = _SOURCE_ROOT / relative
    if (source / marker).is_file():
        return source
    installed = _distribution_resource(relative, marker)
    if installed is not None and (installed / marker).is_file():
        return installed
    candidates = (
        Path(sysconfig.get_path("data")) / _DATA_PREFIX / relative,
        Path(sys.prefix) / _DATA_PREFIX / relative,
        Path(__file__).resolve().parents[1] / _DATA_PREFIX / relative,
    )
    for candidate in candidates:
        if (candidate / marker).is_file():
            return candidate
    return None


def template_root() -> Path:
    """Return the source templates or the same files installed from a wheel."""
    root = _resource_dir("templates", "en/AGENTS.md.tpl")
    if root is None:
        raise WorkflowError(
            "Could not locate packaged rtree-workflow templates; reinstall "
            "the package or run from a source checkout."
        )
    return root


def language_template_root(lang: str) -> Path:
    """Return the template directory for the given language (en or zh)."""
    if lang not in _LANGUAGE_NAMES:
        raise WorkflowError(
            f"Unsupported template language: {lang!r}; expected 'en' or 'zh'."
        )
    directory = template_root() / lang
    if not (directory / "AGENTS.md.tpl").is_file():
        raise WorkflowError(
            f"Template language directory is incomplete: {lang!r}."
        )
    return directory


def documents(lang: str = "en") -> dict[str, Path]:
    """Map destinations to language templates and shared project assets."""
    source = language_template_root(lang)
    result: dict[str, Path] = {}
    for path in sorted(source.rglob("*.md.tpl")):
        relative = path.relative_to(source).as_posix().removesuffix(".tpl")
        result[relative] = path
    scratch_ignore = template_root() / "shared/.scratch/.gitignore"
    if not scratch_ignore.is_file():
        raise WorkflowError(
            "Missing shared template asset: "
            "templates/shared/.scratch/.gitignore."
        )
    result[".rtree/.scratch/.gitignore"] = scratch_ignore
    return result


def render(template: Path, project_name: str) -> bytes:
    """Render a template with the project name and normalized LF newlines."""
    if template.suffix != ".tpl":
        return template.read_bytes()
    text = template.read_text(encoding="utf-8")
    clean_name = project_name.replace("\r", " ").replace("\n", " ")
    text = text.replace("{{PROJECT_NAME}}", clean_name)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.encode("utf-8")


def hook_templates() -> dict[str, bytes]:
    """Return exact canonical hook bytes for installation and hashing."""
    directory = template_root() / "git/hooks"
    result: dict[str, bytes] = {}
    for name in HOOK_NAMES:
        path = directory / name
        if not path.is_file():
            raise WorkflowError(f"Missing hook template: {name}.")
        result[name] = path.read_bytes()
    return result


def skill_path() -> Path:
    """Return the canonical rtree-workflow Skill file from source or wheel."""
    root = _resource_dir("skills", "rtree-workflow/SKILL.md")
    if root is None:
        raise WorkflowError(
            "Could not locate the canonical rtree-workflow Skill; reinstall "
            "the package or run from a source checkout."
        )
    return root / "rtree-workflow/SKILL.md"


def canonical_skill_path() -> Path:
    """Return the canonical Skill path; alias of skill_path()."""
    return skill_path()


def sha256(data: bytes) -> str:
    """Return a stable lowercase SHA-256 digest."""
    return hashlib.sha256(data).hexdigest()


def is_redirect(path: Path) -> bool:
    """Detect symlinks and Windows reparse points without following them."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def local_path(root: Path, name: str) -> Path:
    """Return a project-local path without following redirected components."""
    relative = Path(name)
    if relative.anchor or ".." in relative.parts:
        raise WorkflowError(f"Path escapes the project root: {name}")
    current = root
    for part in relative.parts:
        current /= part
        if is_redirect(current):
            raise WorkflowError(
                f"Refusing to read or write a symlink or junction: {name}"
            )
    return current


def write_bytes(path: Path, data: bytes, mode: int | None = None) -> bool:
    """Atomically write changed bytes, preserving permissions by default."""
    if path.exists() and not path.is_file():
        raise WorkflowError(f"Cannot overwrite a non-regular file: {path}")
    previous = path.stat().st_mode if path.is_file() else None
    if previous is not None and path.read_bytes() == data:
        if mode is None or os.name == "nt" or stat.S_IMODE(previous) == mode:
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        permissions = mode
        if permissions is None:
            permissions = stat.S_IMODE(previous) if previous else 0o644
        temporary.chmod(permissions)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True


def files_under(root: Path, *, skip: tuple[str, ...] = ()) -> Iterator[Path]:
    """Yield ordinary files recursively in deterministic order."""
    skip_keys = {name.casefold() for name in skip}
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        if entry.name.casefold() in skip_keys:
            continue
        if is_redirect(entry):
            raise WorkflowError(
                f"Refusing to traverse a symlink or junction: {entry}"
            )
        if entry.is_dir():
            child_skip = skip if ".git" in skip_keys else skip + (".git",)
            yield from files_under(entry, skip=child_skip)
        elif entry.is_file():
            yield entry
        else:
            raise WorkflowError(f"Unsupported file type: {entry}")


__all__ = [
    "canonical_skill_path",
    "documents",
    "files_under",
    "hook_templates",
    "is_redirect",
    "language_template_root",
    "local_path",
    "render",
    "sha256",
    "skill_path",
    "template_root",
    "write_bytes",
]
