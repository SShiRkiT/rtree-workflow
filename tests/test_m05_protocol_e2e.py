"""Exercise M05 policy through the real CLI, MCP stdio, and Git refs."""

import json
import subprocess
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest

from test_protocol import _call, _rpc

_MANIFEST = ".rtree/.manifest.json"
_WORKFLOW = "refs/heads/rtree-workflow"
_PUBLISH = "refs/heads/repo-publish"
_INCIDENT = "docs/zh/future-node-1-superagent-adaptation.md"
_DENY = "docs/zh/**"
_VERSION = "v1.1.0"
_Result = dict[str, Any]


def _cli(project: Path, name: str, *args: str, exit_code: int = 0) -> _Result:
    response = _call(name, str(project), *args, "--json")
    assert response.returncode == exit_code, response.stdout + response.stderr
    payload = json.loads(response.stdout)
    assert payload["ok"] is (exit_code == 0), payload
    return payload


def _mcp(project: Path, name: str, *, ok: bool = True, **args: Any) -> _Result:
    requests = [
        _rpc("initialize", 1, protocolVersion="2024-11-05"),
        _rpc("notifications/initialized"),
        _rpc(
            "tools/call", 2, name=f"rtree_{name}",
            arguments={"path": str(project), **args},
        ),
    ]
    response = _call("mcp", data=b"\n".join(requests) + b"\n")
    assert response.returncode == 0, response.stdout + response.stderr
    assert response.stderr == b""
    initialized, reply = map(json.loads, response.stdout.splitlines())
    assert initialized["id"] == 1
    assert reply["jsonrpc"] == "2.0"
    assert reply["id"] == 2
    assert "error" not in reply, reply
    result = reply["result"]
    payload = result["structuredContent"]
    assert result["isError"] is not ok, result
    assert payload["ok"] is ok, payload
    assert result["content"][0]["type"] == "text"
    assert json.loads(result["content"][0]["text"]) == payload
    return payload


