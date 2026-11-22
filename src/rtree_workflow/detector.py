"""Detect project state, development commands, and rules without mutation."""

import json
import re
from pathlib import Path
from typing import Any

from ._files import is_redirect, local_path, sha256
from .git_ops import git_result
from .models import (
    RULE_FILES,
    CommandKey,
    CommandMap,
    ProjectFacts,
    ProjectState,
    RuleFile,
    WorkflowError,
)

try:
    import tomllib
except ImportError:  # Python 3.10 has no standard-library TOML parser.
    tomllib = None  # type: ignore[assignment]

_SYSTEM_JUNK = frozenset({".ds_store", "thumbs.db",
    "desktop.ini", "ehthumbs.db"})
_TABLE = re.compile(r"^\s*\[([\w.-]+)\]\s*(?:#.*)?$")
_TOML_NAME = re.compile(r"""^\s*name\s*=\s*(["'])(.*?)\1\s*(?:#.*)?$""")
_MAKE_TARGET = re.compile(r"^([\w.-]+)\s*:(?![=])", re.MULTILINE)
_GO_MODULE = re.compile(r"^\s*module\s+([^\s]+)", re.MULTILINE)


def project_root(path: str | Path) -> Path:
    """Resolve an existing directory supplied as the target project root."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise WorkflowError(f"目标不是已存在的目录：{root}")
    return root


def detect_state(root: Path) -> ProjectState:
    """Classify a project root, ignoring only known OS temporary files."""
    marker = local_path(root, ".git")
    if marker.exists():
        return "GitRepo"
    for item in root.iterdir():
        name = item.name.lower()
        if item.is_file() and not is_redirect(item):
            if name in _SYSTEM_JUNK or name.startswith(("._", "~$")):
                continue
        return "LocalCodeNoGit"
    return "Empty"


def _read_probe(root: Path, name: str) -> str:
    try:
        candidate = local_path(root, name)
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8-sig")
    except (UnicodeError, WorkflowError, OSError):
        pass
    return ""


def _tables(text: str) -> dict[str, Any]:
    """Collect the specific table names and project name used by detection."""
    if tomllib is not None:
        try:
            return tomllib.loads(text)
        except ValueError:
            return {}

    # On 3.10 inspect only simple table headers and literal name assignments.
    result: dict[str, Any] = {}
    table: dict[str, Any] = result
    for line in text.splitlines():
        header = _TABLE.match(line)
        if header:
            table = result
            for component in header[1].split("."):
                table = table.setdefault(component, {})
        else:
            name = _TOML_NAME.match(line)
            if name and table is not result:
                table["name"] = name[2]
    return result


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _package_manager(root: Path) -> str:
    for lock, manager in (
        ("pnpm-lock.yaml", "pnpm"),
        ("yarn.lock", "yarn"),
    ):
        target = root / lock
        if not is_redirect(target) and target.is_file():
            return manager
    return "npm"


def detect_commands(root: Path) -> tuple[str, CommandMap]:
    """Return the project name and evidence-based build/test/lint commands."""
    python = _tables(_read_probe(root, "pyproject.toml"))
    cargo = _tables(_read_probe(root, "Cargo.toml"))
    make = set(_MAKE_TARGET.findall(_read_probe(root, "Makefile")))
    go = _GO_MODULE.search(_read_probe(root, "go.mod"))
    try:
        package = _mapping(json.loads(_read_probe(root, "package.json")))
    except ValueError:
        package = {}
    project = _mapping(python.get("project"))
    tools = _mapping(python.get("tool"))
    rust = _mapping(cargo.get("package"))
    names = (project.get("name"), package.get("name"), rust.get("name"))
    name = next(
        (value.strip() for value in names if isinstance(value, str)
         and value.strip()),
        go[1].strip('"').rstrip("/").split("/")[-1] if go else root.name,
    )

    commands: CommandMap = {"build": None, "test": None, "lint": None}
    if "build-system" in python or project:
        commands["build"] = "python -m build"
    if "pytest" in tools or "pytest" in _mapping(tools.get("uv")):
        commands["test"] = "python -m pytest"
    elif python and (root / "tests").is_dir():
        commands["test"] = "python -m unittest discover -s tests"
    if "ruff" in tools:
        commands["lint"] = "ruff check ."
    elif "pylint" in tools:
        commands["lint"] = "pylint ."

    scripts = _mapping(package.get("scripts"))
    manager = _package_manager(root)
    for key in commands:
        if commands[key] is None and isinstance(scripts.get(key), str):
            commands[key] = f"{manager} run {key}"

    defaults: tuple[tuple[bool, dict[CommandKey, str]], ...] = (
        (bool(cargo), {"build": "cargo build", "test": "cargo test",
                       "lint": "cargo clippy"}),
        (go is not None, {"build": "go build ./...", "test": "go test ./...",
                          "lint": "go vet ./..."}),
    )
    for enabled, candidates in defaults:
        if enabled:
            for key, command in candidates.items():
                if commands[key] is None:
                    commands[key] = command
    aliases: dict[CommandKey, tuple[str, ...]] = {
        "build": ("build", "all"),
        "test": ("test", "tests", "check"),
        "lint": ("lint", "lint-check"),
    }
    for key, targets in aliases.items():
        for target in targets:
            if target in make:
                commands[key] = f"make {target}"
                break
    return name or "project", commands


def scan_rules(root: Path, *, git_repo: bool) -> list[RuleFile]:
    """Report all existing supported AI rule files and their index status."""
    result: list[RuleFile] = []
    for name in RULE_FILES:
        path = local_path(root, name)
        if path.exists() and not path.is_file():
            raise WorkflowError(f"规则路径不是普通文件：{name}")
        if not path.is_file():
            continue
        tracked = git_repo and git_result(
            root, "ls-files", "--error-unmatch", "--", name
        ).returncode == 0
        result.append(
            {
                "path": name,
                "tracked": tracked,
                "status": "tracked" if tracked else "untracked",
                "sha256": sha256(path.read_bytes()),
            }
        )
    return result


def detect(root: Path) -> ProjectFacts:
    """Combine deterministic probes from the target project root."""
    state = detect_state(root)
    name, commands = detect_commands(root)
    return ProjectFacts(
        root, state, name, commands, scan_rules(root,
            git_repo=state == "GitRepo")
    )
