"""Public deterministic operations for R-Tree projects."""

import json
import os
import stat
from pathlib import Path
from typing import Any, Callable, TypeVar

from . import _markdown
from ._files import (
    documents,
    files_under,
    hook_templates,
    local_path,
    render,
    sha256,
    write_bytes,
)
from .detector import detect, project_root
from .git_ops import (
    assert_git_root,
    current_branch,
    ensure_workflow_branch,
    find_ancestor_git_root,
    hook_digests,
    hooks_directory,
    init_main,
    install_hooks,
    plan_hooks,
    ref_commit,
    snapshot_to_workflow_branch,
)
from .models import (
    HOOK_NAMES,
    LINE_LIMITS,
    MANIFEST_PATH,
    REQUIRED_FILES,
    SKILL_DIR,
    TEMPLATE_VERSION,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    Manifest,
    Migration,
    Mode,
    ProjectFacts,
    WorkflowError,
)

SNAPSHOT_MESSAGE = "chore(rtree): snapshot workflow metadata"

_Result = dict[str, Any]
_T = TypeVar("_T")
_ERRORS = (OSError, UnicodeError, WorkflowError, ValueError)
_DRAFTS = (".scratch", ".misc", ".git")


def _manifest(root: Path) -> tuple[_Result, str]:
    path = local_path(root, MANIFEST_PATH)
    if not path.exists():
        return {}, "missing"
    if not path.is_file():
        raise WorkflowError(f"清单路径不是普通文件：{MANIFEST_PATH}")
    try:
        content = json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeError, ValueError):
        return {}, "invalid"
    if not isinstance(content, dict):
        return {}, "invalid"
    return content, "present"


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


