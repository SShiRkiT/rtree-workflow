"""Detect project state without guessing commands or mutating files."""

from pathlib import Path

from ._files import is_redirect, local_path
from .models import ProjectState, WorkflowError

_SYSTEM_JUNK = frozenset(
    {".ds_store", "thumbs.db", "desktop.ini", "ehthumbs.db"}
)


def project_root(path: str | Path) -> Path:
    """Resolve an existing directory supplied as the target project root."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise WorkflowError(f"Target is not an existing directory: {root}")
    return root


def detect_state(root: Path) -> ProjectState:
    """Classify a project root while ignoring known OS temporary files."""
    marker = local_path(root, ".git")
    if marker.exists():
        return "GitRepo"
    for item in root.iterdir():
        name = item.name.lower()
        if item.is_file() and not is_redirect(item):
            if name in _SYSTEM_JUNK or name.startswith(("._", "~$")):
                continue
        return "LocalCodeNoGit"
    return "Empty"


__all__ = ["detect_state", "project_root"]
