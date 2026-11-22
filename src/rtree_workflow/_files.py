"""Resolve canonical templates and enforce project-local file boundaries."""

import hashlib
import os
import re
import stat
import sysconfig
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterator

from .models import (
    COMMAND_PLACEHOLDERS,
    HOOK_NAMES,
    WORKFLOW_SKILL,
    CommandMap,
    WorkflowError,
)

_SOURCE_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE_DATA = "share/rtree-workflow/templates"
_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")
_MANAGED_ASSETS = (".rtree/.scratch/.gitignore",)


def template_root() -> Path:
    """Return the source templates or the same files installed from a wheel."""
    if (_SOURCE_ROOT / "pyproject.toml").is_file():
        source = _SOURCE_ROOT / "templates"
        if (source / "root/AGENTS.md.tpl").is_file():
            return source

    try:
        package = distribution("rtree-workflow")
    except PackageNotFoundError:
        pass
    else:
        suffix = f"{_PACKAGE_DATA}/root/AGENTS.md.tpl"
        for entry in package.files or ():
            if entry.as_posix().endswith(suffix):
                installed = package.locate_file(entry)
                if installed.is_file():
                    return installed.resolve().parents[1]

    package_root = Path(__file__).resolve().parents[1]
    locations = (package_root, Path(sysconfig.get_path("data")))
    for base in locations:
        installed = base / _PACKAGE_DATA
        if (installed / "root/AGENTS.md.tpl").is_file():
            return installed
    raise WorkflowError("找不到 rtree-workflow 发布包的标准 templates/。")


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
        raise WorkflowError(f"目标路径不在项目内：{name}")
    current = root
    for part in relative.parts:
        current /= part
        if is_redirect(current):
            raise WorkflowError(f"拒绝读写符号链接或联接点：{name}")
    return current


def write_bytes(path: Path, data: bytes, mode: int | None = None) -> bool:
    """Atomically write changed bytes, preserving permissions by default."""
    if path.exists() and not path.is_file():
        raise WorkflowError(f"不能覆盖非普通文件：{path}")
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
    for entry in sorted(root.iterdir()):
        if entry.name.lower() in skip:
            continue
        if is_redirect(entry):
            raise WorkflowError(f"拒绝遍历符号链接或联接点：{entry}")
        if entry.is_dir():
            yield from files_under(entry, skip=(".git",))
        elif entry.is_file():
            yield entry
        else:
            raise WorkflowError(f"发现不支持的文件类型：{entry}")


def documents() -> dict[str, Path]:
    """Map destinations to Markdown templates and explicit managed assets."""
    source = template_root()
    result: dict[str, Path] = {}
    for folder in (source / "root", source / ".rtree"):
        for path in sorted(folder.rglob("*.md.tpl")):
            relative = path.relative_to(source)
            if relative.parts[0] == "root":
                relative = path.relative_to(folder)
            result[relative.as_posix().removesuffix(".tpl")] = path
    for name in _MANAGED_ASSETS:
        result[name] = source / name
    return result


def render(template: Path, name: str, commands: CommandMap) -> bytes:
    """Substitute only known structural facts; leave semantic prompts alone."""
    values = {"PROJECT_NAME": name.replace("\r", " ").replace("\n", " ")}
    for key, placeholder in COMMAND_PLACEHOLDERS.items():
        command = commands[key] or "TBD（待项目确认）"
        values[placeholder] = command.replace("`", "'")
    if template.suffix != ".tpl":
        return template.read_bytes()
    text = template.read_text(encoding="utf-8")
    if template.name == "OVERVIEW.md.tpl":
        # This template is rendered inside .rtree/, alongside .misc/.
        skill_link = WORKFLOW_SKILL.removeprefix(".rtree/")
        text = text.replace(f"]({WORKFLOW_SKILL})", f"]({skill_link})")
    return _PLACEHOLDER.sub(lambda match: values[match[1]], text).encode(
        "utf-8"
    )


def hook_templates() -> dict[str, bytes]:
    """Return exact canonical hook bytes for installation and hashing."""
    directory = template_root() / "git/hooks"
    return {name: (directory / name).read_bytes() for name in HOOK_NAMES}
