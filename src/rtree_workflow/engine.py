"""Public orchestration for v3 setup, validation, folding, and release."""

from __future__ import annotations

import json
import os
import posixpath
import re
import shutil
import stat
from copy import deepcopy
from pathlib import Path
from typing import Any, Literal, cast

from . import _markdown, branch_archive, git_ops
from ._files import (
    documents,
    files_under,
    hook_templates,
    is_redirect,
    language_template_root,
    local_path,
    render,
    sha256,
    write_bytes,
)
from .detector import detect_state, project_root
from .models import (
    DEFAULT_PUBLISH_BRANCH,
    GIT_MODEL_V3,
    HOOK_NAMES,
    LINE_LIMITS,
    MANIFEST_PATH,
    PYTHON_CONFIG_KEY,
    REQUIRED_FILES,
    TEMPLATE_VERSION,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    Manifest,
    ManifestData,
    ProjectState,
    PublishPolicyData,
    WorkspaceHygieneData,
    WorkflowError,
)
from .policy import (
    default_sections,
    detect_confusing_root_entries,
    is_legacy_v2_manifest,
    scan_root,
    validate_manifest,
)

_Result = dict[str, Any]
_ERRORS = (
    OSError, UnicodeError, ValueError, WorkflowError, shutil.Error,
)
_ROOT_ACTIONS = ("migrate", "exempt")
_RootAction = Literal["migrate", "exempt"]
_CORE_FORBIDDEN_ROOT_ENTRIES = (
    ".scratch",
    ".state-files",
    ".decisions-files",
    ".misc",
    ".tmp",
)
_LEGACY_DEFAULT_DENY_PATHS = ["docs/zh/**", ".codegraph/**"]
_FOCUS_HEADING_RE = re.compile(r"current\s+focus|当前(?:研发)?焦点", re.I)
_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_STAGE_ID_RE = re.compile(r"(?<![A-Za-z0-9])M(\d+)(?![A-Za-z0-9])")
_STATE_LINK_RE = re.compile(
    r"\]\(\s*(?:<)?([^)>]*\.state-files/[^)>]+?)(?:>)?\s*\)"
)
_DECISION_LINK_RE = re.compile(
    r"\]\(\s*(?:<)?([^)>]*\.decisions-files/[^)>]+?)(?:>)?\s*\)"
)
_ADR_NUMBER_RE = re.compile(r"ADR[-–—]?(\d{4})", re.IGNORECASE)
_DETAIL_STATUS_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?\*\*(?:Status|状态|当前状态)"
    r"(?:\*\*\s*[:：]?|[:：]\*\*)\s*(.+?)\s*$"
    r"",
    re.IGNORECASE,
)
_ADR_STATUS_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?\*\*(?:Status|状态)"
    r"(?:\*\*\s*[:：]?|[:：]\*\*)\s*(.+?)\s*$"
    r"",
    re.IGNORECASE,
)
_TABLE_SEPARATOR_RE = re.compile(r"^:?-{2,}:?$")
_ARCHIVED_HEADING_RE = re.compile(
    r"superseded|rolled[\s_-]*back|archived|已推翻|废弃|归档",
    re.IGNORECASE,
)


def _fail(message: str) -> None:
    """Raise a workflow error with a user-facing explanation."""
    raise WorkflowError(message)


def _normalize_lang(lang: object) -> Literal["en", "zh"]:
    """Validate and narrow the template language argument."""
    if lang not in ("en", "zh"):
        _fail(f"Unsupported lang: {lang!r}; expected 'en' or 'zh'.")
    return cast(Literal["en", "zh"], lang)


def _read_manifest(
    root: Path,
) -> tuple[str, dict[str, Any] | None, str | None]:
    """Return manifest status, raw data, and parse error for a root."""
    path = local_path(root, MANIFEST_PATH)
    if not path.exists():
        return "missing", None, None
    if not path.is_file():
        return "invalid", None, f"{MANIFEST_PATH} is not a file."
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as error:
        return (
            "invalid",
            None,
            f"Cannot parse {MANIFEST_PATH}: {error}",
        )
    if not isinstance(raw, dict):
        return (
            "invalid",
            None,
            f"{MANIFEST_PATH} must contain a JSON object.",
        )
    if is_legacy_v2_manifest(raw):
        return "v2_legacy", raw, None
    try:
        validate_manifest(raw)
    except WorkflowError as error:
        return "invalid", raw, str(error)
    return "v3", raw, None


