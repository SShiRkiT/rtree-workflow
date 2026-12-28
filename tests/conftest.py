"""Session-scoped fixtures shared by the v3 regression suite."""

from __future__ import annotations

import os
import shutil
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=DeprecationWarning)


def pytest_configure(config) -> None:
    config.addinivalue_line("filterwarnings", "ignore::DeprecationWarning")

import pytest

from helpers import REPO_ROOT, commit_all

SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
_existing = os.environ.get("PYTHONPATH", "")
if str(SRC_DIR) not in _existing.split(os.pathsep):
    os.environ["PYTHONPATH"] = (
        str(SRC_DIR) + (os.pathsep + _existing if _existing else "")
    )


@pytest.fixture(scope="session")
def clean_template_info(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """Committed, clean v3 repository plus its setup/validate results."""
    from rtree_workflow import engine

    root = tmp_path_factory.mktemp("v3-template") / "demo"
    root.mkdir()
    setup = engine.rtree_setup(root)
    assert setup["ok"], setup
    commit_all(root, "chore: adopt rtree-workflow")
    validated = engine.rtree_validate(root)
    return {"root": root, "setup": setup, "validated": validated}


@pytest.fixture(scope="session")
def clean_template(clean_template_info) -> Path:
    """Committed, clean v3 repository used as a copy source."""
    return clean_template_info["root"]


@pytest.fixture(scope="session")
def published_template(clean_template: Path, tmp_path_factory):
    """Published template repository plus the publish result."""
    from rtree_workflow import engine

    root = tmp_path_factory.mktemp("v3-published") / "demo"
    shutil.copytree(clean_template, root, symlinks=True)
    result = engine.rtree_publish(
        root, message="Initial public release", version="v3.0.0"
    )
    assert result["ok"], result
    return root, result


@pytest.fixture
def clean_repo(clean_template: Path, tmp_path: Path) -> Path:
    """Fresh copy of the committed clean v3 repository."""
    target = tmp_path / "clean"
    shutil.copytree(clean_template, target, symlinks=True)
    return target


@pytest.fixture
def published_repo(published_template, tmp_path: Path) -> Path:
    """Fresh copy of the published repository."""
    target = tmp_path / "published"
    shutil.copytree(published_template[0], target, symlinks=True)
    return target


@pytest.fixture
def published_result(published_template):
    """Result of the session publish used by assertions."""
    return published_template[1]
