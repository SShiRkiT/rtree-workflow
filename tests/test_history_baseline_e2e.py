"""Verify migration and release gates through CLI, MCP stdio, and Git."""

import json
import os
import shutil
import subprocess
import venv
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from test_m05_protocol_e2e import _cli, _commit, _git, _mcp, _refs, _write

_MANIFEST = ".rtree/.manifest.json"
_WORKFLOW = "refs/heads/rtree-workflow"
_PUBLISH = "refs/heads/repo-publish"
_OLD_ANCESTOR_PATH = "docs/zh/old.md"
_OLD_TIP_PATH = "docs/zh/leaked.md"
_NEW_VIOLATION = "docs/zh/new.md"
_LEGACY_METADATA = ".rtree/accident.md"
_OLD_TAG = "refs/tags/v1.0.6"
_NEW_TAG = "refs/tags/v1.0.7"
_NEW_VERSION = "v1.0.7"
_SOURCE = Path(__file__).resolve().parents[1] / "src"


@dataclass(frozen=True)
class Incident:
    project: Path
    old_ancestor: str
    old_tip: str


@pytest.fixture(scope="module")
def hook_runtime() -> Iterator[Path]:
    """Expose the test source to the isolated interpreter used by the hooks."""
    with TemporaryDirectory(prefix="rtree m06 hooks ") as directory:
        root = Path(directory)
        runtime = root / "runtime"
        venv.EnvBuilder(with_pip=False).create(runtime)
        bin_dir = runtime / ("Scripts" if os.name == "nt" else "bin")
        interpreter = bin_dir / ("python.exe" if os.name == "nt" else "python")
        site_query = "import site; print(site.getsitepackages()[-1])"
        site_packages = subprocess.check_output(
            [str(interpreter), "-I", "-c", site_query],
            encoding="utf-8",
            timeout=30,
        ).strip()
        # The hooks use python -I, so keep import caches in this copy.
        shutil.copytree(
            _SOURCE / "rtree_workflow", root / "rtree_workflow",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        (Path(site_packages) / "rtree-test-auditor.pth").write_text(
            f"{root}\n", encoding="utf-8",
        )
        yield bin_dir


@pytest.fixture
def sandbox(
    monkeypatch: pytest.MonkeyPatch, hook_runtime: Path,
) -> Iterator[Path]:
    for key in tuple(os.environ):
        if key.upper().startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("GIT_DEFAULT_HASH", "sha1")
    monkeypatch.setenv("PATH", str(hook_runtime), prepend=os.pathsep)
    with TemporaryDirectory(prefix="rtree m06 integration ") as directory:
        yield Path(directory).resolve()


def _set_baseline(project: Path, commit: str) -> None:
    manifest = json.loads((project / _MANIFEST).read_bytes())
    manifest["publish_policy"]["history_baseline"] = commit
    _write(project, _MANIFEST, json.dumps(manifest))
    _commit(project, "Commit public history baseline", _MANIFEST)


def _incident(sandbox: Path, *, metadata: bool = False) -> Incident:
    project = sandbox / "incident project"
    project.mkdir()
    plan = _cli(project, "plan")
    _mcp(
        project, "apply", confirmed=True,
        expected_fingerprint=plan["fingerprint"],
    )
    _git(project, "config", "user.name", "History Baseline Test")
    _git(project, "config", "user.email", "baseline@example.invalid")
    _git(project, "config", "commit.gpgsign", "false")
    manifest = json.loads((project / _MANIFEST).read_bytes())
    assert manifest["template_version"] == "2.1.0"
    assert "history_baseline" not in manifest["publish_policy"]
    manifest["publish_policy"]["deny_paths"] = ["docs/zh/**"]
    _write(project, _MANIFEST, json.dumps(manifest))
    _commit(project, "Commit the existing project policy")

    _git(project, "switch", "repo-publish")
    _write(project, _OLD_ANCESTOR_PATH, "# Older incident fixture\n")
    if metadata:
        _write(project, _LEGACY_METADATA, "# Historical workflow metadata\n")
    _commit(project, "Recreate the old public ancestor")
    old_ancestor = _git(project, "rev-parse", "HEAD")
    (project / _OLD_ANCESTOR_PATH).unlink()
    if metadata:
        (project / _LEGACY_METADATA).unlink()
    _write(project, _OLD_TIP_PATH, "# Leaked document fixture\n")
    _commit(project, "Recreate the old public tip")
    old_tip = _git(project, "rev-parse", "HEAD")
    _git(project, "tag", "v1.0.6", old_tip)

    _git(project, "switch", "rtree-workflow")
    _write(project, _OLD_ANCESTOR_PATH, "# Development copy of old path\n")
    _write(project, _OLD_TIP_PATH, "# Development copy of leaked path\n")
    _commit(project, "Recreate both paths in development")
    (project / _OLD_ANCESTOR_PATH).unlink()
    (project / _OLD_TIP_PATH).unlink()
    _write(project, "src/fixed.py", "FIXED = True\n")
    _commit(project, "Prepare a clean public repair tree")
    assert _git(project, "status", "--porcelain=v1", "-uall") == ""
    return Incident(project, old_ancestor, old_tip)


def _seed_public_remote(incident: Incident, sandbox: Path) -> Path:
    """Seed the old public branch and tag in a local bare repository."""
    remote = sandbox / "published remote.git"
    _git(
        sandbox, "clone", "--bare", "--single-branch", "--no-tags",
        "--branch", "repo-publish", incident.project.as_uri(), str(remote),
    )
    _git(remote, "branch", "-m", "repo-publish", "main")
    _git(remote, "update-ref", _OLD_TAG, incident.old_tip)
    _git(incident.project, "remote", "add", "public", remote.as_uri())
    return remote


def _git_rejected(project: Path, path: str, *args: str) -> None:
    result = subprocess.run(
        ["git", *args], cwd=project, capture_output=True, encoding="utf-8",
        errors="replace", check=False, timeout=30,
    )
    assert result.returncode != 0, result.stdout
    assert path in result.stderr, result.stdout + result.stderr


def test_legacy_history_recovers_through_real_publish_and_push(
    sandbox: Path,
) -> None:
    incident = _incident(sandbox)
    project, old_tip = incident.project, incident.old_tip
    remote = _seed_public_remote(incident, sandbox)
    before = _refs(project)
    original = (project / _MANIFEST).read_bytes()
    hooks = project / ".git" / "hooks"
    managed = (hooks / "pre-merge-commit", hooks / "pre-push")
    original_hooks = [hook.read_bytes() for hook in managed]

    preview = _cli(project, "upgrade", "--dry-run", "--upgrade-root-agents")
    assert preview == _mcp(
        project, "upgrade", dry_run=True, upgrade_root_agents=True,
    )
    assert preview["manifest"]["publish_policy"]["history_baseline"] == old_tip
    assert preview["history_baseline"]["commit"] == old_tip
    assert preview["history_baseline"]["action"] == "proposed"
    assert _MANIFEST in preview["proposed"]
    assert preview["changed"] == []
    assert (project / _MANIFEST).read_bytes() == original
    assert [hook.read_bytes() for hook in managed] == original_hooks
    assert _refs(project) == before
    assert _git(project, "status", "--porcelain=v1", "-uall") == ""

    applied = _mcp(project, "upgrade", dry_run=False, upgrade_root_agents=True)
    assert applied["history_baseline"]["commit"] == old_tip
    assert applied["history_baseline"]["action"] == "added"
    assert applied["manifest"] == preview["manifest"]
    migrated = json.loads((project / _MANIFEST).read_bytes())
    assert migrated == applied["manifest"]
    assert _refs(project) == before
    _commit(project, "Approve and commit the proposed baseline", _MANIFEST)

    before = _refs(project)
    sync = _cli(project, "sync-check")
    assert sync == _mcp(project, "sync_check")
    validated = _cli(project, "validate", "--diff")
    assert validated == _mcp(project, "validate", diff=True)
    for payload in (sync, validated):
        assert payload["history_baseline"]["commit"] == old_tip
        assert any(_OLD_TIP_PATH in warning for warning in payload["warnings"])

    dry_run = _cli(project, "publish", "--version", _NEW_VERSION, "--dry-run")
    assert _refs(project) == before
    released = _mcp(project, "publish", version=_NEW_VERSION, dry_run=False)
    for key in ("audit", "source_commit", "tree", "parents", "tags"):
        assert released[key] == dry_run[key], released
    assert released["parents"] == [old_tip]
    assert released["audit"]["policy_commit"] == before[_WORKFLOW]
    assert released["audit"]["violations"] == []
    actual_paths = _git(project, "ls-tree", "-r", "--name-only", _PUBLISH)
    assert actual_paths.splitlines() == released["audit"]["paths"]
    assert "src/fixed.py" in actual_paths.splitlines()
    assert "docs/zh/" not in actual_paths
    new_tip = released["publish_commit"]
    assert new_tip != old_tip
    assert _refs(project) == {
        **before,
        _PUBLISH: new_tip,
        _NEW_TAG: new_tip,
        f"refs/tags/release-base/{_NEW_VERSION}": before[_WORKFLOW],
    }
    assert _git(project, "rev-parse", f"{_PUBLISH}~2") == incident.old_ancestor
    assert _git(project, "ls-tree", "-r", "--name-only", _OLD_TAG)
    assert _git(project, "cat-file", "-p", f"{_OLD_TAG}:{_OLD_TIP_PATH}") == (
        "# Leaked document fixture"
    )
    ancestor_file = f"{incident.old_ancestor}:{_OLD_ANCESTOR_PATH}"
    assert _git(project, "cat-file", "-p", ancestor_file) == (
        "# Older incident fixture"
    )

    preserved = _cli(project, "upgrade", "--dry-run")
    assert preserved["history_baseline"]["commit"] == old_tip
    assert preserved["history_baseline"]["action"] == "preserved"
    assert _MANIFEST not in preserved["proposed"]
    after = _cli(project, "validate", "--diff")
    assert after == _mcp(project, "validate", diff=True)
    assert after["warnings"] == []
    after_sync = _cli(project, "sync-check")
    assert after_sync == _mcp(project, "sync_check")
    assert after_sync["warnings"] == []
    assert _git(project, "status", "--porcelain=v1", "-uall") == ""

    _git(project, "push", "public", "repo-publish:main", _NEW_TAG)
    assert _refs(remote) == {
        "refs/heads/main": new_tip, _OLD_TAG: old_tip, _NEW_TAG: new_tip,
    }


@pytest.mark.parametrize("removed", [False, True], ids=["tip", "ancestor"])
def test_post_baseline_violations_fail_all_public_gates(
    sandbox: Path, removed: bool,
) -> None:
    incident = _incident(sandbox)
    project = incident.project
    remote = _seed_public_remote(incident, sandbox)
    _set_baseline(project, incident.old_tip)
    _mcp(project, "publish", version=_NEW_VERSION)
    _git(project, "push", "public", "repo-publish:main", _NEW_TAG)

    _git(project, "switch", "-c", "incoming", "repo-publish")
    _write(project, _NEW_VIOLATION, "# Newly published incident fixture\n")
    _commit(project, "Introduce a disallowed path after the baseline")
    if removed:
        (project / _NEW_VIOLATION).unlink()
        _commit(project, "Remove the disallowed path from the tip")
    incoming = _git(project, "rev-parse", "HEAD")
    _git(project, "switch", "repo-publish")
    refs = _refs(project)
    _git_rejected(
        project, _NEW_VIOLATION, "merge", "--no-ff", "--no-edit", "incoming",
    )
    assert _refs(project) == refs
    _git(project, "merge", "--abort")
    remote_refs = _refs(remote)
    _git_rejected(project, _NEW_VIOLATION, "push", "public", "incoming:main")
    assert _refs(remote) == remote_refs

    # Simulate a public tip acquired from outside the normal release workflow.
    _git(project, "switch", "rtree-workflow")
    _git(project, "update-ref", _PUBLISH, incoming, refs[_PUBLISH])
    before = _refs(project)
    for command, args in (("validate", ("--diff",)), ("sync-check", ())):
        result = _cli(project, command, *args, exit_code=1)
        errors = result["errors"]
        assert any(_NEW_VIOLATION in error for error in errors), result
    for options in (("--dry-run",), ()):
        failed = _cli(project, "publish", *options, exit_code=1)
        assert _NEW_VIOLATION in json.dumps(failed), failed
        assert failed["publish_commit"] is None
    assert _refs(project) == before


@pytest.mark.parametrize(
    "kind", ["malformed", "missing", "non_ancestor", "metadata"],
)
def test_invalid_baseline_cannot_exempt_public_history(
    sandbox: Path, kind: str,
) -> None:
    incident = _incident(sandbox, metadata=kind == "metadata")
    project = incident.project
    candidate = {
        "malformed": "repo-publish",
        "missing": "1" * len(incident.old_tip),
        "non_ancestor": _git(project, "rev-parse", _WORKFLOW),
        "metadata": incident.old_tip,
    }[kind]
    _set_baseline(project, candidate)
    before = _refs(project)
    expected_message = ".rtree" if kind == "metadata" else "history_baseline"
    for command, args in (("validate", ("--diff",)), ("sync-check", ())):
        failed = _cli(project, command, *args, exit_code=1)
        diagnostic = "\n".join(failed["errors"])
        assert expected_message in diagnostic, failed
    for options in (("--dry-run",), ()):
        failed = _cli(project, "publish", *options, exit_code=1)
        assert failed.get("publish_commit") is None
        assert expected_message in failed["error"], failed
    assert _refs(project) == before
