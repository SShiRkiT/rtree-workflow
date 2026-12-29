"""Integration tests for repo init, clean publish, and safe push."""

from __future__ import annotations

import io
import json
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rtree_workflow import cli, engine, git_ops, policy_gate
from rtree_workflow._markdown import strip_rtree_block
from helpers import commit_all, git_text, run_git, write_file


def _edit_manifest(root: Path, mutate: Callable[[dict], None]) -> None:
    path = root / ".rtree" / ".manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    mutate(manifest)
    path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _run_pre_push(
    root: Path,
    stdin_text: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> tuple[int, str]:
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_text))
    code = policy_gate.main(
        ["pre-push", "public", "https://github.invalid/x.git"]
    )
    return code, capsys.readouterr().err


def test_publish_clean_tree_dirty_gate_and_message_trailer(
    published_repo: Path, published_result: dict
) -> None:
    root = published_repo
    result = published_result
    assert result["ok"] is True and result["changed"] is True
    assert result["dry_run"] is False and result["publish_branch"] == "main"
    assert result["tags"] == ["v3.0.0"]
    assert result["audit"]["paths"] == ["README.md"]
    assert result["audit"]["excluded_paths"] == []
    assert result["audit"]["violations"] == []
    assert result["message_warnings"], "non-conventional subject should warn"
    source_oid = git_text(root, "rev-parse", "rtree-workflow")
    assert result["source_commit"] == source_oid
    assert result["message"].strip().splitlines()[-1] == f"Rtree-Source: {source_oid}"
    assert "Initial public release" in result["message"]
    assert git_text(root, "ls-tree", "-r", "--name-only", "main").splitlines() == [
        "README.md",
    ]
    assert git_text(
        root, "for-each-ref", "--format=%(refname)", "refs/tags"
    ).splitlines() == ["refs/tags/v3.0.0"]
    assert "Rtree-Source:" in git_text(root, "log", "-1", "--format=%B", "main")

    write_file(root, "notes.txt", "local scratch\n")
    blocked = engine.rtree_publish(root, message="docs: release notes")
    assert blocked["ok"] is False
    assert blocked["dirty_files"] == ["notes.txt"]
    assert "uncommitted changes" in blocked["error"]
    missing_message = engine.rtree_publish(root)
    assert missing_message["ok"] is False
    assert "non-empty commit message" in missing_message["error"]

    write_file(root, "CHANGELOG.md", "## 1.1.0\n")
    run_git(root, "add", "CHANGELOG.md")
    run_git(root, "commit", "-q", "-m", "feat: add changelog")
    feature_oid = git_text(root, "rev-parse", "HEAD")
    assert feature_oid == git_text(root, "rev-parse", "rtree-workflow")
    published = engine.rtree_publish(
        root, message="feat: add changelog", allow_dirty=True
    )
    assert published["ok"] is True, published
    assert published["changed"] is True
    assert any("allow_dirty=True" in warning for warning in published["warnings"])
    assert published["dirty_files"] == ["notes.txt"]
    assert published["pending_commits"] == [
        {"oid": feature_oid, "subject": "feat: add changelog"},
    ]
    assert published["message_warnings"] == []
    assert published["tags"] == []
    assert published["message"].strip().splitlines()[-1] == (
        f"Rtree-Source: {feature_oid}"
    )
    assert git_text(root, "ls-tree", "-r", "--name-only", "main").splitlines() == [
        "CHANGELOG.md", "README.md",
    ]
    assert git_text(root, "rev-parse", "main") == published["publish_commit"]
    assert git_text(
        root, "for-each-ref", "--format=%(refname)", "refs/tags"
    ).splitlines() == ["refs/tags/v3.0.0"]


