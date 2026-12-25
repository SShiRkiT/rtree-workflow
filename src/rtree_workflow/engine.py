"""Public deterministic operations for R-Tree projects."""

import json
import os
import re
import stat
from copy import deepcopy
from pathlib import Path
from typing import Any, cast

from . import _markdown, git_ops
from .policy import audit_paths, default_sections, scan_root, validate_manifest
from ._files import (
    documents,
    files_under,
    hook_templates,
    local_path,
    render,
    sha256,
    template_root,
    write_bytes,
)
from .detector import detect, project_root
from .git_ops import (
    assert_git_root,
    current_branch,
    find_ancestor_git_root,
    hook_digests,
    hooks_directory,
    install_hooks,
    plan_hooks,
    ref_commit,
    snapshot_to_workflow_branch,
)
from .models import (
    GIT_MODEL_V1,
    GIT_MODEL_V2,
    HOOK_NAMES,
    LINE_LIMITS,
    MANIFEST_PATH,
    PUBLISH_BRANCH,
    PUBLISH_REF,
    REQUIRED_FILES,
    SKILL_DIR,
    TEMPLATE_VERSION,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    WORKFLOW_SKILL,
    Manifest,
    ManifestData,
    Migration,
    Mode,
    ProjectFacts,
    PublishPolicyData,
    WorkflowError,
)

SNAPSHOT_MESSAGE = "chore(rtree): snapshot workflow metadata"

_Result = dict[str, Any]
_ERRORS = (OSError, UnicodeError, WorkflowError, ValueError)
_DRAFTS = (".scratch", ".misc", ".git")
_SCRATCH_IGNORE = ".rtree/.scratch/.gitignore"
_TOPIC_PREFIXES = ("feat/", "fix/", "refactor/", "hotfix/")
_METADATA_PATHS = ("AGENTS.md", ".rtree")
_V1_TEMPLATE_VERSION = "1.0.0"
_V1_AGENTS_HASH = (
    "4356d7c0dd2a5d351287fd58c531c62bfae474116df5a04cdb660fea583edc61"
)
_V1_HOOK_HASHES = {
    "pre-merge-commit": (
        "7697984e899ed80b338d5a9e2664dd7acda552c236384f7cd2aaca47fa012ae6"
    ),
    "pre-push": (
        "65cd47617406123b9feea731adb259a62d28a2d65aff88caea5650b84277ba04"
    ),
}


_V2_LEGACY_HOOK_HASHES = {
    "pre-merge-commit": "8862b76a8cf370e7823b55b83f7801b3ce6da425ef00e07fb8c6b19ca0fa5f91",
    "pre-push": "58142249d36bf7758e36a1daeb2d126590f9781a192df2942c8d6cd5c93f50bb",
}

_M05_HOOK_HASHES = {
    "pre-merge-commit": (
        "27e06ae80d777a9b71050e2a1b9dced67faaf86021ba0823c4b10576924f4385"
    ),
    "pre-push": (
        "094e401bbb7fa6c9c9d09b7981b73f78da0f68e3439828388e4ef8a412ced23f"
    ),
}


def _policy_sections(previous: _Result, status: str) -> dict[str, dict[str, object]]:
    """Fill missing sections only in a new or known legacy manifest."""
    if status == "invalid":
        raise WorkflowError(f"清单无效，请人工修复：{MANIFEST_PATH}")
    version = previous.get("template_version")
    sections = default_sections()
    if status == "present":
        if version == TEMPLATE_VERSION:
            validate_manifest(previous)
        elif version not in (_V1_TEMPLATE_VERSION, "2.0.0"):
            raise WorkflowError(f"不支持升级清单模板版本：{version!r}")
        for name in sections:
            if name in previous:
                sections[name] = previous[name]
    validate_manifest({"template_version": TEMPLATE_VERSION, **sections})
    return sections


def _manifest(root: Path) -> tuple[_Result, str]:
    path = local_path(root, MANIFEST_PATH)
    if not path.exists():
        return {}, "missing"
    if not path.is_file():
        raise WorkflowError(f"清单路径不是普通文件：{MANIFEST_PATH}")
    try:
        return git_ops.decode_manifest(path.read_bytes()), "present"
    except (ValueError, WorkflowError):
        return {}, "invalid"


def _hashes(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {key: digest for key, digest in value.items()
            if isinstance(key, str) and isinstance(digest, str)}


def _migration_history(value: Any) -> list[Migration]:
    if not isinstance(value, list):
        return []
    history: list[Migration] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        source, dest, digest = (item.get(key) for key in (
            "source", "destination", "sha256"
        ))
        if isinstance(source, str) and isinstance(dest, str):
            if isinstance(digest, str):
                history.append({
                    "source": source,
                    "destination": dest,
                    "tracked": item.get("tracked") is True,
                    "sha256": digest,
                })
    return history


def _git_model(manifest: _Result) -> str:
    model = manifest.get("git_model", GIT_MODEL_V1)
    if model not in (GIT_MODEL_V1, GIT_MODEL_V2):
        raise WorkflowError(f"清单中的 Git 模型无效：{model!r}")
    return model


def _managed_documents() -> dict[str, Path]:
    """Return generated templates plus the optional workflow Skill asset."""
    result = documents()
    skill = template_root() / ".rtree/.misc/.skill/rtree-workflow/SKILL.md"
    if skill.is_file():
        result[WORKFLOW_SKILL] = skill
    return result


def _template_hashes() -> dict[str, str]:
    return {
        name: sha256(file.read_bytes())
        for name, file in _managed_documents().items()
    }


def _manifest_data(
    previous: _Result,
    hooks: dict[str, str],
    *,
    git_model: str = GIT_MODEL_V2,
    migrations: list[Migration] | None = None,
    managed_agents: bool | None = None,
    policy_sections: dict[str, dict[str, object]] | None = None,
) -> ManifestData:
    records = _migration_history(previous.get("migrated_rules"))
    for migration in migrations or []:
        if not any(
            item["source"] == migration["source"]
            and item["sha256"] == migration["sha256"]
            for item in records
        ):
            records.append(migration)
    sections = policy_sections if policy_sections is not None else _policy_sections(
        previous, "present" if previous else "missing",
    )
    return Manifest(
        template_version=TEMPLATE_VERSION,
        branch=WORKFLOW_BRANCH,
        hooks_sha256=hooks,
        migrated_rules=records,
        managed_agents=(
            previous.get("managed_agents") is True
            if managed_agents is None else managed_agents
        ),
        templates_sha256=_template_hashes(),
        git_model=git_model,
        publish_branch=PUBLISH_BRANCH if git_model == GIT_MODEL_V2 else "",
        publish_policy=cast(PublishPolicyData, sections["publish_policy"]),
        workspace_hygiene=sections["workspace_hygiene"],
    ).to_dict()


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
            + "\n").encode("utf-8")


def _digest_optional(path: Path) -> str | None:
    return sha256(path.read_bytes()) if path.is_file() else None


def _is_spec_repository(root: Path) -> bool:
    agents = local_path(root, "AGENTS.md")
    template = root / "templates/root/AGENTS.md.tpl"
    if not agents.is_file() or not template.is_file():
        return False
    return "规范母库" in agents.read_bytes().decode("utf-8", errors="replace")


def _branch_archive_inventory(root: Path) -> _Result:
    """Read archive records through the lazily loaded archive core."""
    from .branch_archive import inspect_archives

    return inspect_archives(root)


