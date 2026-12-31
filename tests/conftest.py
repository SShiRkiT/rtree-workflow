"""Shared fixtures for the v4 pytest suite."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
_existing = os.environ.get("PYTHONPATH", "")
if str(SRC_DIR) not in _existing.split(os.pathsep):
    os.environ["PYTHONPATH"] = str(SRC_DIR) + (os.pathsep + _existing if _existing else "")

from helpers import commit_all, copy_repo  # noqa: E402


@pytest.fixture(scope="session")
def clean_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Session template: fresh v4 setup committed on rtree-workflow."""
    from rtree_workflow import engine

    root = tmp_path_factory.mktemp("v4-clean-template") / "demo"
    root.mkdir()
    setup = engine.rtree_setup(root, lang="en", no_hooks=True)
    assert setup["ok"], setup
    commit_all(root, "chore: adopt rtree-workflow")
    return root


@pytest.fixture()
def clean_repo(clean_template: Path, tmp_path: Path) -> Path:
    """Per-test copy of the committed clean repository."""
    return copy_repo(clean_template, tmp_path, "clean")


@pytest.fixture(scope="session")
def published_template(
    clean_template: Path, tmp_path_factory: pytest.TempPathFactory,
) -> tuple[Path, dict]:
    """Session template published once with a structured message."""
    from rtree_workflow import engine

    root = tmp_path_factory.mktemp("v4-published-template") / "demo"
    shutil.copytree(clean_template, root, symlinks=True)
    result = engine.rtree_publish(root, message="feat: initial release\n\n- initial tree")
    assert result["ok"], result
    return root, result


@pytest.fixture()
def published_repo(
    published_template: tuple[Path, dict], tmp_path: Path,
) -> Path:
    """Per-test copy of the published repository."""
    return copy_repo(published_template[0], tmp_path, "published")


@pytest.fixture()
def published_result(published_template: tuple[Path, dict]) -> dict:
    """Result dict of the session template publish."""
    return published_template[1]