def test_publish_dead_link_rejection_with_mixed_agents_and_baseline(
    published_repo: Path,
) -> None:
    root = published_repo
    baseline = git_text(root, "rev-parse", "main")
    agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    mixed = (
        "# Contributor guide\n\nKeep user intro.\n\n"
        + agents
        + "\nUser tail stays.\n"
    )
    assert strip_rtree_block(mixed) == (
        "# Contributor guide\n\nKeep user intro.\n\nUser tail stays.\n"
    )
    write_file(root, "AGENTS.md", mixed)
    readme = (root / "README.md").read_text(encoding="utf-8")
    write_file(root, "README.md", readme + "\nSee [state](.rtree/STATE.md).\n")
    manifest_path = root / ".rtree" / ".manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["publish_policy"]["history_baseline"] = baseline.upper()
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    commit_all(root, "docs: mixed contributor guide")

    blocked = engine.rtree_publish(root, dry_run=True)
    assert blocked["ok"] is False, blocked
    assert blocked["audit"]["history_baseline"] == baseline.lower()
    assert blocked["audit"]["paths"] == ["AGENTS.md", "README.md"]
    violations = blocked["audit"]["violations"]
    assert violations and all(
        violation["rule"] == "public_dead_link" for violation in violations
    )
    assert any(
        violation["path"] == "README.md"
        and violation["scope"] == "public_dead_link"
        for violation in violations
    )
    assert "Publish admission failed" in blocked["error"]


def test_safe_push_dry_run_real_push_and_rejections(
    published_repo: Path, tmp_path: Path
) -> None:
    root = published_repo
    bare = tmp_path / "remote.git"
    run_git(tmp_path, "init", "--bare", "-q", str(bare))
    run_git(root, "remote", "add", "origin", str(bare))
    no_hooks = tmp_path / "no-hooks"
    no_hooks.mkdir()
    run_git(root, "config", "--local", "core.hooksPath", str(no_hooks))

    main_oid = git_text(root, "rev-parse", "main")
    workflow_oid = git_text(root, "rev-parse", "rtree-workflow")
    run_git(root, "update-ref", "refs/heads/main", workflow_oid)
    leaked = engine.rtree_push(root, "origin", dry_run=True)
    assert leaked["ok"] is False and leaked["dry_run"] is True
    assert leaked["pushed"] is False
    assert "workflow metadata" in leaked["error"]
    assert leaked["refspecs"] == ["refs/heads/main:refs/heads/main"]
    assert git_text(bare, "for-each-ref", "--format=%(refname)").splitlines() == []
    run_git(root, "update-ref", "refs/heads/main", main_oid)

    pushed = engine.rtree_push(root, "origin", version="v3.0.0")
    assert pushed["ok"] is True and pushed["pushed"] is True
    assert pushed["refspecs"] == [
        "refs/heads/main:refs/heads/main",
        "refs/tags/v3.0.0:refs/tags/v3.0.0",
    ]
    remote_refs = set(
        git_text(bare, "for-each-ref", "--format=%(refname)").splitlines()
    )
    assert remote_refs == {"refs/heads/main", "refs/tags/v3.0.0"}
    assert git_text(bare, "rev-parse", "main") == main_oid
    assert git_text(bare, "rev-parse", "refs/tags/v3.0.0") == main_oid

    missing_remote = engine.rtree_push(root, "backup", dry_run=True)
    assert missing_remote["ok"] is False
    assert "is not configured" in missing_remote["error"]