def _inspect(root: Path) -> _Result:
    facts = detect(root)
    metadata = local_path(root, ".rtree")
    if metadata.exists() and not metadata.is_dir():
        raise WorkflowError(".rtree 路径不是目录。")
    meta: list[tuple[str, str]] = []
    if metadata.is_dir():
        meta = [(file.relative_to(root).as_posix(), sha256(file.read_bytes()))
                for file in files_under(metadata, skip=(".scratch", ".git"))]
    manifest, state = _manifest(root)
    model = _git_model(manifest) if state == "present" else None
    publish_head: str | None = None
    private_remotes: list[str] = []
    inventory: _Result = {"records": [], "errors": [], "warnings": [], "info": []}
    git: _Result = {
        "branch": None,
        "head": None,
        "workflow_branch_exists": False,
        "workflow_head": None,
        "hooks_sha256": {},
        "ancestor_root": None,
    }
    if facts.state == "GitRepo":
        assert_git_root(root)
        workflow_head = ref_commit(root, WORKFLOW_REF)
        publish_head = ref_commit(root, PUBLISH_REF)
        private_remotes = git_ops.get_private_backup_remotes(root)
        inventory = _branch_archive_inventory(root)
        git.update(
            branch=current_branch(root),
            head=ref_commit(root, "HEAD"),
            workflow_branch_exists=workflow_head is not None,
            workflow_head=workflow_head,
            publish_branch_exists=publish_head is not None,
            publish_head=publish_head,
            hooks_sha256=hook_digests(root),
            hooks_path=str(hooks_directory(root)),
        )
    else:
        ancestor_root = find_ancestor_git_root(root)
        if ancestor_root is not None:
            git["ancestor_root"] = str(ancestor_root)
    manifest_path = local_path(root, MANIFEST_PATH)
    metadata_hash = sha256(_json_bytes(meta)) if metadata.is_dir() else None
    canonical_hooks = {
        name: sha256(content) for name, content in hook_templates().items()
    } if facts.state == "GitRepo" else {}
    expected = {
        "template_version": TEMPLATE_VERSION,
        "branch": WORKFLOW_BRANCH,
        "hooks_sha256": canonical_hooks,
        "templates_sha256": _template_hashes(),
        "git_model": model,
        "publish_branch": PUBLISH_BRANCH if model == GIT_MODEL_V2 else "",
    }
    current = (
        state == "present"
        and git["hooks_sha256"] == canonical_hooks
        and all(manifest.get(key) == value for key, value in expected.items())
    )
    return {
        "ok": True,
        "path": str(root),
        "state": facts.state,
        "project_name": facts.project_name,
        "commands": facts.commands,
        "rules": facts.rules,
        "is_spec_repository": _is_spec_repository(root),
        "git": git,
        "git_model": model,
        "publish_branch": {
            "name": PUBLISH_BRANCH,
            "exists": publish_head is not None,
            "oid": publish_head,
        },
        "private_backup_remotes": private_remotes,
        "branch_archives": inventory["records"],
        "branch_archive_diagnostics": {
            key: inventory[key] for key in ("errors", "warnings", "info")
        },
        "rtree": {
            "exists": metadata.is_dir(),
            "files": len(meta),
            "sha256": metadata_hash,
        },
        "manifest": {
            "status": state,
            "current": current,
            "sha256": _digest_optional(manifest_path),
            "data": manifest,
        },
    }


def _failure(exc: Exception) -> _Result:
    return {"ok": False, "error": str(exc)}


def rtree_inspect(path: str | Path) -> _Result:
    """Read project, Git, rule, and fingerprint state without changing it."""
    try:
        return _inspect(project_root(path))
    except _ERRORS as exc:
        return _failure(exc)


def _proposal(root: Path, mode: Mode) -> _Result:
    if mode not in ("takeover", "non_invasive"):
        raise WorkflowError(f"未知模式：{mode}")
    status = _inspect(root)
    previous = status["manifest"]["data"]
    records = _migration_history(previous.get("migrated_rules"))
    create: list[str] = []
    retain: list[str] = []
    replace: list[str] = []
    migrations: list[Migration] = []
    conflicts: list[str] = []
    warnings: list[str] = []
    unmanaged = []
    history = {(item["source"], item["sha256"]) for item in records}
    for rule in status["rules"]:
        name = rule["path"]
        if name == "AGENTS.md" and previous.get("managed_agents") is True:
            continue
        if (name, rule["sha256"]) in history and name != "AGENTS.md":
            continue
        unmanaged.append(rule)
        if mode == "non_invasive":
            retain.append(name)
            continue
        target = f"{SKILL_DIR}/{name}"
        archive = local_path(root, target)
        if archive.exists() and (
            not archive.is_file() or _digest_optional(
                archive) != rule["sha256"]
        ):
            conflicts.append(f"迁移归档已存在且内容不同：{target}")
        migrations.append({"source": name, "destination": target,
                           "tracked": rule["tracked"],
                           "sha256": rule["sha256"]})
        (replace if name == "AGENTS.md" else retain).append(name)

    for name in _managed_documents():
        target_path = local_path(root, name)
        if target_path.exists():
            if not target_path.is_file():
                conflicts.append(f"模板目标不是普通文件：{name}")
            elif name not in replace and name not in retain:
                retain.append(name)
        else:
            create.append(name)
    sections = None
    try:
        sections = _policy_sections(previous, status["manifest"]["status"])
    except WorkflowError as exc:
        conflicts.append(str(exc))
    if status["manifest"]["status"] == "missing":
        create.append(MANIFEST_PATH)
    elif status["manifest"]["status"] == "present":
        retain.append(MANIFEST_PATH)
    for folder in (".rtree/.scratch", ".rtree/.state-files",
                   ".rtree/.decisions-files"):
        place = local_path(root, folder)
        if place.exists() and not place.is_dir():
            conflicts.append(f"模板目录被非目录占用：{folder}")
        elif not place.exists():
            create.append(f"{folder}/")
    hooks: list[str] = []
    git_init = "reuse"
    ancestor_root = status["git"]["ancestor_root"]
    if status["state"] == "GitRepo":
        try:
            _, hook_changes = plan_hooks(root, {})
            hooks = list(hook_changes)
        except WorkflowError as exc:
            conflicts.append(str(exc))
        if status["git_model"] == GIT_MODEL_V1:
            conflicts.append("已初始化为 v1；请显式升级至 v2 后再初始化。")
        if status["git"]["head"] is None:
            warnings.append("已有仓库没有首提交；初始化将创建共享空根提交。")
    elif ancestor_root is not None:
        git_init = "blocked_nested_git"
        warnings.append(
            f"目标位于已有 Git 仓库（{ancestor_root}）内部，禁止嵌套建仓"
            "（init_git=true 将被拒绝）；请更换到仓库外目录，"
            "或使用 init_git=false 跳过建仓。"
        )
    else:
        git_init = (
            "empty_v2" if status["state"] == "Empty"
            else "empty_v2_after_confirmation"
        )
        hooks = list(HOOK_NAMES)
        if status["state"] == "LocalCodeNoGit":
            warnings.append("新建 Git 仓库需明确确认，不会暂存现有业务文件。")
    if status["is_spec_repository"]:
        conflicts.append("目标是规范母库；不执行客户项目初始化或接管。")
    if any(rule["tracked"] for rule in status["rules"]):
        warnings.append("检测到已追踪规则；不会移出索引或重写客户分支历史。")
    if mode == "non_invasive" and unmanaged:
        warnings.append("非侵入模式保留原有规则，不迁移或改写它们。")
    return {"ok": not conflicts, "path": str(root), "mode": mode,
            "state": status["state"], "project_name": status["project_name"],
            "branch": WORKFLOW_BRANCH, "create": create, "retain": retain,
            "replace": replace, "migrations": migrations,
            "install_hooks": hooks,
            "git_init": git_init,
            "needs_confirmation": bool(unmanaged), "warnings": warnings,
            "conflicts": conflicts,
            "template_version": TEMPLATE_VERSION,
            **(sections or {}),
            "fingerprint": sha256(_json_bytes([mode, status, sections]))}


def rtree_plan(path: str | Path, mode: Mode = "takeover") -> _Result:
    """Describe initialization and takeover writes without making them."""
    try:
        return _proposal(project_root(path), mode)
    except _ERRORS as exc:
        return _failure(exc)


def _git_project_root(path: Path | str) -> Path:
    root = project_root(path)
    if not local_path(root, ".git").exists():
        raise WorkflowError(f"目标不是 Git 工作区根目录：{root}")
    assert_git_root(root)
    return root