def _root_entry_names(value: object) -> list[str]:
    """Return only string entries from a root-name list."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _clean_root_names(names: list[str]) -> list[str]:
    """Drop root names that could not pass manifest validation."""
    cleaned: list[str] = []
    for name in names:
        if (
            not name
            or name in (".", "..")
            or any(ch in name for ch in "/\\*?[]\x00")
            or (len(name) >= 2 and name[1] == ":")
        ):
            continue
        if name not in cleaned:
            cleaned.append(name)
    return cleaned


def _merge_names(names: list[str]) -> list[str]:
    """Deduplicate root entry names case-insensitively, keeping order."""
    merged: list[str] = []
    seen: set[str] = set()
    for name in names:
        if not name or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        merged.append(name)
    return merged


def _exempt_root_entries(
    data: dict[str, Any] | None, status: str,
) -> list[str]:
    """Read registered exempt root entries from a manifest."""
    if not isinstance(data, dict):
        return []
    hygiene = data.get("workspace_hygiene")
    if not isinstance(hygiene, dict):
        return []
    if status == "v3":
        return _root_entry_names(hygiene.get("exempt_root_entries"))
    if status == "v2_legacy":
        names = _root_entry_names(
            hygiene.get("registered_root_entries")
        )
        names.extend(_root_entry_names(
            hygiene.get("exempt_root_entries")
        ))
        return _merge_names(names)
    return []


def _manifest_publish_branch(
    data: dict[str, Any] | None, status: str,
) -> str | None:
    """Resolve and validate the publish branch declared by a manifest."""
    if status not in ("v3", "v2_legacy"):
        return None
    if not isinstance(data, dict):
        if status == "v3":
            return DEFAULT_PUBLISH_BRANCH
        return None
    declared = data.get("publish_branch", DEFAULT_PUBLISH_BRANCH)
    if status == "v2_legacy" and declared is None:
        declared = DEFAULT_PUBLISH_BRANCH
    if not isinstance(declared, str) or not declared:
        _fail("Manifest field 'publish_branch' must be a non-empty string.")
    return git_ops.publish_branch_name({"publish_branch": declared})


def _manifest_bytes(manifest: Manifest) -> bytes:
    """Serialize a v3 manifest deterministically with a final newline."""
    text = json.dumps(
        manifest.to_dict(),
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
    )
    return (text + "\n").encode("utf-8")


def _canonical_hook_digests() -> dict[str, str]:
    """Return canonical hook template digests keyed by hook name."""
    return {
        name: sha256(content)
        for name, content in hook_templates().items()
    }


def _is_executable(path: Path) -> bool:
    """Report whether a hook is executable on platforms that enforce it."""
    if os.name == "nt":
        return True
    try:
        return bool(path.stat().st_mode & stat.S_IXUSR)
    except OSError:
        return False


def _hook_report(root: Path, *, git_repo: bool, enabled: bool) -> _Result:
    """Summarize hook installation status for inspect and validate."""
    report: _Result = {
        "enabled": enabled,
        "status": "disabled",
        "installed": [],
        "drifted": [],
        "missing": [],
        "not_executable": [],
        "directory": None,
        "digests": {},
    }
    if not enabled:
        if git_repo:
            try:
                report["directory"] = str(
                    git_ops.hooks_directory(root)
                )
                report["digests"] = git_ops.hook_digests(root)
            except (WorkflowError, OSError):
                pass
        return report
    if not git_repo:
        report["status"] = "missing"
        report["missing"] = list(HOOK_NAMES)
        return report
    canonical = _canonical_hook_digests()
    directory = git_ops.hooks_directory(root)
    digests = git_ops.hook_digests(root)
    report["directory"] = str(directory)
    report["digests"] = digests
    for name in HOOK_NAMES:
        digest = digests.get(name)
        if digest is None:
            report["missing"].append(name)
        elif digest != canonical[name]:
            report["drifted"].append(name)
        elif not _is_executable(directory / name):
            report["not_executable"].append(name)
        else:
            report["installed"].append(name)
    if report["missing"]:
        report["status"] = "missing"
    elif report["drifted"] or report["not_executable"]:
        report["status"] = "drifted"
    else:
        report["status"] = "installed"
    return report


def _effective_manifest(
    data: dict[str, Any] | None, status: str,
) -> dict[str, Any]:
    """Return a valid scan manifest for workspace hygiene checks."""
    if status == "v3" and isinstance(data, dict):
        return deepcopy(data)
    sections = default_sections()
    exempt: list[str] = []
    if status == "v2_legacy":
        exempt = _clean_root_names(_exempt_root_entries(data, status))
    return {
        "template_version": TEMPLATE_VERSION,
        "git_model": GIT_MODEL_V3,
        "branch": WORKFLOW_BRANCH,
        "publish_branch": DEFAULT_PUBLISH_BRANCH,
        "lang": "en",
        "hooks_enabled": True,
        "hooks_sha256": {},
        "publish_policy": deepcopy(sections["publish_policy"]),
        "workspace_hygiene": {
            "forbidden_root_entries": list(
                _CORE_FORBIDDEN_ROOT_ENTRIES
            ),
            "exempt_root_entries": exempt,
        },
    }


def _detect_publish_branch(root: Path) -> str:
    """Read-only mirror of the git_ops publish-branch detection."""
    workflow_oid = git_ops.ref_commit(root, WORKFLOW_REF)
    if workflow_oid is not None:
        try:
            manifest = git_ops.committed_manifest(root, workflow_oid)
        except (ValueError, WorkflowError):
            manifest = None
        if isinstance(manifest, dict):
            declared = manifest.get("publish_branch")
            if (
                isinstance(declared, str)
                and declared
                and declared != WORKFLOW_BRANCH
                and git_ops.ref_commit(
                    root, f"refs/heads/{declared}"
                ) is not None
            ):
                return declared
    current = git_ops.current_branch(root)
    candidate = (
        current if current and current != WORKFLOW_BRANCH else None
    )
    for name in ("main", "master", candidate, "repo-publish"):
        if not name or name == WORKFLOW_BRANCH:
            continue
        if git_ops.ref_commit(root, f"refs/heads/{name}") is not None:
            return name
    if candidate is not None:
        return candidate
    return DEFAULT_PUBLISH_BRANCH


def _converged_publish_branch(
    root: Path, state: ProjectState, old_publish: str,
) -> tuple[str, str | None]:
    """Return (target, base_commit) when converging to main is safe."""
    target = DEFAULT_PUBLISH_BRANCH
    if old_publish == target or state != "GitRepo":
        return target, None
    main_oid = git_ops.ref_commit(root, f"refs/heads/{target}")
    if main_oid is not None:
        try:
            tree = git_ops.tree_contains_workflow_metadata(
                root, f"refs/heads/{target}",
            )
            history = git_ops.history_contains_workflow_metadata(
                root, main_oid,
            )
        except WorkflowError as error:
            _fail(
                f"Cannot converge publish branch to '{target}': {error}"
            )
        if tree or history:
            leaked = ", ".join(sorted(set(tree) | set(history)))
            _fail(
                f"Cannot converge publish branch to '{target}': "
                f"existing '{target}' branch contains workflow metadata "
                f"({leaked})."
            )
        return target, None
    old_oid = git_ops.ref_commit(root, f"refs/heads/{old_publish}")
    if old_oid is None:
        _fail(
            f"Cannot converge publish branch to '{target}': neither "
            f"'{target}' nor '{old_publish}' exists locally; create "
            f"'{target}' first."
        )
    try:
        tree = git_ops.tree_contains_workflow_metadata(root, old_oid)
        history = git_ops.history_contains_workflow_metadata(
            root, old_oid,
        )
    except WorkflowError as error:
        _fail(
            f"Cannot converge publish branch to '{target}': {error}"
        )
    if tree or history:
        leaked = ", ".join(sorted(set(tree) | set(history)))
        _fail(
            f"Cannot converge publish branch to '{target}': "
            f"'{old_publish}' contains workflow metadata ({leaked})."
        )
    return target, old_oid


def _local_python(root: Path) -> str | None:
    """Read the recorded rtree.python Git configuration value."""
    result = git_ops.git_result(
        root, "config", "--local", "--get", PYTHON_CONFIG_KEY,
    )
    if result.returncode:
        return None
    text = result.stdout.decode("utf-8", errors="replace").strip()
    return text or None



def _inspect(root: Path) -> _Result:
    """Collect read-only project, Git, manifest, and hook facts."""
    state = detect_state(root)
    status, data, manifest_error = _read_manifest(root)
    warnings: list[str] = []
    publish_branch: str | None = None
    try:
        publish_branch = _manifest_publish_branch(data, status)
    except WorkflowError as error:
        warnings.append(
            f"Cannot resolve manifest publish_branch: {error}"
        )
    git_info: _Result = {
        "repository": state == "GitRepo",
        "current_branch": None,
        "head": None,
        "workflow_branch": WORKFLOW_BRANCH,
        "workflow_branch_exists": False,
        "workflow_oid": None,
        "publish_branch": publish_branch,
        "publish_branch_exists": False,
        "publish_oid": None,
        "branches": [],
        "dirty_count": 0,
        "dirty_files": [],
        "ancestor_root": None,
        "hooks_dir": None,
        "hooks_sha256": {},
        "private_backup_remotes": [],
    }
    git_repo = state == "GitRepo"
    archives: _Result = {
        "count": 0,
        "records": [],
        "errors": [],
        "warnings": [],
        "info": [],
    }
    if git_repo:
        try:
            git_ops.assert_git_root(root)
            branch = git_ops.current_branch(root)
            head = git_ops.ref_commit(root, "HEAD")
            workflow_oid = git_ops.ref_commit(root, WORKFLOW_REF)
            publish_oid = (
                git_ops.ref_commit(
                    root, f"refs/heads/{publish_branch}"
                )
                if publish_branch
                else None
            )
            changes = git_ops.worktree_changes(root)
            dirty_files = sorted(
                {str(change["path"]) for change in changes}
            )
            refs = git_ops.git(
                root,
                "for-each-ref",
                "--format=%(refname:short)",
                "refs/heads",
            ).decode("utf-8", errors="replace")
            branches = sorted(
                name for name in refs.splitlines() if name
            )
            git_info.update(
                current_branch=branch,
                head=head,
                workflow_branch_exists=workflow_oid is not None,
                workflow_oid=workflow_oid,
                publish_branch_exists=publish_oid is not None,
                publish_oid=publish_oid,
                branches=branches,
                dirty_files=dirty_files,
                dirty_count=len(dirty_files),
                private_backup_remotes=(
                    git_ops.get_private_backup_remotes(root)
                ),
            )
            try:
                git_info["hooks_dir"] = str(
                    git_ops.hooks_directory(root)
                )
                git_info["hooks_sha256"] = git_ops.hook_digests(root)
            except WorkflowError as error:
                warnings.append(
                    f"Cannot inspect Git hooks: {error}"
                )
            inventory = branch_archive.inspect_abandoned_archives(root)
            records = cast(
                list[object], inventory.get("records", [])
            )
            archives = {
                "count": len(records),
                "records": records,
                "errors": list(
                    cast(list[str], inventory.get("errors", []))
                ),
                "warnings": list(
                    cast(list[str], inventory.get("warnings", []))
                ),
                "info": list(
                    cast(list[str], inventory.get("info", []))
                ),
            }
        except WorkflowError as error:
            warnings.append(str(error))
    else:
        try:
            ancestor = git_ops.find_ancestor_git_root(root)
        except WorkflowError as error:
            ancestor = None
            warnings.append(
                f"Cannot discover enclosing Git repository: {error}"
            )
        if ancestor is not None:
            git_info["ancestor_root"] = str(ancestor)
    hooks_enabled = True
    if status in ("v3", "v2_legacy") and isinstance(data, dict):
        hooks_enabled = bool(data.get("hooks_enabled", True))
    try:
        hooks = _hook_report(
            root, git_repo=git_repo, enabled=hooks_enabled,
        )
    except WorkflowError as error:
        warnings.append(f"Cannot inspect hooks: {error}")
        hooks = {
            "enabled": hooks_enabled,
            "status": "drifted",
            "installed": [],
            "drifted": list(HOOK_NAMES),
            "missing": [],
            "not_executable": [],
            "directory": git_info.get("hooks_dir"),
            "digests": git_info.get("hooks_sha256", {}),
            "error": str(error),
        }
    exemptions = _exempt_root_entries(data, status)
    exempt_keys = {name.casefold() for name in exemptions}
    try:
        conflicts = [
            name
            for name in detect_confusing_root_entries(root)
            if name.casefold() not in exempt_keys
        ]
    except WorkflowError as error:
        warnings.append(
            f"Cannot scan root entries: {error}"
        )
        conflicts = []
    root_conflicts = [
        {"name": name, "resolutions": list(_ROOT_ACTIONS)}
        for name in conflicts
    ]
    manifest_report: _Result = {
        "status": status,
        "path": MANIFEST_PATH,
        "abs_path": str(local_path(root, MANIFEST_PATH)),
        "data": deepcopy(data) if isinstance(data, dict) else None,
        "error": manifest_error,
        "legacy": status == "v2_legacy",
        "lang": (
            data.get("lang")
            if status == "v3" and isinstance(data, dict)
            else None
        ),
    }
    return {
        "ok": True,
        "path": str(root),
        "project_name": root.name,
        "state": state,
        "git": git_info,
        "manifest": manifest_report,
        "hooks": hooks,
        "root_conflicts": root_conflicts,
        "exempt_root_entries": exemptions,
        "branch_archives": archives,
        "warnings": warnings,
    }


def rtree_inspect(path: str | Path) -> _Result:
    """Inspect project state, Git topology, manifest, and hooks."""
    try:
        root = project_root(path)
        return _inspect(root)
    except _ERRORS as exc:
        return {"ok": False, "error": str(exc)}


def _normalize_resolutions(
    root_resolutions: object,
) -> dict[str, Literal["migrate", "exempt"]]:
    """Validate root resolution choices keyed by casefolded name."""
    if root_resolutions is None:
        return {}
    if not isinstance(root_resolutions, dict):
        _fail(
            "root_resolutions must be a mapping of root entry names to "
            "'migrate' or 'exempt'."
        )
    result: dict[str, Literal["migrate", "exempt"]] = {}
    for raw_name, raw_action in root_resolutions.items():
        if not isinstance(raw_name, str) or not raw_name:
            _fail(
                "root_resolutions keys must be non-empty root entry names."
            )
        if raw_action not in _ROOT_ACTIONS:
            _fail(
                f"Invalid resolution for {raw_name!r}: "
                f"{raw_action!r}; expected 'migrate' or 'exempt'."
            )
        result[raw_name.casefold()] = cast(
            Literal["migrate", "exempt"], raw_action
        )
    return result


def _dir_has_entries(path: Path, *, suffix: str | None = None) -> bool:
    """Return True when directory already contains project entries."""
    if not path.is_dir():
        return False
    for child in path.iterdir():
        if suffix is None:
            return True
        if child.is_file() and child.name.casefold().endswith(suffix):
            return True
    return False


def _plan_documents(
    root: Path, lang: str, state: ProjectState,
) -> _Result:
    """Compute non-destructive document writes without touching files."""
    writes: list[tuple[str, bytes]] = []
    create: list[str] = []
    update: list[str] = []
    preserve: list[str] = []
    project_name = root.name
    has_existing_stages = _dir_has_entries(root / ".rtree/.state-files")
    has_existing_adrs = _dir_has_entries(
        root / ".rtree/.decisions-files", suffix=".md"
    )
    for relative, template in documents(lang).items():
        destination = local_path(root, relative)
        if relative == "AGENTS.md":
            rendered = render(template, project_name).decode("utf-8")
            if destination.exists():
                if not destination.is_file():
                    _fail(
                        "Cannot update AGENTS.md: path is not a file."
                    )
                existing_bytes = destination.read_bytes()
                try:
                    existing = existing_bytes.decode("utf-8-sig")
                except UnicodeError as error:
                    _fail(
                        f"Existing AGENTS.md is not valid UTF-8: {error}"
                    )
                merged = _markdown.inject_rtree_block(
                    existing, rendered
                )
                data = merged.encode("utf-8")
                if data == existing_bytes:
                    preserve.append(relative)
                else:
                    writes.append((relative, data))
                    update.append(relative)
            else:
                data = rendered.encode("utf-8")
                writes.append((relative, data))
                create.append(relative)
            continue
        if relative == "README.md":
            if state != "Empty":
                continue
            if destination.exists():
                preserve.append(relative)
                continue
            data = render(template, project_name)
            writes.append((relative, data))
            create.append(relative)
            continue
        if destination.exists():
            if not destination.is_file():
                _fail(
                    f"Cannot write {relative}: path is not a file."
                )
            preserve.append(relative)
            continue
        if (
            has_existing_stages
            and relative.startswith(".rtree/.state-files/M01-foundation/")
        ):
            continue
        if (
            has_existing_adrs
            and relative == ".rtree/.decisions-files/0000-adr-template.md"
        ):
            continue
        data = render(template, project_name)
        writes.append((relative, data))
        create.append(relative)
    return {
        "writes": writes,
        "create": create,
        "update": update,
        "preserve": preserve,
    }


def _migrate_publish_policy(
    old_data: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[str]]:
    """Convert a legacy v2 publish policy to v3 defaults."""
    tips: list[str] = []
    if not isinstance(old_data, dict):
        return {"deny_paths": []}, tips
    old_policy = old_data.get("publish_policy")
    if not isinstance(old_policy, dict):
        return {"deny_paths": []}, tips
    if "deny_paths" in old_policy:
        raw_deny = old_policy.get("deny_paths")
        if not isinstance(raw_deny, list):
            _fail(
                "Legacy publish_policy.deny_paths must be a list of strings."
            )
        deny_paths = deepcopy(raw_deny)
    else:
        deny_paths = []
    if deny_paths == _LEGACY_DEFAULT_DENY_PATHS:
        deny_paths = []
        tips.append(
            "publish_policy.deny_paths was reset from the legacy default "
            "['docs/zh/**', '.codegraph/**'] to []; configure it in "
            f"{MANIFEST_PATH} if you want to exclude internal paths "
            "from public releases."
        )
    policy: dict[str, Any] = {"deny_paths": deny_paths}
    for key in ("allow_paths", "history_baseline"):
        if key in old_policy and old_policy[key] is not None:
            policy[key] = deepcopy(old_policy[key])
    return policy, tips


def _build_manifest(
    *,
    lang: Literal["en", "zh"],
    publish_branch: str,
    hooks_enabled: bool,
    hooks_sha256: dict[str, str],
    old_status: str,
    old_data: dict[str, Any] | None,
    exempt_root_entries: list[str],
) -> tuple[Manifest, list[str]]:
    """Build and validate the next v3 manifest without writing it."""
    tips: list[str] = []
    policy: dict[str, Any]
    forbidden = list(_CORE_FORBIDDEN_ROOT_ENTRIES)
    if old_status == "v3" and isinstance(old_data, dict):
        old_manifest = Manifest.from_dict(cast(ManifestData, old_data))
        policy = deepcopy(dict(old_manifest.publish_policy))
        if not isinstance(policy.get("deny_paths"), list):
            policy["deny_paths"] = []
        existing_forbidden = _root_entry_names(
            old_manifest.workspace_hygiene.get("forbidden_root_entries")
        )
        known = {name.casefold() for name in forbidden}
        for name in existing_forbidden:
            key = name.casefold()
            if key not in known:
                known.add(key)
                forbidden.append(name)
    elif old_status == "v2_legacy":
        policy, policy_tips = _migrate_publish_policy(old_data)
        tips.extend(policy_tips)
    else:
        policy = {"deny_paths": []}
    hygiene: dict[str, Any] = {
        "forbidden_root_entries": forbidden,
        "exempt_root_entries": list(exempt_root_entries),
    }
    manifest = Manifest(
        template_version=TEMPLATE_VERSION,
        git_model=GIT_MODEL_V3,
        branch=WORKFLOW_BRANCH,
        publish_branch=publish_branch,
        lang=lang,
        hooks_enabled=hooks_enabled,
        hooks_sha256=dict(hooks_sha256),
        publish_policy=cast(PublishPolicyData, policy),
        workspace_hygiene=cast(WorkspaceHygieneData, hygiene),
    )
    validate_manifest(manifest.to_dict())
    deny_paths = manifest.publish_policy.get("deny_paths")
    if isinstance(deny_paths, list) and not deny_paths:
        if not any("deny_paths" in tip for tip in tips):
            tips.append(
                "publish_policy.deny_paths is empty; configure it in "
                f"{MANIFEST_PATH} if you want to exclude internal "
                "paths from public releases."
            )
    return manifest, tips


def _setup_failure(
    root: Path,
    message: str,
    *,
    dry_run: bool,
    git_result: _Result | None = None,
) -> _Result:
    """Format a setup failure result."""
    result: _Result = {
        "ok": False,
        "needs_decision": False,
        "path": str(root),
        "dry_run": dry_run,
        "error": message,
    }
    if git_result is not None:
        result["git"] = git_result
    return result


def _setup(
    root: Path,
    *,
    lang: Literal["en", "zh"],
    dry_run: bool,
    init_git: bool,
    no_hooks: bool,
    publish_branch: str | None,
    root_resolutions: dict[str, _RootAction] | None,
    converge_publish_branch: bool,
) -> _Result:
    """Execute setup planning, conflict negotiation, and application."""
    state = detect_state(root)
    status, old_data, manifest_error = _read_manifest(root)
    if status == "invalid":
        _fail(
            f"Invalid manifest {MANIFEST_PATH}: {manifest_error}; "
            "fix or remove it before running setup."
        )
    metadata_path = local_path(root, ".rtree")
    if metadata_path.exists() and not metadata_path.is_dir():
        _fail(
            ".rtree exists but is not a directory; move or remove it "
            "before running setup."
        )
    exemptions = _exempt_root_entries(old_data, status)
    exemption_keys = {name.casefold() for name in exemptions}
    detected = [
        name
        for name in detect_confusing_root_entries(root)
        if name.casefold() not in exemption_keys
    ]
    resolutions = _normalize_resolutions(root_resolutions)
    unresolved = [
        name for name in detected if name.casefold() not in resolutions
    ]
    if unresolved:
        return {
            "ok": False,
            "needs_decision": True,
            "path": str(root),
            "state": state,
            "root_conflicts": [
                {"name": name, "resolutions": list(_ROOT_ACTIONS)}
                for name in detected
            ],
            "required_resolutions": unresolved,
            "message": (
                "Root entries conflict with the workspace hygiene rules. "
                "Choose 'migrate' (move into .rtree/<name>) or "
                "'exempt' (keep in place and register) for each entry "
                "via root_resolutions, then run setup again."
            ),
        }
    root_actions: list[dict[str, Any]] = []
    for name in detected:
        action = resolutions[name.casefold()]
        target = f".rtree/{name}" if action == "migrate" else None
        root_actions.append(
            {"name": name, "action": action, "target": target}
        )
    for action in root_actions:
        if action["action"] != "migrate":
            continue
        name = str(action["name"])
        source = root / name
        target = metadata_path / name
        if is_redirect(source):
            _fail(f"Refusing to migrate a symlink or junction: {name}.")
        if not source.exists():
            _fail(f"Root entry disappeared during setup: {name}.")
        if target.exists():
            _fail(
                f"Cannot migrate {name}: .rtree/{name} already exists; "
                "resolve the conflict manually."
            )
    old_publish: str | None = None
    if status in ("v3", "v2_legacy"):
        old_publish = _manifest_publish_branch(old_data, status)
    converge_base: str | None = None
    if publish_branch is not None:
        desired = git_ops.publish_branch_name(
            {"publish_branch": publish_branch}
        )
    elif old_publish is not None:
        if (
            converge_publish_branch
            and old_publish != DEFAULT_PUBLISH_BRANCH
        ):
            desired, converge_base = _converged_publish_branch(
                root, state, old_publish,
            )
        else:
            desired = old_publish
    else:
        desired = None
    git_repo = state == "GitRepo"
    git_available = git_repo or init_git
    if desired is not None:
        resolved_publish = desired
    elif git_repo:
        resolved_publish = _detect_publish_branch(root)
    else:
        resolved_publish = DEFAULT_PUBLISH_BRANCH
    hooks_enabled = (not no_hooks) and git_available
    previous_hooks: dict[str, str | tuple[str, ...]] = {}
    if status in ("v3", "v2_legacy") and isinstance(old_data, dict):
        raw_hashes = old_data.get("hooks_sha256")
        if isinstance(raw_hashes, dict):
            for key, value in raw_hashes.items():
                if isinstance(key, str) and isinstance(value, str):
                    previous_hooks[key] = value
    planned_hook_changes: dict[str, bytes] = {}
    if hooks_enabled:
        if git_repo:
            _, planned_hook_changes = git_ops.plan_hooks(
                root, previous_hooks, upgrade=True,
            )
        elif init_git:
            planned_hook_changes = hook_templates()
    if hooks_enabled:
        hooks_sha256 = _canonical_hook_digests()
    elif git_repo:
        try:
            hooks_sha256 = git_ops.hook_digests(root)
        except WorkflowError:
            hooks_sha256 = {}
    else:
        hooks_sha256 = {}
    plan = _plan_documents(root, lang, state)
    exempt_names = _merge_names(
        exemptions
        + [
            str(action["name"])
            for action in root_actions
            if action["action"] == "exempt"
        ]
    )
    manifest, tips = _build_manifest(
        lang=lang,
        publish_branch=resolved_publish,
        hooks_enabled=hooks_enabled,
        hooks_sha256=hooks_sha256,
        old_status=status,
        old_data=old_data,
        exempt_root_entries=exempt_names,
    )
    manifest_path = local_path(root, MANIFEST_PATH)
    manifest_changed = (
        not manifest_path.is_file()
        or manifest_path.read_bytes() != _manifest_bytes(manifest)
    )
    had_workflow = False
    had_publish = False
    current_before: str | None = None
    if git_repo:
        had_workflow = git_ops.ref_commit(root, WORKFLOW_REF) is not None
        had_publish = (
            git_ops.ref_commit(
                root, f"refs/heads/{resolved_publish}"
            )
            is not None
        )
        current_before = git_ops.current_branch(root)
    warnings: list[str] = []
    if dry_run:
        changes: list[str] = []
        for action in root_actions:
            if action["action"] == "migrate":
                changes.append(
                    f"migrate {action['name']} -> {action['target']}"
                )
            else:
                changes.append(f"exempt {action['name']}")
        changes.extend(f"create {name}" for name in plan["create"])
        changes.extend(f"update {name}" for name in plan["update"])
        for name in sorted(planned_hook_changes):
            changes.append(f"install hook {name}")
        if manifest_changed:
            changes.append(f"write {MANIFEST_PATH}")
        git_plan: _Result = {
            "dry_run": True,
            "init_git": init_git,
            "state": state,
            "publish_branch": resolved_publish,
            "current_branch": current_before,
            "would_initialize": bool(init_git and not git_repo),
            "would_create_branches": [],
            "would_switch_to_workflow": False,
        }
        if init_git:
            if git_repo:
                missing_branches: list[str] = []
                if not had_workflow:
                    missing_branches.append(WORKFLOW_BRANCH)
                if not had_publish:
                    missing_branches.append(resolved_publish)
                git_plan["would_create_branches"] = missing_branches
                clean = not git_ops.worktree_changes(root)
                switch = bool(
                    clean and current_before != WORKFLOW_BRANCH
                )
                git_plan["would_switch_to_workflow"] = switch
                for name in missing_branches:
                    changes.append(f"create branch {name}")
                if switch:
                    changes.append(
                        f"switch HEAD to {WORKFLOW_BRANCH}"
                    )
                if not clean and current_before != WORKFLOW_BRANCH:
                    warnings.append(
                        "Working tree has uncommitted changes; setup "
                        "would keep the current branch "
                        f"'{current_before}' until the tree is clean, "
                        "then switch with: git checkout "
                        f"{WORKFLOW_BRANCH}"
                    )
            else:
                git_plan["would_create_branches"] = [
                    WORKFLOW_BRANCH,
                    resolved_publish,
                ]
                changes.append(
                    "initialize Git repository with branches "
                    f"'{WORKFLOW_BRANCH}' and '{resolved_publish}'"
                )
        try:
            hooks_now = _hook_report(
                root, git_repo=git_repo, enabled=hooks_enabled,
            )
        except WorkflowError as error:
            hooks_now = {
                "enabled": hooks_enabled,
                "status": "drifted",
                "installed": [],
                "drifted": [],
                "missing": [],
                "not_executable": [],
                "directory": None,
                "digests": {}
            }
            warnings.append(f"Cannot inspect hooks: {error}")
        return {
            "ok": True,
            "needs_decision": False,
            "path": str(root),
            "state": state,
            "lang": lang,
            "dry_run": True,
            "changed": False,
            "changes": changes,
            "files": {
                "create": list(plan["create"]),
                "update": list(plan["update"]),
                "preserve": list(plan["preserve"]),
            },
            "root_actions": root_actions,
            "exempt_root_entries": exempt_names,
            "publish_branch": resolved_publish,
            "git": git_plan,
            "hooks": {
                "enabled": hooks_enabled,
                "installed": [],
                "planned": sorted(planned_hook_changes),
                "status": hooks_now.get("status", "disabled"),
                "python": None,
                "directory": hooks_now.get("directory"),
            },
            "manifest": {
                "status": status,
                "migrated_from_v2": status == "v2_legacy",
                "path": MANIFEST_PATH,
                "changed": manifest_changed,
                "data": manifest.to_dict(),
            },
            "warnings": warnings,
            "tips": tips,
        }
    changes = []
    applied = False
    git_result: _Result
    if init_git:
        try:
            raw_result = git_ops.init_v3_repo(
                root,
                publish_branch=desired,
                base_commit=converge_base,
            )
        except WorkflowError as error:
            return _setup_failure(root, str(error), dry_run=False)
        if not raw_result.get("ok"):
            message = str(
                raw_result.get("error")
                or "Git repository initialization failed."
            )
            return _setup_failure(
                root,
                message,
                dry_run=False,
                git_result=cast(_Result, raw_result),
            )
        git_result = cast(_Result, raw_result)
        actual_publish = git_result.get("publish_branch")
        if isinstance(actual_publish, str) and actual_publish:
            resolved_publish = actual_publish
        git_repo = True
        if not had_workflow and (
            state != "GitRepo"
            or git_ops.ref_commit(root, WORKFLOW_REF) is not None
        ):
            changes.append(f"create branch {WORKFLOW_BRANCH}")
        if not had_publish and git_ops.ref_commit(
            root, f"refs/heads/{resolved_publish}"
        ) is not None:
            changes.append(f"create branch {resolved_publish}")
        if git_result.get("switched") and (
            state != "GitRepo" or current_before != WORKFLOW_BRANCH
        ):
            changes.append(f"switch HEAD to {WORKFLOW_BRANCH}")
        if git_result.get("changed"):
            applied = True
        if git_result.get("warning"):
            warnings.append(str(git_result["warning"]))
    else:
        git_result = {
            "ok": True,
            "init_git": False,
            "base_commit": None,
            "workflow_commit": (
                git_ops.ref_commit(root, WORKFLOW_REF)
                if git_repo
                else None
            ),
            "publish_commit": (
                git_ops.ref_commit(
                    root, f"refs/heads/{resolved_publish}"
                )
                if git_repo
                else None
            ),
            "publish_branch": resolved_publish,
            "changed": False,
            "switched": False,
            "current_branch": current_before,
            "warning": None,
        }
    for action in root_actions:
        name = str(action["name"])
        if action["action"] == "migrate":
            source = root / name
            target = metadata_path / name
            if source.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(target))
                applied = True
                changes.append(
                    f"migrate {name} -> {action['target']}"
                )
        else:
            changes.append(f"exempt {name}")
    installed_hooks: list[str] = []
    python_value: str | None = None
    if hooks_enabled:
        directory, hook_changes = git_ops.plan_hooks(
            root, previous_hooks, upgrade=True,
        )
        installed_hooks = git_ops.install_hooks(directory, hook_changes)
        for name in sorted(installed_hooks):
            changes.append(f"install hook {name}")
        if installed_hooks:
            applied = True
        previous_python = _local_python(root)
        python_value = git_ops.record_local_python(root)
        if previous_python != python_value:
            changes.append(
                f"set {PYTHON_CONFIG_KEY} = {python_value}"
            )
            applied = True
    written_files: list[str] = []
    update_set = set(plan["update"])
    for relative, data in plan["writes"]:
        path = local_path(root, relative)
        if write_bytes(path, data):
            written_files.append(relative)
            applied = True
            label = "update" if relative in update_set else "create"
            changes.append(f"{label} {relative}")
    manifest, tips = _build_manifest(
        lang=lang,
        publish_branch=resolved_publish,
        hooks_enabled=hooks_enabled,
        hooks_sha256=hooks_sha256,
        old_status=status,
        old_data=old_data,
        exempt_root_entries=exempt_names,
    )
    manifest_written = write_bytes(
        local_path(root, MANIFEST_PATH), _manifest_bytes(manifest),
    )
    if manifest_written:
        applied = True
        changes.append(f"write {MANIFEST_PATH}")
    try:
        final_hooks = _hook_report(
            root, git_repo=git_repo, enabled=hooks_enabled,
        )
    except WorkflowError as error:
        final_hooks = {
            "enabled": hooks_enabled,
            "status": "drifted",
            "directory": None,
        }
        warnings.append(f"Cannot verify hooks after setup: {error}")
    return {
        "ok": True,
        "needs_decision": False,
        "path": str(root),
        "state": state,
        "lang": lang,
        "dry_run": False,
        "changed": applied,
        "changes": changes,
        "files": {
            "create": [
                rel for rel in plan["create"] if rel in written_files
            ],
            "update": [
                rel for rel in plan["update"] if rel in written_files
            ],
            "preserve": list(plan["preserve"]),
        },
        "root_actions": root_actions,
        "exempt_root_entries": exempt_names,
        "publish_branch": resolved_publish,
        "git": git_result,
        "hooks": {
            "enabled": hooks_enabled,
            "installed": installed_hooks,
            "status": final_hooks.get("status", "disabled"),
            "python": python_value,
            "directory": final_hooks.get("directory"),
        },
        "manifest": {
            "status": status,
            "migrated_from_v2": status == "v2_legacy",
            "path": MANIFEST_PATH,
            "changed": manifest_written,
            "data": manifest.to_dict(),
        },
        "warnings": warnings,
        "tips": tips,
    }


def rtree_setup(
    path: str | Path,
    *,
    lang: Literal["en", "zh"] = "en",
    dry_run: bool = False,
    init_git: bool = True,
    no_hooks: bool = False,
    publish_branch: str | None = None,
    root_resolutions: dict[str, _RootAction] | None = None,
    converge_publish_branch: bool = False,
) -> _Result:
    """Initialize, adopt, refresh, or migrate a v3 rtree project."""
    try:
        root = project_root(path)
        checked_lang = _normalize_lang(lang)
        language_template_root(checked_lang)
        return _setup(
            root,
            lang=checked_lang,
            dry_run=bool(dry_run),
            init_git=bool(init_git),
            no_hooks=bool(no_hooks),
            publish_branch=publish_branch,
            root_resolutions=root_resolutions,
            converge_publish_branch=bool(converge_publish_branch),
        )
    except _ERRORS as exc:
        return {
            "ok": False,
            "dry_run": bool(dry_run),
            "error": str(exc),
        }


def _check_documents(
    root: Path, errors: list[str], metrics: _Result,
) -> None:
    """Check required files, line limits, links, and placeholders."""
    candidates: list[tuple[str, Path]] = []
    seen: set[Path] = set()
    for name in REQUIRED_FILES:
        try:
            path = local_path(root, name)
        except WorkflowError as error:
            errors.append(str(error))
            continue
        if not path.is_file():
            errors.append(f"Missing required file: {name}.")
            continue
        if path not in seen:
            seen.add(path)
            candidates.append((name, path))
    metadata: Path | None = None
    try:
        metadata = local_path(root, ".rtree")
    except WorkflowError as error:
        errors.append(str(error))
    if metadata is not None and metadata.is_dir():
        try:
            for path in files_under(
                metadata, skip=(".scratch", ".git")
            ):
                if path.suffix.lower() != ".md" or path in seen:
                    continue
                relative = path.relative_to(root).as_posix()
                seen.add(path)
                candidates.append((relative, path))
        except WorkflowError as error:
            errors.append(str(error))
    metrics["markdown_files"] = len(candidates)
    for name, path in candidates:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            errors.append(
                f"Markdown file is not readable UTF-8: {name}: {error}"
            )
            continue
        count = len(text.splitlines())
        if name in LINE_LIMITS:
            metrics["line_counts"][name] = count
            limit = LINE_LIMITS[name]
            if count > limit:
                errors.append(
                    f"{name} exceeds the line limit: {count} > {limit}."
                )
        for line, target in _markdown.broken_links(root, path, text):
            errors.append(
                f"{name}:{line} broken Markdown link: {target}."
            )
        for line, token in _markdown.placeholders(text):
            errors.append(
                f"{name}:{line} unresolved placeholder: {token}."
            )


def _detail_state(path: Path) -> tuple[str | None, int | None]:
    """Read an explicit task-detail status marker from a Markdown file."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return None, None
    for number, line in enumerate(lines, 1):
        match = _DETAIL_STATUS_RE.match(line)
        if match is None:
            continue
        value = match.group(1).rstrip("\\").strip()
        return _markdown.parse_explicit_state(value), number
    return None, None


