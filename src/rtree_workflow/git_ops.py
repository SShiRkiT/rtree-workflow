"""Git operations that leave the user's checkout and index untouched."""

import os
import stat
import subprocess
from pathlib import Path

from ._files import files_under, hook_templates, is_redirect, sha256
from ._files import local_path, write_bytes
from .models import HOOK_NAMES, WORKFLOW_BRANCH, WORKFLOW_REF, WorkflowError

_GIT_OVERRIDES = (
    "GIT_COMMON_DIR", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
    "GIT_NAMESPACE", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX", "GIT_CONFIG",
    "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS",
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
    root: Path, previous: dict[str, str], *, upgrade: bool = False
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
            managed = sha256(old) == previous.get(name) or _legacy_template(
                old, expected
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