def publish(
    root: Path | str,
    *,
    source: str | None = None,
    version: str | None = None,
    upstream_commit: str | None = None,
    strategy: str = "ff_only",
    dry_run: bool = False,
    message: str | None = None,
) -> dict[str, Any]:
    """Publish the product tree and optional version tags on the clean line."""
    try:
        path = _git_project_root(root)
        if ref_commit(path, PUBLISH_REF) is None:
            raise WorkflowError(f"请先升级至 v2 并建立 {PUBLISH_BRANCH} 分支。")
        workflow = ref_commit(path, WORKFLOW_REF)
        if workflow is None:
            raise WorkflowError(f"缺少可信策略来源：{WORKFLOW_BRANCH}")
        git_ops.publish_manifest(path, workflow)
        return git_ops.publish_clean_tree(
            path,
            source=source,
            version=version,
            upstream_commit=upstream_commit,
            strategy=strategy,
            dry_run=dry_run,
            message=message,
        )
    except _ERRORS as exc:
        return {
            **_failure(exc),
            "dry_run": dry_run,
            "audit": {"violations": []},
            "message": None,
            "message_warnings": [],
            "pending_commits": [],
        }


def archive_branch(
    root: Path | str,
    *,
    branch: str,
    merge_commit: str,
    confirmed: bool = False,
) -> dict[str, Any]:
    """Archive and delete an integrated branch after explicit confirmation."""
    try:
        return git_ops.archive_branch(
            _git_project_root(root),
            branch=branch,
            merge_commit=merge_commit,
            confirmed=confirmed,
        )
    except _ERRORS as exc:
        return _failure(exc)


def abandon_branch(
    root: Path | str,
    *,
    branch: str,
    reason: str,
    confirmed: bool = False,
    superseded_by: str | None = None,
    confirm_token: str | None = None,
) -> dict[str, Any]:
    """Preview or confirm archival of a branch with unmerged development."""
    try:
        path = _git_project_root(root)
        from .branch_archive import abandon_branch as abandon

        return abandon(
            path,
            branch=branch,
            reason=reason,
            confirmed=confirmed,
            superseded_by=superseded_by,
            confirm_token=confirm_token,
        )
    except _ERRORS as exc:
        return _failure(exc)


def _semantic_todos(root: Path, facts: ProjectFacts) -> list[dict[str, str]]:
    topics = {
        "README.md": "产品定位、安装与首个使用示例",
        ".rtree/OVERVIEW.md": "架构、目标、依赖与业务主链路",
        ".rtree/CONTEXT.md": "领域术语、实体与边界",
        ".rtree/STATE.md": "实际研发阶段、任务节点及验收标准",
        ".rtree/DECISION.md": "已确认方向及对应可核实的决策记录",
    }
    templates = documents()
    result: list[dict[str, str]] = []
    for name, topic in topics.items():
        file = local_path(root, name)
        initial = render(templates[name], facts.project_name, facts.commands)
        if file.is_file() and file.read_bytes() == initial:
            result.append({"path": name, "todo": topic})
    entry = local_path(root, "AGENTS.md").read_bytes()
    if "TBD（待项目确认）".encode("utf-8") in entry:
        result.extend(
            {"path": "AGENTS.md", "todo": f"确认 {name} 工程命令"}
            for name, value in facts.commands.items()
            if value is None
        )
    return result


def rtree_apply(
    path: str | Path,
    mode: Mode = "takeover",
    init_git: bool = True,
    confirmed: bool = False,
    *,
    expected_fingerprint: str | None = None,
) -> _Result:
    """Apply a preflighted proposal; archive original rules before writing."""
    changed: list[str] = []
    plan: _Result = {}
    local_exclude = None
    try:
        root = project_root(path)
        plan = _proposal(root, mode)
        if (expected_fingerprint is not None
                and expected_fingerprint != plan["fingerprint"]):
            return {"ok": False, "needs_confirmation": True, "plan": plan,
                    "error": "已确认提案已过期，请复核并重新确认。",
                    "changed": changed}
        if plan["needs_confirmation"] and not confirmed:
            return {"ok": False, "needs_confirmation": True, "plan": plan,
                    "changed": changed}
        if not plan["ok"]:
            raise WorkflowError("存在初始化冲突，请先检查 plan.conflicts。")
        state = plan["state"]
        if init_git and plan["git_init"] == "blocked_nested_git":
            raise WorkflowError("目标位于已有 Git 仓库，拒绝嵌套建仓。")
        initialize = init_git and (state == "Empty" or (
            state == "LocalCodeNoGit" and confirmed
        ))
        if _proposal(root, mode) != plan:
            raise WorkflowError("目标状态已变化，请重新生成提案。")
        facts = detect(root)
        previous, _ = _manifest(root)
        git_repo = initialize or state == "GitRepo"
        if initialize or (
            state == "GitRepo" and (
                _git_model(previous) != GIT_MODEL_V2
                or ref_commit(root, WORKFLOW_REF) is None
                or ref_commit(root, PUBLISH_REF) is None
            )
        ):
            old_refs = {ref: ref_commit(root, ref) for ref in (
                WORKFLOW_REF, PUBLISH_REF
            )} if not initialize else {}
            bootstrap = git_ops.init_v2_repo(root)
            if not bootstrap["ok"]:
                raise WorkflowError(str(bootstrap["error"]))
            if initialize:
                changed.append("git:init:v2")
            for name, ref in ((WORKFLOW_BRANCH, WORKFLOW_REF),
                              (PUBLISH_BRANCH, PUBLISH_REF)):
                if old_refs.get(ref) is None:
                    changed.append(f"git:branch:{name}")
        if git_repo:
            directory, hooks = plan_hooks(root, {})
            local_exclude = git_ops.ensure_local_model_exclude(root)
            if not local_exclude["ok"]:
                raise WorkflowError(str(local_exclude["error"]))
            if local_exclude["added"]:
                changed.append(git_ops.LOCAL_EXCLUDE_CHANGE)
        for migration in plan["migrations"]:
            source = local_path(root, migration["source"])
            archive = local_path(root, migration["destination"])
            content = source.read_bytes()
            if sha256(content) != migration["sha256"]:
                raise WorkflowError(f"迁移源已变化：{migration['source']}")
            if archive.exists() and archive.read_bytes() != content:
                raise WorkflowError(f"迁移归档已变化：{migration['destination']}")
            if write_bytes(archive, content):
                changed.append(migration["destination"])
        managed = previous.get("managed_agents") is True
        for name, template in _managed_documents().items():
            target = local_path(root, name)
            if target.exists() and name not in plan["replace"]:
                continue
            if write_bytes(target, render(template, facts.project_name,
                                          facts.commands)):
                changed.append(name)
            if name == "AGENTS.md":
                managed = True
        scratch = local_path(root, ".rtree/.scratch")
        if not scratch.exists():
            scratch.mkdir()
            changed.append(".rtree/.scratch/")
        hook_status = {}
        if git_repo:
            changed.extend(f"git:hook:{name}" for name in install_hooks(
                directory, hooks
            ))
            hook_status = hook_digests(root)
        manifest = _manifest_data(
            previous,
            hook_status,
            git_model=GIT_MODEL_V2,
            migrations=plan["migrations"],
            managed_agents=managed,
            policy_sections={name: plan[name] for name in default_sections()},
        )
        if write_bytes(local_path(root, MANIFEST_PATH), _json_bytes(manifest)):
            changed.append(MANIFEST_PATH)
        todo = _semantic_todos(root, facts)
        return {"ok": True, "needs_confirmation": False, "plan": plan,
                "changed": changed, "semantic_todos": todo,
                "manifest": manifest, "local_exclude": local_exclude}
    except _ERRORS as exc:
        return {**_failure(exc), "changed": changed, "plan": plan,
                "needs_confirmation": False, "local_exclude": local_exclude}


