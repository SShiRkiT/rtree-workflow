"""Verify canonical bytes across real Git autocrlf clone configurations."""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from rtree_workflow import _files, engine
from rtree_workflow.git_ops import hook_digests

_REPO = Path(__file__).resolve().parents[1]
_MANIFEST = ".rtree/.manifest.json"
_SKILL = ".rtree/.misc/.skill/rtree-workflow/SKILL.md"
_SKILLS = (
    "skills/rtree-workflow/SKILL.md",
    f"templates/{_SKILL}",
    _SKILL,
)
_IGNORE = ".rtree/.scratch/.gitignore"
_STALE = f"模板 SHA256 已过期：{_MANIFEST}"
_HOOKS = {"git:hook:pre-merge-commit", "git:hook:pre-push"}

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None, reason="Git executable not available",
)


def _git(root: Path, *args: str) -> bytes:
    """Run real Git with a process-local identity and no interactive input."""
    result = subprocess.run(
        [
            "git", "-C", str(root),
            "-c", "user.name=Rtree Line Endings Test",
            "-c", "user.email=line-endings@localhost",
            "-c", "commit.gpgsign=false",
            "-c", "core.hooksPath=.git/hooks",
            *args,
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, (
        args, result.returncode, result.stdout, result.stderr,
    )
    return result.stdout


def _manifest(root: Path) -> dict[str, Any]:
    """Read the manifest without normalizing its resource fingerprints."""
    return json.loads((root / _MANIFEST).read_bytes())


def _source(root: Path, *, attributes: bool) -> tuple[Path, str, set[str]]:
    """Commit only tracked mother-repository files in an external fixture."""
    assert root.resolve() != _REPO
    assert _REPO not in root.resolve().parents
    source = root / "source"
    source.mkdir()
    _git(source, "init", "--template=", "-b", "repo-publish")
    _git(source, "commit", "--allow-empty", "-m", "Clean public baseline")
    baseline = _git(source, "rev-parse", "HEAD").decode("ascii").strip()
    assert _git(source, "ls-tree", "-r", "--name-only", "repo-publish") == b""
    _git(source, "checkout", "-b", "rtree-workflow")
    tracked = {
        os.fsdecode(name)
        for name in _git(_REPO, "ls-files", "-z").split(b"\0") if name
    }
    assert not any(
        name == ".git" or name.startswith((".git/", ".dsh-orchestrator/"))
        for name in tracked
    )
    names = tracked | {".gitattributes"}
    if not attributes:
        names.discard(".gitattributes")
    for name in sorted(names):
        destination = source / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((_REPO / name).read_bytes())
    # Exercise preservation of a real, committed optional history baseline.
    manifest = _manifest(source)
    manifest["publish_policy"]["history_baseline"] = baseline
    (source / _MANIFEST).write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)
         + "\n").encode("utf-8")
    )
    _git(source, "-c", "core.autocrlf=false", "add", "--", *sorted(names))
    _git(source, "commit", "-m", "Track canonical resources and workflow")
    committed = {
        os.fsdecode(name)
        for name in _git(source, "ls-files", "-z").split(b"\0") if name
    }
    assert committed == names
    assert _git(source, "status", "--porcelain") == b""
    return source, baseline, names


def _clone(root: Path, source: Path, autocrlf: str) -> Path:
    """Make a real local clone with the requested checkout-local Git option."""
    target = root / f"clone-{autocrlf}"
    config_before = (source / ".git/config").read_bytes()
    _git(
        root, "-c", f"core.autocrlf={autocrlf}", "clone", "--template=",
        "--no-hardlinks", "--config", f"core.autocrlf={autocrlf}",
        "--branch", "rtree-workflow", str(source), str(target),
    )
    _git(target, "branch", "--no-track", "repo-publish", "origin/repo-publish")
    # Keep the installed hooks private to this clone even with host defaults.
    _git(target, "config", "--local", "core.hooksPath", ".git/hooks")
    assert (source / ".git/config").read_bytes() == config_before
    assert _git(
        target, "config", "--local", "--get", "core.autocrlf",
    ).strip() == autocrlf.encode("ascii")
    assert _git(target, "status", "--porcelain") == b""
    return target


def _canonical_names(names: set[str]) -> list[str]:
    """Select all paths covered by this mother-repository LF contract."""
    return sorted(
        {name for name in names if name.startswith("templates/")}
        | set(_SKILLS) | {_IGNORE, _MANIFEST}
    )


