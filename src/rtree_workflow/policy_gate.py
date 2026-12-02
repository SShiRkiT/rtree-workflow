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

from .history_policy import checked_history_baseline
from .models import (
    ARCHIVE_TAG_PREFIX,
    MANIFEST_PATH,
    PRIVATE_BACKUP_REMOTE_CONFIG,
    PUBLISH_REF,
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

    def object_type(self, oid: str) -> str | None:
        if self.read(
            "rev-parse", "--quiet", "--verify", "--end-of-options",
            f"{oid}^{{object}}", missing_ok=True,
        ) is None:
            return None
        return _text(self.read("cat-file", "-t", oid)).strip()

    def is_ancestor(self, base: str, tip: str) -> bool:
        return self.read(
            "merge-base", "--is-ancestor", base, tip, missing_ok=True,
        ) is not None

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
    historical_exemption: bool = False,
) -> None:
    candidates = list(paths)
    if development:
        candidates = [path for path in candidates if not _metadata(path)]
    else:
        for path in candidates:
            if _metadata(path):
                raise WorkflowError(f"{context}含根 AGENTS.md 或 .rtree/：{path!r}。")
    try:
        violations = audit_paths(
            manifest, candidates, historical_exemption=historical_exemption,
        )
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


def _merge_sources(git: GitAudit, branch: str, development: bool) -> set[str]:
    workflow = git.resolve_commit(WORKFLOW_REF)
    action = git.env.get("GIT_REFLOG_ACTION", "")
    merge_head = git.git_path("MERGE_HEAD")
    recorded = merge_head.read_bytes().splitlines() if merge_head.is_file() else []
    sources: set[str] = set()
    for oid in recorded:
        if not _OID.fullmatch(oid):
            raise WorkflowError("无法识别 MERGE_HEAD 中的合并来源。")
        source = git.resolve_commit(oid.decode("ascii"))
        if source is None:
            raise WorkflowError("无法读取 MERGE_HEAD 中的合并来源。")
        sources.add(source)

    # Automatic Git merges can call the hook before writing MERGE_HEAD.
    if action.startswith("merge "):
        merge_args = action.removeprefix("merge ").split()
    elif action == "pull" or action.startswith("pull "):
        merge_args = ["FETCH_HEAD"]
    else:
        merge_args = []
    for source in merge_args:
        full_ref = _text(git.read(
            "rev-parse", "--quiet", "--symbolic-full-name", "--verify",
            "--end-of-options", source, missing_ok=True,
        )).strip()
        if not development and (
            _is_workflow_ref(source) or _is_workflow_ref(full_ref)
        ):
            raise WorkflowError(f"禁止将 rtree-workflow 分支合并到 {branch}。")
        if not recorded:
            if source == "FETCH_HEAD":
                sources.update(_fetch_sources(git))
            else:
                tip = git.resolve_commit(source)
                if tip is None:
                    raise WorkflowError("无法确认自动合并的提交来源。")
                sources.add(tip)
    if action and not sources:
        raise WorkflowError("无法确认自动合并的提交来源。")
    if not development and workflow in sources:
        raise WorkflowError(f"禁止将 rtree-workflow 分支合并到 {branch}。")
    return sources


def _fetch_sources(git: GitAudit) -> Iterable[str]:
    fetch_head = git.git_path("FETCH_HEAD")
    for line in fetch_head.read_bytes().splitlines():
        fields = line.split(b"\t", 2)
        if len(fields) != 3 or fields[1]:
            continue
        oid = fields[0]
        if not _OID.fullmatch(oid):
            raise WorkflowError("无法识别 FETCH_HEAD 中的合并来源。")
        tip = git.resolve_commit(oid.decode("ascii"))
        if tip is None:
            raise WorkflowError("无法读取 FETCH_HEAD 中的合并来源。")
        yield tip