def _validate_manifest(
    root: Path, hooks: dict[str, str], manifest: _Result, status: str,
    model: str,
) -> list[str]:
    if status in ("missing", "invalid"):
        label = "缺失" if status == "missing" else "无效"
        return [f"{label}模板指纹清单：{MANIFEST_PATH}"]
    errors: list[str] = []
    version = manifest.get("template_version")
    legacy_templates = model == GIT_MODEL_V1 and version == _V1_TEMPLATE_VERSION
    if version != TEMPLATE_VERSION and not legacy_templates:
        errors.append(f"模板版本过期：{MANIFEST_PATH}，应为 {TEMPLATE_VERSION}")
    if manifest.get("branch") != WORKFLOW_BRANCH:
        errors.append(f"清单分支漂移：{MANIFEST_PATH}，应为 {WORKFLOW_BRANCH}")
    if model == GIT_MODEL_V2 and manifest.get("publish_branch") != PUBLISH_BRANCH:
        errors.append(f"清单发布分支漂移：{MANIFEST_PATH}，应为 {PUBLISH_BRANCH}")
    if manifest.get("hooks_sha256") != hooks:
        errors.append(f"清单中的 Git 钩子 SHA256 与实际文件不一致：{MANIFEST_PATH}")
    if "templates_sha256" in manifest or model == GIT_MODEL_V2:
        expected = _template_hashes()
        if legacy_templates:
            expected.pop(_SCRATCH_IGNORE, None)
            expected["AGENTS.md"] = _V1_AGENTS_HASH
        if manifest.get("templates_sha256") != expected:
            errors.append(f"模板 SHA256 已过期：{MANIFEST_PATH}")
    migrations = manifest.get("migrated_rules")
    if not isinstance(migrations, list):
        errors.append(f"缺少迁移列表：{MANIFEST_PATH}")
    else:
        history = _migration_history(migrations)
        if len(history) != len(migrations):
            errors.append(f"迁移列表存在无效记录：{MANIFEST_PATH}")
        for record in history:
            name = record["destination"]
            if not name.startswith(f"{SKILL_DIR}/"):
                errors.append(f"迁移归档不在允许目录：{name}")
            elif _digest_optional(local_path(root, name)) != record["sha256"]:
                errors.append(f"迁移归档缺失或 SHA256 不匹配：{name}")
    return errors


def _check_documents(
    root: Path, errors: list[str], metrics: _Result, *, git_model: str,
) -> None:
    candidates: list[Path] = []
    for name in REQUIRED_FILES:
        path = local_path(root, name)
        if not path.is_file():
            errors.append(f"缺少必备文件：{name}")
        elif name == "AGENTS.md":
            candidates.append(path)
    metadata = local_path(root, ".rtree")
    if metadata.is_dir():
        candidates.extend(path for path in files_under(metadata, skip=_DRAFTS)
                          if path.suffix.lower() == ".md")
    metrics["markdown_files"] = len(candidates)
    for path in candidates:
        name = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeError:
            errors.append(f"Markdown 文件不是有效 UTF-8：{name}")
            continue
        count = len(text.splitlines())
        if name in LINE_LIMITS:
            metrics["line_counts"][name] = count
            if count > LINE_LIMITS[name]:
                errors.append(f"{name} 超出行数门禁：{count} > {LINE_LIMITS[name]}")
        for line, target in _markdown.broken_links(root, path, text):
            errors.append(f"{name}:{line} Markdown 断链：{target}")
        for line, token in _markdown.placeholders(text):
            errors.append(f"{name}:{line} 未替换占位符：{token}")
        if name == "AGENTS.md":
            labels = {
                "legacy_rules_section": "含旧「R-Tree 核心工作流铁律」章节",
                "missing_misc_route": "缺少 .rtree/.misc/ 路由",
                "legacy_workflow_branch": "含旧 workflow 分支引用或 Git 规范",
            }
            drift = _markdown.agents_drift(text)
            if git_model == GIT_MODEL_V1 and not any(
                _markdown._branch_line(line) != line
                for _, line, commands in _markdown._entry_lines(text)
                if not commands
            ):
                drift = [code for code in drift if code != "legacy_workflow_branch"]
            errors.extend(f"AGENTS.md {labels[code]}" for code in drift)


def _state_semantics(value: str) -> str | None:
    text = value.strip().lower()
    if not text or text.startswith("[填写："):
        return None
    marker = re.match(r"^`?\[([ >x-])\]`?", text)
    if marker:
        return {
            " ": "pending", ">": "active", "x": "completed", "-": "cancelled",
        }[marker.group(1)]
    if re.match(r"^(?:已取消|取消|cancelled\b|canceled\b)", text):
        return "cancelled"
    if any(token in text for token in (
        "已完成", "完成", "accepted", "implemented",
    )):
        return "completed"
    if any(token in text for token in (
        "进行中", "实施中", "in progress",
    )):
        return "active"
    if any(token in text for token in ("待办", "未开始", "proposed", "pending")):
        return "pending"
    return None


def _read_detail_state(path: Path) -> tuple[str | None, int | None]:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return None, None
    patterns = (
        re.compile(
            r"^\s*(?:[-*+]\s+)?\*\*(?:状态|当前状态)：\*\*\s*(.+?)\\?\s*$"
        ),
        re.compile(r"^\s*\|\s*当前状态\s*\|\s*([^|]+)\|"),
    )
    for number, line in enumerate(lines, 1):
        for pattern in patterns:
            match = pattern.match(line)
            if match:
                return _state_semantics(match.group(1)), number
    return None, None


def _cancelled_detail_warnings(
    root: Path, detail: Path, actual: str | None,
) -> list[str]:
    """Report missing fields only for explicitly cancelled task nodes."""
    name = detail.relative_to(root).as_posix()
    warnings: list[str] = []
    if actual is None:
        warnings.append(f"取消节点 {name} 缺少明确状态：[-] 已取消")
    try:
        text = detail.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return warnings
    fields: dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(
            r"^\s*(?:[-*+]\s+)?\*\*(取消原因|归档引用|替代依据)：\*\*"
            r"\s*(.*?)\\?\s*$",
            line,
        )
        if match:
            fields[match.group(1)] = match.group(2).strip().strip("`").strip()
    if not fields.get("取消原因"):
        warnings.append(f"取消节点 {name} 缺少非空取消原因")
    archive = fields.get("归档引用", "")
    if not archive:
        warnings.append(f"取消节点 {name} 缺少归档引用（可先记录拟归档引用）")
    elif not re.search(
        r"refs/tags/archive/abandoned/(?:feat|fix|refactor)/[^\s`]+/"
        r"(?:[0-9a-f]{64}|[0-9a-f]{40})(?=[`\s]|$)", archive,
    ):
        warnings.append(f"取消节点 {name} 归档引用须为完整 abandoned Tag 引用")
    for number in re.findall(r"ADR-(\d{4})", fields.get("替代依据", "")):
        directory = local_path(root, ".rtree/.decisions-files")
        if not any(directory.glob(f"{number}-*.md")):
            warnings.append(f"取消节点 {name} 替代依据指向缺失 ADR-{number}")
    return warnings


_FOCUS_HEADING = re.compile(r"当前研发焦点|current\s+focus", re.I)
_FOCUS_LEADING_MARKER = re.compile(r"^\s*[-*+]\s+`?\[([ >xX-])\]`?")
_FOCUS_INLINE_TERMINAL = re.compile(
    r"(?:^\s*\|\s*|[：:|｜]\s*)`?\[([xX-])\]`?(?=$|[\s：:|｜，。；])"
)
_FOCUS_ACTIVE_HINT = re.compile(
    r"`?\[>\]`?|进行中|实施中|阻塞|blocked|in\s+progress", re.I,
)
_FOCUS_TERMINAL_TEXT = re.compile(
    r"(?:[（(]\s*(?P<paren>已完成|已发版|已取消|已废弃|已归档"
    r"|cancelled|canceled)(?:[，,;；\s][^）)]*)?[）)]"
    r"|[：:|｜]\s*(?P<sep>已完成|已发版|已取消|已废弃|已归档)"
    r"|^\s*[-*+]\s+(?P<lead>已完成|已发版|已取消)(?:[：:，。；\s]|$))",
    re.I,
)
_FOCUS_STATE_LINK = re.compile(
    r"\]\((?:<)?([^)>]*\.state-files/[^)>]+)(?:>)?\)"
)


def _resolve_state_detail(root: Path, target: str) -> tuple[str, Path]:
    if target.startswith(".state-files/"):
        normalized = ".rtree/" + target
    elif not target.startswith(".rtree/"):
        normalized = ".rtree/" + target.lstrip("./")
    else:
        normalized = target
    return normalized, local_path(root, normalized)


def _focus_warning(line: int, label: str) -> str:
    return (
        f"STATE.md:{line} 「当前研发焦点」仅保留进行中（[>]）或阻塞节点，"
        f"建议将{label}条目移出至「阶段进度总览」与「最近更新」"
    )


