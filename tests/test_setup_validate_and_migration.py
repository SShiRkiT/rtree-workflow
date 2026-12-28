"""Integration tests for setup, validation, migration, and STATE folding."""

from __future__ import annotations

import json
from pathlib import Path

from rtree_workflow import engine
from helpers import commit_all, copy_repo, git_text, run_git, write_file

CORE = [".scratch", ".state-files", ".decisions-files", ".misc", ".tmp"]


def test_setup_new_repos_and_no_hooks_pass_validate(
    clean_template_info: dict, tmp_path: Path
) -> None:
    en = clean_template_info["root"]
    created = clean_template_info["setup"]
    validated = clean_template_info["validated"]
    assert created["ok"] is True, created
    assert created["state"] == "Empty" and created["lang"] == "en"
    assert created["publish_branch"] == "main"
    assert {
        "AGENTS.md", "README.md", ".rtree/STATE.md",
        ".rtree/.scratch/.gitignore",
    } <= set(created["files"]["create"])
    assert set(created["hooks"]["installed"]) == {"pre-push", "pre-merge-commit"}
    assert git_text(en, "rev-parse", "--abbrev-ref", "HEAD") == "rtree-workflow"
    assert set(
        git_text(
            en, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        ).splitlines()
    ) == {"main", "rtree-workflow"}
    assert (en / "README.md").read_text(encoding="utf-8").startswith("# demo\n")
    assert validated["ok"] is True, validated
    assert validated["errors"] == [] and validated["warnings"] == []
    assert validated["manifest"]["status"] == "v3"
    assert validated["hooks"]["status"] == "installed"

    zh = tmp_path / "zh"
    zh.mkdir()
    zh_setup = engine.rtree_setup(zh, lang="zh", no_hooks=True, init_git=False)
    assert zh_setup["ok"] is True, zh_setup
    assert zh_setup["manifest"]["data"]["lang"] == "zh"
    assert zh_setup["manifest"]["data"]["hooks_enabled"] is False
    assert zh_setup["hooks"]["enabled"] is False
    assert "当前研发状态" in (zh / ".rtree/STATE.md").read_text(encoding="utf-8")
    zh_validated = engine.rtree_validate(zh)
    assert zh_validated["ok"] is True, zh_validated
    assert zh_validated["errors"] == []
    assert zh_validated["hooks"]["status"] == "disabled"


