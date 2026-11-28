"""Audit Git index and commit trees against the shared publication policy."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

from .models import (
    ARCHIVE_TAG_PREFIX,
    MANIFEST_PATH,
    PRIVATE_BACKUP_REMOTE_CONFIG,
    RELEASE_BASE_TAG_PREFIX,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    WorkflowError,
)
from .policy import audit_paths, validate_manifest

_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
_DEVELOPMENT_PREFIXES = ("feat/", "fix/", "refactor/", "hotfix/")
_TAG_HINT = (
    "禁止对外部远端使用 git push --tags；"
    "请仅显式推送 repo-publish:main 与纯净版本 Tag。"
)
_CI_POLICY_ENV = "RTREE_PUBLISH_POLICY_JSON"


class GitAudit:
    """Read the active Git repository and, for merges, its active index."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.executable = self._resolve_git()
        self.env = dict(os.environ)
        self.env.update(
            GIT_NO_REPLACE_OBJECTS="1",
            GIT_NO_LAZY_FETCH="1",
            GIT_OPTIONAL_LOCKS="0",
            LC_ALL="C",
        )

    def _resolve_git(self) -> str:
        # An absolute executable avoids Windows searching the candidate cwd.
        root = self.root.resolve()
        for entry in os.get_exec_path():
            directory = Path(entry)
            if not directory.is_absolute() or directory.resolve().is_relative_to(root):
                continue
            executable = shutil.which(str(directory / "git"))
            if executable:
                return executable
        raise WorkflowError("在受信 PATH 中找不到 Git。")

    def read(self, *args: str, missing_ok: bool = False) -> bytes | None:
        result = subprocess.run(
            [self.executable, "-C", str(self.root), "-c", "core.fsmonitor=false", *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=self.env,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout
        if missing_ok and result.returncode == 1:
            return None
        raise WorkflowError(f"Git {args[0]} 读取失败（退出码 {result.returncode}）。")

    def resolve_commit(self, ref: str) -> str | None:
        result = self.read(
            "rev-parse", "--quiet", "--verify", "--end-of-options",
            f"{ref}^{{commit}}", missing_ok=True,
        )
        return _text(result).strip() if result is not None else None

    def require_complete_history(self) -> None:
        if self.read("rev-parse", "--is-shallow-repository") != b"false\n":
            raise WorkflowError("浅克隆无法审查完整历史，请补齐历史后重试。")
        grafts = self.git_path("info/grafts")
        if self.env.get("GIT_GRAFT_FILE") or os.path.lexists(grafts):
            raise WorkflowError("检测到 graft 历史覆盖，无法可靠审查实际提交历史。")

    def git_path(self, name: str) -> Path:
        path = _text(self.read("rev-parse", "--git-path", name)).rstrip("\r\n")
        return self.root / Path(path)

    def workflow_policy(self) -> dict:
        tip = self.resolve_commit(WORKFLOW_REF)
        if tip is None:
            raise WorkflowError(f"缺少受信研发引用 {WORKFLOW_REF}，无法加载发布策略。")
        entry = self.read("ls-tree", "--full-tree", "-z", tip, "--", MANIFEST_PATH)
        if not entry or not entry.startswith((b"100644 blob ", b"100755 blob ")):
            raise WorkflowError(
                f"受信研发引用 {WORKFLOW_REF} 缺少普通策略清单，"
                "请升级并提交策略后重试。"
            )
        return _parse_policy(self.read("cat-file", "blob", f"{tip}:{MANIFEST_PATH}"))

    def tree_paths(self, commit: str) -> Iterable[str]:
        entries = _nul_items(self.read("ls-tree", "-rtz", "--full-tree", commit))
        for index, entry in enumerate(entries):
            attributes, _, path = entry.partition("\t")
            children_follow = (
                attributes.startswith("040000 tree ")
                and index + 1 < len(entries)
                and entries[index + 1].partition("\t")[2].startswith(f"{path}/")
            )
            if not children_follow:
                yield path


def _text(raw: bytes | None) -> str:
    return (raw or b"").decode("utf-8", errors="surrogateescape")


def _nul_items(raw: bytes | None) -> list[str]:
    if not raw:
        return []
    if not raw.endswith(b"\0"):
        raise WorkflowError("Git 返回的路径记录不完整。")
    return _text(raw[:-1]).split("\0")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON key")
        result[name] = value
    return result


def _parse_policy(raw: bytes | str | None, *, redact: bool = False) -> dict:
    if not raw:
        raise WorkflowError("缺少受信发布策略，无法继续审计。")
    try:
        manifest = json.loads(raw, object_pairs_hook=_unique_keys)
        validate_manifest(manifest)
    except (ValueError, UnicodeError, WorkflowError, RecursionError) as exc:
        detail = "受信发布策略无效，无法继续审计。"
        if not redact and isinstance(exc, WorkflowError):
            detail = f"{detail}{exc}"
        raise WorkflowError(detail) from None
    return manifest


def _metadata(path: str) -> bool:
    return path.split("/", 1)[0] in {"AGENTS.md", ".rtree"}


def _audit(
    manifest: dict, paths: Iterable[str], context: str, *,
    development: bool = False, redact: bool = False,
) -> None:
    candidates = list(paths)
    if development:
        candidates = [path for path in candidates if not _metadata(path)]
    else:
        for path in candidates:
            if _metadata(path):
                raise WorkflowError(f"{context}含根 AGENTS.md 或 .rtree/：{path!r}。")
    try:
        violations = audit_paths(manifest, candidates)
    except (WorkflowError, RecursionError):
        raise WorkflowError(f"{context}包含无法按受信策略审计的公开路径。") from None
    if violations:
        first = violations[0]
        detail = "路径违反受信发布策略" if redact else first["reason"]
        raise WorkflowError(f"{context}{detail}：{first['path']!r}。")


def _is_workflow_ref(source: str) -> bool:
    return source in {WORKFLOW_BRANCH, WORKFLOW_REF} or (
        source.startswith("refs/remotes/") and source.endswith(f"/{WORKFLOW_BRANCH}")
    )


def _protect_merge_sources(git: GitAudit, branch: str) -> None:
    tip = git.resolve_commit(WORKFLOW_REF)
    action = os.environ.get("GIT_REFLOG_ACTION", "")
    merge_head = git.git_path("MERGE_HEAD")
    recorded = merge_head.read_bytes().splitlines() if merge_head.is_file() else []
    if tip is not None and tip.encode("ascii") in recorded:
        raise WorkflowError(f"禁止将 rtree-workflow 分支合并到 {branch}。")
    if action.startswith("merge "):
        for source in action.removeprefix("merge ").split():
            full_ref = _text(git.read(
                "rev-parse", "--quiet", "--symbolic-full-name", "--verify",
                "--end-of-options", source, missing_ok=True,
            )).strip()
            if _is_workflow_ref(source) or _is_workflow_ref(full_ref) or (
                tip is not None and git.resolve_commit(source) == tip
            ):
                raise WorkflowError(f"禁止将 rtree-workflow 分支合并到 {branch}。")


def _merge(git: GitAudit) -> None:
    ref = git.read("symbolic-ref", "--quiet", "HEAD", missing_ok=True)
    branch = _text(ref).rstrip("\r\n").removeprefix("refs/heads/")
    development = branch == WORKFLOW_BRANCH or branch.startswith(_DEVELOPMENT_PREFIXES)
    if not development:
        _protect_merge_sources(git, branch or "detached HEAD")
        if git.read(
            "diff", "--cached", "--name-only", "--no-ext-diff", "--no-renames",
            "--", "AGENTS.md", ".rtree",
        ):
            raise WorkflowError("暂存区含有根 AGENTS.md 或 .rtree/ 的改动。")
    paths = _nul_items(git.read("ls-files", "--cached", "--full-name", "-z"))
    _audit(git.workflow_policy(), paths, "暂存区", development=development)


def _is_zero(oid: bytes) -> bool:
    return not oid.strip(b"0")


def _backup_ref(ref: str) -> bool:
    return ref == WORKFLOW_REF or ref.startswith((
        f"refs/tags/{ARCHIVE_TAG_PREFIX}", f"refs/tags/{RELEASE_BASE_TAG_PREFIX}",
    ))


def _history(git: GitAudit, tip: str, base: str | None) -> Iterable[str]:
    # Check the ref tip even if it points at an already reachable commit.
    yield tip
    args = (tip, f"^{base}") if base else (tip,)
    for commit in _text(git.read("rev-list", *args)).splitlines():
        if commit != tip:
            yield commit


def _push(git: GitAudit, remote_name: str, remote_url: str) -> None:
    manifest = None
    checked: set[str] = set()
    private = False
    started = False
    for line in sys.stdin.buffer:
        fields = line.rstrip(b"\r\n").split(b" ")
        if len(fields) != 4:
            raise WorkflowError("无法识别推送引用，未执行推送。")
        local_ref, local_oid, remote_ref, remote_oid = fields
        if not local_ref or not remote_ref or not all(
            _OID.fullmatch(oid) for oid in (local_oid, remote_oid)
        ) or len(local_oid) != len(remote_oid):
            raise WorkflowError("无法识别推送引用，未执行推送。")
        if _is_zero(local_oid):
            continue
        if not started:
            git.require_complete_history()
            names = _nul_items(git.read(
                "config", "--local", "--null", "--get-all",
                PRIVATE_BACKUP_REMOTE_CONFIG, missing_ok=True,
            ))
            private = any(name and name in (remote_name, remote_url) for name in names)
            started = True
        tip = git.resolve_commit(local_oid.decode("ascii"))
        if tip is None:
            raise WorkflowError(f"引用 {_text(local_ref)!r} 不指向可审查的提交。")
        if private and _backup_ref(_text(remote_ref)):
            continue
        if manifest is None:
            manifest = git.workflow_policy()
        base = None if _is_zero(remote_oid) else git.resolve_commit(remote_oid.decode("ascii"))
        for commit in _history(git, tip, base):
            if commit in checked:
                continue
            try:
                _audit(manifest, git.tree_paths(commit), f"提交 {commit} ")
            except WorkflowError:
                if not private:
                    print(_TAG_HINT, file=sys.stderr)
                raise
            checked.add(commit)


def _ci(git: GitAudit, before: str | None, after: str) -> None:
    # Only the provider supplies the policy. Never read it from the audited Git data.
    manifest = _parse_policy(os.environ.get(_CI_POLICY_ENV), redact=True)
    git.require_complete_history()
    if not _OID.fullmatch(after.encode("ascii")) or (
        before is not None and not _OID.fullmatch(before.encode("ascii"))
    ):
        raise WorkflowError("CI 必须提供完整的提交或 Tag 对象 ID。")
    if _is_zero(after.encode("ascii")):
        raise WorkflowError("CI 审计缺少候选提交或 Tag 对象。")
    tip = git.resolve_commit(after)
    if tip is None:
        raise WorkflowError("CI 候选对象不指向可审查的提交。")
    base = None
    if before and not _is_zero(before.encode("ascii")):
        base = git.resolve_commit(before)
        if base is None:
            raise WorkflowError("CI 缺少基线对象，请补齐历史后重试。")
    for commit in _history(git, tip, base):
        _audit(manifest, git.tree_paths(commit), f"提交 {commit} ", redact=True)


def main(argv: list[str] | None = None) -> int:
    """Run a hook or the read-only CI checker."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    commands.add_parser("pre-merge-commit")
    push = commands.add_parser("pre-push")
    push.add_argument("remote_name")
    push.add_argument("remote_url")
    ci = commands.add_parser("ci")
    ci.add_argument("--repo", required=True, type=Path)
    ci.add_argument("--before")
    ci.add_argument("--after", required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "pre-merge-commit":
            _merge(GitAudit(Path.cwd()))
        elif args.operation == "pre-push":
            _push(GitAudit(Path.cwd()), args.remote_name, args.remote_url)
        else:
            _ci(GitAudit(args.repo), args.before, args.after)
    except (OSError, UnicodeError, WorkflowError) as exc:
        if args.operation == "pre-merge-commit":
            message = f"拒绝合并：{exc} 请改用 rtree_publish 进行纯净发布。"
        elif args.operation == "pre-push":
            message = f"拒绝推送：{exc}"
        else:
            message = f"拒绝 CI 审计：{exc}"
        print(message, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