def _git(project: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.autocrlf=false", *args],
        cwd=project,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout.decode("utf-8").rstrip("\r\n")


def _refs(project: Path) -> dict[str, str]:
    records = _git(
        project, "for-each-ref", "--format=%(refname) %(objectname)",
    )
    return dict(record.split(" ", 1) for record in records.splitlines())


def _commit(project: Path, message: str, *paths: str) -> None:
    _git(project, "add", "--all", "--", *paths)
    _git(
        project, "-c", "user.name=M05 Protocol Test",
        "-c", "user.email=m05@example.invalid", "-c", "commit.gpgsign=false",
        "commit", "-m", message,
    )


def _write(project: Path, path: str, contents: str) -> None:
    target = project / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(contents.encode("utf-8"))


@pytest.fixture
def project() -> Iterator[Path]:
    """Create and dispose of a Git repository outside the source checkout."""
    with TemporaryDirectory(prefix="rtree m05 protocol ") as directory:
        root = Path(directory).resolve()
        proposal = _cli(root, "plan")
        assert proposal["git_init"] == "empty_v2", proposal
        _mcp(
            root, "apply", confirmed=True, init_git=True,
            expected_fingerprint=proposal["fingerprint"],
        )
        assert _git(root, "symbolic-ref", "HEAD") == _WORKFLOW

        manifest = json.loads((root / _MANIFEST).read_bytes())
        manifest["publish_policy"]["deny_paths"] = [_DENY, "docs/drafts/**"]
        _write(root, _MANIFEST, json.dumps(manifest))
        _commit(root, "Commit workflow and project policy")
        assert _git(root, "status", "--porcelain=v1") == ""
        _cli(root, "validate")
        yield root


def test_incident_blocks_both_publish_modes_and_clean_tree_publishes(
    project: Path,
) -> None:
    adr = "docs/adr/0001-public.md"
    release = "docs/releases/v1.1.0.md"
    changed = "lib/value.py"
    deleted = "lib/old.py"
    _write(project, adr, "# Public decision\n")
    _write(project, changed, "VALUE = 1\n")
    _write(project, deleted, "OLD = True\n")
    _commit(project, "Add public baseline", adr, changed, deleted)
    _cli(project, "publish", "--version", "v1.0.0", "--dry-run")
    _mcp(project, "publish", version="v1.0.0", dry_run=False)

    _write(project, _INCIDENT, "# Internal incident regression fixture\n")
    _commit(project, "Reproduce misplaced internal document", _INCIDENT)
    before = _refs(project)
    cli_validation = _cli(project, "validate", "--diff", exit_code=1)
    mcp_validation = _mcp(project, "validate", diff=True, ok=False)
    assert cli_validation == mcp_validation
    assert any(
        _INCIDENT in error and _DENY in error
        for error in cli_validation["errors"]
    ), cli_validation
    assert _refs(project) == before

    for dry_run in (True, False):
        options = ("--dry-run",) if dry_run else ()
        cli_failure = _cli(
            project, "publish", "--version", _VERSION, *options, exit_code=1,
        )
        assert _refs(project) == before
        mcp_failure = _mcp(
            project, "publish", version=_VERSION, dry_run=dry_run, ok=False,
        )
        assert _refs(project) == before
        assert cli_failure == mcp_failure
        assert cli_failure["dry_run"] is dry_run
        assert cli_failure["publish_commit"] is None
        assert cli_failure["tags"] == []
        audit = cli_failure["audit"]
        assert _INCIDENT in audit["paths"]
        assert audit["file_count"] == len(audit["paths"])
        assert any(
            item["path"] == _INCIDENT and item["rule"] == _DENY
            and item["scope"] == "source" for item in audit["violations"]
        )

    (project / _INCIDENT).unlink()
    (project / deleted).unlink()
    _write(project, changed, "VALUE = 2\n")
    _write(project, release, "# Release notes\n")
    _commit(
        project, "Prepare clean public tree", _INCIDENT, changed,
        deleted, release,
    )
    _mcp(project, "validate")

    before = _refs(project)
    preview = _cli(project, "publish", "--version", _VERSION, "--dry-run")
    assert _refs(project) == before
    assert preview["dry_run"] is True
    assert preview["audit"] == {
        "policy_commit": before[_WORKFLOW],
        "paths": ["README.md", adr, release, changed],
        "file_count": 4,
        "diff": {
            "added": [release],
            "deleted": [deleted],
            "modified": [changed],
        },
        "violations": [],
    }

    published = _mcp(project, "publish", version=_VERSION, dry_run=False)
    assert published["dry_run"] is False
    for key in ("audit", "source_commit", "tree", "parents", "tags"):
        assert published[key] == preview[key], published
    assert published["parents"] == [before[_PUBLISH]]
    assert published["source_commit"] == before[_WORKFLOW]
    assert published["tags"] == [_VERSION, f"release-base/{_VERSION}"]
    after = _refs(project)
    assert after == {
        **before,
        _PUBLISH: published["publish_commit"],
        f"refs/tags/{_VERSION}": published["publish_commit"],
        f"refs/tags/release-base/{_VERSION}": before[_WORKFLOW],
    }
    assert after[_PUBLISH] != before[_PUBLISH]
    published_tree = _git(project, "rev-parse", f"{_PUBLISH}^{{tree}}")
    assert published_tree == published["tree"]
    published_paths = _git(project, "ls-tree", "-r", "--name-only", _PUBLISH)
    assert published_paths.splitlines() == published["audit"]["paths"]
    assert _git(project, "symbolic-ref", "HEAD") == _WORKFLOW
    assert _git(project, "status", "--porcelain=v1") == ""


def test_physical_root_violations_outside_git_changes(project: Path) -> None:
    entries = (".scratch", ".agents", ".dsh-isolated")
    (project / entries[0]).mkdir()
    for entry in entries[1:]:
        ignore = f"{entry}/.gitignore"
        _write(project, ignore, "*\n")
        assert _git(project, "check-ignore", "--", ignore) == ignore
    assert _git(project, "status", "--porcelain=v1", "-uall") == ""

    sync = _cli(project, "sync-check", exit_code=1)
    assert sync == _mcp(project, "sync_check", ok=False)
    validated = _cli(project, "validate", "--diff", exit_code=1)
    assert validated == _mcp(project, "validate", diff=True, ok=False)
    assert validated["info"]["sync_check"] == sync
    assert sync["changes"] == []
    assert {(item["path"], item["scope"]) for item in sync["violations"]} == {
        (entry, "workspace_root") for entry in entries
    }
    for payload in (sync, validated):
        for entry in entries:
            assert any(
                entry in error and "forbidden_root_entries" in error
                for error in payload["errors"]
            ), payload


def test_legacy_v2_manifest_upgrades_without_changing_git_model(
    project: Path,
) -> None:
    path = project / _MANIFEST
    legacy = json.loads(path.read_bytes())
    legacy["template_version"] = "2.0.0"
    del legacy["publish_policy"]
    del legacy["workspace_hygiene"]
    _write(project, _MANIFEST, json.dumps(legacy))
    _commit(project, "Install legacy v2 manifest fixture", _MANIFEST)
    original = path.read_bytes()
    before = _refs(project)

    assert any("rtree_upgrade" in error for error in _cli(
        project, "validate", exit_code=1,
    )["errors"])
    old_publish = _mcp(project, "publish", dry_run=True, ok=False)
    assert "rtree_upgrade" in old_publish["error"], old_publish

    preview = _cli(project, "upgrade", "--dry-run", "--upgrade-root-agents")
    assert preview == _mcp(
        project, "upgrade", dry_run=True, upgrade_root_agents=True,
    )
    assert preview["dry_run"] is True
    assert preview["proposed"] == [_MANIFEST]
    assert preview["changed"] == []
    assert path.read_bytes() == original
    assert _refs(project) == before
    assert _git(project, "status", "--porcelain=v1") == ""

    upgrade = _mcp(project, "upgrade", dry_run=False, upgrade_root_agents=True)
    assert upgrade["dry_run"] is False
    assert upgrade["changed"] == preview["proposed"]
    assert upgrade["manifest"] == preview["manifest"]
    migrated = json.loads(path.read_bytes())
    assert migrated == upgrade["manifest"]
    assert migrated["template_version"] == "2.1.0"
    assert migrated["git_model"] == legacy["git_model"] == "v2"
    assert migrated["publish_policy"] == {"deny_paths": [_DENY]}
    hygiene = migrated["workspace_hygiene"]
    assert {".scratch", ".agents", ".dsh-isolated"} <= set(
        hygiene["forbidden_root_entries"]
    )
    assert hygiene["registered_root_entries"] == []
    assert _refs(project) == before
    _cli(project, "validate")
    _mcp(project, "validate")
    assert _mcp(project, "publish", dry_run=True, ok=False) == old_publish
    assert _refs(project) == before

    _commit(project, "Commit upgraded project policy", _MANIFEST)
    updated = _refs(project)
    assert _cli(project, "publish", "--dry-run")["audit"]["policy_commit"] == (
        updated[_WORKFLOW]
    )
    assert _refs(project) == updated