def _state_cross_check(root: Path, errors: list[str]) -> None:
    """Cross-check explicit STATE.md markers against task-spec statuses."""
    try:
        state_path = local_path(root, ".rtree/STATE.md")
    except WorkflowError:
        return
    if not state_path.is_file():
        return
    try:
        text = state_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return
    lines = text.splitlines()
    cache: dict[Path, tuple[str | None, int | None]] = {}

    def lookup(target: str) -> tuple[str | None, int | None, str | None]:
        clean = target.split("#", 1)[0].strip()
        if not clean:
            return None, None, None
        normalized = clean.replace("\\", "/")
        if normalized.startswith(".rtree/"):
            relative = normalized
        else:
            relative = posixpath.normpath(
                posixpath.join(".rtree", normalized)
            )
        if relative.startswith("../") or relative == "..":
            return None, None, None
        try:
            detail = local_path(root, relative)
        except WorkflowError:
            return None, None, None
        if not detail.is_file():
            return None, None, None
        if detail not in cache:
            cache[detail] = _detail_state(detail)
        status, line_no = cache[detail]
        return status, line_no, relative

    for number, line in enumerate(lines, 1):
        marker = _markdown.parse_explicit_state(line)
        if marker is None:
            continue
        for target in _STATE_LINK_RE.findall(line):
            actual, detail_line, relative = lookup(target)
            if actual is None or relative is None:
                continue
            if actual != marker:
                errors.append(
                    f"State mismatch: STATE.md:{number} is {marker}, "
                    f"but {relative}:{detail_line or 1} is {actual}."
                )
    for index, line in enumerate(lines):
        heading = _HEADING_RE.match(line)
        if heading is None:
            continue
        level = len(heading.group(1))
        title = heading.group(2)
        marker = _markdown.parse_explicit_state(title)
        stage_match = _STAGE_ID_RE.search(title)
        if marker is None or stage_match is None:
            continue
        end = index + 1
        while end < len(lines):
            nested = _HEADING_RE.match(lines[end])
            if (
                nested is not None
                and len(nested.group(1)) <= level
            ):
                break
            end += 1
        block = "\n".join(lines[index:end])
        stage_id = stage_match.group(0)
        for target in _STATE_LINK_RE.findall(block):
            if not target.split("#", 1)[0].endswith("_stage.md"):
                continue
            actual, detail_line, relative = lookup(target)
            if actual is None or relative is None:
                continue
            if actual != marker:
                errors.append(
                    f"Stage status mismatch: STATE.md:{index + 1} marks "
                    f"{stage_id} as {marker}, but "
                    f"{relative}:{detail_line or 1} is {actual}."
                )