def _merge(git: GitAudit) -> None:
    ref = git.read("symbolic-ref", "--quiet", "HEAD", missing_ok=True)
    branch = _text(ref).rstrip("\r\n").removeprefix("refs/heads/")
    development = branch == WORKFLOW_BRANCH or branch.startswith(
        _DEVELOPMENT_PREFIXES
    )
    sources = set()
    if not development:
        sources = _merge_sources(git, branch or "detached HEAD", development)
        if git.read(
            "diff", "--cached", "--name-only", "--no-ext-diff", "--no-renames",
            "--", "AGENTS.md", ".rtree",
        ):
            raise WorkflowError("暂存区含有根 AGENTS.md 或 .rtree/ 的改动。")
    paths = _nul_items(git.read("ls-files", "--cached", "--full-name", "-z"))
    manifest = git.workflow_policy()
    _audit(manifest, paths, "暂存区", development=development)
    has_baseline = "history_baseline" in manifest["publish_policy"]
    if development:
        if not has_baseline:
            return
        sources = _merge_sources(git, branch, development)
    if not sources and not has_baseline:
        return

    git.require_complete_history()
    head = git.resolve_commit("HEAD")
    baseline = None
    checked: set[tuple[str, bool]] = set()
    if has_baseline:
        public = git.resolve_commit(PUBLISH_REF)
        if public is None:
            if development:
                raise WorkflowError("缺少公开发布引用，无法核验发布历史基线。")
            public = head
        for tip in dict.fromkeys((public,) if development else (public, head)):
            if tip is None:
                raise WorkflowError("缺少公开提交，无法核验发布历史基线。")
            baseline = _checked_baseline(git, manifest, tip)
            # Only the old publication tip can use the repair exemption.
            _audit_history(
                git, manifest, tip, baseline,
                include_tip=not (tip == public == baseline), checked=checked,
            )
    elif head is not None:
        # Existing public history keeps the legacy delta for project rules.
        baseline = head
        _audit_history(
            git, manifest, head, baseline, include_tip=False, checked=checked,
        )
    for source in sorted(sources):
        _audit_history(
            git, manifest, source, baseline,
            exclude=head if development else None,
            include_tip=False, development=development,
            checked=None if development else checked,
        )


def _is_zero(oid: bytes) -> bool:
    return not oid.strip(b"0")


def _backup_ref(ref: str) -> bool:
    return ref == WORKFLOW_REF or ref.startswith((
        f"refs/tags/{ARCHIVE_TAG_PREFIX}", f"refs/tags/{RELEASE_BASE_TAG_PREFIX}",
    ))


def _internal_ref(ref: str) -> bool:
    return ref.startswith((
        f"refs/tags/{ARCHIVE_TAG_PREFIX}",
        f"refs/tags/{RELEASE_BASE_TAG_PREFIX}",
        "refs/archive/",
    ))


def _archive_object(git: GitAudit, oid: str) -> bool:
    """Inspect the original object and every nested tag for the reserved marker."""
    seen: set[str] = set()
    while git.object_type(oid) == "tag":
        if oid in seen:
            raise WorkflowError("附注 Tag 链存在循环，无法审查对象身份。")
        seen.add(oid)
        raw = git.read("cat-file", "tag", oid) or b""
        headers, separator, message = raw.partition(b"\n\n")
        if not separator:
            raise WorkflowError("附注 Tag 对象不完整，无法审查归档身份。")
        try:
            marker, _ = json.JSONDecoder().raw_decode(_text(message).lstrip())
        except (ValueError, RecursionError):
            marker = None
        if (
            isinstance(marker, dict)
            and marker.get("kind") == "rtree.branch-archive"
        ):
            return True
        target = headers.split(b"\n", 1)[0].removeprefix(b"object ")
        if not _OID.fullmatch(target):
            raise WorkflowError("附注 Tag 目标无效，无法审查归档身份。")
        oid = target.decode("ascii")
    return False


def _public_identity(
    git: GitAudit, oid: str, *, source_ref: str | None = None,
    destination_ref: str | None = None,
) -> None:
    for label, ref in (("来源", source_ref), ("目标", destination_ref)):
        if ref is not None and _internal_ref(ref):
            raise WorkflowError(
                f"{label}引用 {ref!r} 为内部归档或发布基线引用，禁止公开传输。"
            )
    if _archive_object(git, oid):
        raise WorkflowError("候选对象含废弃归档附注对象，禁止公开传输。")


def _checked_baseline(
    git: GitAudit, manifest: dict, tip: str, *, redact: bool = False,
) -> str | None:
    try:
        return checked_history_baseline(
            manifest, tip, object_type=git.object_type,
            is_ancestor=git.is_ancestor,
        )
    except WorkflowError:
        if redact:
            raise WorkflowError("CI 发布历史基线无效，无法继续审计。") from None
        raise


def _history(git: GitAudit, tip: str, *excluded: str | None) -> list[str]:
    revs = (f"^{oid}" for oid in excluded if oid is not None)
    return _text(git.read("rev-list", tip, *revs)).splitlines()


