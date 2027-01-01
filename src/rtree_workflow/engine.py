"""Public orchestration for v4 setup, validation, audit, and release."""

from __future__ import annotations

import os
import stat
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import _markdown, branch_archive, git_ops
from ._files import (
    documents,
    files_under,
    hook_templates,
    language_template_root,
    local_path,
    render,
    sha256,
    write_bytes,
)
from .detector import detect_state, project_root
from .models import (
    DEFAULT_PUBLISH_BRANCH,
    HOOK_NAMES,
    LINE_LIMITS,
    MANIFEST_PATH,
    REQUIRED_FILES,
    TEMPLATE_VERSION,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    Manifest,
    WorkflowError,
)
from .policy import default_sections, validate_manifest

_Result = dict[str, Any]
_ERRORS = (OSError, UnicodeError, ValueError, WorkflowError)
_ADR_REVISED_TOKENS = (
    "修订", "取代", "废弃", "回滚", "superseded", "deprecated", "revised", "amended",
)


def _fail(message: str) -> None:
    raise WorkflowError(message)


def _normalize_lang(lang: object) -> str:
    if lang not in ("en", "zh"):
        raise WorkflowError(f"Unsupported template language: {lang!r}.")
    return str(lang)


def _read_manifest(root: Path) -> tuple[str, dict[str, Any] | None, str | None]:
    path = local_path(root, MANIFEST_PATH)
    if not path.is_file():
        return "missing", None, None
    try:
        import json
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise WorkflowError("Manifest must be a JSON object.")
        validate_manifest(data)
        return "ok", data, None
    except (OSError, ValueError, WorkflowError) as exc:
        return "invalid", None, str(exc)