def _decision_status(value: str) -> str | None:
    """Classify ADR status text without false supersession hits."""
    return _markdown.parse_decision_status(value)


def _decision_cross_check(root: Path, errors: list[str]) -> None:
    """Cross-check the DECISION.md index against formal ADR files."""
    try:
        index_path = local_path(root, ".rtree/DECISION.md")
    except WorkflowError:
        return
    if not index_path.is_file():
        return
    try:
        lines = index_path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return
    indexed: dict[str, tuple[str, str | None, int]] = {}
    table_rows: list[tuple[int, str]] = []
    archived = False

    def parse_rows() -> None:
        if not table_rows:
            return
        header = table_rows[0][1].strip("|").split("|")
        header_cells = [cell.strip().casefold() for cell in header]
        status_col: int | None = None
        for col, cell in enumerate(header_cells):
            if cell in ("status", "状态"):
                status_col = col
                break
        body = table_rows[1:]
        if body and all(
            _TABLE_SEPARATOR_RE.match(
                cell.strip().replace(" ", "")
            )
            for cell in body[0][1].strip("|").split("|")
        ):
            body = body[1:]
        for row_number, row in body:
            if "<!--" in row:
                continue
            link = _DECISION_LINK_RE.search(row)
            if link is None:
                continue
            target = link.group(1).strip()
            basename = posixpath.basename(
                target.split("#", 1)[0].replace("\\", "/")
            )
            number_match = re.match(r"(\d{4})-", basename)
            if number_match is not None:
                adr_number = number_match.group(1)
            else:
                number_match = _ADR_NUMBER_RE.search(row)
                if number_match is None:
                    continue
                adr_number = number_match.group(1)
            if adr_number == "0000":
                continue
            cells = [
                cell.strip() for cell in row.strip("|").split("|")
            ]
            indexed_status: str | None = None
            if status_col is not None and status_col < len(cells):
                indexed_status = _decision_status(cells[status_col])
            if indexed_status is None:
                if archived:
                    for cell in cells[1:]:
                        parsed = _decision_status(cell)
                        if parsed is not None:
                            indexed_status = parsed
                            break
                elif status_col is None:
                    indexed_status = "accepted"
            indexed[adr_number] = (target, indexed_status, row_number)
        table_rows.clear()

    for number, line in enumerate(lines, 1):
        heading = _HEADING_RE.match(line)
        stripped = line.strip()
        if heading is not None:
            parse_rows()
            archived = bool(
                _ARCHIVED_HEADING_RE.search(heading.group(2))
            )
            continue
        if stripped.startswith("|"):
            table_rows.append((number, stripped))
        else:
            parse_rows()
    parse_rows()
    formal: dict[str, tuple[str, str | None, int]] = {}
    try:
        directory = local_path(root, ".rtree/.decisions-files")
    except WorkflowError:
        directory = None
    if directory is not None and directory.is_dir():
        for path in sorted(directory.glob("*.md")):
            name_match = re.match(r"(\d{4})-", path.name)
            if name_match is None or name_match.group(1) == "0000":
                continue
            actual_status: str | None = None
            status_line = 1
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError):
                text = ""
            for line_no, line in enumerate(text.splitlines(), 1):
                match = _ADR_STATUS_RE.match(line)
                if match is None:
                    continue
                actual_status = _decision_status(
                    match.group(1).rstrip("\\").strip()
                )
                status_line = line_no
                break
            formal[name_match.group(1)] = (
                path.name, actual_status, status_line
            )
    for adr_number, (target, indexed_status, line_no) in indexed.items():
        expected = formal.get(adr_number)
        if expected is None:
            continue
        actual_name, actual_status, actual_line = expected
        target_name = posixpath.basename(
            target.split("#", 1)[0].replace("\\", "/")
        )
        if target_name != actual_name:
            errors.append(
                f"ADR number/file mismatch: DECISION.md:{line_no} links "
                f"{target_name} but the ADR file is {actual_name}."
            )
        if (
            indexed_status
            and actual_status
            and indexed_status != actual_status
            and indexed_status != "proposed"
        ):
            errors.append(
                f"ADR status mismatch: DECISION.md:{line_no} says "
                f"{indexed_status} but .rtree/.decisions-files/"
                f"{actual_name}:{actual_line} says {actual_status}."
            )
    for adr_number, (name, actual_status, actual_line) in formal.items():
        if adr_number in indexed:
            continue
        if actual_status in (
            "accepted", "superseded", "deprecated", "rolled-back",
        ):
            errors.append(
                f"ADR is missing from DECISION.md: "
                f".rtree/.decisions-files/{name}:{actual_line}."
            )


