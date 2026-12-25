"""Git operations that leave the user's checkout and index untouched."""

import json
import os
import re
import stat
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from ._files import (
    files_under,
    hook_templates,
    is_redirect,
    local_path,
    sha256,
    write_bytes,
)
from .history_policy import checked_history_baseline
from .models import (
    ARCHIVE_TAG_PREFIX,
    GIT_MODEL_V2,
    HOOK_NAMES,
    MANIFEST_PATH,
    PRIVATE_BACKUP_REMOTE_CONFIG,
    PUBLISH_BRANCH,
    PUBLISH_REF,
    RELEASE_BASE_TAG_PREFIX,
    RTREE_SOURCE_TRAILER,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    WorkflowError,
)
from .policy import audit_paths, scan_root, validate_manifest

_GIT_OVERRIDES = (
    "GIT_COMMON_DIR", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
    "GIT_NAMESPACE", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX", "GIT_CONFIG",
    "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
)
LOCAL_EXCLUDE_RULE = "/dsh-orchestrator-model.md"
LOCAL_EXCLUDE_CHANGE = "git:info/exclude"
_TREE_OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_TREE_BATCH_SIZE = 128
_TREE_MODES = {
    "40000": "tree", "100644": "blob", "100755": "blob",
    "120000": "blob", "160000": "commit",
}


def _raw_tree_entries(
    root: Path, data: bytes, width: int,
) -> list[tuple[str, str, str, bytes]]:
    """Validate one binary tree object without reading any referenced object."""
    entries = []
    seen_names: set[bytes] = set()
    position = 0
    previous_key = None
    while position < len(data):
        space = data.find(b" ", position)
        if space <= position:
            raise WorkflowError(f"Git 树对象格式损坏，缺少模式分隔：{root}")
        mode_bytes = data[position:space]
        try:
            mode = mode_bytes.decode("ascii")
        except UnicodeDecodeError as exc:
            raise WorkflowError(f"Git 树对象模式损坏：{root}") from exc
        if mode not in _TREE_MODES:
            raise WorkflowError(f"Git 树对象含无效模式 {mode!r}：{root}")
        nul = data.find(b"\0", space + 1)
        if nul < 0:
            raise WorkflowError(f"Git 树对象格式损坏，缺少名称分隔：{root}")
        name = data[space + 1:nul]
        if (
            not name or b"/" in name or name in (b".", b"..")
            or name in seen_names
        ):
            raise WorkflowError(f"Git 树对象含无效条目名称：{root}")
        seen_names.add(name)
        kind = _TREE_MODES[mode]
        key = name + (b"/" if kind == "tree" else b"")
        if previous_key is not None and key <= previous_key:
            raise WorkflowError(f"Git 树对象条目顺序或名称无效：{root}")
        previous_key = key
        start = nul + 1
        end = start + width
        if end > len(data):
            raise WorkflowError(f"Git 树对象格式损坏，对象 ID 不完整：{root}")
        entries.append((mode, kind, data[start:end].hex(), name))
        position = end
    return entries


