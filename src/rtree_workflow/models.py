"""Constants and typed structures for the R-Tree core."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypedDict, cast

WORKFLOW_BRANCH = "rtree-workflow"
WORKFLOW_REF = f"refs/heads/{WORKFLOW_BRANCH}"
PUBLISH_BRANCH = "repo-publish"
PUBLISH_REF = f"refs/heads/{PUBLISH_BRANCH}"
GIT_MODEL_V1 = "v1"
GIT_MODEL_V2 = "v2"
TEMPLATE_VERSION = "2.1.0"
ARCHIVE_TAG_PREFIX = "archive/"
RELEASE_BASE_TAG_PREFIX = "release-base/"
PRIVATE_BACKUP_REMOTE_CONFIG = "rtree.privateBackupRemote"
RTREE_SOURCE_TRAILER = "Rtree-Source"
MANIFEST_PATH = ".rtree/.manifest.json"
SKILL_DIR = ".rtree/.misc/.skill"
WORKFLOW_SKILL = f"{SKILL_DIR}/rtree-workflow/SKILL.md"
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


class _ManifestGitFields(TypedDict, total=False):
    git_model: str
    publish_branch: str | None


class PublishPolicyData(TypedDict, total=False):
    """Serialized publication fields, allowing legacy manifests without policy."""

    deny_paths: list[str]
    allow_paths: list[str]
    history_baseline: str


class ManifestData(_ManifestGitFields):
    """Serialized manifest fields, including legacy dictionaries."""

    template_version: str
    branch: str
    hooks_sha256: dict[str, str]
    migrated_rules: list[Migration]
    managed_agents: bool
    templates_sha256: dict[str, str]
    publish_policy: PublishPolicyData
    workspace_hygiene: dict[str, object]


@dataclass
class Manifest:
    """Installed version and fingerprints; no timestamps or absolute paths."""

    template_version: str
    branch: str
    hooks_sha256: dict[str, str]
    migrated_rules: list[Migration]
    managed_agents: bool
    templates_sha256: dict[str, str]
    git_model: str = GIT_MODEL_V2
    publish_branch: str = PUBLISH_BRANCH
    publish_policy: PublishPolicyData = field(default_factory=dict)
    workspace_hygiene: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> ManifestData:
        """Return a JSON-ready manifest with an explicit Git model."""
        return {
            "template_version": self.template_version,
            "branch": self.branch,
            "hooks_sha256": self.hooks_sha256.copy(),
            "migrated_rules": [item.copy() for item in self.migrated_rules],
            "managed_agents": self.managed_agents,
            "templates_sha256": self.templates_sha256.copy(),
            "git_model": self.git_model,
            "publish_branch": self.publish_branch,
            "publish_policy": self.publish_policy.copy(),
            "workspace_hygiene": self.workspace_hygiene.copy(),
        }

    @classmethod
    def from_dict(cls, data: ManifestData) -> "Manifest":
        """Read both v2 and pre-Git-model v1 manifests."""
        template_version = data["template_version"]
        default_model = GIT_MODEL_V1 if template_version == "1.0.0" else GIT_MODEL_V2
        git_model = data.get("git_model", default_model)
        default_publish = "" if git_model == GIT_MODEL_V1 else PUBLISH_BRANCH
        return cls(
            template_version=template_version,
            branch=data["branch"],
            hooks_sha256=data["hooks_sha256"].copy(),
            migrated_rules=[item.copy() for item in data["migrated_rules"]],
            managed_agents=data["managed_agents"],
            templates_sha256=data["templates_sha256"].copy(),
            git_model=git_model,
            publish_branch=data.get("publish_branch", default_publish) or "",
            publish_policy=cast(PublishPolicyData, dict(data.get("publish_policy", {}))),
            workspace_hygiene=dict(data.get("workspace_hygiene", {})),
        )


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