def _check_publish_isolation(
    root: Path, publish_name: str, publish_oid: str, errors: list[str],
) -> None:
    """Reject workflow metadata on the publish branch tip or history."""
    try:
        leaked_tree = git_ops.tree_contains_workflow_metadata(
            root, publish_oid,
        )
    except WorkflowError as error:
        errors.append(
            f"Cannot inspect publish branch '{publish_name}' tip: {error}"
        )
    else:
        if leaked_tree:
            errors.append(
                f"Publish branch '{publish_name}' tip contains workflow "
                f"metadata: {', '.join(leaked_tree)}; run "
                "'rtree publish' to regenerate a clean publish commit."
            )
    try:
        leaked_history = git_ops.history_contains_workflow_metadata(
            root, publish_oid,
        )
    except WorkflowError as error:
        errors.append(
            f"Cannot inspect publish branch '{publish_name}' history: "
            f"{error}"
        )
    else:
        if leaked_history:
            errors.append(
                f"Publish branch '{publish_name}' history contains "
                f"workflow metadata: {', '.join(leaked_history)}; "
                "run 'rtree publish' to regenerate a clean publish "
                "history."
            )


def _state_warnings(root: Path, warnings: list[str]) -> None:
    """Append gentle focus and folding reminders for STATE.md."""
    try:
        state_path = local_path(root, ".rtree/STATE.md")
    except WorkflowError:
        return
    if not state_path.is_file():
        return
    try:
        text = state_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return
    focus_level = 0
    for line_number, line in _markdown._unfenced(
        _markdown._without_comments(text)
    ):
        heading = _markdown._HEADING.match(line)
        if heading is not None:
            level = len(heading.group(1))
            if focus_level and level <= focus_level:
                focus_level = 0
            if _FOCUS_HEADING_RE.search(heading.group(2)):
                focus_level = level
            continue
        if not focus_level:
            continue
        marker = _markdown.parse_explicit_state(line)
        if marker in ("completed", "cancelled"):
            warnings.append(
                f"STATE.md:{line_number} Current Focus lists a {marker} "
                "item; move completed or cancelled items out of "
                "Current Focus into the stage overview and updates."
            )
    try:
        _new_text, changed, folded = _markdown.fold_state_md(
            text, keep_recent=2
        )
    except ValueError:
        changed = False
        folded = []
    if changed:
        warnings.append(
            "STATE.md has foldable completed stages ("
            + ", ".join(folded)
            + "); run 'rtree state fold' to merge them into lines."
        )