class _TreeBatch:
    """Read request-local trees through bounded cat-file --batch commands."""

    def __init__(self, root: Path) -> None:
        self.root = root

    @staticmethod
    def _width(trees: list[str]) -> int:
        if not trees:
            raise WorkflowError("批量读取树对象缺少对象 ID。")
        widths = set()
        for tree in trees:
            try:
                encoded = tree.encode("ascii", errors="strict")
            except UnicodeEncodeError as exc:
                raise WorkflowError(f"Git 树对象 ID 无效：{tree!r}") from exc
            if not _TREE_OID.fullmatch(encoded):
                raise WorkflowError(f"Git 树对象 ID 无效：{tree!r}")
            widths.add(len(encoded) // 2)
        if len(widths) != 1:
            raise WorkflowError("同一批 Git 树对象的散列宽度不一致。")
        return widths.pop()

    def _read(self, trees: list[str]) -> dict[str, bytes]:
        if not 1 <= len(trees) <= _TREE_BATCH_SIZE:
            raise WorkflowError("Git 树对象批量大小超出限制。")
        width = self._width(trees)
        payload = b"".join(tree.encode("ascii") + b"\n" for tree in trees)
        data = git(self.root, "cat-file", "--batch", data=payload)
        objects: dict[str, bytes] = {}
        position = 0
        for tree in trees:
            end = data.find(b"\n", position)
            if end < 0:
                raise WorkflowError(f"Git 树对象批量响应不完整：{tree}")
            header = data[position:end].split(b" ")
            position = end + 1
            if (
                len(header) != 3 or header[0] != tree.encode("ascii")
                or header[1] != b"tree" or not header[2].isdigit()
            ):
                raise WorkflowError(f"Git 树对象缺失或响应头无效：{tree}")
            try:
                size = int(header[2])
            except ValueError as exc:
                raise WorkflowError(f"Git 树对象响应大小无效：{tree}") from exc
            if str(size).encode("ascii") != header[2]:
                raise WorkflowError(f"Git 树对象响应大小无效：{tree}")
            end = position + size
            if end >= len(data) or data[end:end + 1] != b"\n":
                raise WorkflowError(f"Git 树对象响应长度或分隔无效：{tree}")
            objects[tree] = data[position:end]
            position = end + 1
        if position != len(data):
            raise WorkflowError("Git 树对象批量响应含多余数据。")
        return objects

    def history_metadata(self, trees: Iterable[str]) -> list[str]:
        """Inspect only root trees; never descend into their entries."""
        roots = list(dict.fromkeys(trees))
        found: set[str] = set()
        for start in range(0, len(roots), _TREE_BATCH_SIZE):
            chunk = roots[start:start + _TREE_BATCH_SIZE]
            objects = self._read(chunk)
            width = self._width([roots[0]])
            for tree in chunk:
                names = {
                    entry[3] for entry in _raw_tree_entries(
                        self.root, objects[tree], width,
                    )
                }
                found.update(
                    name for name in _METADATA_NAMES
                    if name.encode("ascii") in names
                )
                if len(found) == len(_METADATA_NAMES):
                    break
            if len(found) == len(_METADATA_NAMES):
                break
        return [name for name in _METADATA_NAMES if name in found]

    def _walk(self, roots: list[str]) -> dict[
        str, list[tuple[str, str, str, bytes]],
    ]:
        parsed: dict[str, list[tuple[str, str, str, bytes]]] = {}
        discovered = set(roots)
        pending = roots
        while pending:
            layer = list(dict.fromkeys(pending))
            following = []
            for start in range(0, len(layer), _TREE_BATCH_SIZE):
                chunk = layer[start:start + _TREE_BATCH_SIZE]
                objects = self._read(chunk)
                width = self._width([layer[0]])
                for tree in chunk:
                    entries = _raw_tree_entries(self.root, objects[tree], width)
                    parsed[tree] = entries
                    for _, kind, child, _ in entries:
                        if kind == "tree" and child not in discovered:
                            discovered.add(child)
                            following.append(child)
                del objects
            pending = following
        return parsed

    @staticmethod
    def _entries_and_roots(
        root: str, parsed: dict[str, list[tuple[str, str, str, bytes]]],
    ) -> tuple[dict[str, tuple[str, str, str]], set[str]]:
        entries: dict[str, tuple[str, str, str]] = {}
        root_names: set[str] = set()
        pending = [("", root)]
        while pending:
            prefix, tree = pending.pop()
            for mode, kind, oid, raw_name in parsed[tree]:
                try:
                    name = raw_name.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise WorkflowError(
                        f"Git 树条目名称不是有效 UTF-8：{tree}"
                    ) from exc
                path = prefix + name
                if kind == "tree":
                    pending.append((path + "/", oid))
                else:
                    entries[path] = (mode, kind, oid)
                if not prefix:
                    root_names.add(name)
        return entries, root_names

    def audit_trees(
        self, trees: Iterable[str], manifest: dict, *,
        historical_exemption: bool = False,
        project_tree: bool = False,
    ) -> list[dict]:
        """Visit each request deduplicated tree and subtree layer by layer."""
        roots = list(dict.fromkeys(trees))
        violations: list[dict] = []
        for start in range(0, len(roots), _TREE_BATCH_SIZE):
            chunk = roots[start:start + _TREE_BATCH_SIZE]
            parsed = self._walk(chunk)
            for tree in chunk:
                entries, root_names = self._entries_and_roots(tree, parsed)
                violations.extend(_audit_tree_entries(
                    entries, root_names, manifest,
                    historical_exemption=historical_exemption,
                    project_tree=project_tree,
                ))
            del parsed
        return violations


_PROTECTED_BRANCHES = {WORKFLOW_BRANCH, PUBLISH_BRANCH, "main", "master"}
_VERSION_PATTERN = re.compile(
    r"v[0-9]+\.[0-9]+\.[0-9]+([-.][0-9A-Za-z.]+)?"
)
_CONVENTIONAL_SUBJECT = re.compile(
    r"^(feat|fix|bugfix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(\([A-Za-z0-9_./-]+\))?!?: \S+"
)
_SOURCE_TRAILER_LINE = re.compile(
    r"^Rtree-Source:\s*([0-9a-fA-F]{40})\s*$", re.MULTILINE,
)
_INTERNAL_MESSAGE_TERMS = (
    ".rtree",
    "AGENTS.md",
    "rtree-workflow",
    ".scratch",
    "release-base/",
    "archive/abandoned/",
    ".state-files",
    ".decisions-files",
    ".manifest.json",
)


def git_result(
    root: Path, *args: str, data: bytes | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Run Git without a shell or inherited repository/index overrides."""
    env = os.environ.copy()
    for key in _GIT_OVERRIDES:
        env.pop(key, None)
    env.update(LC_ALL="C", GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
    try:
        return subprocess.run(
            ["git", "-C", str(root), "-c", "core.fsmonitor=false", *args],
            input=data,
            stdin=subprocess.DEVNULL if data is None else None,
            capture_output=True,
            env=env,
            check=False,
        )
    except OSError as exc:
        raise WorkflowError(f"无法运行 Git：{exc}") from exc


def _checked(result: subprocess.CompletedProcess[bytes]) -> bytes:
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise WorkflowError(detail or f"Git 退出码：{result.returncode}")
    return result.stdout


def git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    """Return raw stdout, reporting UTF-8 Git failures with context."""
    return _checked(git_result(root, *args, data=data))


def _text(root: Path, *args: str) -> str:
    return git(root, *args).decode("utf-8", errors="replace").rstrip("\r\n")


def ref_commit(root: Path, ref: str) -> str | None:
    """Return the reference's commit ID, or None for a missing reference."""
    result = git_result(root, "rev-parse", "--quiet",
        "--verify", f"{ref}^{{commit}}")
    if result.returncode == 1:
        return None
    return _checked(result).decode("ascii").strip()


def current_branch(root: Path) -> str | None:
    """Return the branch name, or None for a detached HEAD."""
    result = git_result(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if result.returncode == 1:
        return None
    return _checked(result).decode("utf-8").rstrip("\r\n")


def assert_git_root(root: Path) -> None:
    """Require a genuine Git worktree root before mutating anything."""
    top = Path(_text(root, "rev-parse", "--show-toplevel")).resolve()
    if top != root:
        raise WorkflowError(f"目标并非 Git 工作区根目录：{root}")


def _name_status(data: bytes) -> list[dict[str, str]]:
    """Parse Git's NUL-delimited name-status format, including rename pairs."""
    fields = iter(data.split(b"\0")[:-1])
    changes: list[dict[str, str]] = []
    try:
        for raw_status in fields:
            status = raw_status.decode("ascii")
            path = next(fields).decode("utf-8", errors="surrogateescape")
            change = {"status": status, "path": path}
            if status.startswith(("R", "C")):
                change["old_path"] = path
                change["path"] = next(fields).decode(
                    "utf-8", errors="surrogateescape"
                )
            changes.append(change)
    except StopIteration as exc:
        raise WorkflowError("Git 返回了不完整的工作区变更记录。") from exc
    return changes


def worktree_changes(root: Path) -> list[dict[str, str]]:
    """Read staged, unstaged, and untracked changes, without writing the index."""
    assert_git_root(root)
    diff = (
        "--name-status", "-z", "--find-renames", "--no-ext-diff",
        "--no-textconv", "--ignore-submodules=none",
    )
    # --cached without an explicit revision compares against the empty tree
    # when HEAD is unborn; it does not need to create an empty-tree object.
    groups = (
        ("staged", _name_status(git(root, "diff", "--cached", *diff, "--"))),
        ("unstaged", _name_status(git(root, "diff", *diff, "--"))),
    )
    changes = [
        {**change, "scope": scope}
        for scope, entries in groups
        for change in entries
    ]
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    changes.extend(
        {"scope": "untracked", "status": "?",
         "path": path.decode("utf-8", errors="surrogateescape")}
        for path in untracked.split(b"\0") if path
    )
    return changes


def _identity_config(root: Path) -> list[str]:
    for kind in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if git_result(root, "var", kind).returncode:
            return ["-c", "user.name=R-Tree Workflow", "-c",
                    "user.email=rtree-workflow@localhost"]
    return []


def _discover_git_dir(target: Path) -> Path | None:
    result = git_result(target, "rev-parse", "--git-dir")
    if result.returncode:
        return None
    git_dir = result.stdout.decode("utf-8", errors="replace").rstrip("\r\n")
    return (target / git_dir).resolve()


def find_ancestor_git_root(target: Path) -> Path | None:
    """Find the enclosing worktree or Git directory without modifying it."""
    if (target / ".git").exists():
        return None
    try:
        git_dir = _discover_git_dir(target)
    except WorkflowError as exc:
        # Git-less inspection and --no-init-git must still work without Git.
        if isinstance(exc.__cause__, FileNotFoundError):
            return None
        raise
    if git_dir is None:
        return None
    result = git_result(target, "rev-parse", "--show-toplevel")
    if result.returncode:
        # Bare repositories and Git metadata directories have no worktree.
        return git_dir
    top = result.stdout.decode("utf-8", errors="replace").rstrip("\r\n")
    return Path(top).resolve()


def init_main(root: Path) -> str:
    """Create a Git repo whose initial main commit contains no files."""
    if _discover_git_dir(root) is not None:
        raise WorkflowError("目标位于已有 Git 仓库，拒绝嵌套建仓。")
    result = git_result(root, "init", "-b", "main", "--template=")
    if result.returncode:
        detail = result.stderr.lower()
        if b"unknown switch" not in detail and b"unknown option" not in detail:
            _checked(result)
        git(root, "init", "--template=")
        git(root, "symbolic-ref", "HEAD", "refs/heads/main")
    return git(
        root,
        *_identity_config(root),
        "-c", "core.hooksPath=.git/rtree-bootstrap-no-hooks",
        "-c", "commit.gpgsign=false",
        "commit", "--allow-empty", "-m", "chore: initial empty commit",
    ).decode("utf-8", errors="replace").strip()


def ensure_workflow_branch(root: Path) -> bool:
    """Create the workflow branch at HEAD without switching branches."""
    if ref_commit(root, WORKFLOW_REF) is not None:
        return False
    head = ref_commit(root, "HEAD")
    if head is None:
        return False
    git(root, "update-ref", WORKFLOW_REF, head, "0" * len(head))
    return True


def _absolute(root: Path, name: str) -> Path:
    path = Path(name)
    return path if path.is_absolute() else root / path


def ensure_local_model_exclude(
    root: Path, *, dry_run: bool = False,
) -> dict[str, object]:
    """Ensure the repository-local rule while preserving existing bytes."""
    status: dict[str, object] = {
        "ok": False, "rule": LOCAL_EXCLUDE_RULE, "present": None,
        "added": False,
    }
    try:
        root = root.resolve()
        assert_git_root(root)
        common = _absolute(root, _text(root, "rev-parse", "--git-common-dir"))
        if is_redirect(common):
            raise WorkflowError(f"拒绝写入重定向的 Git 公共目录：{common}")
        path = local_path(common, "info/exclude")
        try:
            mode = path.stat().st_mode
        except FileNotFoundError:
            content = b""
        else:
            if not stat.S_ISREG(mode):
                raise WorkflowError(f"Git 排除规则路径不是普通文件：{path}")
            content = path.read_bytes()
        rule = LOCAL_EXCLUDE_RULE.encode("ascii")
        lines = content.removeprefix(b"\xef\xbb\xbf").split(b"\n")
        status["present"] = any(
            line.removesuffix(b"\r").rstrip(b" ") == rule for line in lines
        )
        if not status["present"] and not dry_run:
            # Keep the existing newline convention and add a separator if needed.
            newline = b"\r\n" if b"\r\n" in content else b"\n"
            separator = (
                newline if content and not content.endswith(b"\n") else b""
            )
            updated = content + separator + rule + newline
            status["added"] = write_bytes(path, updated)
            status["present"] = True
        status["ok"] = True
    except (OSError, ValueError, WorkflowError) as exc:
        status["error"] = f"无法处理 Git 本地排除规则：{exc}"
    return status


def hooks_directory(root: Path, *, for_write: bool = False) -> Path:
    """Resolve actual Git hook location; forbid shared custom write paths."""
    common = _absolute(root, _text(root, "rev-parse", "--git-common-dir"))
    default = common / "hooks"
    configured = git_result(root, "config", "--path",
        "--get", "core.hooksPath")
    if configured.returncode == 1:
        effective = default
    else:
        value = _checked(configured).decode("utf-8").rstrip("\r\n")
        effective = _absolute(root, value)
    if for_write:
        if effective.resolve() != default.resolve(
            ) or not effective.is_absolute():
            raise WorkflowError(f"拒绝覆盖自定义 Git 钩子目录：{effective}")
        if is_redirect(common) or is_redirect(
            default) or is_redirect(effective):
            raise WorkflowError(f"拒绝写入重定向的 Git 钩子目录：{effective}")
        if effective.exists() and not effective.is_dir():
            raise WorkflowError(f"Git 钩子目录不是目录：{effective}")
    return effective


def hook_digests(root: Path) -> dict[str, str]:
    """Fingerprint the effective hook files without following hook symlinks."""
    directory = hooks_directory(root)
    result: dict[str, str] = {}
    for name in HOOK_NAMES:
        path = directory / name
        if not is_redirect(path) and path.is_file():
            result[name] = sha256(path.read_bytes())
    return result


def _legacy_template(current: bytes, source: bytes) -> bool:
    current = current.replace(b"\r\n", b"\n")
    source = source.replace(b"\r\n", b"\n")
    return current in (source, source.replace(b"rtree-workflow", b"workflow"))


def plan_hooks(
    root: Path, previous: dict[str, str | tuple[str, ...]], *, upgrade: bool = False
) -> tuple[Path, dict[str, bytes]]:
    """Preflight hook files; only replace known managed hook content."""
    directory = hooks_directory(root, for_write=True)
    changes: dict[str, bytes] = {}
    for name, expected in hook_templates().items():
        target = directory / name
        if is_redirect(target) or (target.exists() and not target.is_file()):
            raise WorkflowError(f"Git 钩子路径不是普通文件：{target}")
        old = target.read_bytes() if target.is_file() else None
        if old == expected and (
            os.name == "nt" or target.stat().st_mode & stat.S_IXUSR
        ):
            continue
        if old is not None and old != expected:
            known = previous.get(name, ())
            if isinstance(known, str):
                known = (known,)
            managed = (
                sha256(old) in known
                or sha256(old.replace(b"\r\n", b"\n")) in known
                or _legacy_template(old, expected)
            )
            if not upgrade or not managed:
                raise WorkflowError(f"钩子内容冲突，请保留并人工处理：{target}")
        changes[name] = expected
    return directory, changes


def install_hooks(directory: Path, changes: dict[str, bytes]) -> list[str]:
    """Copy canonical bytes to preflighted locations and mark executable."""
    return [
        name for name, content in changes.items()
        if write_bytes(directory / name, content, 0o755)
    ]


def _tree(root: Path, records: list[bytes]) -> str:
    data = b"".join(record + b"\0" for record in records)
    return git(root, "mktree", "-z", data=data).decode("ascii").strip()


def _entry(mode: str, kind: str, oid: str, name: str) -> bytes:
    return f"{mode} {kind} {oid}\t".encode("ascii") + os.fsencode(name)


def _blob(root: Path, path: Path) -> bytes:
    oid = git(root, "hash-object", "-w", "--stdin", data=path.read_bytes())
    mode = "100755" if os.name != "nt" and os.access(path,
        os.X_OK) else "100644"
    return _entry(mode, "blob", oid.decode("ascii").strip(), path.name)


def _metadata_tree(root: Path, directory: Path, files: list[Path]) -> str:
    records = []
    for name in sorted({path.relative_to(directory).parts[
        0] for path in files}):
        path = directory / name
        if path.is_dir():
            children = [item for item in files if path in item.parents]
            oid = _metadata_tree(root, path, children)
            records.append(_entry("040000", "tree", oid, name))
        else:
            records.append(_blob(root, path))
    return _tree(root, records)


def snapshot_to_workflow_branch(
    root: Path, message: str
) -> tuple[str, bool, list[str]]:
    """Build metadata trees with plumbing and compare-and-swap the branch."""
    assert_git_root(root)
    agents = local_path(root, "AGENTS.md")
    metadata = local_path(root, ".rtree")
    if not agents.is_file() or not metadata.is_dir():
        raise WorkflowError("缺少 AGENTS.md 或 .rtree/，不能创建完整快照。")
    files = list(files_under(metadata, skip=(".scratch", ".git")))
    if not files:
        raise WorkflowError(".rtree/ 没有可快照的元数据文件。")
    previous = ref_commit(root, WORKFLOW_REF)
    base = previous or ref_commit(root, "HEAD")
    if base is None:
        raise WorkflowError("Git 仓库没有可作为快照基线的提交。")
    worktrees = _text(root, "worktree", "list", "--porcelain").splitlines()
    if f"branch {WORKFLOW_REF}" in worktrees:
        raise WorkflowError(f"{WORKFLOW_BRANCH} 正被检出，拒绝更新其引用。")

    prior_tree = _text(root, "rev-parse", f"{base}^{{tree}}")
    existing = git(root, "ls-tree", "-z", prior_tree).split(b"\0")
    records = [
        record for record in existing
        if record and record.split(b"\t",
            1)[1] not in (b"AGENTS.md", b".rtree")
    ]
    records.extend([
        _blob(root, agents),
        _entry("040000", "tree", _metadata_tree(root,
            metadata, files), ".rtree"),
    ])
    tree = _tree(root, records)
    names = ["AGENTS.md", *(path.relative_to(root).as_posix(
        ) for path in files)]
    if tree == prior_tree and previous:
        return previous, False, names

    commit = git(
        root, *_identity_config(root), "-c", "commit.gpgsign=false",
        "commit-tree", tree, "-p", base, "-F", "-",
        data=message.encode("utf-8"),
    ).decode("ascii").strip()
    git(root, "update-ref", WORKFLOW_REF, commit,
        previous or "0" * len(commit))
    return commit, True, names


_METADATA_NAMES = ("AGENTS.md", ".rtree")


def tree_contains_workflow_metadata(root: Path, rev: str) -> list[str]:
    """Return forbidden entries at the root of the given commit or tree."""
    tree = _text(
        root, "rev-parse", "--verify", "--end-of-options", f"{rev}^{{tree}}",
    )
    return _metadata_in_tree(root, tree)


def _metadata_in_tree(root: Path, tree: str) -> list[str]:
    entries = git(
        root, "ls-tree", "-z", "--name-only", tree, "--", *_METADATA_NAMES,
    ).split(b"\0")
    return [name for name in _METADATA_NAMES if name.encode("ascii") in entries]


def _require_complete_history(root: Path) -> None:
    if _text(root, "rev-parse", "--is-shallow-repository") == "true":
        raise WorkflowError("浅克隆无法校验完整历史，请先补齐 Git 历史。")
    grafts = _absolute(
        root, _text(root, "rev-parse", "--git-path", "info/grafts"),
    )
    if grafts.exists() or os.environ.get("GIT_GRAFT_FILE"):
        raise WorkflowError("Git grafts 可能遮蔽祖先，拒绝校验历史。")


def history_contains_workflow_metadata(root: Path, rev_range: str) -> list[str]:
    """Return forbidden root entries in any commit in the revision range."""
    _require_complete_history(root)
    trees = _text(
        root, "rev-list", "--format=%T", "--no-commit-header",
        "--end-of-options", rev_range, "--",
    ).splitlines()
    return _TreeBatch(root).history_metadata(trees)


def get_private_backup_remotes(root: Path) -> list[str]:
    """Read private backup remote names from the repository's local config."""
    result = git_result(
        root, "config", "--local", "--null", "--get-all",
        PRIVATE_BACKUP_REMOTE_CONFIG,
    )
    if result.returncode == 1:
        return []
    return _checked(result).decode("utf-8").split("\0")[:-1]


def _resolve_commit(root: Path, rev: str) -> str | None:
    if not rev:
        return None
    result = git_result(
        root, "rev-parse", "--verify", "--quiet", "--end-of-options",
        f"{rev}^{{commit}}",
    )
    if result.returncode == 1:
        return None
    return _checked(result).decode("ascii").strip()


def _is_symbolic_ref(root: Path, ref: str) -> bool:
    result = git_result(root, "symbolic-ref", "--quiet", "--no-recurse", ref)
    if result.returncode == 1:
        return False
    _checked(result)
    return True


def _direct_branch_commit(root: Path, ref: str) -> str | None:
    if _is_symbolic_ref(root, ref):
        raise WorkflowError(f"拒绝修改符号引用：{ref}")
    return _resolve_commit(root, ref)


def _ref_transaction(root: Path, commands: list[str]) -> None:
    actions = ["start"]
    for command in commands:
        actions.extend(("option no-deref", command))
    actions.extend(("prepare", "commit", ""))
    git(root, "update-ref", "--stdin", data="\n".join(actions).encode("utf-8"))


def _worktree_check(root: Path, ref: str) -> None:
    fields = git(root, "worktree", "list", "--porcelain", "-z").split(b"\0")
    if f"branch {ref}".encode("utf-8") in fields:
        raise WorkflowError(f"{ref} 正被某个工作树检出，拒绝修改引用。")


def _commit_tree(
    root: Path, tree: str, parents: list[str], message: str,
) -> str:
    args = ["commit-tree", tree]
    for parent in parents:
        args.extend(("-p", parent))
    return git(
        root, *_identity_config(root), "-c", "commit.gpgsign=false",
        *args, "-F", "-", data=message.encode("utf-8"),
    ).decode("ascii").strip()


def _require_clean_history(root: Path, commit: str, label: str) -> None:
    paths = history_contains_workflow_metadata(root, commit)
    if paths:
        raise WorkflowError(f"{label}历史含工作流元数据：{', '.join(paths)}")


def init_v2_repo(
    root: Path, *, base_commit: str | None = None,
) -> dict[str, object]:
    """Initialize both v2 branches at the same clean root or takeover base."""
    try:
        root = root.resolve()
        if _discover_git_dir(root) is None:
            if base_commit is not None:
                raise WorkflowError(f"无法解析接管基线：{base_commit}")
            git(root, "init", "--template=", "-b", WORKFLOW_BRANCH)
        assert_git_root(root)

        base = None
        if base_commit is not None:
            base = _resolve_commit(root, base_commit)
            if base is None:
                raise WorkflowError(f"无法解析接管基线：{base_commit}")
        else:
            for ref in ("refs/heads/main", "refs/heads/master", "HEAD"):
                base = _resolve_commit(root, ref)
                if base is not None:
                    break

        empty = base is None
        if empty:
            if _text(root, "rev-list", "--all", "--max-count=1"):
                raise WorkflowError("已有 Git 历史，请显式指定接管基线。")
            tree = _tree(root, [])
            base = _commit_tree(root, tree, [], "chore: initial empty commit\n")
        assert base is not None
        _require_clean_history(root, base, "接管基线")

        commands = []
        changed = False
        for ref in (WORKFLOW_REF, PUBLISH_REF):
            current = _direct_branch_commit(root, ref)
            if current is not None and current != base:
                raise WorkflowError(f"目标分支已存在且基线不符：{ref}")
            if current is None:
                if not empty:
                    _worktree_check(root, ref)
                commands.append(f"create {ref} {base}")
                changed = True
            else:
                commands.append(f"verify {ref} {base}")
        _ref_transaction(root, commands)
        if empty:
            git(root, "symbolic-ref", "HEAD", WORKFLOW_REF)
        return {
            "ok": True,
            "base_commit": base,
            "workflow_commit": base,
            "publish_commit": base,
            "changed": changed,
        }
    except (OSError, ValueError, WorkflowError) as exc:
        return {"ok": False, "error": str(exc)}


def _git_with_env(
    root: Path,
    args: list[str],
    extra_env: dict[str, str],
    *,
    data: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run Git with a bounded set of extra environment variables."""
    env = os.environ.copy()
    for key in _GIT_OVERRIDES:
        env.pop(key, None)
    env.update(extra_env)
    env.update(LC_ALL="C", GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
    try:
        return subprocess.run(
            ["git", "-C", str(root), "-c", "core.fsmonitor=false", *args],
            input=data,
            stdin=subprocess.DEVNULL if data is None else None,
            capture_output=True,
            env=env,
            check=False,
        )
    except OSError as exc:
        raise WorkflowError(f"无法运行 Git：{exc}") from exc


def _git_with_index(
    root: Path, index: Path, *args: str,
) -> bytes:
    result = _git_with_env(root, list(args), {"GIT_INDEX_FILE": str(index)})
    return _checked(result)


def _is_abandoned_archive_ref(ref: str) -> bool:
    """Recognize the complete reserved path for a new abandoned archive."""
    return re.fullmatch(
        r"refs/tags/archive/abandoned/(?:feat|fix|refactor)/"
        r"[^/]+(?:/[^/]+)*/(?:[0-9a-f]{40}|[0-9a-f]{64})",
        ref,
    ) is not None


def _tag_chain_has_archive_marker(root: Path, oid: str) -> bool:
    """Find an archive kind marker in a tag chain without trusting its schema."""
    seen: set[str] = set()
    while _text(root, "cat-file", "-t", oid) == "tag":
        if oid in seen:
            raise WorkflowError("附注 Tag 链存在循环，无法审查发布来源。")
        seen.add(oid)
        headers, separator, message = git(root, "cat-file", "tag", oid).partition(
            b"\n\n"
        )
        if not separator:
            raise WorkflowError("附注 Tag 对象不完整，无法审查发布来源。")
        try:
            marker, _ = json.JSONDecoder().raw_decode(
                message.decode("utf-8", errors="replace").lstrip()
            )
        except (ValueError, RecursionError):
            # A damaged JSON document must not erase an explicit archive identity.
            if re.search(rb'"kind"\s*:\s*"rtree\.branch-archive"', message):
                return True
            marker = None
        if (
            isinstance(marker, dict)
            and marker.get("kind") == "rtree.branch-archive"
        ):
            return True
        target = headers.split(b"\n", 1)[0].removeprefix(b"object ")
        if re.fullmatch(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})", target) is None:
            raise WorkflowError("附注 Tag 目标无效，无法审查发布来源。")
        oid = target.decode("ascii")
    return False


def _reject_abandoned_publish_input(root: Path, revision: str, label: str) -> None:
    """Reject archive provenance before peeling a publication input to a commit."""
    # Also inspect the original tag when callers explicitly request ^{commit}.
    anchor = re.split(r"[\^~:]", revision, maxsplit=1)[0]
    prefixes = (
        f"refs/tags/{ARCHIVE_TAG_PREFIX}abandoned/",
        f"{ARCHIVE_TAG_PREFIX}abandoned/",
        "refs/archive/abandoned/",
    )
    if anchor.startswith(prefixes):
        raise WorkflowError(f"{label}为废弃归档引用，禁止用于发布：{revision}")
    symbolic = git_result(
        root, "rev-parse", "--quiet", "--verify", "--symbolic-full-name",
        "--end-of-options", anchor,
    )
    if symbolic.returncode not in (0, 1):
        _checked(symbolic)
    if symbolic.stdout.decode("utf-8").strip().startswith(prefixes):
        raise WorkflowError(f"{label}为废弃归档引用，禁止用于发布：{revision}")
    original = git_result(
        root, "rev-parse", "--quiet", "--verify", "--end-of-options",
        f"{anchor}^{{object}}",
    )
    if original.returncode == 1:
        return
    oid = _checked(original).decode("ascii").strip()
    if _tag_chain_has_archive_marker(root, oid):
        raise WorkflowError(f"{label}含废弃归档附注对象，禁止用于发布。")


def _source_commit(root: Path, source: str | None, workflow: str) -> str:
    if source is None:
        return workflow
    _reject_abandoned_publish_input(root, source, "发布来源")
    resolved = _resolve_commit(root, source)
    if resolved is None:
        raise WorkflowError(f"无法解析发布来源：{source}")
    if git_result(
        root, "merge-base", "--is-ancestor", resolved, workflow,
    ).returncode == 0:
        return resolved
    hotfix_refs = _text(
        root, "for-each-ref", "--format=%(refname)", "refs/heads/hotfix/",
    ).splitlines()
    for ref in hotfix_refs:
        tip = _resolve_commit(root, ref)
        if tip is not None and git_result(
            root, "merge-base", "--is-ancestor", resolved, tip,
        ).returncode == 0:
            return resolved
    raise WorkflowError("发布来源必须是 rtree-workflow 的祖先或 hotfix/* 提交。")


def _tree_oid(root: Path, commit: str) -> str:
    return _text(root, "rev-parse", "--verify", f"{commit}^{{tree}}")


def _remove_metadata_from_index(root: Path, index: Path) -> None:
    for path in _METADATA_NAMES:
        _git_with_index(
            root, index, "update-index", "--force-remove", "--", path,
        )
    _git_with_index(
        root, index, "rm", "--cached", "--force", "-r", "--ignore-unmatch", "--",
        *_METADATA_NAMES,
    )


def projected_paths(paths: Iterable[str]) -> list[str]:
    """Exclude only the workflow metadata reserved by the v2 model."""
    return [path for path in paths if path.split("/", 1)[0] not in _METADATA_NAMES]


def tree_entries(root: Path, oid: str) -> dict[str, tuple[str, str, str]]:
    """Map each Git leaf to its mode, type, and object ID."""
    result = {}
    for record in git(root, "ls-tree", "-r", "-z", oid, "--").split(b"\0"):
        if record:
            info, path = record.split(b"\t", 1)
            mode, kind, object_id = info.decode("ascii").split()
            result[path.decode("utf-8")] = (mode, kind, object_id)
    return result


def _is_ancestor(root: Path, ancestor: str, tip: str) -> bool:
    result = git_result(root, "merge-base", "--is-ancestor", ancestor, tip)
    if result.returncode == 1:
        return False
    _checked(result)
    return True


def public_tip(root: Path) -> str | None:
    """Resolve the direct local publication ref."""
    return _direct_branch_commit(root, PUBLISH_REF)


def public_history_baseline(
    root: Path, manifest: dict, tip: str | None,
) -> str | None:
    """Verify the cutoff against the original Git object graph."""
    if tip is not None:
        _require_complete_history(root)
    return checked_history_baseline(
        manifest,
        tip,
        object_type=lambda oid: _text(root, "cat-file", "-t", oid),
        is_ancestor=lambda ancestor, descendant: _is_ancestor(
            root, ancestor, descendant,
        ),
    )


def _audit_tree_entries(
    entries: dict[str, tuple[str, str, str]], root_names: set[str], manifest: dict,
    *, historical_exemption: bool = False, project_tree: bool = False,
) -> list[dict]:
    """Apply the same path, root-entry and metadata rules to either reader."""
    paths = set(projected_paths(entries) if project_tree else entries)
    forbidden = manifest["workspace_hygiene"]["forbidden_root_entries"]
    if forbidden:
        occupied = {path.split("/", 1)[0] for path in paths}
        paths.update((root_names & set(forbidden)) - occupied)
        if project_tree:
            paths = set(projected_paths(paths))
    violations = audit_paths(
        manifest, sorted(paths), historical_exemption=historical_exemption,
    )
    if not project_tree:
        violations.extend(metadata_violations(
            name for name in _METADATA_NAMES if name in root_names
        ))
    return violations


def audit_tree(
    root: Path, manifest: dict, oid: str, *, historical_exemption: bool = False,
    project_tree: bool = False,
) -> list[dict]:
    """Audit every leaf and detect forbidden empty root trees."""
    entries = tree_entries(root, oid)
    root_names: set[str] = set()
    forbidden = manifest["workspace_hygiene"]["forbidden_root_entries"]
    if forbidden or not project_tree:
        root_entries = git(
            root, "ls-tree", "-z", "--name-only", oid, "--",
        ).split(b"\0")
        root_names = {name.decode("utf-8") for name in root_entries if name}
    return _audit_tree_entries(
        entries, root_names, manifest,
        historical_exemption=historical_exemption, project_tree=project_tree,
    )


def audit_history(root: Path, manifest: dict, oid: str) -> list[dict]:
    """Audit the full public DAG on both sides of its verified cutoff."""
    baseline = public_history_baseline(root, manifest, oid)
    ranges = [(False, [oid])]
    if baseline is not None:
        ranges = [(True, [baseline]), (False, [oid, f"^{baseline}"])]
    return _audit_history_ranges(root, manifest, ranges)


def _audit_history_ranges(
    root: Path, manifest: dict, ranges: Iterable[tuple[bool, list[str]]],
) -> list[dict]:
    """Audit caller-selected ranges with independent tree deduplication."""
    violations: list[dict] = []
    reader = _TreeBatch(root)
    for historical_exemption, revisions in ranges:
        trees = _text(
            root, "rev-list", "--format=%T", "--no-commit-header",
            "--end-of-options", *revisions, "--",
        ).splitlines()
        # Recheck trees shared by both ranges under the rules for each range.
        for item in reader.audit_trees(
            trees, manifest, historical_exemption=historical_exemption,
        ):
            if item not in violations:
                violations.append(item)
    return violations


def metadata_violations(paths: Iterable[str]) -> list[dict]:
    return [
        {
            "path": path,
            "rule": "workflow_metadata",
            "reason": "含工作流元数据",
            "kind": "metadata",
        }
        for path in sorted(paths)
    ]


def _unique_json_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise WorkflowError(f"清单包含重复字段：{key}")
        result[key] = value
    return result


def decode_manifest(data: bytes) -> dict:
    """Read the same unambiguous JSON object from Git or disk."""
    manifest = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_json_keys)
    if not isinstance(manifest, dict):
        raise WorkflowError("清单必须是 JSON 对象。")
    return manifest


def committed_manifest(root: Path, commit: str) -> dict | None:
    """Read the manifest of one exact commit, preserving missing versus invalid."""
    record = git(root, "ls-tree", "-z", commit, "--", MANIFEST_PATH)
    if not record:
        return None
    if not record.startswith((b"100644 blob ", b"100755 blob ")):
        raise WorkflowError(f"已提交的清单不是普通文件：{MANIFEST_PATH}")
    oid = record.split(b"\t", 1)[0].decode("ascii").split()[2]
    return decode_manifest(git(root, "cat-file", "blob", oid))


def publish_manifest(root: Path, workflow_oid: str) -> dict:
    """Load the trusted policy from the pinned development tip."""
    try:
        manifest = committed_manifest(root, workflow_oid)
        if manifest is None:
            raise WorkflowError(
                f"研发主线缺少已提交的 {MANIFEST_PATH}，请运行 rtree_upgrade 并提交。"
            )
        validate_manifest(manifest)
    except (ValueError, WorkflowError) as exc:
        raise WorkflowError(f"研发主线的发布策略无效：{exc}") from exc
    if manifest.get("git_model") != GIT_MODEL_V2:
        raise WorkflowError("请先升级至 v2 并提交研发主线发布策略。")
    return manifest


def _version_tags(root: Path, version: str) -> list[str]:
    if _VERSION_PATTERN.fullmatch(version) is None:
        raise WorkflowError(f"版本号格式无效：{version}")
    tags = [version, f"{RELEASE_BASE_TAG_PREFIX}{version}"]
    for tag in tags:
        if _resolve_commit(root, f"refs/tags/{tag}") is not None:
            raise WorkflowError(f"Tag 已存在，拒绝覆盖：{tag}")
    return tags


def _format_publish_message(message: str, source_oid: str) -> str:
    """规范化换行与首尾空白，并在末尾追加一次 Rtree-Source trailer。"""
    cleaned = message.replace("\r\n", "\n").replace("\r", "\n").strip()
    trailer = f"{RTREE_SOURCE_TRAILER}: {source_oid}"
    non_empty_lines = [line for line in cleaned.split("\n") if line.strip()]
    if non_empty_lines and non_empty_lines[-1].strip() == trailer:
        return f"{cleaned}\n"
    return f"{cleaned}\n\n{trailer}\n"


def _publish_message_warnings(cleaned: str) -> list[str]:
    """对公开提交消息正文做非阻塞的格式与内部词卫生检查。"""
    warnings: list[str] = []
    first_line = cleaned.split("\n", 1)[0] if cleaned else ""
    if len(first_line) > 72:
        warnings.append(
            f"首行长度为 {len(first_line)} 字符，超过 72 字符，"
            "在 GitHub 提交列表中可能折行或截断。"
        )
    if _CONVENTIONAL_SUBJECT.match(first_line) is None:
        warnings.append(
            "首行不符合 Conventional Commits 格式，建议使用语义化前缀"
            "（如 feat:、fix:、bugfix:、docs: 等）。"
        )
    lowered = cleaned.lower()
    matched = [
        word for word in _INTERNAL_MESSAGE_TERMS if word.lower() in lowered
    ]
    if matched:
        warnings.append(
            f"消息包含内部元数据词（{', '.join(matched)}），"
            "请勿在公开提交信息中泄露内部研发元数据。"
        )
    return warnings


def _pending_commits(
    root: Path, manifest: dict, previous: str, source_oid: str,
) -> list[dict[str, str]]:
    """提取上次发布来源之后至少含一个公开非拒绝路径的提交线索。"""
    try:
        body = git(
            root, "log", "-1", "--format=%B", previous,
        ).decode("utf-8", errors="replace")
        trailers = [
            match.group(1) for match in _SOURCE_TRAILER_LINE.finditer(body)
        ]
        if not trailers:
            return []
        last_source_oid = trailers[-1].lower()
        resolved = _resolve_commit(root, last_source_oid)
        if resolved is None or not _is_ancestor(root, resolved, source_oid):
            return []
        revision_range = f"{last_source_oid}..{source_oid}"
        log_format = "--format=%H%x1f%s"
        output = git(
            root, "log", "--no-merges", "--max-count=50", log_format,
            revision_range, "--",
        )
        if not output.strip():
            output = git(
                root, "log", "--first-parent", "--max-count=50", log_format,
                revision_range, "--",
            )
        pending: list[dict[str, str]] = []
        for line in output.decode("utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            oid, separator, subject = line.partition("\x1f")
            if not separator:
                continue
            changed_raw = git(
                root, "diff-tree", "--no-commit-id", "--name-only", "-r",
                "--root", "-z", oid,
            )
            changed = [
                item.decode("utf-8", errors="surrogateescape")
                for item in changed_raw.split(b"\0") if item
            ]
            public = projected_paths(changed)
            denied = {
                item["path"] for item in audit_paths(manifest, public)
            }
            if any(path not in denied for path in public):
                pending.append({"oid": oid, "subject": subject})
        return pending
    except (OSError, ValueError, WorkflowError):
        return []


def publish_clean_tree(
    root: Path,
    *,
    source: str | None = None,
    version: str | None = None,
    upstream_commit: str | None = None,
    strategy: str = "ff_only",
    dry_run: bool = False,
    message: str | None = None,
) -> dict[str, object]:
    """Publish a metadata-free tree without changing checkout or real index."""
    result: dict[str, object] = {
        "ok": False,
        "source_commit": "",
        "previous_publish": None,
        "publish_commit": None,
        "tree": "",
        "parents": [],
        "changed": False,
        "tags": [],
        "dry_run": dry_run,
        "audit": {"violations": []},
        "message": None,
        "message_warnings": [],
        "pending_commits": [],
    }
    try:
        cleaned_message: str | None = None
        if message is not None:
            cleaned_message = (
                message.replace("\r\n", "\n").replace("\r", "\n").strip()
            )
            if not cleaned_message:
                raise WorkflowError("发布提交消息不能为空。")
        elif not dry_run:
            raise WorkflowError(
                "正式发布必须提供非空提交消息（message）；"
                "可先执行 dry_run=true 获取待发布变更线索。"
            )
        if strategy not in ("ff_only", "allow_clean_merge"):
            raise WorkflowError(f"不支持的发布策略：{strategy}")
        assert_git_root(root)
        _worktree_check(root, PUBLISH_REF)
        _require_complete_history(root)
        workflow_oid = _direct_branch_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            raise WorkflowError(f"缺少可信策略来源：{WORKFLOW_REF}")
        manifest = publish_manifest(root, workflow_oid)
        source_oid = _source_commit(root, source, workflow_oid)
        previous = public_tip(root)
        baseline = public_history_baseline(root, manifest, previous)
        if previous is None:
            raise WorkflowError(f"请先升级至 v2 并建立 {PUBLISH_BRANCH} 分支。")
        result["source_commit"] = source_oid
        result["previous_publish"] = previous
        tags = _version_tags(root, version) if version else []
        if upstream_commit is not None:
            _reject_abandoned_publish_input(root, upstream_commit, "上游提交")
            upstream_oid = _resolve_commit(root, upstream_commit)
            if upstream_oid is None:
                raise WorkflowError(f"无法解析上游提交：{upstream_commit}")
        else:
            upstream_oid = None

        if strategy == "ff_only" and upstream_oid is not None and previous is not None:
            if git_result(
                root, "merge-base", "--is-ancestor", previous, upstream_oid,
            ).returncode and git_result(
                root, "merge-base", "--is-ancestor", upstream_oid, previous,
            ).returncode:
                raise WorkflowError("上游提交与当前发布分支分叉，ff_only 拒绝发布。")
        parents: list[str] = [previous] if previous else []
        if strategy == "allow_clean_merge" and upstream_oid is not None:
            if git_result(
                root, "merge-base", "--is-ancestor", upstream_oid, source_oid,
            ).returncode:
                raise WorkflowError("上游提交未被研发来源吸收，拒绝纯净合并。")
            if upstream_oid not in parents:
                parents.append(upstream_oid)
        result["parents"] = parents
        candidate = tree_entries(root, source_oid)
        public = projected_paths(candidate)
        prior = tree_entries(root, previous)
        violations = [
            {**item, "scope": "source"}
            for item in audit_tree(root, manifest, source_oid, project_tree=True)
        ]
        violations.extend(
            {**item, "scope": "workspace_root"} for item in scan_root(root, manifest)
        )
        for parent in parents:
            if baseline is not None and parent != previous:
                # The fixed cutoff was verified against previous, not this fork.
                history = _audit_history_ranges(root, manifest, [
                    (True, [parent]), (False, [parent, f"^{baseline}"]),
                ])
            else:
                history = audit_history(root, manifest, parent)
            violations.extend(
                {**item, "scope": "public_history", "parent": parent}
                for item in history
            )
        public_set = set(public)
        delta = {
            "added": sorted(public_set - prior.keys()),
            "deleted": sorted(prior.keys() - public_set),
            "modified": sorted(
                path for path in public_set & prior.keys()
                if candidate[path] != prior[path]
            ),
        }
        result["audit"] = {
            "policy_commit": workflow_oid,
            "paths": sorted(public),
            "file_count": len(public),
            "diff": delta,
            "violations": violations,
        }
        if baseline is not None:
            result["audit"]["history_baseline"] = baseline
        if violations:
            details = "; ".join(
                f"{item['scope']} {item['path']}: {item['reason']}"
                for item in violations
            )
            raise WorkflowError(f"发布准入失败：{details}")

        with tempfile.TemporaryDirectory(prefix="rtree-index-") as temporary:
            index = Path(temporary) / "index"
            _git_with_index(root, index, "read-tree", source_oid)
            _remove_metadata_from_index(root, index)
            tree = _git_with_index(root, index, "write-tree").decode("ascii").strip()
        result["tree"] = tree
        if tree_entries(root, tree) != {path: candidate[path] for path in public}:
            raise WorkflowError("生成的发布树与已审计的文件投影不一致。")
        if _metadata_in_tree(root, tree):
            raise WorkflowError("生成的发布树含工作流元数据。")
        result["pending_commits"] = _pending_commits(
            root, manifest, previous, source_oid,
        )
        unchanged = (
            previous is not None
            and _tree_oid(root, previous) == tree
            and version is None
            and upstream_oid is None
        )
        if cleaned_message is None:
            if unchanged:
                result.update(
                    ok=True,
                    publish_commit=previous,
                    changed=False,
                    message=None,
                )
            else:
                result.update(
                    ok=True,
                    publish_commit=None,
                    changed=True,
                    tags=tags,
                    message=None,
                )
            return result

        warnings = _publish_message_warnings(cleaned_message)
        final_message = _format_publish_message(cleaned_message, source_oid)
        result["message"] = final_message
        result["message_warnings"] = warnings
        if unchanged:
            result.update(
                ok=True,
                publish_commit=previous,
                changed=False,
            )
            return result
        commit = _commit_tree(root, tree, parents, final_message)
        result["publish_commit"] = commit
        result["changed"] = True
        result["tags"] = tags
        if not dry_run:
            commands = [
                f"verify {WORKFLOW_REF} {workflow_oid}",
                f"update {PUBLISH_REF} {commit} {previous}",
            ]
            if version:
                commands.extend([
                    f"create refs/tags/{version} {commit}",
                    f"create refs/tags/{RELEASE_BASE_TAG_PREFIX}{version} {source_oid}",
                ])
            _ref_transaction(root, commands)
        result["ok"] = True
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result


def archive_branch(
    root: Path,
    *,
    branch: str,
    merge_commit: str,
    confirmed: bool = False,
) -> dict[str, object]:
    """Archive an integrated topic branch and delete it in one ref transaction."""
    result: dict[str, object] = {
        "ok": False,
        "branch": branch,
        "branch_commit": "",
        "merge_commit": "",
        "tag": f"{ARCHIVE_TAG_PREFIX}{branch}",
    }
    if not confirmed:
        result["needs_confirmation"] = True
        result["error"] = "归档分支需要 confirmed=True。"
        return result
    try:
        if branch in _PROTECTED_BRANCHES or branch.startswith("refs/"):
            raise WorkflowError(f"禁止归档受保护分支：{branch}")
        if ".." in branch or branch.endswith("/"):
            raise WorkflowError(f"分支名无效：{branch}")
        ref = f"refs/heads/{branch}"
        branch_oid = _direct_branch_commit(root, ref)
        if branch_oid is None:
            raise WorkflowError(f"分支不存在：{branch}")
        merge_oid = _resolve_commit(root, merge_commit)
        if merge_oid is None:
            raise WorkflowError(f"无法解析合并提交：{merge_commit}")
        _worktree_check(root, ref)
        workflow_oid = _resolve_commit(root, WORKFLOW_REF)
        if workflow_oid is None:
            raise WorkflowError(f"缺少研发分支：{WORKFLOW_REF}")
        if git_result(
            root, "merge-base", "--is-ancestor", branch_oid, merge_oid,
        ).returncode:
            raise WorkflowError("合并提交不包含待归档分支尖端。")
        if git_result(
            root, "merge-base", "--is-ancestor", merge_oid, workflow_oid,
        ).returncode:
            raise WorkflowError("合并提交不在 rtree-workflow 历史上。")
        tag = f"refs/tags/{ARCHIVE_TAG_PREFIX}{branch}"
        if _is_abandoned_archive_ref(tag):
            raise WorkflowError("分支名会占用新版废弃归档保留路径，请重命名分支后再归档。")
        if _resolve_commit(root, tag) is not None:
            raise WorkflowError(f"归档 Tag 已存在：{ARCHIVE_TAG_PREFIX}{branch}")
        _ref_transaction(root, [
            f"create {tag} {merge_oid}",
            f"delete {ref} {branch_oid}",
        ])
        result.update(
            ok=True,
            branch_commit=branch_oid,
            merge_commit=merge_oid,
        )
        return result
    except (OSError, ValueError, WorkflowError) as exc:
        result["error"] = str(exc)
        return result