def _state_focus_warnings(root: Path) -> list[str]:
    """Gently warn when Current Focus still lists completed or cancelled items."""
    state = local_path(root, ".rtree/STATE.md")
    if not state.is_file():
        return []
    try:
        text = state.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return []
    warnings: list[str] = []
    focus_level = 0
    for number, line in _markdown._unfenced(_markdown._without_comments(text)):
        heading = _markdown._HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if focus_level and level <= focus_level:
                focus_level = 0
            if _FOCUS_HEADING.search(heading.group(2)):
                focus_level = level
            continue
        if not focus_level or not line.strip():
            continue
        leading = _FOCUS_LEADING_MARKER.match(line)
        if leading:
            mark = _state_semantics(f"[{leading.group(1)}]")
            if mark in ("completed", "cancelled"):
                label = "已完成" if mark == "completed" else "已取消"
                warnings.append(_focus_warning(number, label))
            continue
        if not _FOCUS_ACTIVE_HINT.search(line):
            inline = _FOCUS_INLINE_TERMINAL.search(line)
            if inline:
                mark = _state_semantics(f"[{inline.group(1)}]")
                label = "已完成" if mark == "completed" else "已取消"
                warnings.append(_focus_warning(number, label))
                continue
            terminal = _FOCUS_TERMINAL_TEXT.search(line)
            if terminal:
                raw = (
                    terminal.group("paren")
                    or terminal.group("sep")
                    or terminal.group("lead")
                    or ""
                ).lower()
                if raw in ("已取消", "已废弃", "cancelled", "canceled"):
                    label = "已取消"
                elif raw == "已发版":
                    label = "已发版"
                else:
                    label = "已完成"
                warnings.append(_focus_warning(number, label))
                continue
        linked_states: list[str] = []
        for target in _FOCUS_STATE_LINK.findall(line):
            _, detail = _resolve_state_detail(root, target)
            if detail.is_file():
                actual, _ = _read_detail_state(detail)
                if actual:
                    linked_states.append(actual)
        if "active" not in linked_states:
            if "completed" in linked_states:
                warnings.append(_focus_warning(number, "已完成"))
            elif "cancelled" in linked_states:
                warnings.append(_focus_warning(number, "已取消"))
    return warnings


def _state_cross_checks(root: Path) -> tuple[list[str], list[str]]:
    """Cross-check STATE markers against explicit detail-file metadata."""
    state = local_path(root, ".rtree/STATE.md")
    if not state.is_file():
        return [], []
    try:
        lines = state.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return [], []
    link_pattern = re.compile(
        r"^\s*-\s+(?:[`']?)(?:\[([ >xX-])\])(?:[`']?).*?\]\((?:<)?"
        r"([^)>]*\.state-files/[^)>]+)(?:>)?\)"
    )
    errors: list[str] = []
    warnings: list[str] = []
    branch = current_branch(root) if local_path(root, ".git").exists() else None
    feature_branch = bool(branch and branch != WORKFLOW_BRANCH
                          and branch != "repo-publish")
    checked: set[Path] = set()
    for number, line in enumerate(lines, 1):
        match = link_pattern.match(line)
        if not match:
            continue
        marker = _state_semantics(f"[{match.group(1)}]")
        target, detail = _resolve_state_detail(root, match.group(2))
        if not detail.is_file():
            errors.append(f"STATE.md:{number} 指向缺失详档：{target}")
            continue
        actual, detail_line = _read_detail_state(detail)
        checked.add(detail)
        if marker == "cancelled" or actual == "cancelled":
            warnings.extend(_cancelled_detail_warnings(root, detail, actual))
        if marker is None or actual is None or marker == actual:
            continue
        location = f"{target}:{detail_line or 1}"
        message = (f"状态冲突：STATE.md:{number} 为 {marker}，"
                   f"详档 {location} 为 {actual}")
        if feature_branch:
            warnings.append(message + "；特性分支暂缓更新总索引")
        else:
            errors.append(message)
    directory = local_path(root, ".rtree/.state-files")
    if directory.is_dir():
        for detail in sorted(directory.rglob("*.md")):
            if detail in checked:
                continue
            actual, _ = _read_detail_state(detail)
            if actual == "cancelled":
                warnings.extend(_cancelled_detail_warnings(root, detail, actual))
    return errors, warnings


def _decision_semantics(value: str) -> str | None:
    text = value.strip().lower()
    if "accept" in text or "implement" in text or "采纳" in text or "接受" in text:
        return "accepted"
    if "supersed" in text or "取代" in text:
        return "superseded"
    if "roll" in text or "回滚" in text:
        return "rolled-back"
    if "deprecated" in text or "废弃" in text:
        return "deprecated"
    if "accept" in text or "implement" in text or "采纳" in text or "接受" in text:
        return "accepted"
    if "propos" in text or "提议" in text:
        return "proposed"
    return None


def _decision_cross_checks(root: Path) -> tuple[list[str], list[str]]:
    """Cross-check the decision index with formal ADR documents."""
    index = local_path(root, ".rtree/DECISION.md")
    if not index.is_file():
        return [], []
    try:
        lines = index.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return [], []
    link = re.compile(
        r"ADR-(?P<number>\d{4}).*?\]\((?:<)?(?P<path>[^)>]*\.decisions-files/[^)>]+)"
    )
    indexed: dict[str, tuple[str, str | None, int]] = {}
    errors: list[str] = []
    warnings: list[str] = []
    for number, line in enumerate(lines, 1):
        if "<!--" in line or "0000" in line:
            continue
        match = link.search(line)
        if not match:
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        status = cells[1] if len(cells) > 1 else line
        key = match.group("number")
        indexed[key] = (match.group("path").removeprefix("./"),
                        _decision_semantics(status), number)
    directory = local_path(root, ".rtree/.decisions-files")
    formal: dict[str, tuple[str, str | None, int]] = {}
    if directory.is_dir():
        for path in sorted(directory.glob("*.md")):
            match = re.match(r"(?P<number>\d{4})-", path.name)
            if not match or match.group("number") == "0000":
                continue
            actual, detail_line = _read_detail_state(path)
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError):
                text = ""
            decision_state = None
            for state_line in text.splitlines():
                match_state = re.match(r"^\s*\*\*状态：\*\*\s*(.+)", state_line)
                if match_state:
                    decision_state = _decision_semantics(
                        match_state.group(1).rstrip("\\")
                    )
                    break
            formal[match.group("number")] = (
                path.name, decision_state, detail_line or 1
            )
    for number, (target, indexed_state, line) in indexed.items():
        expected = formal.get(number)
        if expected is None:
            errors.append(f"DECISION.md:{line} 指向缺失 ADR：{target}")
            continue
        if Path(target).name != expected[0]:
            errors.append(f"ADR 编号/文件名不一致：DECISION.md:{line} {target}，"
                          f"实际 {expected[0]}")
        if (indexed_state and expected[1] and indexed_state != expected[1]
                and indexed_state != "proposed"):
            errors.append(f"ADR 状态冲突：DECISION.md:{line} 为 {indexed_state}，"
                          f"{expected[0]}:{expected[2]} 为 {expected[1]}")
    for number, (name, state, line) in formal.items():
        if number not in indexed:
            message = f"ADR 未登记：.rtree/.decisions-files/{name}:{line}"
            if state in {"accepted", "superseded", "deprecated", "rolled-back"}:
                errors.append(message)
            elif state != "proposed":
                warnings.append(message)
    return errors, warnings


def _workspace_policy_audit(
    root: Path, manifest: _Result, changes: list[dict[str, str]],
) -> list[dict]:
    violations = [
        {**item, "scope": "workspace_root"} for item in scan_root(root, manifest)
    ]
    for scope in ("staged", "unstaged", "untracked"):
        paths = git_ops.projected_paths({
            item["path"] for item in changes
            if item["scope"] == scope and not item["status"].startswith("D")
        })
        violations.extend(
            {**item, "scope": scope} for item in audit_paths(manifest, sorted(paths))
        )
    return violations


def _policy_error(item: dict) -> str:
    return f"发布策略违规（{item['scope']}）{item['path']}：{item['reason']}"