def _validate(
    root: Path,
    errors: list[str],
    warnings: list[str],
    info: list[str],
) -> _Result:
    """Run every deterministic validation check for one project root."""
    state = detect_state(root)
    status, manifest_data, manifest_error = _read_manifest(root)
    metrics: _Result = {
        "line_counts": {},
        "line_limits": dict(LINE_LIMITS),
        "markdown_files": 0,
        "hooks_sha256": {},
    }
    manifest_info: _Result = {
        "status": status,
        "path": MANIFEST_PATH,
        "error": manifest_error,
    }
    if status == "missing":
        errors.append(
            f"Missing manifest {MANIFEST_PATH}; run 'rtree setup' to "
            "initialize the project."
        )
    elif status == "v2_legacy":
        errors.append(
            "Legacy v2 manifest detected; run 'rtree setup' to migrate "
            f"it to manifest template_version {TEMPLATE_VERSION}."
        )
    elif status == "invalid":
        errors.append(
            f"Invalid manifest {MANIFEST_PATH}: {manifest_error}; run "
            "'rtree setup' after fixing it."
        )
    _check_documents(root, errors, metrics)
    _state_cross_check(root, errors)
    _decision_cross_check(root, errors)
    metadata: Path | None = None
    try:
        metadata = local_path(root, ".rtree")
    except WorkflowError as error:
        errors.append(str(error))
    if metadata is not None and metadata.is_dir():
        try:
            tree_paths = [
                ".rtree/" + path.relative_to(metadata).as_posix()
                for path in files_under(metadata, skip=(".git",))
            ]
        except WorkflowError as error:
            errors.append(str(error))
        else:
            for first, second in _markdown.case_folding_collisions(
                tree_paths
            ):
                errors.append(
                    "Case-folding path collision under .rtree/: "
                    f"{first} vs {second}."
                )
    effective = _effective_manifest(manifest_data, status)
    violations: list[dict[str, object]] = []
    try:
        violations = scan_root(root, effective)
    except WorkflowError as error:
        errors.append(f"Cannot check workspace hygiene: {error}")
    for item in violations:
        path_name = str(item.get("path", ""))
        rule_name = str(item.get("rule", ""))
        errors.append(
            f"Root hygiene violation: {path_name} matches "
            f"workspace_hygiene.forbidden_root_entries ({rule_name}); "
            "move it under .rtree/ or exempt it via 'rtree setup'."
        )
    hooks_enabled = True
    if status in ("v3", "v2_legacy") and isinstance(manifest_data, dict):
        hooks_enabled = bool(manifest_data.get("hooks_enabled", True))
    git_info: _Result = {
        "repository": state == "GitRepo",
        "current_branch": None,
        "workflow_branch_exists": False,
        "publish_branch": None,
        "publish_branch_exists": False,
        "dirty_count": 0,
    }
    hooks_report: dict[str, Any] | None = None
    archives: _Result = {"count": 0, "errors": [], "warnings": []}
    if state == "GitRepo":
        try:
            git_ops.assert_git_root(root)
            current = git_ops.current_branch(root)
            workflow_oid = git_ops.ref_commit(root, WORKFLOW_REF)
            git_info["current_branch"] = current
            git_info["workflow_branch_exists"] = (
                workflow_oid is not None
            )
            if workflow_oid is None:
                errors.append(
                    f"Missing development branch '{WORKFLOW_BRANCH}'; "
                    "run 'rtree setup' to create the two-branch topology."
                )
            publish_name: str | None = None
            if status in ("v3", "v2_legacy"):
                try:
                    publish_name = _manifest_publish_branch(
                        manifest_data, status,
                    )
                except WorkflowError as error:
                    errors.append(
                        f"Invalid publish_branch in {MANIFEST_PATH}: {error}"
                    )
            git_info["publish_branch"] = publish_name
            if publish_name is not None:
                publish_oid = git_ops.ref_commit(
                    root, f"refs/heads/{publish_name}"
                )
                git_info["publish_branch_exists"] = (
                    publish_oid is not None
                )
                if publish_oid is None:
                    errors.append(
                        f"Missing publish branch '{publish_name}'; run "
                        "'rtree setup' to create the two-branch topology."
                    )
                else:
                    _check_publish_isolation(
                        root, publish_name, publish_oid, errors,
                    )
            try:
                report = _hook_report(
                    root, git_repo=True, enabled=hooks_enabled,
                )
            except WorkflowError as error:
                errors.append(
                    f"Cannot inspect Git hooks: {error}; run "
                    "'rtree setup' to repair hooks."
                )
            else:
                hooks_report = report
                metrics["hooks_sha256"] = report["digests"]
                if status in ("v3", "v2_legacy") and hooks_enabled:
                    for name in report["missing"]:
                        errors.append(
                            f"Git hook is missing: {name}; run "
                            "'rtree setup' to install the hooks."
                        )
                    for name in report["drifted"]:
                        errors.append(
                            "Git hook content drifted from the "
                            f"canonical template: {name}; run "
                            "'rtree setup' to refresh hooks."
                        )
                    for name in report["not_executable"]:
                        errors.append(
                            f"Git hook is not executable: {name}; run "
                            "'rtree setup' or make the hook executable."
                        )
            try:
                inventory = branch_archive.inspect_abandoned_archives(
                    root
                )
            except (OSError, ValueError, WorkflowError) as error:
                errors.append(
                    f"Cannot inspect abandoned branch archives: {error}"
                )
            else:
                records = cast(
                    list[object], inventory.get("records", [])
                )
                archive_errors = cast(
                    list[str], inventory.get("errors", [])
                )
                archive_warnings = cast(
                    list[str], inventory.get("warnings", [])
                )
                archive_info = cast(
                    list[str], inventory.get("info", [])
                )
                archives = {
                    "count": len(records),
                    "errors": list(archive_errors),
                    "warnings": list(archive_warnings),
                }
                errors.extend(archive_errors)
                warnings.extend(archive_warnings)
                info.extend(archive_info)
            try:
                changes = git_ops.worktree_changes(root)
            except WorkflowError as error:
                errors.append(
                    f"Cannot read uncommitted changes: {error}"
                )
            else:
                dirty_paths = sorted(
                    {str(change["path"]) for change in changes}
                )
                git_info["dirty_count"] = len(dirty_paths)
                if dirty_paths:
                    shown = ", ".join(dirty_paths[:5])
                    suffix = (
                        f" (and {len(dirty_paths) - 5} more)"
                        if len(dirty_paths) > 5 else ""
                    )
                    warnings.append(
                        f"Working tree has {len(dirty_paths)} "
                        f"uncommitted change(s): {shown}{suffix}; commit "
                        "them before publishing."
                    )
                    outside = [
                        item for item in dirty_paths
                        if item != ".rtree"
                        and not item.startswith(".rtree/")
                    ]
                    inside = [
                        item for item in dirty_paths
                        if item == ".rtree" or item.startswith(".rtree/")
                    ]
                    if outside and not inside:
                        warnings.append(
                            "Changes exist outside .rtree/ but .rtree/ "
                            "has no updates; update .rtree/ state before "
                            "committing."
                        )
        except WorkflowError as error:
            errors.append(str(error))
    else:
        info.append(
            "Not a Git repository; Git topology and hook checks were "
            "skipped."
        )
    if hooks_report is None:
        try:
            hooks_report = _hook_report(
                root, git_repo=False, enabled=hooks_enabled,
            )
        except WorkflowError as error:
            hooks_report = {
                "enabled": hooks_enabled,
                "status": "missing",
                "installed": [],
                "drifted": [],
                "missing": [],
                "not_executable": [],
                "directory": None,
                "digests": {}
            }
            errors.append(
                f"Cannot inspect Git hooks: {error}"
            )
    _state_warnings(root, warnings)
    result: _Result = {
        "ok": not errors,
        "path": str(root),
        "state": state,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "violations": violations,
        "metrics": metrics,
        "manifest": manifest_info,
        "git": git_info,
        "hooks": hooks_report,
        "archives": archives,
    }
    if errors:
        result["error"] = "; ".join(errors)
    return result