def test_setup_root_conflict_needs_decision_then_resolutions(
    tmp_path: Path,
) -> None:
    base = tmp_path / "conflict"
    (base / ".tmp").mkdir(parents=True)
    (base / ".tmp" / "cache.txt").write_text("keep\n", encoding="utf-8")
    write_file(base, "AGENTS.md", "# Team rules\n\nKeep my text.\n")
    before = sorted(
        p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()
    )
    decision = engine.rtree_setup(base, init_git=False)
    assert decision["ok"] is False and decision["needs_decision"] is True
    assert decision["root_conflicts"] == [
        {"name": ".tmp", "resolutions": ["migrate", "exempt"]},
    ]
    assert decision["required_resolutions"] == [".tmp"]
    assert "conflict" in decision["message"]
    assert sorted(
        p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()
    ) == before
    assert not (base / ".rtree").exists()

    migrated = engine.rtree_setup(
        base, init_git=False, root_resolutions={".tmp": "migrate"}
    )
    assert migrated["ok"] is True, migrated
    assert migrated["root_actions"] == [
        {"name": ".tmp", "action": "migrate", "target": ".rtree/.tmp"},
    ]
    assert (base / ".rtree/.tmp/cache.txt").read_text(encoding="utf-8") == "keep\n"
    assert not (base / ".tmp").exists()
    agents = (base / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.startswith("# Team rules\n\nKeep my text.\n")
    assert "<!-- rtree-begin -->" in agents
    assert engine.rtree_validate(base)["ok"] is True

    exempt = tmp_path / "exempt"
    (exempt / ".tmp").mkdir(parents=True)
    (exempt / ".tmp/cache.txt").write_text("keep\n", encoding="utf-8")
    resolved = engine.rtree_setup(
        exempt, init_git=False, root_resolutions={".tmp": "exempt"}
    )
    assert resolved["ok"] is True, resolved
    assert resolved["root_actions"] == [
        {"name": ".tmp", "action": "exempt", "target": None},
    ]
    assert (exempt / ".tmp/cache.txt").is_file()
    assert resolved["manifest"]["data"]["workspace_hygiene"][
        "exempt_root_entries"
    ] == [".tmp"]
    assert engine.rtree_validate(exempt)["ok"] is True
    inspected = engine.rtree_inspect(exempt)
    assert inspected["ok"] is True and inspected["root_conflicts"] == []


def test_setup_preserves_user_docs_and_other_agent_files(
    tmp_path: Path,
) -> None:
    root = tmp_path / "userfiles"
    root.mkdir()
    write_file(root, "AGENTS.md", "# Team rules\n\nDo not delete me.\n")
    sentinels = {
        "CLAUDE.md": "claude rules\n",
        ".cursorrules": "cursor rules\n",
        "GEMINI.md": "gemini rules\n",
        "README.md": "# Existing product\n\nKept.\n",
    }
    for name, text in sentinels.items():
        write_file(root, name, text)
    first = engine.rtree_setup(root, init_git=False)
    assert first["ok"] is True, first
    assert first["files"]["preserve"] == []
    assert "README.md" not in first["files"]["create"]
    for name, text in sentinels.items():
        assert (root / name).read_text(encoding="utf-8") == text
    agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.startswith("# Team rules\n\nDo not delete me.\n")
    assert agents.count("<!-- rtree-begin -->") == 1
    assert agents.count("<!-- rtree-end -->") == 1
    agents_bytes = (root / "AGENTS.md").read_bytes()
    manifest_bytes = (root / ".rtree/.manifest.json").read_bytes()
    second = engine.rtree_setup(root, init_git=False)
    assert second["ok"] is True and second["changed"] is False
    assert (root / "AGENTS.md").read_bytes() == agents_bytes
    assert (root / ".rtree/.manifest.json").read_bytes() == manifest_bytes


def test_setup_skips_sample_stage_and_adr_on_existing_repo(
    tmp_path: Path,
) -> None:
    root = tmp_path / "existing"
    write_file(root, ".rtree/.state-files/M01-custom/_stage.md", "# M01\n")
    write_file(
        root, ".rtree/.decisions-files/0001-choice.md",
        "# ADR-0001\n\n**Status:** Accepted\n",
    )
    result = engine.rtree_setup(root, init_git=False)
    assert result["ok"] is True, result
    assert not (root / ".rtree/.state-files/M01-foundation").exists()
    assert not (root / ".rtree/.decisions-files/0000-adr-template.md").exists()
    assert (root / ".rtree/.state-files/M01-custom/_stage.md").is_file()
    assert (root / ".rtree/.decisions-files/0001-choice.md").is_file()


def test_setup_migrates_v2_manifest_and_converges_publish_branch(
    tmp_path: Path,
) -> None:
    v2 = tmp_path / "v2"
    v2.mkdir()
    run_git(v2, "init", "-q", "-b", "main")
    write_file(v2, "app.py", "print('product')\n")
    main_head = commit_all(v2, "feat: initial product")
    run_git(v2, "checkout", "-q", "-b", "rtree-workflow")
    legacy_manifest = {
        "template_version": "2.4.0",
        "git_model": "v2",
        "branch": "rtree-workflow",
        "publish_branch": "repo-publish",
        "lang": "zh",
        "hooks_enabled": True,
        "hooks_sha256": {"pre-push": "0" * 64, "pre-merge-commit": "0" * 64},
        "templates_sha256": {".rtree/STATE.md": "1" * 64},
        "migrated_rules": ["legacy"],
        "managed_agents": {"file": "AGENTS.md"},
        "publish_policy": {"deny_paths": ["docs/zh/**", ".codegraph/**"]},
        "workspace_hygiene": {"registered_root_entries": [".cache-root"]},
    }
    write_file(
        v2, ".rtree/.manifest.json", json.dumps(legacy_manifest, indent=2) + "\n"
    )
    commit_all(v2, "chore: v2 workflow metadata")
    preserve = copy_repo(v2, tmp_path, "v2_preserve")
    converge = copy_repo(v2, tmp_path, "v2_converge")

    migrated = engine.rtree_setup(preserve, lang="zh")
    assert migrated["ok"] is True, migrated
    assert migrated["manifest"]["migrated_from_v2"] is True
    data = migrated["manifest"]["data"]
    assert data["template_version"] == "3.0.0" and data["git_model"] == "v3"
    assert data["publish_branch"] == "repo-publish" and data["lang"] == "zh"
    assert data["publish_policy"] == {"deny_paths": []}
    assert data["workspace_hygiene"]["forbidden_root_entries"] == CORE
    assert data["workspace_hygiene"]["exempt_root_entries"] == [".cache-root"]
    for removed in ("templates_sha256", "migrated_rules", "managed_agents"):
        assert removed not in data
    assert "registered_root_entries" not in data["workspace_hygiene"]
    assert any(
        "deny_paths was reset from the legacy default" in tip
        for tip in migrated["tips"]
    )
    assert set(migrated["hooks"]["installed"]) == {
        "pre-push", "pre-merge-commit",
    }
    branches = set(
        git_text(
            preserve, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        ).splitlines()
    )
    assert {"main", "rtree-workflow", "repo-publish"} <= branches
    assert git_text(preserve, "rev-parse", "main") == main_head
    converged = engine.rtree_setup(
        converge, lang="zh", converge_publish_branch=True
    )
    assert converged["ok"] is True, converged
    assert converged["publish_branch"] == "main"
    assert converged["manifest"]["data"]["publish_branch"] == "main"
    converge_branches = set(
        git_text(
            converge, "for-each-ref", "--format=%(refname:short)", "refs/heads"
        ).splitlines()
    )
    assert converge_branches == {"main", "rtree-workflow"}


def test_validate_reminders_hard_errors_and_state_fold(
    clean_template: Path, tmp_path: Path
) -> None:
    sync_repo = copy_repo(clean_template, tmp_path, "sync")
    write_file(sync_repo, "NOTES.md", "scratch notes\n")
    validated = engine.rtree_validate(sync_repo)
    assert validated["ok"] is True, validated
    assert validated["errors"] == []
    assert any("uncommitted change" in row for row in validated["warnings"])
    assert any(
        "Changes exist outside .rtree/ but .rtree/ has no updates" in row
        for row in validated["warnings"]
    )

    hard_repo = tmp_path / "hard"
    hard_repo.mkdir()
    assert engine.rtree_setup(hard_repo, init_git=False)["ok"] is True
    state_text = "\n".join([
        "# Demo · Current Development State",
        "",
        "## 1. Current Focus",
        "",
        "- [>] M05 active work",
        "- [x] M02 finished item should move out",
        "",
        "## 3. Stages & Features Overview",
        "",
        "### [>] M05 · Current",
        "",
        "### [x] M04 · Fourth",
        "",
        "See [M04 detail](.state-files/M04/_stage.md).",
        "",
        "### [x] M03 · Third",
        "",
        "### [x] M02 · Second",
        "",
        "### [x] M01 · First",
        "",
        "## 5. Recent Updates",
        "",
        "- none",
        "",
    ])
    write_file(hard_repo, ".rtree/STATE.md", state_text)
    write_file(
        hard_repo,
        ".rtree/.state-files/M04/_stage.md",
        "# M04\n\n**Status:** `[>]` in progress\n",
    )
    write_file(
        hard_repo,
        ".rtree/.decisions-files/0001-hidden.md",
        "# ADR-0001 · Hidden\n\n**Status**: Accepted\n",
    )
    hard = engine.rtree_validate(hard_repo)
    assert hard["ok"] is False and hard["errors"]
    errors = "\n".join(hard["errors"])
    assert "Stage status mismatch" in errors and "M04/_stage.md" in errors
    assert "ADR is missing from DECISION.md" in errors
    warnings = "\n".join(hard["warnings"])
    assert "Current Focus lists a completed item" in warnings
    assert "STATE.md has foldable completed stages (" in warnings
    assert "M01" in warnings.split("foldable completed stages", 1)[1]

    fold_repo = copy_repo(clean_template, tmp_path, "fold")
    lines = ["# State", "", "## Stages", ""]
    for number in range(1, 7):
        marker = "x" if number <= 5 else ">"
        lines += [
            f"### [{marker}] M{number:02d} · Stage {number}",
            "",
            f"Detail: [stage](.state-files/M{number:02d}/_stage.md).",
            "",
        ]
    lines += ["## Recent Updates", "", "- none", ""]
    write_file(fold_repo, ".rtree/STATE.md", "\n".join(lines) + "\n")
    before = (fold_repo / ".rtree/STATE.md").read_bytes()
    preview = engine.rtree_state_fold(fold_repo, dry_run=True)
    assert preview["ok"] is True and preview["changed"] is True
    assert preview["written"] is False
    assert preview["folded_stages"] == ["M01", "M02", "M03", "M04"]
    assert (fold_repo / ".rtree/STATE.md").read_bytes() == before
    assert preview["lines_before"] >= preview["lines_after"]

    applied = engine.rtree_state_fold(fold_repo)
    assert applied["ok"] is True and applied["changed"] is True
    assert applied["written"] is True
    assert applied["folded_stages"] == ["M01", "M02", "M03", "M04"]
    text = (fold_repo / ".rtree/STATE.md").read_text(encoding="utf-8")
    assert "`[x]` **M01–M04** (folded)" in text
    assert "[M01](.state-files/M01/_stage.md)" in text
    assert "[M04](.state-files/M04/_stage.md)" in text
    assert "[x] M05 · Stage 5" in text and "[>] M06 · Stage 6" in text
    again = engine.rtree_state_fold(fold_repo)
    assert again["ok"] is True and again["changed"] is False
    assert again["folded_stages"] == []
    missing = engine.rtree_state_fold(tmp_path / "nowhere")
    assert missing["ok"] is False and missing["error"]