def rtree_sync_check(path: str | Path) -> _Result:
    """Report workspace policy violations and read-only synchronization reminders."""
    try:
        root = project_root(path)
        git_repo = local_path(root, ".git").exists()
        changes = git_ops.worktree_changes(root) if git_repo else []
        branch = current_branch(root) if git_repo else None
        manifest, status = _manifest(root)
        violations = []
        history_baseline = None
        try:
            if status == "missing" and not git_repo:
                manifest = {"template_version": TEMPLATE_VERSION, **default_sections()}
            validate_manifest(manifest)
            violations = _workspace_policy_audit(root, manifest, changes)
            if git_repo:
                committed, history_baseline = _committed_policy_audit(root, manifest)
                violations.extend(committed)
            else:
                git_ops.public_history_baseline(root, manifest, None)
        except WorkflowError as exc:
            policy_error = str(exc)
        else:
            policy_error = None
        state_errors, state_warnings = _state_cross_checks(root)
        focus_warnings = _state_focus_warnings(root)
        return _sync_report(
            branch, changes, violations, history_baseline,
            state_errors, state_warnings, focus_warnings,
            policy_error=policy_error, git_repo=git_repo,
        )
    except _ERRORS as exc:
        return _failure(exc)


def _sync_report(
    branch: str | None, changes: list[dict[str, str]], violations: list[dict],
    history_baseline: _Result | None, state_errors: list[str],
    state_warnings: list[str], focus_warnings: list[str], *,
    policy_error: str | None = None, git_repo: bool = True,
) -> _Result:
    """Format one sync report from completed checks without sharing their state."""
    changes = deepcopy(changes)
    violations = deepcopy(violations)
    history_baseline = deepcopy(history_baseline)
    state_errors = list(state_errors)
    state_warnings = list(state_warnings)
    focus_warnings = list(focus_warnings)
    warnings: list[str] = _history_baseline_warnings(history_baseline)
    paths = {change["path"] for change in changes}
    rtree_paths = {path for path in paths if path.startswith(".rtree/")}
    state_paths = {path for path in rtree_paths if ".state-files/" in path}
    decision_paths = {path for path in rtree_paths if ".decisions-files/" in path}
    mainline = branch == WORKFLOW_BRANCH
    suggestions: list[dict[str, Any]] = []

    source_paths = {path for path in paths if (
        path.startswith(("src/", "templates/", "skills/"))
        or ("/" not in path and path.endswith((".py", ".toml", ".yaml", ".yml")))
    )}
    if source_paths and not state_paths:
        suggestions.append({"target": ".rtree/.state-files/",
                            "reason": "源码、模板或 Skill 有变更但未更新功能详档。",
                            "triggers": sorted(source_paths), "priority": "medium"})
    if (state_paths or source_paths) and ".rtree/STATE.md" not in paths:
        reason = ("同步 STATE.md 总索引。" if mainline else
                  "特性分支暂缓改总索引，合回后再同步 STATE.md")
        suggestions.append({"target": ".rtree/STATE.md", "reason": reason,
                            "triggers": sorted(state_paths | source_paths),
                            "priority": "high" if mainline else "low"})
    formal_decisions = {path for path in decision_paths
                        if not path.endswith("0000-adr-template.md")}
    if formal_decisions and ".rtree/DECISION.md" not in paths:
        suggestions.append({"target": ".rtree/DECISION.md",
                            "reason": "ADR 文件已变更但决策索引未同步。",
                            "triggers": sorted(formal_decisions), "priority": "high"})
    structural = {change["path"] for change in changes
                  if change["status"].startswith(("A", "D")) and
                  change["path"].startswith(("src/", "templates/", "skills/"))}
    if structural and ".rtree/OVERVIEW.md" not in paths:
        suggestions.append({"target": ".rtree/OVERVIEW.md",
                            "reason": "顶层源码、模板或 Skill 拓扑变更，建议检查 OVERVIEW.md。",
                            "triggers": sorted(structural), "priority": "low"})
    errors = [_policy_error(item) for item in violations] + state_errors
    warnings.extend(state_warnings + focus_warnings)
    suggestions.extend(
        {"target": ".rtree/.state-files/", "reason": warning,
         "triggers": [], "priority": "medium"}
        for warning in state_warnings
    )
    suggestions.extend(
        {"target": ".rtree/STATE.md", "reason": warning,
         "triggers": [".rtree/STATE.md"], "priority": "low"}
        for warning in focus_warnings
    )
    if policy_error:
        errors.insert(0, policy_error)
    summary = f"检测到 {len(changes)} 项工作区变更，生成 {len(suggestions)} 条同步提醒。"
    if violations or policy_error:
        summary += " 发布策略门禁未通过，请升级清单或清理违规路径后重新检查。"
    if state_errors:
        summary += " 状态索引与详档不一致，请同步节点状态。"
    if not errors and not changes and not suggestions:
        summary = "工作区干净，无需同步提醒。" if git_repo else (
            "工作区不是 Git 仓库，未发现可诊断变更。"
        )
    if _history_baseline_warnings(history_baseline):
        summary += " 公开基线尖端仍有待清理路径。"
    return {
        "ok": not errors, "branch": branch, "changes": changes,
        "suggestions": suggestions, "summary": summary,
        "violations": violations, "errors": errors, "warnings": warnings,
        "history_baseline": history_baseline,
        **({"error": "；".join(errors)} if errors else {}),
    }


def _history_baseline_warnings(history_baseline: _Result | None) -> list[str]:
    if history_baseline is None:
        return []
    return [
        f"公开尖端仍为历史基线 {history_baseline['commit']}，待清理："
        f"{item['path']} ({item['reason']})"
        for item in history_baseline["violations"]
    ]


def _committed_policy_audit(
    root: Path, manifest: _Result,
) -> tuple[list[dict], _Result | None]:
    violations = []
    workflow = ref_commit(root, WORKFLOW_REF)
    publish_oid = git_ops.public_tip(root)
    baseline = git_ops.public_history_baseline(root, manifest, publish_oid)
    head = ref_commit(root, "HEAD")
    for scope, oid in (("development_tip", workflow), ("checkout", head)):
        if oid is None or (scope == "checkout" and oid in (workflow, publish_oid)):
            continue
        violations.extend(
            {**item, "scope": scope}
            for item in git_ops.audit_tree(root, manifest, oid, project_tree=True)
        )
    history_baseline = None
    if publish_oid is not None:
        tip = git_ops.audit_tree(root, manifest, publish_oid)
        history = git_ops.audit_history(root, manifest, publish_oid)
        if baseline is not None:
            history_baseline = {"commit": baseline, "violations": []}
        if baseline == publish_oid and not history:
            history_baseline["violations"] = [
                {**item, "scope": "publish_tip"} for item in tip
            ]
        else:
            violations.extend({**item, "scope": "publish_tip"} for item in tip)
        violations.extend(
            {**item, "scope": "publish_history"}
            for item in history if item not in tip
        )
    return violations, history_baseline


def _publish_gate_errors(root: Path, oid: str) -> list[str]:
    errors: list[str] = []
    for label, probe in (
        ("尖端文件树", git_ops.tree_contains_workflow_metadata),
        ("提交历史", git_ops.history_contains_workflow_metadata),
    ):
        try:
            forbidden = probe(root, oid)
        except _ERRORS as exc:
            errors.append(f"{PUBLISH_BRANCH} {label}无法校验：{exc}")
        else:
            if forbidden:
                errors.append(
                    f"{PUBLISH_BRANCH} {label}含工作流元数据：{', '.join(forbidden)}"
                )
    return errors


