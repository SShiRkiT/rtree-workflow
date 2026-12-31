"""Shared subprocess and filesystem helpers for the v4 test suite."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
_GIT_ARGS = (
    "-c", "user.name=Rtree Test",
    "-c", "user.email=tests@localhost",
    "-c", "commit.gpgsign=false",
    "-c", "core.autocrlf=false",
)


def run_git(
    root: Path,
    *args: str,
    input_text: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    """Run git in *root* with deterministic identity and isolated stdin."""
    env = os.environ.copy()
    for key in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
        "GIT_COMMON_DIR", "GIT_CONFIG_COUNT",
    ):
        env.pop(key, None)
    completed = subprocess.run(
        ["git", "-C", str(root), *_GIT_ARGS, *args],
        input=None if input_text is None else input_text.encode("utf-8"),
        stdin=subprocess.DEVNULL if input_text is None else None,
        capture_output=True,
        timeout=30,
        check=False,
        env=env,
    )
    if check and completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace")
        raise AssertionError(f"git {' '.join(args)} failed ({completed.returncode}): {detail}")
    return completed


def git_text(
    root: Path, *args: str, input_text: str | None = None,
) -> str:
    """Return stripped git stdout text."""
    return run_git(root, *args, input_text=input_text).stdout.decode("utf-8", errors="replace").strip()


def write_file(root: Path, relative: str, text: str) -> Path:
    """Write UTF-8 LF text, creating parent directories."""
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    return target


def commit_all(root: Path, message: str) -> str:
    """Stage all changes and commit, returning the new commit id."""
    run_git(root, "add", "-A")
    run_git(root, "commit", "-q", "--allow-empty", "-m", message)
    return git_text(root, "rev-parse", "HEAD")


def copy_repo(source: Path, tmp_path: Path, name: str = "repo") -> Path:
    """Copy a template repository (including .git) into a test directory."""
    target = tmp_path / name
    shutil.copytree(source, target, symlinks=True)
    return target


def run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Run `python -m rtree_workflow` in an isolated child process."""
    env = os.environ.copy()
    pythonpath = str(SRC_DIR)
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = pythonpath + (os.pathsep + existing if existing else "")
    return subprocess.run(
        [sys.executable, "-B", "-m", "rtree_workflow", *args],
        cwd=str(cwd or REPO_ROOT),
        input=None if input_text is None else input_text.encode("utf-8"),
        stdin=subprocess.DEVNULL if input_text is None else None,
        capture_output=True,
        timeout=30,
        env=env,
    )