@pytest.mark.parametrize("autocrlf", ["true", "input", "false"])
def test_delivered_lf_contract_in_real_clone(
    tmp_path: Path, autocrlf: str,
) -> None:
    """Use clone resources for exact hashing, standard upgrade, and gates."""
    source, baseline, names = _source(tmp_path, attributes=True)
    clone = _clone(tmp_path, source, autocrlf)
    for name in _canonical_names(names):
        data = (clone / name).read_bytes()
        assert b"\r" not in data, name
        assert data == (source / name).read_bytes(), name
        attributes = _git(clone, "check-attr", "text", "eol", "--", name)
        assert b": text: set\n" in attributes, attributes
        assert b": eol: lf\n" in attributes, attributes
    assert len({(clone / name).read_bytes() for name in _SKILLS}) == 1
    assert (clone / _IGNORE).read_bytes() == (
        clone / "templates" / _IGNORE
    ).read_bytes()
    original = _manifest(clone)
    assert original["publish_policy"]["history_baseline"] == baseline
    with (
        patch.object(
            _files, "template_root", return_value=clone / "templates",
        ),
        patch.object(
            engine, "template_root", return_value=clone / "templates",
        ),
    ):
        hashes = engine._template_hashes()
        assert len(hashes) == 11
        assert hashes == original["templates_sha256"]
        expected_hooks = {
            name: hashlib.sha256(data).hexdigest()
            for name, data in _files.hook_templates().items()
        }
        assert expected_hooks == original["hooks_sha256"]
        assert all(
            b"\r" not in data for data in _files.hook_templates().values()
        )
        preview = engine.rtree_upgrade(
            clone, dry_run=True, upgrade_root_agents=False,
        )
        assert preview["ok"], preview
        assert set(preview["proposed"]) == (
            _HOOKS | {"git:info/exclude"}
        ), preview
        assert preview["manifest"] == original
        assert preview["history_baseline"]["action"] == "preserved"
        result = engine.rtree_upgrade(
            clone, dry_run=False, upgrade_root_agents=False,
        )
        assert result["ok"], result
        assert set(result["changed"]) == _HOOKS | {"git:info/exclude"}, result
        assert result["manifest"]["templates_sha256"] == hashes
        assert _manifest(clone) == original
        assert hook_digests(clone) == expected_hooks
        for name, data in _files.hook_templates().items():
            assert (clone / ".git/hooks" / name).read_bytes() == data
        sync = engine.rtree_sync_check(clone)
        assert (
            sync["ok"] and not sync["errors"] and not sync["violations"]
        ), sync
        validation = engine.rtree_validate(clone, diff=True)
        assert validation["ok"], validation
        assert (
            not validation["errors"] and not validation["violations"]
        ), validation
        again = engine.rtree_upgrade(
            clone, dry_run=True, upgrade_root_agents=False,
        )
        assert again["ok"] and again["proposed"] == [], again
        assert again["manifest"] == original
        assert again["history_baseline"]["commit"] == baseline
        assert again["history_baseline"]["action"] == "preserved"
    assert _git(clone, "status", "--porcelain") == b""
    print(
        f"GREEN autocrlf={autocrlf}: all canonical paths LF; 11 exact hashes; "
        "own 2 hooks installed; validate --diff/sync-check passed; "
        "upgrade idempotent; policies and committed baseline preserved",
        flush=True,
    )


def test_legacy_no_attributes_clone_reproduces_stale_hashes(
    tmp_path: Path,
) -> None:
    """Retain a real red checkout without weakening exact byte validation."""
    source, _, names = _source(tmp_path, attributes=False)
    clone = _clone(tmp_path, source, "true")
    assert ".gitattributes" not in names
    assert not (clone / ".gitattributes").exists()
    template = "templates/root/AGENTS.md.tpl"
    canonical = (source / template).read_bytes()
    actual = (clone / template).read_bytes()
    assert b"\r" not in canonical
    assert b"\r\n" in actual
    assert actual.replace(b"\r\n", b"\n") == canonical
    with (
        patch.object(
            _files, "template_root", return_value=clone / "templates",
        ),
        patch.object(
            engine, "template_root", return_value=clone / "templates",
        ),
    ):
        manifest = _manifest(clone)
        hashes = engine._template_hashes()
        changed = {
            name for name in hashes
            if hashes[name] != manifest["templates_sha256"][name]
        }
        assert len(changed) == 11, changed
        validation = engine.rtree_validate(clone, diff=True)
        assert not validation["ok"], validation
        assert _STALE in validation["errors"], validation
    print(
        "RED legacy autocrlf=true: clone templates CRLF; "
        f"11 exact hashes differ; validator={_STALE}",
        flush=True,
    )
