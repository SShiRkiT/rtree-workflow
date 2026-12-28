"""Constants and typed data structures for the v3 R-Tree core."""

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Literal, TypedDict, cast

TEMPLATE_VERSION = "3.0.0"
GIT_MODEL_V3 = "v3"
DEFAULT_PUBLISH_BRANCH = "main"
WORKFLOW_BRANCH = "rtree-workflow"
WORKFLOW_REF = f"refs/heads/{WORKFLOW_BRANCH}"
PRIVATE_BACKUP_REMOTE_CONFIG = "rtree.privateBackupRemote"
PYTHON_CONFIG_KEY = "rtree.python"
RTREE_SOURCE_TRAILER = "Rtree-Source"
ARCHIVE_TAG_PREFIX = "archive/"
MANIFEST_PATH = ".rtree/.manifest.json"
HOOK_NAMES = ("pre-merge-commit", "pre-push")
LINE_LIMITS = {
    "AGENTS.md": 85,
    ".rtree/STATE.md": 120,
    ".rtree/DECISION.md": 100,
}
REQUIRED_FILES = (
    "AGENTS.md",
    ".rtree/OVERVIEW.md",
    ".rtree/CONTEXT.md",
    ".rtree/STATE.md",
    ".rtree/DECISION.md",
)
RTREE_BLOCK_BEGIN = "<!-- rtree-begin -->"
RTREE_BLOCK_END = "<!-- rtree-end -->"
_DEFAULT_FORBIDDEN_ROOT_ENTRIES = (
    ".scratch",
    ".state-files",
    ".decisions-files",
    ".misc",
    ".tmp",
)
ProjectState = Literal["Empty", "LocalCodeNoGit", "GitRepo"]


class _PublishPolicyRequired(TypedDict):
    deny_paths: list[str]


class PublishPolicyData(_PublishPolicyRequired, total=False):
    """Serialized publish policy fields; only deny_paths is required."""

    allow_paths: list[str]
    history_baseline: str


class WorkspaceHygieneData(TypedDict):
    """Serialized root-entry protection settings."""

    forbidden_root_entries: list[str]
    exempt_root_entries: list[str]


class ManifestData(TypedDict):
    """Serialized v3 manifest fields."""

    template_version: str
    git_model: str
    branch: str
    publish_branch: str
    lang: Literal["en", "zh"]
    hooks_enabled: bool
    hooks_sha256: dict[str, str]
    publish_policy: PublishPolicyData
    workspace_hygiene: WorkspaceHygieneData


@dataclass
class Manifest:
    """Installed v3 version, branch, and policy metadata."""

    template_version: str = TEMPLATE_VERSION
    git_model: str = GIT_MODEL_V3
    branch: str = WORKFLOW_BRANCH
    publish_branch: str = DEFAULT_PUBLISH_BRANCH
    lang: Literal["en", "zh"] = "en"
    hooks_enabled: bool = True
    hooks_sha256: dict[str, str] = field(default_factory=dict)
    publish_policy: PublishPolicyData = field(
        default_factory=lambda: {"deny_paths": []}
    )
    workspace_hygiene: WorkspaceHygieneData = field(
        default_factory=lambda: {
            "forbidden_root_entries": list(_DEFAULT_FORBIDDEN_ROOT_ENTRIES),
            "exempt_root_entries": [],
        }
    )

    def to_dict(self) -> ManifestData:
        """Return a JSON-ready manifest without sharing mutable values."""
        return {
            "template_version": self.template_version,
            "git_model": self.git_model,
            "branch": self.branch,
            "publish_branch": self.publish_branch,
            "lang": self.lang,
            "hooks_enabled": self.hooks_enabled,
            "hooks_sha256": self.hooks_sha256.copy(),
            "publish_policy": cast(
                PublishPolicyData, deepcopy(self.publish_policy)
            ),
            "workspace_hygiene": cast(
                WorkspaceHygieneData, deepcopy(self.workspace_hygiene)
            ),
        }

    @classmethod
    def from_dict(cls, data: ManifestData) -> "Manifest":
        """Create a manifest from v3 data, filling missing optional fields."""
        raw = dict(data)
        lang = raw.get("lang", "en")
        if lang not in ("en", "zh"):
            lang = "en"
        publish_policy = raw.get("publish_policy")
        workspace_hygiene = raw.get("workspace_hygiene")
        policy_value: PublishPolicyData = (
            cast(PublishPolicyData, deepcopy(publish_policy))
            if isinstance(publish_policy, dict)
            else {"deny_paths": []}
        )
        hygiene_value: WorkspaceHygieneData = (
            cast(WorkspaceHygieneData, deepcopy(workspace_hygiene))
            if isinstance(workspace_hygiene, dict)
            else {
                "forbidden_root_entries": list(
                    _DEFAULT_FORBIDDEN_ROOT_ENTRIES
                ),
                "exempt_root_entries": [],
            }
        )
        return cls(
            template_version=raw.get("template_version", TEMPLATE_VERSION),
            git_model=raw.get("git_model", GIT_MODEL_V3),
            branch=raw.get("branch", WORKFLOW_BRANCH),
            publish_branch=raw.get("publish_branch", DEFAULT_PUBLISH_BRANCH),
            lang=cast(Literal["en", "zh"], lang),
            hooks_enabled=bool(raw.get("hooks_enabled", True)),
            hooks_sha256=dict(raw.get("hooks_sha256", {})),
            publish_policy=policy_value,
            workspace_hygiene=hygiene_value,
        )


class WorkflowError(RuntimeError):
    """An unsafe or failed operation with a user-facing explanation."""


__all__ = [
    "ARCHIVE_TAG_PREFIX",
    "DEFAULT_PUBLISH_BRANCH",
    "GIT_MODEL_V3",
    "HOOK_NAMES",
    "LINE_LIMITS",
    "MANIFEST_PATH",
    "Manifest",
    "ManifestData",
    "PRIVATE_BACKUP_REMOTE_CONFIG",
    "PYTHON_CONFIG_KEY",
    "ProjectState",
    "PublishPolicyData",
    "REQUIRED_FILES",
    "RTREE_BLOCK_BEGIN",
    "RTREE_BLOCK_END",
    "RTREE_SOURCE_TRAILER",
    "TEMPLATE_VERSION",
    "WORKFLOW_BRANCH",
    "WORKFLOW_REF",
    "WorkspaceHygieneData",
    "WorkflowError",
]