def rtree_validate(path: str | Path) -> _Result:
    """Run the deterministic, read-only validation gate for a project."""
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    try:
        root = project_root(path)
        return _validate(root, errors, warnings, info)
    except _ERRORS as exc:
        errors.append(str(exc))
        return {
            "ok": False,
            "path": str(Path(path)),
            "errors": errors,
            "warnings": warnings,
            "info": info,
            "violations": [],
            "metrics": {},
            "error": str(exc),
        }


def _publish_failure(message: str, *, dry_run: bool) -> _Result:
    """Return a publish failure with the frozen result key set."""
    return {
        "ok": False,
        "source_commit": "",
        "previous_publish": None,
        "publish_commit": None,
        "publish_branch": None,
        "tree": "",
        "parents": [],
        "changed": False,
        "tags": [],
        "dry_run": dry_run,
        "audit": {"violations": []},
        "message": None,
        "message_warnings": [],
        "pending_commits": [],
        "dirty_files": [],
        "warnings": [],
        "tips": [],
        "error": message,
    }


def rtree_publish(
    path: str | Path,
    *,
    message: str | None = None,
    source: str | None = None,
    version: str | None = None,
    upstream_commit: str | None = None,
    strategy: str = "ff_only",
    allow_dirty: bool = False,
    dry_run: bool = False,
) -> _Result:
    """Generate a clean public commit from a development source commit."""
    dry_run = bool(dry_run)
    allow_dirty = bool(allow_dirty)
    for name, value in (
        ("message", message),
        ("source", source),
        ("version", version),
        ("upstream_commit", upstream_commit),
        ("strategy", strategy),
    ):
        if value is not None and not isinstance(value, str):
            return _publish_failure(
                f"{name} must be a string.", dry_run=dry_run,
            )
    try:
        root = project_root(path)
        return cast(
            _Result,
            git_ops.publish_clean_tree(
                root,
                source=source,
                version=version,
                upstream_commit=upstream_commit,
                strategy=strategy,
                dry_run=dry_run,
                message=message,
                allow_dirty=allow_dirty,
            ),
        )
    except _ERRORS as exc:
        return _publish_failure(str(exc), dry_run=dry_run)