def _audit_history(
    git: GitAudit, manifest: dict, tip: str, baseline: str | None, *,
    remote_base: str | None = None, exclude: str | None = None,
    include_tip: bool = True, development: bool = False, redact: bool = False,
    checked: set[tuple[str, bool]] | None = None,
) -> None:
    checks = set() if checked is None else checked
    full_checks = None
    if baseline is not None or remote_base is not None:
        full_checks = set(_history(git, tip, baseline, remote_base))
    commits = _history(git, tip, exclude)
    if include_tip:
        # The tip always gets the full policy, even when it equals the baseline.
        _audit_commit(git, manifest, tip, False, development, redact, checks)
    for commit in commits:
        if include_tip and commit == tip:
            continue
        exempt = full_checks is not None and commit not in full_checks
        _audit_commit(git, manifest, commit, exempt, development, redact, checks)


def _audit_commit(
    git: GitAudit, manifest: dict, commit: str, exempt: bool,
    development: bool, redact: bool, checked: set[tuple[str, bool]],
) -> None:
    if (commit, exempt) in checked or (commit, False) in checked:
        return
    _audit(
        manifest, git.tree_paths(commit), f"提交 {commit} ",
        development=development, redact=redact, historical_exemption=exempt,
    )
    checked.add((commit, exempt))


def _audit_reference(
    git: GitAudit, manifest: dict, tip: str, remote_base: str | None, *,
    redact: bool = False, checked: set[tuple[str, bool]] | None = None,
) -> None:
    baseline = _checked_baseline(git, manifest, tip, redact=redact)
    if remote_base is not None and not git.is_ancestor(remote_base, tip):
        remote_base = None
    _audit_history(
        git, manifest, tip, baseline, remote_base=remote_base,
        redact=redact, checked=checked,
    )


def _push(git: GitAudit, remote_name: str, remote_url: str) -> None:
    manifest = None
    checked: set[tuple[str, bool]] = set()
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
        if private and _backup_ref(_text(remote_ref)):
            if git.resolve_commit(local_oid.decode("ascii")) is None:
                raise WorkflowError(f"引用 {_text(local_ref)!r} 不指向可审查的提交。")
            continue
        try:
            oid = local_oid.decode("ascii")
            _public_identity(
                git, oid, source_ref=_text(local_ref),
                destination_ref=_text(remote_ref),
            )
            tip = git.resolve_commit(oid)
            if tip is None:
                raise WorkflowError(f"引用 {_text(local_ref)!r} 不指向可审查的提交。")
            if manifest is None:
                manifest = git.workflow_policy()
            remote_base = None
            if not _is_zero(remote_oid):
                remote_base = git.resolve_commit(remote_oid.decode("ascii"))
            _audit_reference(git, manifest, tip, remote_base, checked=checked)
        except WorkflowError:
            if not private:
                print(_TAG_HINT, file=sys.stderr)
            raise


def _ci(
    git: GitAudit, before: str | None, after: str, ref_name: str | None = None,
) -> None:
    # Only the provider supplies the policy. Never read it from the audited Git data.
    manifest = _parse_policy(os.environ.get(_CI_POLICY_ENV), redact=True)
    git.require_complete_history()
    if not _OID.fullmatch(after.encode("ascii")) or (
        before is not None and not _OID.fullmatch(before.encode("ascii"))
    ):
        raise WorkflowError("CI 必须提供完整的提交或 Tag 对象 ID。")
    if _is_zero(after.encode("ascii")):
        raise WorkflowError("CI 审计缺少候选提交或 Tag 对象。")
    if ref_name is not None and (
        not ref_name.startswith("refs/")
        or git.read("check-ref-format", ref_name, missing_ok=True) is None
    ):
        raise WorkflowError("CI ref-name 必须为实际事件的完整引用名。")
    _public_identity(git, after, destination_ref=ref_name)
    tip = git.resolve_commit(after)
    if tip is None:
        raise WorkflowError("CI 候选对象不指向可审查的提交。")
    base = None
    if before and not _is_zero(before.encode("ascii")):
        base = git.resolve_commit(before)
        if base is None:
            raise WorkflowError("CI 缺少基线对象，请补齐历史后重试。")
    _audit_reference(git, manifest, tip, base, redact=True)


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
    ci.add_argument("--ref-name")
    args = parser.parse_args(argv)
    try:
        if args.operation == "pre-merge-commit":
            _merge(GitAudit(Path.cwd()))
        elif args.operation == "pre-push":
            _push(GitAudit(Path.cwd()), args.remote_name, args.remote_url)
        else:
            _ci(GitAudit(args.repo), args.before, args.after, args.ref_name)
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