def test_publish_excludes_deny_paths_end_to_end(
    published_repo: Path, capsys
) -> None:
    root = published_repo
    code = cli.main(["publish", str(root), "--dry-run"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Excluded paths:" not in out

    main_before = git_text(root, "rev-parse", "main")
    write_file(
        root,
        "AGENTS.md",
        "# Contributor guide\n\nProject-specific contributor notes.\n",
    )
    write_file(
        root,
        "docs/internal/secret guide.md",
        "# Internal guide\n\nSee [state](../../.rtree/STATE.md).\n",
    )
    write_file(root, "docs/internal/nested/plan.md", "# Plan\n")
    write_file(root, "CHANGELOG.md", "## 1.1.0\n")
    _edit_manifest(
        root,
        lambda manifest: manifest["publish_policy"].update(
            deny_paths=["AGENTS.md", "docs/internal/**"]
        ),
    )
    commit_all(root, "docs: add internal guide")

    code = cli.main(["publish", str(root), "--dry-run"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Excluded paths:" in out
    assert "  - AGENTS.md" in out
    assert "  - docs/internal/secret guide.md" in out
    assert git_text(root, "rev-parse", "main") == main_before

    excluded = [
        "AGENTS.md",
        "docs/internal/nested/plan.md",
        "docs/internal/secret guide.md",
    ]
    dry = engine.rtree_publish(root, dry_run=True)
    assert dry["ok"] is True, dry
    assert dry["changed"] is True
    assert dry["audit"]["paths"] == ["CHANGELOG.md", "README.md"]
    assert dry["audit"]["excluded_paths"] == excluded
    assert dry["audit"]["violations"] == []

    published = engine.rtree_publish(
        root, message="feat: exclude internal contributor docs"
    )
    assert published["ok"] is True, published
    assert published["changed"] is True
    assert published["audit"]["paths"] == ["CHANGELOG.md", "README.md"]
    assert published["audit"]["excluded_paths"] == excluded
    assert published["audit"]["violations"] == []
    assert git_text(root, "rev-parse", "main") == published["publish_commit"]
    assert git_text(
        root, "ls-tree", "-r", "--name-only", "main"
    ).splitlines() == ["CHANGELOG.md", "README.md"]


def test_publish_rejects_dead_links_to_denied_paths(
    published_repo: Path,
) -> None:
    root = published_repo
    write_file(
        root,
        "AGENTS.md",
        "# Contributor guide\n\nProject-specific contributor notes.\n",
    )
    write_file(
        root,
        "docs/internal/secret.md",
        "# Internal guide\n\nSee [state](../../.rtree/STATE.md).\n",
    )
    readme = (root / "README.md").read_text(encoding="utf-8")
    write_file(
        root,
        "README.md",
        readme
        + "\nSee [internal](docs/internal/secret.md).\n"
        + "See [contributors](AGENTS.md).\n",
    )
    _edit_manifest(
        root,
        lambda manifest: manifest["publish_policy"].update(
            deny_paths=["AGENTS.md", "docs/internal/**"]
        ),
    )
    commit_all(root, "docs: link internal docs from public readme")

    blocked = engine.rtree_publish(root, dry_run=True)
    assert blocked["ok"] is False, blocked
    assert "Publish admission failed" in blocked["error"]
    assert blocked["audit"]["paths"] == ["README.md"]
    assert blocked["audit"]["excluded_paths"] == [
        "AGENTS.md",
        "docs/internal/secret.md",
    ]
    violations = blocked["audit"]["violations"]
    assert violations
    assert all(
        violation["rule"] == "public_dead_link"
        and violation["scope"] == "public_dead_link"
        and violation["path"] == "README.md"
        for violation in violations
    )
    reasons = " ".join(
        violation["reason"] for violation in violations
    )
    assert "docs/internal/secret.md" in reasons
    assert "AGENTS.md" in reasons


def test_publish_forbidden_root_not_bypassed_by_deny_paths(
    published_repo: Path,
) -> None:
    root = published_repo
    write_file(root, ".scratch/leak.md", "internal scratch notes\n")
    _edit_manifest(
        root,
        lambda manifest: manifest["publish_policy"].update(
            deny_paths=[".scratch/**"]
        ),
    )
    commit_all(root, "chore: add scratch notes")
    shutil.rmtree(root / ".scratch")

    blocked = engine.rtree_publish(root, dry_run=True, allow_dirty=True)
    assert blocked["ok"] is False, blocked
    assert blocked["dirty_files"] == [".scratch/leak.md"]
    assert blocked["audit"]["paths"] == ["README.md"]
    assert blocked["audit"]["excluded_paths"] == [".scratch/leak.md"]
    violations = blocked["audit"]["violations"]
    assert any(
        violation["scope"] == "source"
        and violation["path"] == ".scratch"
        and violation["rule"] == ".scratch"
        for violation in violations
    )
    assert not any(
        violation["scope"] == "workspace_root"
        for violation in violations
    )
    assert "Publish admission failed" in blocked["error"]
    assert "forbidden_root_entries" in blocked["error"]


def test_publish_exempt_root_with_deny_and_allow_paths(
    published_repo: Path,
) -> None:
    root = published_repo
    write_file(root, ".tmp/cache.txt", "temporary cache\n")
    write_file(root, "docs/guide.md", "# User guide\n")
    _edit_manifest(
        root,
        lambda manifest: (
            manifest["publish_policy"].update(
                deny_paths=[".tmp/**"],
                allow_paths=["README.md", "docs/**"],
            ),
            manifest["workspace_hygiene"].update(
                exempt_root_entries=[".tmp"]
            ),
        ),
    )
    commit_all(root, "docs: add guide and local cache")

    dry = engine.rtree_publish(root, dry_run=True)
    assert dry["ok"] is True, dry
    assert dry["changed"] is True
    assert dry["audit"]["paths"] == ["README.md", "docs/guide.md"]
    assert dry["audit"]["excluded_paths"] == [".tmp/cache.txt"]
    assert dry["audit"]["violations"] == []

    published = engine.rtree_publish(root, message="docs: add user guide")
    assert published["ok"] is True, published
    assert published["changed"] is True
    assert git_text(
        root, "ls-tree", "-r", "--name-only", "main"
    ).splitlines() == ["README.md", "docs/guide.md"]


def test_pre_push_allows_clean_publish_and_blocks_denied_branches(
    published_repo: Path, monkeypatch, capsys
) -> None:
    root = published_repo
    write_file(
        root,
        "docs/internal/secret.md",
        "# Internal guide\n\nSee [state](../../.rtree/STATE.md).\n",
    )
    _edit_manifest(
        root,
        lambda manifest: manifest["publish_policy"].update(
            deny_paths=["docs/internal/**"]
        ),
    )
    commit_all(root, "docs: add internal guide")
    published = engine.rtree_publish(
        root, message="feat: exclude internal docs"
    )
    assert published["ok"] is True, published
    main_oid = git_text(root, "rev-parse", "main")
    workflow_oid = git_text(root, "rev-parse", "rtree-workflow")
    zeros = "0" * 40

    code, err = _run_pre_push(
        root,
        f"refs/heads/main {main_oid} refs/heads/main {zeros}\n",
        monkeypatch,
        capsys,
    )
    assert code == 0 and err == ""

    code, err = _run_pre_push(
        root,
        f"refs/heads/rtree-workflow {workflow_oid} "
        f"refs/heads/rtree-workflow {zeros}\n",
        monkeypatch,
        capsys,
    )
    assert code == 1
    assert "Push blocked:" in err

    run_git(root, "checkout", "-q", "-b", "feat/leak", "main")
    write_file(root, "docs/internal/leak.md", "# Leak\n")
    run_git(root, "add", "docs/internal/leak.md")
    run_git(root, "commit", "-q", "-m", "docs: add internal leak")
    leak_oid = git_text(root, "rev-parse", "HEAD")
    run_git(root, "checkout", "-q", "rtree-workflow")

    code, err = _run_pre_push(
        root,
        f"refs/heads/feat/leak {leak_oid} "
        f"refs/heads/feat/leak {zeros}\n",
        monkeypatch,
        capsys,
    )
    assert code == 1
    assert "Push blocked:" in err
    assert "Path matches publication deny rule: docs/internal/**" in err