def _push_failure(
    message: str,
    *,
    remote: str,
    version: str | None,
    dry_run: bool,
) -> _Result:
    """Return a push failure with the frozen result key set."""
    return {
        "ok": False,
        "remote": remote,
        "remote_branch": None,
        "publish_branch": None,
        "refspecs": [],
        "version": version,
        "dry_run": dry_run,
        "pushed": False,
        "output": "",
        "error": message,
    }


def rtree_push(
    path: str | Path,
    remote: str = "origin",
    *,
    remote_branch: str | None = None,
    version: str | None = None,
    dry_run: bool = False,
) -> _Result:
    """Push only the publish branch and an optional version tag."""
    dry_run = bool(dry_run)
    if not isinstance(remote, str) or not remote:
        return _push_failure(
            "remote must be a non-empty string.",
            remote=str(remote),
            version=version,
            dry_run=dry_run,
        )
    for name, value in (
        ("remote_branch", remote_branch),
        ("version", version),
    ):
        if value is not None and not isinstance(value, str):
            return _push_failure(
                f"{name} must be a string.",
                remote=remote,
                version=version,
                dry_run=dry_run,
            )
    try:
        root = project_root(path)
        return cast(
            _Result,
            git_ops.safe_push(
                root,
                remote=remote,
                remote_branch=remote_branch,
                version=version,
                dry_run=dry_run,
            ),
        )
    except _ERRORS as exc:
        return _push_failure(
            str(exc), remote=remote, version=version, dry_run=dry_run,
        )


def rtree_close_branch(
    path: str | Path,
    *,
    branch: str,
    mode: Literal["merged", "abandoned"],
    reason: str | None = None,
    superseded_by: str | None = None,
    keep_tag: bool = False,
    dry_run: bool = False,
    confirmed: bool = False,
    confirm_token: str | None = None,
) -> _Result:
    """Close one local development branch as merged or abandoned."""
    if not isinstance(branch, str):
        return {
            "ok": False,
            "mode": mode,
            "branch": str(branch),
            "dry_run": bool(dry_run),
            "executed": False,
            "deleted": False,
            "error": "branch must be a string.",
        }
    try:
        root = project_root(path)
        return cast(
            _Result,
            branch_archive.close_branch(
                root,
                branch=branch,
                mode=mode,
                reason=reason,
                superseded_by=superseded_by,
                keep_tag=keep_tag,
                dry_run=dry_run,
                confirmed=confirmed,
                confirm_token=confirm_token,
            ),
        )
    except _ERRORS as exc:
        return {
            "ok": False,
            "mode": mode,
            "branch": branch,
            "dry_run": bool(dry_run),
            "executed": False,
            "deleted": False,
            "error": str(exc),
        }


def rtree_state_fold(
    path: str | Path,
    *,
    keep_recent: int = 2,
    dry_run: bool = False,
) -> _Result:
    """Fold completed STATE.md stages that are far behind the latest."""
    dry_run = bool(dry_run)
    try:
        root = project_root(path)
        state_path = local_path(root, ".rtree/STATE.md")
        if not state_path.is_file():
            _fail("Missing .rtree/STATE.md; run 'rtree setup' first.")
        try:
            text = state_path.read_text(encoding="utf-8-sig")
        except UnicodeError as error:
            _fail(f".rtree/STATE.md is not valid UTF-8: {error}")
        new_text, changed, folded = _markdown.fold_state_md(
            text, keep_recent=keep_recent,
        )
        written = False
        if changed and not dry_run:
            written = write_bytes(
                state_path, new_text.encode("utf-8")
            )
        return {
            "ok": True,
            "path": str(root),
            "file": ".rtree/STATE.md",
            "dry_run": dry_run,
            "changed": changed,
            "written": written,
            "folded_stages": folded,
            "lines_before": len(text.splitlines()),
            "lines_after": len(new_text.splitlines()),
        }
    except _ERRORS as exc:
        return {
            "ok": False,
            "dry_run": dry_run,
            "error": str(exc),
        }


__all__ = [
    "WorkflowError",
    "rtree_close_branch",
    "rtree_inspect",
    "rtree_publish",
    "rtree_push",
    "rtree_setup",
    "rtree_state_fold",
    "rtree_validate",
]
