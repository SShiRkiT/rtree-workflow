"""Preview, preserve, and inspect abandoned internal topic branches."""

import hashlib
import json
import os
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import git_ops
from ._files import is_redirect
from .models import WORKFLOW_REF, WorkflowError

_ARCHIVE_PREFIX = "refs/tags/archive/abandoned/"
_ARCHIVES = "refs/tags/archive/"
_LOCK_NAME = "rtree-abandon-branch.lock"
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")
_FIELDS = {
    "kind", "schema_version", "status", "branch", "tip_oid", "base_oid",
    "workflow_oid", "reason", "superseded_by", "created_at",
    "plan_fingerprint",
}


def _text(root: Path, *args: str) -> str:
    return git_ops.git(root, *args).decode("utf-8").rstrip("\r\n")


def _branch_ref(root: Path, branch: str) -> str:
    if not isinstance(branch, str) or not branch.startswith(
        ("feat/", "fix/", "refactor/")
    ):
        raise WorkflowError("只允许归档 feat/*、fix/*、refactor/* 短期分支。")
    ref = f"refs/heads/{branch}"
    if git_ops.git_result(root, "check-ref-format", ref).returncode:
        raise WorkflowError(f"分支名无效：{branch}")
    return ref


def _ref_oid(root: Path, ref: str) -> str | None:
    if git_ops._is_symbolic_ref(root, ref):
        raise WorkflowError(f"拒绝修改或信任符号引用：{ref}")
    result = git_ops.git_result(
        root, "rev-parse", "--verify", "--quiet", "--end-of-options", ref,
    )
    if result.returncode == 1:
        return None
    return git_ops._checked(result).decode("ascii").strip()


def _commit_ref(root: Path, ref: str) -> str | None:
    oid = _ref_oid(root, ref)
    if oid is not None and _text(root, "cat-file", "-t", oid) != "commit":
        raise WorkflowError(f"分支引用没有直接指向提交：{ref}")
    return oid


def _common_dir(root: Path) -> Path:
    common = Path(_text(root, "rev-parse", "--git-common-dir"))
    if not common.is_absolute():
        common = root / common
    if is_redirect(common):
        raise WorkflowError(f"拒绝重定向的 Git 公共目录：{common}")
    return common.resolve()


