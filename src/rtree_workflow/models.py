"""Constants and typed data structures for the v4 R-Tree core."""

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

TEMPLATE_VERSION = "4.0.0"
SUPPORTED_TEMPLATE_VERSIONS = ("3.0.0", "4.0.0")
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
LINE_LIMITS = {"AGENTS.md": 85, "STATE.md": 120, "DECISION.md": 100}
REQUIRED_FILES = (
    "AGENTS.md",
    ".rtree/OVERVIEW.md",
    ".rtree/CONTEXT.md",
    ".rtree/STATE.md",
    ".rtree/DECISION.md",
)
RTREE_BLOCK_BEGIN = "<!-- rtree-begin -->"
RTREE_BLOCK_END = "<!-- rtree-end -->"
ProjectState = Literal["Empty", "LocalCodeNoGit", "GitRepo"]


class PublishPolicyData(TypedDict, total=False):
    """Serialized publish policy fields."""

    deny_paths: list[str]


class ManifestData(TypedDict, total=False):
    """Serialized v4 manifest fields (v3 keys tolerated on read)."""

    template_version: str
    lang: Literal["en", "zh"]
    publish_branch: str
    publish_remote_branch: str
    publish_auto_push: bool
    publish_policy: PublishPolicyData
    hooks_enabled: bool
    hooks_sha256: dict[str, str]


@dataclass
class Manifest:
    """Manifest metadata for clean publishing and hook tracking."""

    template_version: str = TEMPLATE_VERSION
    lang: Literal["en", "zh"] = "en"
    publish_branch: str = DEFAULT_PUBLISH_BRANCH
    publish_remote_branch: str | None = None
    publish_auto_push: bool = False
    publish_policy: PublishPolicyData = field(
        default_factory=lambda: {"deny_paths": []}
    )
    hooks_enabled: bool = True
    hooks_sha256: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready minimal manifest dictionary."""
        result: dict[str, Any] = {
            "template_version": self.template_version,
            "lang": self.lang,
            "publish_branch": self.publish_branch,
            "publish_policy": deepcopy(self.publish_policy),
            "hooks_enabled": self.hooks_enabled,
            "hooks_sha256": self.hooks_sha256.copy(),
        }
        if self.publish_remote_branch:
            result["publish_remote_branch"] = self.publish_remote_branch
        if self.publish_auto_push is True:
            result["publish_auto_push"] = True
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Manifest":
        """Create a manifest from v4 or v3 data, ignoring legacy fields."""
        raw = data if isinstance(data, dict) else {}
        lang = raw.get("lang", "en")
        policy = raw.get("publish_policy")
        deny_paths = (
            [item for item in policy.get("deny_paths", []) if isinstance(item, str)]
            if isinstance(policy, dict) and isinstance(policy.get("deny_paths", []), list)
            else []
        )
        remote_branch = raw.get("publish_remote_branch")
        return cls(
            template_version=str(raw.get("template_version", TEMPLATE_VERSION)),
            lang="zh" if lang == "zh" else "en",
            publish_branch=str(raw.get("publish_branch", DEFAULT_PUBLISH_BRANCH)),
            publish_remote_branch=(
                remote_branch if isinstance(remote_branch, str) and remote_branch else None
            ),
            publish_policy={"deny_paths": deny_paths},
            publish_auto_push=raw.get("publish_auto_push") is True,
            hooks_enabled=bool(raw.get("hooks_enabled", True)),
            hooks_sha256=dict(raw.get("hooks_sha256") or {})
            if isinstance(raw.get("hooks_sha256", {}), dict) else {},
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
    "SUPPORTED_TEMPLATE_VERSIONS",
    "TEMPLATE_VERSION",
    "WORKFLOW_BRANCH",
    "WORKFLOW_REF",
    "WorkflowError",
]