def rtree_validate(
    path: str | Path, check_diff: bool = False, *, diff: bool | None = None
) -> _Result:
    """Run read-only file, Markdown, hook, manifest, and drift gates."""
    if diff is not None:
        check_diff = diff
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    metrics: _Result = {"line_counts": {}, "line_limits": LINE_LIMITS.copy()}
    violations: list[dict] = []
    history_baseline = None
    sync_inputs: dict[str, Any] | None = None
    try:
        root = project_root(path)
        manifest, status = _manifest(root)
        model = _git_model(manifest) if status == "present" else None
        spec = _is_spec_repository(root)
        if model == GIT_MODEL_V1:
            info.append("当前为 v1 Git 模型，可显式升级至 v2。")
        if spec:
            info.append("规范母库例外：允许追踪元数据，仍检查钩子和模板漂移。")
        # With no valid manifest, still report current Markdown and hook drift.
        effective_model = model or GIT_MODEL_V2
        _check_documents(root, errors, metrics, git_model=effective_model)
        state_errors, state_warnings = _state_cross_checks(root)
        focus_warnings = _state_focus_warnings(root)
        decision_errors, decision_warnings = _decision_cross_checks(root)
        errors.extend(state_errors + decision_errors)
        warnings.extend(state_warnings + focus_warnings + decision_warnings)
        facts = detect(root)
        hooks: dict[str, str] = {}
        if model == GIT_MODEL_V2:
            if not local_path(root, _SCRATCH_IGNORE).is_file():
                errors.append(f"缺少受管资产：{_SCRATCH_IGNORE}")
        if facts.state == "GitRepo":
            assert_git_root(root)
            inventory = _branch_archive_inventory(root)
            errors.extend(inventory["errors"])
            warnings.extend(inventory["warnings"])
            info.extend(inventory["info"])
            hooks = hook_digests(root)
            expected = {
                name: sha256(content) for name, content in hook_templates().items()
            }
            if model == GIT_MODEL_V1:
                for name, digest in _V1_HOOK_HASHES.items():
                    if hooks.get(name) == digest:
                        expected[name] = digest
            directory = hooks_directory(root)
            for name in HOOK_NAMES:
                if name not in hooks:
                    errors.append(f"缺少 Git 钩子或钩子不是普通文件：{name}")
                elif hooks[name] != expected[name]:
                    errors.append(f"Git 钩子 SHA256 漂移：{name}")
                elif os.name != "nt" and not (
                    (directory / name).stat().st_mode & stat.S_IXUSR
                ):
                    errors.append(f"Git 钩子没有可执行权限：{name}")
            if ref_commit(root, WORKFLOW_REF) is None:
                if model == GIT_MODEL_V2:
                    errors.append(f"缺少研发分支：{WORKFLOW_BRANCH}")
                else:
                    warnings.append(f"尚无 {WORKFLOW_BRANCH} 工作流分支。")
            if model == GIT_MODEL_V2:
                publish_oid = ref_commit(root, PUBLISH_REF)
                if publish_oid is None:
                    errors.append(f"缺少发布分支：{PUBLISH_BRANCH}")
                else:
                    errors.extend(_publish_gate_errors(root, publish_oid))
            branch = current_branch(root)
            workflow_checkout = branch == WORKFLOW_BRANCH or (
                model == GIT_MODEL_V2 and branch is not None
                and branch.startswith(_TOPIC_PREFIXES)
            )
            if not (spec or workflow_checkout) and any(
                rule["path"] == "AGENTS.md" and rule["tracked"]
                for rule in facts.rules
            ):
                warnings.append("AGENTS.md 已在当前分支跟踪；请核实隔离历史。")
        elif model == GIT_MODEL_V2 and manifest.get("hooks_sha256"):
            errors.append(
                f"非 Git 仓库，无法校验 {WORKFLOW_BRANCH} 与 {PUBLISH_BRANCH}。"
            )
        else:
            warnings.append("非 Git 仓库，跳过双钩子校验。")
        errors.extend(_validate_manifest(root, hooks, manifest, status, effective_model))
        if status == "present" and not (
            model == GIT_MODEL_V1
            and manifest.get("template_version") == _V1_TEMPLATE_VERSION
            and not (
                isinstance(manifest.get("publish_policy"), dict)
                and "history_baseline" in manifest["publish_policy"]
            )
        ):
            validate_manifest(manifest)
            changes = git_ops.worktree_changes(root) if facts.state == "GitRepo" else []
            violations = _workspace_policy_audit(root, manifest, changes)
            if facts.state == "GitRepo":
                committed, history_baseline = _committed_policy_audit(root, manifest)
                violations.extend(committed)
            else:
                git_ops.public_history_baseline(root, manifest, None)
            warnings.extend(_history_baseline_warnings(history_baseline))
            errors.extend(
                _policy_error(item) for item in violations
                if item.get("kind") != "metadata" or model != GIT_MODEL_V2
            )
            if (
                status == "present" and model == GIT_MODEL_V2
                and facts.state == "GitRepo"
            ):
                sync_inputs = {
                    "branch": branch, "changes": changes, "violations": violations,
                    "history_baseline": history_baseline,
                    "state_errors": state_errors, "state_warnings": state_warnings,
                    "focus_warnings": focus_warnings,
                }
        metrics["hooks_sha256"] = hooks
    except _ERRORS as exc:
        errors.append(str(exc))
    info_payload: Any = info
    if check_diff:
        if sync_inputs is not None:
            try:
                sync_check = _sync_report(**sync_inputs)
            except _ERRORS:
                sync_check = rtree_sync_check(path)
        else:
            sync_check = rtree_sync_check(path)
        if sync_check.get("ok"):
            info_payload = {"messages": info, "sync_check": sync_check}
            warnings.extend(
                f"同步提醒：{item['target']}：{item['reason']}"
                for item in sync_check.get("suggestions", [])
            )
        else:
            warnings.append(f"同步诊断未完成：{sync_check.get('error', '未知错误')}")
            info_payload = {"messages": info, "sync_check": sync_check}
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "info": info_payload,
        "metrics": metrics,
        "violations": violations,
        "history_baseline": history_baseline,
    }


def _migration_base(
    root: Path, workflow_oid: str | None, publish_oid: str | None,
) -> str:
    base = next((oid for ref in ("refs/heads/main", "refs/heads/master", "HEAD")
                 if (oid := ref_commit(root, ref)) is not None), None)
    if base is None:
        raise WorkflowError("缺少可用于 v2 迁移的业务基线提交。")
    target = publish_oid or base
    gate_errors = _publish_gate_errors(root, target)
    if gate_errors:
        raise WorkflowError("；".join(gate_errors))
    for label, oid in (("业务基线", base), (WORKFLOW_BRANCH, workflow_oid)):
        if oid is None:
            continue
        check = git_ops.git_result(root, "merge-base", oid, target)
        if check.returncode == 1:
            raise WorkflowError(f"{label}与发布分支没有共同祖先，拒绝迁移。")
        if check.returncode != 0:
            raise WorkflowError(check.stderr.decode("utf-8", errors="replace").strip())
    return target


def _upgrade_history_baseline(
    root: Path,
    manifest: ManifestData,
    workflow_oid: str | None,
    publish_oid: str | None,
    *,
    dry_run: bool,
) -> _Result | None:
    baseline = git_ops.public_history_baseline(root, manifest, publish_oid)
    if workflow_oid is not None:
        committed = git_ops.committed_manifest(root, workflow_oid)
        policy = committed.get("publish_policy") if committed is not None else None
        if isinstance(policy, dict) and "history_baseline" in policy:
            trusted = git_ops.public_history_baseline(root, committed, publish_oid)
            if baseline != trusted:
                raise WorkflowError(
                    f"工作区历史基线与已提交的历史基线 {trusted} 不一致，"
                    "请恢复已提交的基线后重试。"
                )
    if publish_oid is None:
        return None
    violations = git_ops.audit_history(root, manifest, publish_oid)
    if baseline is not None:
        blockers = violations
    else:
        historical = {
            **manifest,
            "publish_policy": {**manifest["publish_policy"],
                               "history_baseline": publish_oid},
        }
        blockers = git_ops.audit_history(root, historical, publish_oid)
    if blockers:
        details = "；".join(
            _policy_error({**item, "scope": "publish_history"}) for item in blockers
        )
        raise WorkflowError(f"公开历史存在无法豁免的路径：{details}")
    if baseline is not None:
        return {"commit": baseline, "action": "preserved",
                "reason": "保留现有公开历史基线。", "violations": []}
    if violations:
        manifest["publish_policy"]["history_baseline"] = publish_oid
        return {"commit": publish_oid,
                "action": "proposed" if dry_run else "added",
                "reason": "现有公开历史命中项目发布路径策略。",
                "violations": violations}
    return None