def _reason(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise WorkflowError("废弃原因 reason 不能为空。")
    return value.strip()


def _superseded(root: Path, value: str | None, workflow: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise WorkflowError("superseded_by 必须为 ADR 编号、提交或空值。")
    value = value.strip()
    if not value:
        return None
    adr = re.fullmatch(r"ADR-([0-9]+)", value, re.IGNORECASE)
    if adr:
        number = int(adr[1])
        normalized = f"ADR-{number:04d}"
        entries = git_ops.tree_entries(root, workflow)
        index = entries.get(".rtree/DECISION.md")
        if index is None or index[0] not in ("100644", "100755"):
            raise WorkflowError("研发树缺少 ADR 决策索引。")
        content = git_ops.git(
            root, "cat-file", "blob", index[2],
        ).decode("utf-8")
        for path, entry in entries.items():
            match = re.fullmatch(
                r"\.rtree/\.decisions-files/([0-9]+)-[^/]+\.md", path,
            )
            if match is None or int(match[1]) != number:
                continue
            if entry[0] not in ("100644", "100755"):
                continue
            relative = path.removeprefix(".rtree/")
            if relative not in content or re.search(
                rf"\bADR-0*{number}\b", content, re.IGNORECASE,
            ) is None:
                continue
            document = git_ops.git(
                root, "cat-file", "blob", entry[2],
            ).decode("utf-8")
            if re.search(rf"\bADR-0*{number}\b", document, re.IGNORECASE):
                return normalized
        raise WorkflowError(f"研发树没有已登记的 ADR：{normalized}")
    oid = git_ops._resolve_commit(root, value)
    if oid is None:
        raise WorkflowError(f"无法解析替代项提交或 ADR：{value}")
    return oid


def _worktrees(root: Path, ref: str) -> str:
    snapshot = git_ops.git(root, "worktree", "list", "--porcelain", "-z")
    if f"branch {ref}".encode("utf-8") in snapshot.split(b"\0"):
        raise WorkflowError(f"{ref} 正被工作树占用（含残留登记），拒绝归档。")
    return snapshot.decode("utf-8", errors="surrogateescape")


def _complete_history(root: Path) -> None:
    git_ops._require_complete_history(root)
    partial = git_ops.git_result(
        root, "config", "--get-regexp",
        r"^(extensions\.partialclone|remote\..*\.promisor)$",
    )
    if partial.returncode != 1:
        git_ops._checked(partial)
        raise WorkflowError("部分克隆可能触发对象下载，不能只读证明完整历史。")


def _base(root: Path, tip: str, workflow: str) -> str:
    result = git_ops.git_result(root, "merge-base", "--all", tip, workflow)
    if result.returncode == 1:
        raise WorkflowError("分支与研发线没有共同祖先。")
    bases = git_ops._checked(result).decode("ascii").splitlines()
    if len(bases) != 1:
        raise WorkflowError("分支与研发线存在多个共同祖先，不能可靠归档。")
    return bases[0]


def _summary(
    root: Path, tip: str, workflow: str, base: str,
) -> dict[str, object]:
    commits = _text(
        root, "rev-list", "--reverse", "--topo-order",
        tip, f"^{workflow}", "--",
    ).splitlines()
    return {
        "unique_commit_count": len(commits),
        "unique_commits": commits,
        "changed_files": git_ops._name_status(git_ops.git(
            root, "diff", "--name-status", "-z", "--find-renames",
            "--no-ext-diff", "--no-textconv", base, tip, "--",
        )),
    }


def _plan(
    root: Path, branch: str, reason: str, superseded_by: str | None,
) -> dict[str, object]:
    ref = _branch_ref(root, branch)
    _complete_history(root)
    tip = _commit_ref(root, ref)
    if tip is None:
        raise WorkflowError(f"分支不存在：{branch}")
    workflow = _commit_ref(root, WORKFLOW_REF)
    if workflow is None:
        raise WorkflowError(f"缺少研发分支：{WORKFLOW_REF}")
    superseded = _superseded(root, superseded_by, workflow)
    snapshot = _worktrees(root, ref)
    base = _base(root, tip, workflow)
    summary = _summary(root, tip, workflow, base)
    if not summary["unique_commit_count"]:
        raise WorkflowError("分支没有未合入研发线的独有提交，请使用已合回归档入口。")
    archive_ref = f"{_ARCHIVE_PREFIX}{branch}/{tip}"
    if _ref_oid(root, archive_ref) is not None:
        raise WorkflowError(f"归档引用已存在，拒绝覆盖：{archive_ref}")
    bound = {
        "common_dir": os.path.normcase(str(_common_dir(root))),
        "branch": branch,
        "tip_oid": tip,
        "base_oid": base,
        "workflow_oid": workflow,
        "archive_ref": archive_ref,
        "archive_absent": True,
        "reason": reason,
        "superseded_by": superseded,
        "worktrees": snapshot,
    }
    fingerprint = hashlib.sha256(json.dumps(
        bound, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    return {
        "branch": branch, "tip_oid": tip, "base_oid": base,
        "workflow_oid": workflow, **summary, "archive_ref": archive_ref,
        "reason": reason, "superseded_by": superseded,
        "confirm_token": fingerprint,
    }


@contextmanager
def _tool_lock(common: Path) -> Iterator[None]:
    path = common / _LOCK_NAME
    owner = uuid.uuid4().hex.encode("ascii")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise WorkflowError(f"归档工具锁已存在，请确认持有者：{path}") from exc
    identity = os.fstat(descriptor)
    published = False
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(owner)
        published = True
        yield
    finally:
        try:
            current = path.lstat()
            if (
                current.st_dev == identity.st_dev
                and current.st_ino == identity.st_ino
                and not is_redirect(path)
                and (not published or path.read_bytes() == owner)
            ):
                path.unlink()
        except FileNotFoundError:
            pass


def _json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise WorkflowError(f"归档 JSON 重复字段：{key}")
        value[key] = item
    return value


def _tag_record(
    root: Path, ref: str, oid: str, *,
    proof: "_ArchiveProof | None" = None,
) -> dict[str, object]:
    if proof is None:
        _complete_history(root)
    else:
        proof.require_history()
    if not git_ops._is_abandoned_archive_ref(ref):
        raise WorkflowError("新版归档引用命名无效。")
    if git_ops._is_symbolic_ref(root, ref):
        raise WorkflowError("归档引用不得为符号引用。")
    if _text(root, "cat-file", "-t", oid) != "tag":
        raise WorkflowError("新版归档必须为附注 Tag。")
    data = git_ops.git(root, "cat-file", "tag", oid)
    header, separator, body = data.partition(b"\n\n")
    if not separator:
        raise WorkflowError("归档 Tag 缺少附注 JSON。")
    headers: dict[str, str] = {}
    for line in header.decode("utf-8").splitlines():
        key, space, value = line.partition(" ")
        if not space or key in headers:
            raise WorkflowError("归档 Tag 头字段无效。")
        headers[key] = value
    if set(headers) != {"object", "type", "tag", "tagger"}:
        raise WorkflowError("归档 Tag 头字段不完整。")
    if headers["type"] != "commit" or headers["tag"] != ref.removeprefix(
        "refs/tags/"
    ):
        raise WorkflowError("归档 Tag 名字或目标类型与引用不符。")
    try:
        metadata = json.loads(
            body.decode("utf-8"), object_pairs_hook=_json_object,
        )
    except RecursionError as exc:
        raise WorkflowError("归档 JSON 嵌套过深。") from exc
    if not isinstance(metadata, dict) or set(metadata) != _FIELDS:
        raise WorkflowError("归档 JSON 字段与 schema_version=1 契约不符。")
    if (
        metadata["kind"] != "rtree.branch-archive"
        or type(metadata["schema_version"]) is not int
        or metadata["schema_version"] != 1
        or metadata["status"] != "abandoned"
    ):
        raise WorkflowError("归档 JSON 身份、版本或状态无效。")
    suffix = ref.removeprefix(_ARCHIVE_PREFIX)
    branch, slash, tip = suffix.rpartition("/")
    if not ref.startswith(_ARCHIVE_PREFIX) or not slash:
        raise WorkflowError("新版归档引用命名无效。")
    _branch_ref(root, branch)
    if metadata["branch"] != branch or metadata["tip_oid"] != tip:
        raise WorkflowError("归档 JSON 的分支或尖端与引用名不符。")
    if headers["object"] != tip:
        raise WorkflowError("归档 Tag 未直接指向记录尖端。")
    for field in ("tip_oid", "base_oid", "workflow_oid"):
        value = metadata[field]
        if (
            not isinstance(value, str)
            or not re.fullmatch(r"[0-9a-f]+", value)
            or git_ops._resolve_commit(root, value) != value
            or _text(root, "cat-file", "-t", value) != "commit"
        ):
            raise WorkflowError(f"归档 {field} 不是完整提交 OID。")
    if not isinstance(metadata["reason"], str) or _reason(
        metadata["reason"]
    ) != metadata["reason"]:
        raise WorkflowError("归档原因没有规范化。")
    superseded = metadata["superseded_by"]
    if superseded is not None and (
        not isinstance(superseded, str)
        or _superseded(
            root, superseded, metadata["workflow_oid"],
        ) != superseded
    ):
        raise WorkflowError("归档替代项没有规范化或不可验证。")
    fingerprint = metadata["plan_fingerprint"]
    if not isinstance(fingerprint, str) or not _FINGERPRINT.fullmatch(
        fingerprint
    ):
        raise WorkflowError("归档计划指纹无效。")
    created = metadata["created_at"]
    if not isinstance(created, str):
        raise WorkflowError("归档创建时间无效。")
    timestamp = datetime.fromisoformat(created.replace("Z", "+00:00"))
    if timestamp.utcoffset() != timezone.utc.utcoffset(timestamp):
        raise WorkflowError("归档创建时间必须使用 UTC。")
    base = _base(root, tip, metadata["workflow_oid"])
    if base != metadata["base_oid"]:
        raise WorkflowError("归档共同祖先与归档时研发历史不符。")
    if git_ops._is_ancestor(root, tip, metadata["workflow_oid"]):
        raise WorkflowError("废弃尖端已在归档时研发历史中，不是未合入分支。")
    return {
        **metadata,
        "archive_ref": ref, "archive_oid": oid, "format": "annotated",
    }


def _create_tag(
    root: Path, plan: dict[str, object],
) -> tuple[str, dict[str, object]]:
    metadata = {
        "kind": "rtree.branch-archive", "schema_version": 1,
        "status": "abandoned",
        **{key: plan[key] for key in (
            "branch", "tip_oid", "base_oid", "workflow_oid", "reason",
            "superseded_by",
        )},
        "created_at": datetime.now(timezone.utc).isoformat(),
        "plan_fingerprint": plan["confirm_token"],
    }
    identity = _text(
        root, *git_ops._identity_config(root), "var", "GIT_COMMITTER_IDENT",
    )
    content = (
        f"object {plan['tip_oid']}\ntype commit\n"
        f"tag {str(plan['archive_ref']).removeprefix('refs/tags/')}\n"
        f"tagger {identity}\n\n"
        + json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n"
    ).encode("utf-8")
    oid = git_ops.git(root, "mktag", data=content).decode("ascii").strip()
    record = _tag_record(root, str(plan["archive_ref"]), oid)
    if any(record[key] != value for key, value in metadata.items()):
        raise WorkflowError("写入后的归档 Tag 元数据与计划不一致。")
    return oid, record


def _completed_retry(
    root: Path, branch: str, reason: str,
    superseded_by: str | None, token: str,
) -> dict[str, object] | None:
    if _commit_ref(root, _branch_ref(root, branch)) is not None:
        return None
    refs = _text(root, "for-each-ref", "--format=%(refname)", _ARCHIVE_PREFIX)
    for ref in refs.splitlines():
        if not ref.startswith(f"{_ARCHIVE_PREFIX}{branch}/"):
            continue
        oid = _ref_oid(root, ref)
        if oid is None:
            continue
        try:
            record = _tag_record(root, ref, oid)
        except (OSError, ValueError, WorkflowError):
            continue
        if (
            record["branch"] == branch
            and record["plan_fingerprint"] == token
            and record["reason"] == reason
            and record["superseded_by"] == _superseded(
                root, superseded_by, str(record["workflow_oid"]),
            )
        ):
            return {
                **record,
                **_summary(
                    root, str(record["tip_oid"]),
                    str(record["workflow_oid"]), str(record["base_oid"]),
                ),
                "ok": True, "executed": False, "already_completed": True,
                "needs_confirmation": False, "deleted": True,
                "confirm_token": token,
            }
    return None


def abandon_branch(
    root: Path, *, branch: str, reason: str, confirmed: bool = False,
    superseded_by: str | None = None, confirm_token: str | None = None,
) -> dict[str, object]:
    """Preview or atomically preserve and delete a confirmed topic ref.

    Confirmation tokens bind the common Git repository, original graph and
    worktree registrations. A successful request can be retried with its token.
    """
    result: dict[str, object] = {
        "ok": False, "executed": False, "branch": branch,
    }
    try:
        root = root.resolve()
        git_ops.assert_git_root(root)
        reason = _reason(reason)
        _branch_ref(root, branch)
        if type(confirmed) is not bool:
            raise WorkflowError("confirmed 必须为布尔值。")
        if not confirmed:
            return {
                **_plan(root, branch, reason, superseded_by), "ok": True,
                "executed": False, "needs_confirmation": True,
            }
        if not isinstance(confirm_token, str) or not _FINGERPRINT.fullmatch(
            confirm_token
        ):
            raise WorkflowError("正式归档必须提供预览返回的 confirm_token。")
        _complete_history(root)
        with _tool_lock(_common_dir(root)):
            completed = _completed_retry(
                root, branch, reason, superseded_by, confirm_token,
            )
            if completed is not None:
                return completed
            plan = _plan(root, branch, reason, superseded_by)
            result.update(plan)
            if plan["confirm_token"] != confirm_token:
                raise WorkflowError("confirm_token 已过期或与当前归档计划不符，请重新预览。")
            oid, record = _create_tag(root, plan)
            ref = f"refs/heads/{branch}"
            _worktrees(root, ref)
            git_ops._ref_transaction(root, [
                f"verify {WORKFLOW_REF} {plan['workflow_oid']}",
                f"create {plan['archive_ref']} {oid}",
                f"delete {ref} {plan['tip_oid']}",
            ])
            result.update(
                executed=True, archive_oid=oid,
                needs_confirmation=False, deleted=True,
            )
            if _ref_oid(root, str(plan["archive_ref"])) != oid or _ref_oid(
                root, ref,
            ) is not None:
                raise WorkflowError("归档事务已提交，但回读引用出现并发变化，请检查归档引用。")
            verified = _tag_record(root, str(plan["archive_ref"]), oid)
            if verified != record:
                raise WorkflowError("归档事务提交后对象回读不一致。")
            return {
                **result, "ok": True, "already_completed": False,
            }
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


class _ArchiveProof:
    """Share read-only history and workflow proofs within one inventory."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._history_checked = False
        self._history_error: Exception | None = None
        self._workflow_checked = False
        self._workflow: str | None = None
        self._workflow_error: Exception | None = None

    def history_error(self) -> Exception | None:
        if not self._history_checked:
            self._history_checked = True
            try:
                _complete_history(self.root)
            except (OSError, ValueError, WorkflowError) as exc:
                self._history_error = exc
        return self._history_error

    def require_history(self) -> None:
        error = self.history_error()
        if error is not None:
            raise error

    def workflow(self) -> tuple[str | None, Exception | None]:
        if not self._workflow_checked:
            self._workflow_checked = True
            try:
                self._workflow = _commit_ref(self.root, WORKFLOW_REF)
            except (OSError, ValueError, WorkflowError) as exc:
                self._workflow_error = exc
        return self._workflow, self._workflow_error


def _legacy_record(
    root: Path, ref: str, oid: str, proof: _ArchiveProof, info: list[str],
) -> dict[str, object]:
    """Classify one legacy ref with the original strict checks; share proofs."""
    record: dict[str, object] = {
        "archive_ref": ref, "archive_oid": oid, "format": "legacy",
        "branch": ref.removeprefix(_ARCHIVES), "tip_oid": None,
        "status": "unclassified",
    }
    history_error = proof.history_error()
    if history_error is not None:
        info.append(f"{ref}：无法证明 legacy 合并关系：{history_error}")
    else:
        if git_ops._tag_chain_has_archive_marker(root, oid):
            return _tag_record(root, ref, oid, proof=proof)
        try:
            tip = git_ops._resolve_commit(root, ref)
            record["tip_oid"] = tip
            workflow, workflow_error = proof.workflow()
            if workflow_error is not None:
                raise workflow_error
            if (
                tip is not None and workflow is not None
                and git_ops._is_ancestor(root, tip, workflow)
            ):
                record["status"] = "merged"
        except (OSError, ValueError, WorkflowError) as exc:
            info.append(f"{ref}：无法证明 legacy 合并关系：{exc}")
    if record["status"] == "unclassified":
        info.append(f"{ref}：legacy 归档未分类，未假定已合并。")
    return record


_REF_FORMAT = "%(refname)%00%(objectname)%00%(symref)"


def _ref_triples(data: bytes) -> list[tuple[str, str, str]] | None:
    """Parse strict refname/objectname/symref triples, rejecting anomalies."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    entries: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for line in text.splitlines():
        fields = line.split("\0")
        if len(fields) != 3:
            return None
        ref, oid, symref = fields
        if (
            not ref.startswith(_ARCHIVES) or ref in seen
            or re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", oid) is None
        ):
            return None
        seen.add(ref)
        entries.append((ref, oid, symref))
    return entries


def _archive_snapshot(root: Path) -> list[tuple[str, str, str]] | None:
    """Enumerate archive refs once; None selects the original serial path."""
    result = git_ops.git_result(
        root, "for-each-ref", f"--format={_REF_FORMAT}", _ARCHIVES,
    )
    if result.returncode:
        return None
    return _ref_triples(result.stdout)


def _object_types(root: Path, oids: list[str]) -> dict[str, str] | None:
    """Read object types in one batch; None means fall back per reference."""
    data = "".join(f"{oid}\n" for oid in oids).encode("ascii")
    result = git_ops.git_result(
        root, "cat-file", "--batch-check=%(objectname) %(objecttype)", data=data,
    )
    if result.returncode:
        return None
    try:
        lines = result.stdout.decode("ascii").splitlines()
    except UnicodeDecodeError:
        return None
    if len(lines) != len(oids):
        return None
    kinds: dict[str, str] = {}
    for expected, line in zip(oids, lines):
        fields = line.split(" ")
        if len(fields) != 2:
            return None
        oid, kind = fields
        if oid != expected or kind not in (
            "commit", "tree", "blob", "tag", "missing",
        ):
            return None
        kinds[expected] = kind
    return kinds


def _merged_archives(
    root: Path, workflow: str,
) -> list[tuple[str, str, str]] | None:
    """List archive refs reachable from the verified workflow commit."""
    result = git_ops.git_result(
        root, "for-each-ref", f"--merged={workflow}",
        f"--format={_REF_FORMAT}", _ARCHIVES,
    )
    if result.returncode:
        return None
    return _ref_triples(result.stdout)


def _inspect_archives_serial(root: Path) -> dict[str, object]:
    """Original per-reference inventory, also used when batching is unsupported."""
    records: list[dict[str, object]] = []
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    result: dict[str, object] = {
        "records": records, "errors": errors,
        "warnings": warnings, "info": info,
    }
    try:
        root = root.resolve()
        git_ops.assert_git_root(root)
        refs = _text(root, "for-each-ref", "--format=%(refname)", _ARCHIVES)
        for ref in sorted(refs.splitlines()):
            try:
                oid = _ref_oid(root, ref)
                if oid is None:
                    raise WorkflowError("枚举后归档引用消失。")
                if git_ops._is_abandoned_archive_ref(ref):
                    records.append(_tag_record(root, ref, oid))
                    continue
                record: dict[str, object] = {
                    "archive_ref": ref, "archive_oid": oid, "format": "legacy",
                    "branch": ref.removeprefix(_ARCHIVES), "tip_oid": None,
                    "status": "unclassified",
                }
                try:
                    _complete_history(root)
                except (OSError, ValueError, WorkflowError) as exc:
                    info.append(f"{ref}：无法证明 legacy 合并关系：{exc}")
                else:
                    if git_ops._tag_chain_has_archive_marker(root, oid):
                        records.append(_tag_record(root, ref, oid))
                        continue
                    try:
                        tip = git_ops._resolve_commit(root, ref)
                        record["tip_oid"] = tip
                        workflow = _commit_ref(root, WORKFLOW_REF)
                        if (
                            tip is not None and workflow is not None
                            and git_ops._is_ancestor(root, tip, workflow)
                        ):
                            record["status"] = "merged"
                    except (OSError, ValueError, WorkflowError) as exc:
                        info.append(f"{ref}：无法证明 legacy 合并关系：{exc}")
                if record["status"] == "unclassified":
                    info.append(f"{ref}：legacy 归档未分类，未假定已合并。")
                records.append(record)
            except (OSError, ValueError, WorkflowError) as exc:
                errors.append(f"{ref}：{exc}")
    except (OSError, ValueError, WorkflowError) as exc:
        errors.append(str(exc))
    return result


def inspect_archives(root: Path) -> dict[str, object]:
    """Read archive records and diagnostics without public-path audits.

    Each malformed record produces an error independently. Legacy archive tags
    are classified as merged only when ancestry is provable in development.
    Plain lightweight legacy refs share one enumeration and batched object
    type and ancestry queries. Annotated, symbolic, reserved or undecidable
    refs keep their original strict individual checks, and any batch failure
    falls back to the original per-reference path.
    """
    try:
        root = root.resolve()
        git_ops.assert_git_root(root)
        snapshot = _archive_snapshot(root)
    except (OSError, ValueError, WorkflowError):
        return _inspect_archives_serial(root)
    if snapshot is None:
        return _inspect_archives_serial(root)
    entries = sorted(snapshot)
    proof = _ArchiveProof(root)
    kinds: dict[str, str] = {}
    workflow: str | None = None
    workflow_error: Exception | None = None
    merged: set[tuple[str, str]] = set()
    uncertain: set[str] = set()
    # An incomplete history proves nothing: stay in the read-free legacy path
    # without reading tag objects, and keep canonical refs strictly checked.
    if entries and proof.history_error() is None:
        workflow, workflow_error = proof.workflow()
        plain = [
            (ref, oid) for ref, oid, symref in entries
            if not symref and not git_ops._is_abandoned_archive_ref(ref)
        ]
        if plain:
            try:
                typed = _object_types(
                    root, list(dict.fromkeys(oid for _, oid in plain)),
                )
            except (OSError, ValueError, WorkflowError):
                return _inspect_archives_serial(root)
            if typed is None or any(
                typed.get(oid) not in ("commit", "tag") for _, oid in plain
            ):
                return _inspect_archives_serial(root)
            kinds = typed
            candidates = {
                ref: oid for ref, oid in plain if kinds[oid] == "commit"
            }
            if workflow is not None and candidates:
                try:
                    ancestors = _merged_archives(root, workflow)
                except (OSError, ValueError, WorkflowError):
                    return _inspect_archives_serial(root)
                if ancestors is None:
                    return _inspect_archives_serial(root)
                for ref, oid, symref in ancestors:
                    if symref or ref not in candidates:
                        continue
                    if candidates[ref] == oid:
                        merged.add((ref, oid))
                    else:
                        # Identity differs from the single snapshot: ask the
                        # original individual check about this ref only.
                        uncertain.add(ref)
    records: list[dict[str, object]] = []
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    result: dict[str, object] = {
        "records": records, "errors": errors,
        "warnings": warnings, "info": info,
    }
    for ref, oid, symref in entries:
        try:
            if symref:
                raise WorkflowError(f"拒绝修改或信任符号引用：{ref}")
            if git_ops._is_abandoned_archive_ref(ref):
                records.append(_tag_record(root, ref, oid, proof=proof))
                continue
            # Only direct lightweight commits use the batch proof. Annotated
            # tags, marker chains, reserved paths and undecidable refs retain
            # the original individual checks and diagnostics.
            if kinds.get(oid) != "commit" or ref in uncertain:
                records.append(_legacy_record(root, ref, oid, proof, info))
                continue
            record: dict[str, object] = {
                "archive_ref": ref, "archive_oid": oid, "format": "legacy",
                "branch": ref.removeprefix(_ARCHIVES), "tip_oid": oid,
                "status": (
                    "merged" if (ref, oid) in merged else "unclassified"
                ),
            }
            if record["status"] == "unclassified":
                if workflow_error is not None:
                    info.append(
                        f"{ref}：无法证明 legacy 合并关系：{workflow_error}"
                    )
                info.append(f"{ref}：legacy 归档未分类，未假定已合并。")
            records.append(record)
        except (OSError, ValueError, WorkflowError) as exc:
            errors.append(f"{ref}：{exc}")
    return result