def _manifest_data(
    previous: _Result,
    hooks: dict[str, str],
    *,
    migrations: list[Migration] | None = None,
    managed_agents: bool | None = None,
) -> Manifest:
    records = _migration_history(previous.get("migrated_rules"))
    for migration in migrations or []:
        if not any(item["source"] == migration["source"] and
                   item["sha256"] == migration["sha256"] for item in records):
            records.append(migration)
    return {
        "template_version": TEMPLATE_VERSION,
        "branch": WORKFLOW_BRANCH,
        "hooks_sha256": hooks,
        "migrated_rules": records,
        "managed_agents": (
            previous.get("managed_agents") is True
            if managed_agents is None else managed_agents
        ),
        "templates_sha256": {
            name: sha256(file.read_bytes()) for name,
            file in documents().items()
        },
    }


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
        git.update(
            branch=current_branch(root),
            head=ref_commit(root, "HEAD"),
            workflow_branch_exists=workflow_head is not None,
            workflow_head=workflow_head,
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
    expected = dict(_manifest_data({}, canonical_hooks))
    compared = (
        "template_version", "branch", "hooks_sha256", "templates_sha256"
    )
    current = (
        state == "present"
        and git["hooks_sha256"] == canonical_hooks
        and all(manifest.get(key) == expected[key] for key in compared)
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

    for name in documents():
        target_path = local_path(root, name)
        if target_path.exists():
            if not target_path.is_file():
                conflicts.append(f"模板目标不是普通文件：{name}")
            elif name not in replace and name not in retain:
                retain.append(name)
        else:
            create.append(name)
    if status["manifest"]["status"] == "invalid":
        conflicts.append(f"清单无效，请先检查或升级：{MANIFEST_PATH}")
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
        if status["git"]["head"] is None:
            warnings.append("已有仓库没有首提交，不创建或改写 Git 基线。")
    elif ancestor_root is not None:
        git_init = "blocked_nested_git"
        warnings.append(
            f"目标位于已有 Git 仓库（{ancestor_root}）内部，禁止嵌套建仓"
            "（init_git=true 将被拒绝）；请更换到仓库外目录，"
            "或使用 init_git=false 跳过建仓。"
        )
    else:
        git_init = (
            "empty_main" if status["state"] == "Empty"
            else "empty_main_after_confirmation"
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
            "fingerprint": sha256(_json_bytes([mode, status]))}


def rtree_plan(path: str | Path, mode: Mode = "takeover") -> _Result:
    """Describe initialization and takeover writes without making them."""
    try:
        return _proposal(project_root(path), mode)
    except _ERRORS as exc:
        return _failure(exc)


def _record(changes: list[str], name: str, operation: Callable[[], _T]) -> _T:
    result = operation()
    if result:
        changes.append(name)
    return result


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
        initialize = init_git and (state == "Empty" or (
            state == "LocalCodeNoGit" and confirmed
        ))
        if _proposal(root, mode) != plan:
            raise WorkflowError("目标状态已变化，请重新生成提案。")
        facts = detect(root)
        previous, _ = _manifest(root)
        if initialize:
            init_main(root)
            changed.append("git:init:main")
        git_repo = initialize or state == "GitRepo"
        if git_repo:
            directory, hooks = plan_hooks(root, {})
            _record(changed, f"git:branch:{WORKFLOW_BRANCH}",
                    lambda: ensure_workflow_branch(root))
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
        for name, template in documents().items():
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
        manifest = _manifest_data(previous, hook_status,
                                  migrations=plan["migrations"],
                                  managed_agents=managed)
        if write_bytes(local_path(root, MANIFEST_PATH), _json_bytes(manifest)):
            changed.append(MANIFEST_PATH)
        todo = _semantic_todos(root, facts)
        return {"ok": True, "needs_confirmation": False, "plan": plan,
                "changed": changed, "semantic_todos": todo,
                "manifest": manifest}
    except _ERRORS as exc:
        return {**_failure(exc), "changed": changed, "plan": plan,
                "needs_confirmation": False}


def _validate_manifest(root: Path, hooks: dict[str, str]) -> list[str]:
    manifest, status = _manifest(root)
    if status in ("missing", "invalid"):
        label = "缺失" if status == "missing" else "无效"
        return [f"{label}模板指纹清单：{MANIFEST_PATH}"]
    errors: list[str] = []
    if manifest.get("template_version") != TEMPLATE_VERSION:
        errors.append(f"模板版本过期：{MANIFEST_PATH}，应为 {TEMPLATE_VERSION}")
    if manifest.get("branch") != WORKFLOW_BRANCH:
        errors.append(f"清单分支漂移：{MANIFEST_PATH}，应为 {WORKFLOW_BRANCH}")
    if manifest.get("hooks_sha256") != hooks:
        errors.append(f"清单中的 Git 钩子 SHA256 与实际文件不一致：{MANIFEST_PATH}")
    if "templates_sha256" in manifest:
        expected = _manifest_data({}, {})["templates_sha256"]
        if manifest["templates_sha256"] != expected:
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


def _check_documents(root: Path, errors: list[str], metrics: _Result) -> None:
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
            labels = {"legacy_rules_section": "含旧「R-Tree 核心工作流铁律」章节",
                      "missing_misc_route": "缺少 .rtree/.misc/ 路由",
                      "legacy_workflow_branch": "含旧 workflow 分支引用"}
            errors.extend(f"AGENTS.md {labels[code]}"
                          for code in _markdown.agents_drift(text))


def rtree_validate(path: str | Path) -> _Result:
    """Run read-only file, Markdown, hook, manifest, and drift gates."""
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    metrics: _Result = {"line_counts": {}, "line_limits": LINE_LIMITS.copy()}
    try:
        root = project_root(path)
        _check_documents(root, errors, metrics)
        facts = detect(root)
        hooks: dict[str, str] = {}
        if facts.state == "GitRepo":
            assert_git_root(root)
            hooks = hook_digests(root)
            expected = hook_templates()
            directory = hooks_directory(root)
            for name in HOOK_NAMES:
                if name not in hooks:
                    errors.append(f"缺少 Git 钩子或钩子不是普通文件：{name}")
                elif hooks[name] != sha256(expected[name]):
                    errors.append(f"Git 钩子 SHA256 漂移：{name}")
                elif os.name != "nt" and not (
                    (directory / name).stat().st_mode & stat.S_IXUSR
                ):
                    errors.append(f"Git 钩子没有可执行权限：{name}")
            if ref_commit(root, WORKFLOW_REF) is None:
                warnings.append(f"尚无 {WORKFLOW_BRANCH} 工作流分支。")
            if not _is_spec_repository(root) and any(
                rule["path"] == "AGENTS.md" and rule["tracked"]
                for rule in facts.rules
            ) and current_branch(root) != WORKFLOW_BRANCH:
                warnings.append("AGENTS.md 已在当前分支跟踪；请核实隔离历史。")
        else:
            warnings.append("非 Git 仓库，跳过双钩子校验。")
        if _is_spec_repository(root):
            info.append("规范母库例外：允许追踪元数据，仍检查钩子和模板漂移。")
        errors.extend(_validate_manifest(root, hooks))
        metrics["hooks_sha256"] = hooks
    except _ERRORS as exc:
        errors.append(str(exc))
    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "metrics": metrics,
    }


def rtree_upgrade(
    path: str | Path, dry_run: bool = False, upgrade_root_agents: bool = False
) -> _Result:
    """Refresh managed hooks and manifest; optionally patch legacy AGENTS."""
    changed: list[str] = []
    try:
        root = project_root(path)
        facts = detect(root)
        previous, _ = _manifest(root)
        hooks: dict[str, bytes] = {}
        hashes: dict[str, str] = {}
        git_repo = facts.state == "GitRepo"
        if git_repo:
            assert_git_root(root)
            directory, hooks = plan_hooks(
                root, _hashes(previous.get("hooks_sha256")), upgrade=True
            )
            hashes = {name: sha256(data) for name,
                data in hook_templates().items()}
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
        manifest = _manifest_data(previous, hashes)
        data = _json_bytes(manifest)
        destination = local_path(root, MANIFEST_PATH)
        proposed = [f"git:hook:{hook}" for hook in hooks]
        if patch is not None:
            proposed.append("AGENTS.md")
        if not destination.is_file() or destination.read_bytes() != data:
            proposed.append(MANIFEST_PATH)
        if not dry_run:
            if git_repo:
                changed.extend(f"git:hook:{name}" for name in install_hooks(
                    directory, hooks
                ))
            if patch is not None and write_bytes(agents, patch):
                changed.append("AGENTS.md")
            if write_bytes(destination, data):
                changed.append(MANIFEST_PATH)
        return {"ok": True, "dry_run": dry_run, "proposed": proposed,
                "changed": changed, "manifest": manifest}
    except _ERRORS as exc:
        return {**_failure(exc), "dry_run": dry_run, "changed": changed}


def rtree_snapshot(
    path: str | Path, message: str = SNAPSHOT_MESSAGE
) -> _Result:
    """Commit only metadata changes to the dedicated branch using plumbing."""
    try:
        root = project_root(path)
        if not message.strip():
            raise WorkflowError("快照提交消息不能为空。")
        commit, changed, names = snapshot_to_workflow_branch(root, message)
        return {"ok": True, "branch": WORKFLOW_BRANCH, "commit": commit,
                "changed": changed, "files": names}
    except _ERRORS as exc:
        return _failure(exc)