def rtree_upgrade(
    path: str | Path,
    dry_run: bool = False,
    upgrade_root_agents: bool = False,
    *,
    migrate_to_v2: bool = False,
) -> _Result:
    """Refresh managed assets and optionally migrate the old Git model."""
    changed: list[str] = []
    local_exclude = None
    try:
        root = project_root(path)
        facts = detect(root)
        previous, status = _manifest(root)
        sections = _policy_sections(previous, status)
        hooks: dict[str, bytes] = {}
        hashes: dict[str, str] = {}
        git_repo = facts.state == "GitRepo"
        workflow_oid: str | None = None
        publish_oid: str | None = None
        if git_repo:
            assert_git_root(root)
            workflow_oid = ref_commit(root, WORKFLOW_REF)
            publish_oid = git_ops.public_tip(root)
            directory, hooks = plan_hooks(
                root,
                {
                    name: (digest, _V2_LEGACY_HOOK_HASHES[name], _M05_HOOK_HASHES[name])
                    for name, digest in _V1_HOOK_HASHES.items()
                },
                upgrade=True,
            )
            hashes = {
                name: sha256(data) for name, data in hook_templates().items()
            }
        if status == "present":
            model = _git_model(previous)
        elif workflow_oid and publish_oid:
            model = GIT_MODEL_V2
        else:
            model = GIT_MODEL_V1
        base = None
        branch_changes: list[str] = []
        if migrate_to_v2 and model != GIT_MODEL_V2:
            if not git_repo:
                raise WorkflowError("迁移至 v2 需要现有 Git 工作区。")
            base = _migration_base(root, workflow_oid, publish_oid)
            if workflow_oid is None:
                branch_changes.append(f"git:branch:{WORKFLOW_BRANCH}")
            if publish_oid is None:
                branch_changes.append(f"git:branch:{PUBLISH_BRANCH}")
            model = GIT_MODEL_V2
        scratch = local_path(root, _SCRATCH_IGNORE)
        if scratch.exists() and not scratch.is_file():
            raise WorkflowError(f"受管资产路径不是普通文件：{_SCRATCH_IGNORE}")
        scratch_data = None if scratch.exists() else documents()[_SCRATCH_IGNORE].read_bytes()
        skill_source = _managed_documents().get(WORKFLOW_SKILL)
        skill = local_path(root, WORKFLOW_SKILL)
        if skill_source is not None and skill.exists() and not skill.is_file():
            raise WorkflowError(f"受管资产路径不是普通文件：{WORKFLOW_SKILL}")
        skill_data = (
            skill_source.read_bytes()
            if skill_source is not None and (
                not skill.is_file() or skill.read_bytes() != skill_source.read_bytes()
            ) else None
        )
        agents = local_path(root, "AGENTS.md")
        patch: bytes | None = None
        if upgrade_root_agents and agents.is_file():
            original = agents.read_bytes()
            bom = b"\xef\xbb\xbf" if original.startswith(
                b"\xef\xbb\xbf") else b""
            text = original.decode("utf-8-sig")
            canonical = documents()["AGENTS.md"].read_text(encoding="utf-8")
            next_text = _markdown.upgrade_agents(text, canonical)
            if next_text != text:
                patch = bom + next_text.encode("utf-8")
        manifest = _manifest_data(
            previous, hashes, git_model=model, policy_sections=sections,
        )
        history_baseline = _upgrade_history_baseline(
            root, manifest, workflow_oid, publish_oid, dry_run=dry_run,
        )
        data = _json_bytes(manifest)
        destination = local_path(root, MANIFEST_PATH)
        proposed = [*branch_changes, *(f"git:hook:{hook}" for hook in hooks)]
        if scratch_data is not None:
            proposed.append(_SCRATCH_IGNORE)
        if skill_data is not None:
            proposed.append(WORKFLOW_SKILL)
        if patch is not None:
            proposed.append("AGENTS.md")
        if not destination.is_file() or destination.read_bytes() != data:
            proposed.append(MANIFEST_PATH)
        if git_repo:
            local_exclude = git_ops.ensure_local_model_exclude(root, dry_run=dry_run)
            if not local_exclude["ok"]:
                raise WorkflowError(str(local_exclude["error"]))
            if local_exclude["added"] or not local_exclude["present"]:
                proposed.insert(0, git_ops.LOCAL_EXCLUDE_CHANGE)
            if local_exclude["added"]:
                changed.append(git_ops.LOCAL_EXCLUDE_CHANGE)
        if not dry_run:
            if base is not None and branch_changes:
                if workflow_oid is None:
                    bootstrap = git_ops.init_v2_repo(root, base_commit=base)
                    if not bootstrap["ok"]:
                        raise WorkflowError(str(bootstrap["error"]))
                elif publish_oid is None:
                    git_ops.git(root, "branch", "--no-track", PUBLISH_BRANCH, base)
                changed.extend(branch_changes)
            if git_repo:
                changed.extend(f"git:hook:{name}" for name in install_hooks(
                    directory, hooks
                ))
            if scratch_data is not None and write_bytes(scratch, scratch_data):
                changed.append(_SCRATCH_IGNORE)
            if skill_data is not None and write_bytes(skill, skill_data):
                changed.append(WORKFLOW_SKILL)
            if patch is not None and write_bytes(agents, patch):
                changed.append("AGENTS.md")
            if write_bytes(destination, data):
                changed.append(MANIFEST_PATH)
        return {
            "ok": True,
            "dry_run": dry_run,
            "proposed": proposed,
            "changed": changed,
            "manifest": manifest,
            "local_exclude": local_exclude,
            "history_baseline": history_baseline,
        }
    except _ERRORS as exc:
        return {**_failure(exc), "dry_run": dry_run, "changed": changed,
                "local_exclude": local_exclude}


def _snapshot_v2(
    root: Path, branch: str, message: str,
) -> tuple[str, bool, list[str]]:
    head = ref_commit(root, "HEAD")
    if head is None:
        raise WorkflowError("Git 仓库没有可作为快照基线的提交。")
    agents = local_path(root, "AGENTS.md")
    metadata = local_path(root, ".rtree")
    if not agents.is_file() or not metadata.is_dir():
        raise WorkflowError("缺少 AGENTS.md 或 .rtree/，不能创建完整快照。")
    git_ops.git(root, "add", "--all", "--", *_METADATA_PATHS)
    diff = git_ops.git_result(
        root, "diff", "--cached", "--quiet", head, "--", *_METADATA_PATHS
    )
    if diff.returncode not in (0, 1):
        detail = diff.stderr.decode("utf-8", errors="replace").strip()
        raise WorkflowError(detail or f"无法检查 {branch} 的快照差异。")
    changed = diff.returncode == 1
    commit = head
    if changed:
        # Leave other staged paths out of the snapshot commit.
        git_ops.git(
            root, *git_ops._identity_config(root),
            "-c", "commit.gpgsign=false", "commit", "--only", "-F", "-",
            "--", *_METADATA_PATHS, data=message.encode("utf-8"),
        )
        next_head = ref_commit(root, "HEAD")
        if next_head is None:
            raise WorkflowError("无法读取新快照提交。")
        commit = next_head
    records = git_ops.git(
        root, "ls-tree", "-r", "--name-only", "-z", commit,
        "--", *_METADATA_PATHS,
    )
    files = [os.fsdecode(name) for name in records.split(b"\0") if name]
    return commit, changed, files


def rtree_snapshot(
    path: str | Path, message: str = SNAPSHOT_MESSAGE
) -> _Result:
    """Commit workflow metadata on the appropriate development branch."""
    try:
        root = _git_project_root(path)
        if not message.strip():
            raise WorkflowError("快照提交消息不能为空。")
        manifest, status = _manifest(root)
        if status == "invalid":
            raise WorkflowError(f"清单无效，请先检查或升级：{MANIFEST_PATH}")
        is_v2 = _git_model(manifest) == GIT_MODEL_V2 or (
            status == "missing" and ref_commit(root, PUBLISH_REF) is not None
        )
        if is_v2:
            branch = current_branch(root)
            if branch is None or not (
                branch == WORKFLOW_BRANCH or branch.startswith(_TOPIC_PREFIXES)
            ):
                raise WorkflowError(
                    f"禁止在 {branch or 'detached HEAD'} 上提交工作流快照；"
                    "请切换到研发主线或短期工作分支。"
                )
            commit, changed, names = _snapshot_v2(root, branch, message)
        else:
            branch = WORKFLOW_BRANCH
            commit, changed, names = snapshot_to_workflow_branch(root, message)
        return {"ok": True, "branch": branch, "commit": commit,
                "changed": changed, "files": names}
    except _ERRORS as exc:
        return _failure(exc)