def _manifest_bytes(manifest: Manifest) -> bytes:
    import json
    return (json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _canonical_hook_digests() -> dict[str, str]:
    return {
        name: sha256(data)
        for name, data in hook_templates().items()
    }


def _is_executable(path: Path) -> bool:
    if os.name == "nt":
        return True
    return bool(path.stat().st_mode & stat.S_IXUSR)


def _hook_report(root: Path, *, git_repo: bool, enabled: bool) -> _Result:
    """Inspect hook managed sections and digests for drift reporting."""
    if not git_repo:
        return {
            "enabled": enabled, "status": "disabled" if not enabled else "skipped",
            "directory": None, "installed": [], "missing": [], "drifted": [],
            "not_executable": [], "digests": {},
        }
    directory = git_ops.hooks_directory(root)
    expected = hook_templates()
    digests = git_ops.hook_digests(root)
    installed: list[str] = []
    missing: list[str] = []
    drifted: list[str] = []
    not_executable: list[str] = []
    for name, expected_bytes in expected.items():
        target = directory / name
        if not target.is_file():
            missing.append(name)
            continue
        raw = target.read_bytes()
        installed.append(name)
        expected_section = git_ops.managed_hook_section(
            expected_bytes.decode("utf-8")
        )
        actual_section = git_ops.managed_hook_section(raw.decode("utf-8", errors="replace"))
        if actual_section != expected_section:
            drifted.append(name)
        if not _is_executable(target):
            not_executable.append(name)
    if not enabled:
        status = "disabled"
    elif missing:
        status = "missing"
    elif drifted or not_executable:
        status = "drifted"
    else:
        status = "ok"
    return {
        "enabled": enabled, "status": status, "directory": str(directory),
        "installed": installed, "missing": missing, "drifted": drifted,
        "not_executable": not_executable, "digests": digests,
    }


def _inspect(root: Path) -> _Result:
    """Collect read-only project, Git, manifest, and hook facts."""
    state = detect_state(root)
    status, data, manifest_error = _read_manifest(root)
    warnings: list[str] = []
    manifest_model = Manifest.from_dict(data or {})
    git_info: _Result = {
        "repository": state == "GitRepo", "current_branch": None,
        "head": None, "workflow_branch": WORKFLOW_BRANCH,
        "workflow_branch_exists": False, "workflow_oid": None,
        "publish_branch": manifest_model.publish_branch,
        "publish_branch_exists": False, "publish_oid": None,
        "dirty_count": 0, "dirty_files": [],
        "private_backup_remotes": [],
    }
    hooks_report: _Result = {
        "enabled": manifest_model.hooks_enabled, "status": "skipped",
        "directory": None, "installed": [], "missing": [],
        "drifted": [], "not_executable": [], "digests": {},
    }
    if state == "GitRepo":
        git_ops.assert_git_root(root)
        git_info["current_branch"] = git_ops.current_branch(root)
        git_info["head"] = git_ops.resolve_commit(root, "HEAD")
        git_info["workflow_oid"] = git_ops.resolve_commit(root, WORKFLOW_REF)
        git_info["workflow_branch_exists"] = git_info["workflow_oid"] is not None
        git_info["publish_oid"] = git_ops.resolve_commit(
            root, f"refs/heads/{manifest_model.publish_branch}"
        )
        git_info["publish_branch_exists"] = git_info["publish_oid"] is not None
        changes = git_ops.worktree_changes(root)
        git_info["dirty_count"] = len({c["path"] for c in changes})
        git_info["dirty_files"] = sorted({c["path"] for c in changes})
        git_info["private_backup_remotes"] = git_ops.get_private_backup_remotes(root)
        hooks_report = _hook_report(
            root, git_repo=True, enabled=manifest_model.hooks_enabled,
        )
    scratch_dir = local_path(root, ".rtree/.scratch")
    scratch_count = 0
    if scratch_dir.is_dir():
        scratch_count = sum(1 for p in scratch_dir.iterdir() if p.is_file())
    return {
        "ok": True,
        "path": str(root),
        "state": state,
        "git": git_info,
        "manifest": {
            "status": status, "path": MANIFEST_PATH,
            "data": data, "error": manifest_error,
        },
        "hooks": hooks_report,
        "workflow": {
            "template_version": TEMPLATE_VERSION,
            "publish_branch": manifest_model.publish_branch,
            "publish_remote_branch": git_ops.publish_remote_branch_name(
                manifest_model.to_dict()
            ),
            "publish_auto_push": manifest_model.publish_auto_push,
        },
        "scratch_file_count": scratch_count,
        "warnings": warnings,
    }


def rtree_inspect(path: str | Path) -> _Result:
    """Inspect project, Git, manifest, and hook state without writing."""
    try:
        return _inspect(project_root(path))
    except _ERRORS as exc:
        return {"ok": False, "error": str(exc), "path": str(Path(path))}


def _setup(
    root: Path, *, lang: str, dry_run: bool,
    hooks_enabled_override: bool | None = None,
) -> _Result:
    """Create or refresh two-branch topology, templates, manifest, hooks."""
    lang = _normalize_lang(lang)
    status, existing_data, manifest_error = _read_manifest(root)
    if status == "invalid":
        warnings: list[str] = [f"Replacing invalid manifest: {manifest_error}"]
    else:
        warnings = []
    old_manifest = existing_data or {}
    publish_branch = (
        old_manifest.get("publish_branch")
        if isinstance(old_manifest.get("publish_branch"), str)
        else _detect_publish(root)
    )
    publish_remote_branch = old_manifest.get("publish_remote_branch")
    state = detect_state(root)
    git_result: _Result = {"ok": True, "switched_to_workflow": True}
    if not dry_run:
        git_result = git_ops.init_v3_repo(root, publish_branch=publish_branch)
        if not git_result.get("ok"):
            return {
                "ok": False, "error": git_result.get("error"),
                "git": git_result, "dry_run": False,
            }
        if git_result.get("warning"):
            warnings.append(str(git_result["warning"]))
    switched = bool(git_result.get("switched_to_workflow", True))
    if not switched:
        warnings.append(
            f"WARNING: Working tree is dirty and still on branch "
            f"{git_ops.current_branch(root)!r}, not {WORKFLOW_BRANCH}. "
            f"Switch with 'git checkout {WORKFLOW_BRANCH}' after committing or stashing."
        )
    manifest = Manifest.from_dict(old_manifest)
    manifest.template_version = TEMPLATE_VERSION
    manifest.lang = lang  # type: ignore[assignment]
    manifest.publish_branch = str(publish_branch or DEFAULT_PUBLISH_BRANCH)
    manifest.publish_remote_branch = (
        str(publish_remote_branch) if isinstance(publish_remote_branch, str) and publish_remote_branch else None
    )
    if hooks_enabled_override is not None:
        manifest.hooks_enabled = hooks_enabled_override
    manifest.publish_policy = old_manifest.get("publish_policy") if isinstance(old_manifest.get("publish_policy"), dict) else default_sections()["publish_policy"]
    manifest.hooks_sha256 = _canonical_hook_digests()

    rendered = documents(lang)
    created: list[str] = []
    updated: list[str] = []
    preserved: list[str] = []
    changes: list[str] = []
    agents_rel = "AGENTS.md"
    state_dir = local_path(root, ".rtree/.state-files")
    decisions_dir = local_path(root, ".rtree/.decisions-files")
    has_state_docs = state_dir.is_dir() and any(state_dir.rglob("*.md"))
    has_adrs = decisions_dir.is_dir() and any(decisions_dir.glob("*.md"))
    for rel, template_path in sorted(rendered.items()):
        target = local_path(root, rel)
        if has_state_docs and rel.startswith(".rtree/.state-files/M01-foundation/"):
            continue
        if has_adrs and rel == ".rtree/.decisions-files/0000-adr-template.md":
            continue
        if rel == agents_rel and target.is_file():
            existing_text = target.read_text(encoding="utf-8-sig")
            block_template = render(template_path, root.name).decode("utf-8")
            new_text = _markdown.inject_rtree_block(existing_text, block_template)
            payload = new_text.encode("utf-8")
        elif target.is_file():
            preserved.append(rel)
            continue
        else:
            payload = render(template_path, root.name)
        if target.exists() and target.read_bytes() == payload:
            continue
        if target.exists():
            updated.append(rel)
        else:
            created.append(rel)
        if not dry_run:
            write_bytes(target, payload)
            changes.append(f"write {rel}")

    manifest_path = local_path(root, MANIFEST_PATH)
    manifest_payload = _manifest_bytes(manifest)
    manifest_changed = not manifest_path.is_file() or manifest_path.read_bytes() != manifest_payload
    if manifest_changed and not dry_run:
        write_bytes(manifest_path, manifest_payload)
        changes.append(f"write {MANIFEST_PATH}")

    installed_hooks: list[str] = []
    python_value: str | None = None
    if not dry_run and state != "Empty" or (not dry_run and git_ops.git_result(root, "rev-parse", "--git-dir").returncode == 0):
        python_value = git_ops.record_local_python(root)
        if manifest.hooks_enabled:
            try:
                directory, hook_changes = git_ops.plan_hooks(
                    root, old_manifest.get("hooks_sha256", {}), upgrade=True,
                )
                installed_hooks = git_ops.install_hooks(directory, hook_changes)
                changes.extend(f"hook {name}" for name in installed_hooks)
            except WorkflowError as exc:
                warnings.append(f"Hook installation skipped: {exc}")

    tips = [
        "Install the R-Tree Skill for your agent host: rtree install-skills --target <claude|cursor|codex|gemini>.",
        "Commit your changes on rtree-workflow, then run 'rtree publish --dry-run'.",
    ]
    hooks_final = _hook_report(root, git_repo=True, enabled=manifest.hooks_enabled) if (not dry_run and git_ops.git_result(root, "rev-parse", "--git-dir").returncode == 0) else {"status": "dry-run"}
    return {
        "ok": True, "needs_decision": False, "path": str(root),
        "lang": lang, "dry_run": dry_run,
        "changed": bool(created or updated or manifest_changed or installed_hooks or git_result.get("changed")),
        "changes": changes,
        "files": {"create": created, "update": updated, "preserve": preserved},
        "publish_branch": manifest.publish_branch,
        "switched_to_workflow": switched,
        "git": git_result,
        "hooks": {"enabled": manifest.hooks_enabled, "installed": installed_hooks, "python": python_value, "status": hooks_final.get("status")},
        "manifest": {"status": "written" if manifest_changed else "unchanged", "path": MANIFEST_PATH, "data": manifest.to_dict()},
        "warnings": warnings,
        "tips": tips,
    }


def _detect_publish(root: Path) -> str:
    if git_ops.git_result(root, "rev-parse", "--git-dir").returncode == 0:
        current = git_ops.current_branch(root)
        if current and current != WORKFLOW_BRANCH:
            return current
        for name in ("main", "master", "repo-publish"):
            if git_ops.resolve_commit(root, f"refs/heads/{name}"):
                return name
    return DEFAULT_PUBLISH_BRANCH


def rtree_setup(
    path: str | Path,
    *,
    lang: str = "en",
    dry_run: bool = False,
    no_hooks: bool | None = None,
    **kwargs: Any,
) -> _Result:
    """Initialize or refresh a project's R-Tree v4 layout."""
    try:
        root = project_root(path)
        if not dry_run:
            for rel in (".rtree",):
                target = local_path(root, rel)
                if target.exists() and target.is_symlink():
                    _fail(f"Redirected .rtree directory: {target}")
        override = False if no_hooks else (kwargs.get("hooks_enabled") if isinstance(kwargs.get("hooks_enabled"), bool) else None)
        return _setup(root, lang=lang, dry_run=bool(dry_run), hooks_enabled_override=override)
    except _ERRORS as exc:
        return {"ok": False, "dry_run": dry_run, "error": str(exc)}


def rtree_validate(path: str | Path) -> _Result:
    """Run read-only validation: hard errors for leaks/links, soft warnings for style."""
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    try:
        root = project_root(path)
    except _ERRORS as exc:
        return {"ok": False, "errors": [str(exc)], "warnings": [], "error": str(exc)}
    status, manifest_data, manifest_error = _read_manifest(root)
    if status == "missing":
        errors.append(f"Missing manifest {MANIFEST_PATH}; run 'rtree setup' first.")
    elif status == "invalid":
        errors.append(f"Invalid manifest {MANIFEST_PATH}: {manifest_error}")

    candidates: list[tuple[str, Path]] = []
    seen: set[Path] = set()
    for name in REQUIRED_FILES:
        path_obj = local_path(root, name)
        if not path_obj.is_file():
            errors.append(f"Missing required file: {name}.")
        else:
            seen.add(path_obj)
            candidates.append((name, path_obj))
    metadata = local_path(root, ".rtree")
    if metadata.is_dir():
        for item in files_under(metadata, skip=(".scratch", ".tmp", ".git")):
            if item.suffix.lower() == ".md" and item not in seen:
                seen.add(item)
                candidates.append((item.relative_to(root).as_posix(), item))

    line_counts: dict[str, int] = {}
    for name, file_path in candidates:
        try:
            text = file_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            errors.append(f"Cannot read {name} as UTF-8: {exc}")
            continue
        short_name = name.split("/")[-1]
        count = _markdown.managed_block_line_count(text) if short_name == "AGENTS.md" else len(text.splitlines())
        line_counts[name] = count
        if short_name in LINE_LIMITS and count > LINE_LIMITS[short_name]:
            label = "managed block" if short_name == "AGENTS.md" else "file"
            warnings.append(f"{name} {label} lines {count} exceed soft limit {LINE_LIMITS[short_name]}.")
        for line, target in _markdown.broken_links(root, file_path, text):
            if name.startswith(".rtree/") or name.endswith("AGENTS.md"):
                if name.startswith(".rtree/"):
                    errors.append(f"{name}:{line} broken Markdown link: {target}.")
        for line, token in _markdown.placeholders(text):
            errors.append(f"{name}:{line} unresolved {{{{...}}}} placeholder: {token}.")
        for line, token in _markdown.template_placeholders(text):
            warnings.append(f"{name}:{line} possible template hint left unfilled: {token}.")

    manifest_model = Manifest.from_dict(manifest_data or {})
    publish_name = manifest_model.publish_branch
    git_info: _Result = {
        "repository": False, "current_branch": None,
        "workflow_branch_exists": False, "publish_branch": publish_name,
        "publish_branch_exists": False, "dirty_count": 0,
    }
    is_git = git_ops.git_result(root, "rev-parse", "--git-dir").returncode == 0
    hooks_report = _hook_report(root, git_repo=is_git, enabled=manifest_model.hooks_enabled)
    if is_git:
        git_ops.assert_git_root(root)
        git_info["repository"] = True
        git_info["current_branch"] = git_ops.current_branch(root)
        workflow_oid = git_ops.resolve_commit(root, WORKFLOW_REF)
        git_info["workflow_branch_exists"] = workflow_oid is not None
        if workflow_oid is None:
            errors.append(f"Missing development branch {WORKFLOW_BRANCH}; run 'rtree setup'.")
        publish_oid = git_ops.resolve_commit(root, f"refs/heads/{publish_name}")
        git_info["publish_branch_exists"] = publish_oid is not None
        if publish_oid:
            for item in git_ops.audit_tree(root, manifest_model.to_dict(), publish_oid):
                errors.append(f"Publish branch '{publish_name}' tip contains forbidden metadata: {item['path']}.")
            if (
                workflow_oid and publish_oid != workflow_oid
                and git_ops.is_ancestor(root, workflow_oid, publish_oid)
            ):
                errors.append(
                    f"Publish branch '{publish_name}' descends from {WORKFLOW_BRANCH}; run 'rtree publish' to rebuild."
                )
        changes = git_ops.worktree_changes(root)
        dirty_count = len({c["path"] for c in changes})
        git_info["dirty_count"] = dirty_count
        if dirty_count:
            warnings.append(f"Working tree has {dirty_count} uncommitted change(s).")
    else:
        info.append("Not a Git repository; branch and hook checks skipped.")
    if manifest_model.hooks_enabled and is_git:
        if hooks_report["missing"]:
            warnings.append(f"Git hooks not installed: {', '.join(hooks_report['missing'])}; run 'rtree setup'.")
        if hooks_report["drifted"]:
            warnings.append(f"Git hook managed section drifted: {', '.join(hooks_report['drifted'])}; run 'rtree setup'.")

    result: _Result = {
        "ok": not errors, "path": str(root), "errors": errors,
        "warnings": warnings, "info": info,
        "metrics": {"line_counts": line_counts, "line_limits": dict(LINE_LIMITS), "markdown_files": len(candidates), "hooks_sha256": hooks_report.get("digests", {})},
        "manifest": {"status": status, "path": MANIFEST_PATH},
        "git": git_info, "hooks": hooks_report,
    }
    if errors:
        result["error"] = "; ".join(errors)
    return result


def rtree_audit(path: str | Path, *, limit: int = 30) -> _Result:
    """Collect deterministic hygiene facts for AI review without NLP guesses."""
    try:
        root = project_root(path)
        rtree_dir = local_path(root, ".rtree")
        over_soft: list[str] = []
        line_counts: _Result = {}
        for name, limit_key in (("AGENTS.md", "AGENTS.md"), (".rtree/STATE.md", "STATE.md"), (".rtree/DECISION.md", "DECISION.md")):
            p = local_path(root, name)
            if not p.is_file():
                continue
            text = p.read_text(encoding="utf-8-sig")
            total = len(text.splitlines())
            entry: dict[str, Any] = {"total_lines": total}
            count_for_limit = total
            if name == "AGENTS.md":
                managed = _markdown.managed_block_line_count(text)
                entry["managed_lines"] = managed
                count_for_limit = managed
            entry["lines"] = count_for_limit
            if count_for_limit > LINE_LIMITS[limit_key]:
                over_soft.append(name)
            line_counts[name] = entry

        state_files: list[dict[str, Any]] = []
        state_root = rtree_dir / ".state-files"
        if state_root.is_dir():
            for p in sorted(state_root.rglob("*.md")):
                rel = p.relative_to(rtree_dir).as_posix()
                count = len(p.read_text(encoding="utf-8-sig").splitlines())
                line_counts[rel] = {"total_lines": count, "lines": count}
                state_files.append({"path": f".rtree/{rel}", "_full": p, "lines": count})

        decisions_root = rtree_dir / ".decisions-files"
        adr_files = sorted(decisions_root.glob("*.md")) if decisions_root.is_dir() else []
        for p in adr_files:
            rel = p.relative_to(rtree_dir).as_posix()
            count = len(p.read_text(encoding="utf-8-sig").splitlines())
            line_counts[rel] = {"total_lines": count, "lines": count}

        broken: list[str] = []
        for p in sorted(rtree_dir.rglob("*.md")):
            if ".scratch" in p.relative_to(rtree_dir).parts:
                continue
            for line_no, target in _markdown.broken_links(root, p, p.read_text(encoding="utf-8-sig")):
                broken.append(f"{p.relative_to(root).as_posix()}:{line_no}: {target}")

        decision_text = (rtree_dir / "DECISION.md").read_text(encoding="utf-8-sig") if (rtree_dir / "DECISION.md").is_file() else ""
        unindexed_adrs = [
            p.name for p in adr_files
            if not p.name.startswith("0000-") and p.name not in decision_text and p.stem not in decision_text
        ]

        head_oid = git_ops.resolve_commit(root, "HEAD")
        for item in state_files:
            full: Path = item.pop("_full")
            commits_behind: int | None = None
            last_date: str | None = None
            if head_oid:
                rel_path = full.relative_to(root).as_posix()
                log_out = git_ops.git_result(root, "log", "-1", "--format=%H%x1f%ad", "--date=short", head_oid, "--", rel_path)
                if log_out.returncode == 0 and log_out.stdout.strip():
                    sha, _, date_str = log_out.stdout.decode("utf-8", errors="replace").strip().partition("\x1f")
                    last_date = date_str
                    cnt = git_ops.git_result(root, "rev-list", "--count", f"{sha}..{head_oid}")
                    if cnt.returncode == 0 and cnt.stdout.decode("ascii").strip().isdigit():
                        commits_behind = int(cnt.stdout.decode("ascii").strip())
            item["commits_behind"] = commits_behind
            item["last_modified_date"] = last_date
        stale_state_files = [
            item for item in state_files
            if item["commits_behind"] is not None and item["commits_behind"] > 20
        ]

        recent_fix: list[dict[str, str]] = []
        workflow_oid = git_ops.resolve_commit(root, WORKFLOW_REF)
        if workflow_oid and limit > 0:
            log = git_ops.git_result(root, "log", "-n", str(min(limit * 8, 500)), "--format=%h%x1f%ad%x1f%s", "--date=short", workflow_oid)
            if log.returncode == 0:
                for line in log.stdout.decode("utf-8", errors="replace").splitlines():
                    parts = line.split("\x1f", 2)
                    if len(parts) == 3 and any(word in parts[2].lower() for word in ("fix", "revert", "refactor", "bug")):
                        recent_fix.append({"sha": parts[0], "date": parts[1], "subject": parts[2]})
                        if len(recent_fix) >= limit:
                            break

        scratch_dir = rtree_dir / ".scratch"
        scratch_files: list[str] = []
        if scratch_dir.is_dir():
            for p in sorted(scratch_dir.rglob("*")):
                if p.is_file():
                    rel_parts = p.relative_to(scratch_dir).parts
                    if p.name == ".gitignore" and len(rel_parts) == 1:
                        continue
                    if rel_parts[0] == ".tmp":
                        continue
                    scratch_files.append(p.relative_to(rtree_dir).as_posix())

        revised_adrs: list[str] = []
        for p in adr_files:
            if p.name.startswith("0000-"):
                continue
            head_lines = "\n".join(p.read_text(encoding="utf-8-sig").splitlines()[:15]).lower()
            if any(token in head_lines for token in _ADR_REVISED_TOKENS):
                revised_adrs.append(p.name)

        return {
            "ok": True,
            "path": str(root),
            "line_counts": line_counts,
            "over_soft_limit": over_soft,
            "unindexed_adrs": unindexed_adrs,
            "broken_links": broken,
            "stale_state_files": stale_state_files,
            "recent_fix_commits": recent_fix,
            "scratch_files": scratch_files,
            "revised_adrs": revised_adrs,
        }
    except _ERRORS as exc:
        return {"ok": False, "error": str(exc)}


def rtree_publish(
    path: str | Path,
    *,
    message: str | None = None,
    source: str | None = None,
    version: str | None = None,
    merge_prs: Sequence[str] | str | None = None,
    merge_pr: str | Sequence[str] | None = None,
    allow_dirty: bool = False,
    dry_run: bool = False,
) -> _Result:
    """Publish a clean projection from rtree-workflow, optionally with PR merges."""
    try:
        root = project_root(path)
        return git_ops.publish_clean_tree(
            root, source=source, version=version, merge_pr=merge_pr,
            merge_prs=merge_prs, dry_run=bool(dry_run), message=message,
            allow_dirty=bool(allow_dirty),
        )
    except _ERRORS as exc:
        return {"ok": False, "dry_run": bool(dry_run), "error": str(exc)}


def rtree_push(
    path: str | Path,
    remote: str = "origin",
    *,
    remote_branch: str | None = None,
    version: str | None = None,
    dry_run: bool = False,
) -> _Result:
    """Push only the publish branch (to publish_remote_branch) and optional tag."""
    try:
        root = project_root(path)
        return git_ops.safe_push(
            root, remote=remote, remote_branch=remote_branch,
            version=version, dry_run=bool(dry_run),
        )
    except _ERRORS as exc:
        return {"ok": False, "dry_run": bool(dry_run), "remote": remote, "error": str(exc)}


def rtree_close_branch(
    path: str | Path,
    *,
    branch: str,
    mode: str,
    reason: str | None = None,
    keep_tag: bool = False,
    dry_run: bool = False,
    yes: bool = False,
) -> _Result:
    """Close a merged or abandoned branch atomically."""
    try:
        root = project_root(path)
        return branch_archive.close_branch(
            root, branch, mode=mode, reason=reason, keep_tag=bool(keep_tag),
            yes=bool(yes), dry_run=bool(dry_run),
        )
    except _ERRORS as exc:
        return {"ok": False, "branch": branch, "mode": mode, "error": str(exc)}


__all__ = [
    "WorkflowError", "rtree_audit", "rtree_close_branch", "rtree_inspect",
    "rtree_publish", "rtree_push", "rtree_setup", "rtree_validate",
]
