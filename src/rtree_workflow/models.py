"""Constants and typed structures for the R-Tree core."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict

WORKFLOW_BRANCH = "rtree-workflow"
WORKFLOW_REF = f"refs/heads/{WORKFLOW_BRANCH}"
TEMPLATE_VERSION = "1.0.0"
MANIFEST_PATH = ".rtree/.manifest.json"
SKILL_DIR = ".rtree/.misc/.skill"
HOOK_NAMES = ("pre-merge-commit", "pre-push")
LINE_LIMITS = {
    "AGENTS.md": 85,
    ".rtree/STATE.md": 90,
    ".rtree/DECISION.md": 100,
}
REQUIRED_FILES = (
    "AGENTS.md",
    ".rtree/OVERVIEW.md",
    ".rtree/CONTEXT.md",
    ".rtree/STATE.md",
    ".rtree/DECISION.md",
)
RULE_FILES = (
    "AGENTS.md",
    "CLAUDE.md",
    ".cursorrules",
    ".github/copilot-instructions.md",
    "GEMINI.md",
)
ProjectState = Literal["Empty", "LocalCodeNoGit", "GitRepo"]
Mode = Literal["takeover", "non_invasive"]
CommandKey = Literal["build", "test", "lint"]
CommandMap = dict[CommandKey, str | None]
COMMAND_PLACEHOLDERS: dict[CommandKey, str] = {
    "build": "BUILD_CMD",
    "test": "TEST_CMD",
    "lint": "LINT_CMD",
}


class RuleFile(TypedDict):
    """One discovered AI rule and its current index state."""

    path: str
    tracked: bool
    status: Literal["tracked", "untracked"]
    sha256: str


class Migration(TypedDict):
    """Byte-preserving archive of an existing AI rule."""

    source: str
    destination: str
    tracked: bool
    sha256: str


class Manifest(TypedDict):
    """Installed version and fingerprints; no timestamps or absolute paths."""

    template_version: str
    branch: str
    hooks_sha256: dict[str, str]
    migrated_rules: list[Migration]
    managed_agents: bool
    templates_sha256: dict[str, str]


@dataclass(frozen=True)
class ProjectFacts:
    """Deterministically detected top-level project facts."""

    root: Path
    state: ProjectState
    project_name: str
    commands: CommandMap
    rules: list[RuleFile]


class WorkflowError(RuntimeError):
    """An unsafe or failed operation with a user-facing explanation."""
