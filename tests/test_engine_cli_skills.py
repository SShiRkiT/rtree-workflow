"""Tests for setup/validate/audit, the 8 CLI leaf commands, and Skill installs."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

from rtree_workflow import cli, engine, skill_installer
from rtree_workflow.models import RTREE_BLOCK_BEGIN, RTREE_BLOCK_END
from helpers import REPO_ROOT, commit_all, git_text, run_cli, run_git, write_file


def _manifest_path(root: Path) -> Path:
    return root / ".rtree" / ".manifest.json"


def test_setup_new_and_existing_repo_preserves_branches_and_manifest(
    tmp_path: Path,
) -> None:
    """Existing publish_branch / publish_remote_branch survive re-setup."""
    root = tmp_path / "existing"
    root.mkdir()
    run_git(root, "init", "-q", "-b", "trunk")
    write_file(root, "app.py", "print(1)\n")
    commit_all(root, "feat: existing trunk commit")

    first = engine.rtree_setup(root, lang="zh", publish_branch="trunk")
    assert first["ok"] is True
    data = json.loads(_manifest_path(root).read_text(encoding="utf-8"))
    data["publish_remote_branch"] = "github-trunk"
    _manifest_path(root).write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n",
    )
    commit_all(root, "chore: setup rtree")

    again = engine.rtree_setup(root, lang="zh")
    assert again["ok"] is True
    assert again["publish_branch"] == "trunk"
    assert again["manifest"]["data"]["publish_remote_branch"] == "github-trunk"
    assert git_text(root, "branch", "--show-current") == "rtree-workflow"
    assert engine.rtree_validate(root)["ok"] is True


def test_setup_dirty_worktree_stays_on_original_branch_with_warning(
    tmp_path: Path,
) -> None:
    """Dirty worktree on legacy branch is not switched; loud warning given."""
    root = tmp_path / "dirty"
    root.mkdir()
    run_git(root, "init", "-q", "-b", "main")
    write_file(root, "tracked.py", "v1\n")
    commit_all(root, "feat: initial")
    write_file(root, "tracked.py", "v2 dirty edit\n")
    result = engine.rtree_setup(root)
    assert result["ok"] is True
    assert result["switched_to_workflow"] is False
    assert result["git"]["switched_to_workflow"] is False
    assert git_text(root, "branch", "--show-current") == "main"
    assert any("dirty" in w.lower() or "uncommitted" in w.lower() for w in result["warnings"])
    assert result["publish_branch"] == "main"


def test_publish_auto_push_preserved_across_setup_and_inspect(
    tmp_path: Path,
) -> None:
    """publish_auto_push survives re-setup and is exposed by rtree_inspect."""
    root = tmp_path / "auto-push"
    root.mkdir()
    assert engine.rtree_setup(root, no_hooks=True)["ok"] is True
    default_info = engine.rtree_inspect(root)
    assert default_info["workflow"]["publish_auto_push"] is False

    path = _manifest_path(root)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["publish_auto_push"] = True
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    commit_all(root, "chore: enable publish_auto_push")

    again = engine.rtree_setup(root, no_hooks=True)
    assert again["ok"] is True
    assert again["manifest"]["data"]["publish_auto_push"] is True
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["publish_auto_push"] is True
    assert engine.rtree_inspect(root)["workflow"]["publish_auto_push"] is True


def test_setup_dry_run_writes_nothing(tmp_path: Path) -> None:
    """setup --dry-run reports changes without touching filesystem."""
    root = tmp_path / "dry"
    root.mkdir()
    result = engine.rtree_setup(root, dry_run=True)
    assert result["ok"] is True and result["dry_run"] is True
    assert not (root / ".rtree").exists()
    assert not (root / ".git").exists()


def test_validate_soft_line_limits_and_hard_errors(clean_repo: Path) -> None:
    """AGENTS user prose unlimited; managed block & state limits warn only."""
    root = clean_repo
    original_agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    long_prose = "\n".join(f"user rule {i}" for i in range(220))
    write_file(root, "AGENTS.md", long_prose + "\n\n" + original_agents)
    commit_all(root, "docs: add long user prose")
    prose_val = engine.rtree_validate(root)
    assert prose_val["ok"] is True
    assert not any("AGENTS.md managed block lines" in w for w in prose_val["warnings"])

    # Inflate only the managed block above 85 lines.
    inflated = original_agents.replace(
        RTREE_BLOCK_END,
        "\n".join(f"managed rule {i}" for i in range(95)) + "\n" + RTREE_BLOCK_END,
    )
    write_file(root, "AGENTS.md", long_prose + "\n\n" + inflated)
    write_file(root, ".rtree/STATE.md", "\n".join(f"state line {i}" for i in range(130)) + "\n")
    write_file(root, ".rtree/DECISION.md", "\n".join(f"decision {i}" for i in range(105)) + "\n")
    commit_all(root, "docs: inflate soft-limit docs")
    soft = engine.rtree_validate(root)
    assert soft["ok"] is True and soft["errors"] == []
    joined = "\n".join(soft["warnings"])
    assert "AGENTS.md managed block lines" in joined and "85" in joined
    assert ".rtree/STATE.md file lines" in joined and "120" in joined
    assert ".rtree/DECISION.md file lines" in joined and "100" in joined

    # Residual [...] and TBD produce warnings, never errors.
    write_file(root, ".rtree/CONTEXT.md", "Term meaning [fill domain term] and TBD\n")
    hints = engine.rtree_validate(root)
    assert hints["ok"] is True
    assert any("possible template hint" in w for w in hints["warnings"])

    # Uncommitted change produces neutral warning only.
    write_file(root, "untracked-note.txt", "scratch\n")
    dirty_val = engine.rtree_validate(root)
    assert dirty_val["ok"] is True
    assert any("uncommitted change" in w for w in dirty_val["warnings"])

    # Hard errors: missing required file, broken link, {{...}} placeholder.
    (root / ".rtree" / "OVERVIEW.md").unlink()
    write_file(root, ".rtree/CONTEXT.md", "[broken](does-not-exist.md)\n")
    write_file(root, ".rtree/DECISION.md", "Value is {{CUSTOM_TOKEN}}\n")
    hard = engine.rtree_validate(root)
    assert hard["ok"] is False
    hard_errs = "\n".join(hard["errors"])
    assert "Missing required file: .rtree/OVERVIEW.md" in hard_errs
    assert "broken Markdown link" in hard_errs
    assert "unresolved {{...}} placeholder" in hard_errs


def test_audit_collects_all_hygiene_facts(
    clean_repo: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """rtree audit --json collects every reverse-audit signal precisely."""
    root = clean_repo
    write_file(root, ".rtree/STATE.md", "\n".join(f"s{i}" for i in range(135)) + "\n[missing](gone.md)\n")
    write_file(root, ".rtree/.decisions-files/0042-orphan-choice.md", "# ADR-0042\n\nBody.\n")
    write_file(root, ".rtree/.decisions-files/0043-superseded-choice.md", "# ADR-0043\n\nStatus: Superseded\n")
    write_file(root, ".rtree/.decisions-files/0044-revised-choice.md", "# ADR-0044\n\n本决策已修订。\n")
    write_file(root, ".rtree/DECISION.md", "# Decisions\n\nSee 0043-superseded-choice.md and 0044-revised-choice.md.\n")
    write_file(root, ".rtree/.scratch/note.md", "scratch note\n")
    write_file(root, ".rtree/.scratch/.tmp/tmp.md", "tmp note\n")
    commit_all(root, "feat: initial audit fixture")

    # Build 22 child commits via one fast-import stream so _stage.md is stale.
    import subprocess
    chunks: list[str] = []
    for i in range(22):
        msg = f"fix: batch bug {i}"
        ref = "refs/heads/rtree-workflow"
        body = msg.encode("utf-8").decode("utf-8")
        chunks.append(
            f"commit {ref}\n"
            "committer Rtree Test <tests@localhost> 1700000000 +0000\n"
            f"data {len(body.encode('utf-8'))}\n{body}\n"
        )
        if i == 0:
            chunks.append(f"from {git_text(root, 'rev-parse', 'HEAD')}\n")
        payload = f"payload {i}"
        chunks.append(
            "M 100644 inline dummy.txt\n"
            f"data {len(payload)}\n{payload}\n"
        )
        chunks.append("\n")
    stream = "".join(chunks) + "done\n"
    proc = subprocess.run(
        ["git", "-C", str(root), "fast-import", "--quiet"],
        input=stream.encode("utf-8"), capture_output=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr.decode()
    run_git(root, "reset", "--hard", "-q", "rtree-workflow")

    facts = engine.rtree_audit(root)
    completed = run_cli(["audit", str(root), "--json", "--limit", "5"])
    assert completed.returncode == 0, completed.stderr.decode()
    cli_facts = json.loads(completed.stdout.decode("utf-8"))
    assert cli_facts["ok"] is True
    assert facts["ok"] is True
    assert ".rtree/STATE.md" in facts["over_soft_limit"]
    assert "0042-orphan-choice.md" in facts["unindexed_adrs"]
    assert "0043-superseded-choice.md" not in facts["unindexed_adrs"]
    assert any("gone.md" in entry for entry in facts["broken_links"])
    stale_paths = [s["path"] for s in facts["stale_state_files"]]
    assert ".rtree/.state-files/M01-foundation/_stage.md" in stale_paths
    assert any("fix:" in c["subject"] for c in facts["recent_fix_commits"])
    assert ".scratch/note.md" in facts["scratch_files"]
    assert not any(".tmp" in p for p in facts["scratch_files"])
    assert "0043-superseded-choice.md" in facts["revised_adrs"]
    assert "0044-revised-choice.md" in facts["revised_adrs"]


def test_audit_collects_fix_revert_refactor_subjects(clean_repo: Path) -> None:
    """Commit subjects containing fix, revert, or refactor are collected."""
    root = clean_repo
    for subject in ("fix: null pointer", "revert: bad patch", "refactor: split module"):
        commit_all(root, subject)
    facts = engine.rtree_audit(root)
    subjects = [c["subject"] for c in facts["recent_fix_commits"]]
    assert "fix: null pointer" in subjects
    assert "revert: bad patch" in subjects
    assert "refactor: split module" in subjects


def test_cli_eight_leaf_commands_and_exit_codes(
    clean_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    """All 8 v4 leaf commands run with expected 0/1/2 exit codes."""
    root = clean_repo
    assert engine.rtree_publish(root, message="feat: init\n\n- init")["ok"] is True

    # inspect: 0 + valid JSON
    assert cli.main(["inspect", str(root), "--json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["ok"] is True and info["manifest"]["status"] == "ok"

    # validate: 0 on clean repo
    assert cli.main(["validate", str(root), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    # audit: 0
    assert cli.main(["audit", str(root), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    # setup: 0
    assert cli.main(["setup", str(root), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    # publish: 0 with -m, 1 without message
    write_file(root, "f.py", "A = 1\n")
    commit_all(root, "feat: f")
    assert cli.main(["publish", str(root), "-m", "feat: f", "-m", "- add f", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert cli.main(["publish", str(root), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False

    # push: 1 with unconfigured remote; 0 with local bare remote dry-run
    assert cli.main(["push", str(root), "missing-remote", "--dry-run", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False
    bare = tmp_path / "push-bare.git"
    run_git(tmp_path, "init", "--bare", "-q", str(bare))
    run_git(root, "remote", "add", "origin", str(bare))
    assert cli.main(["push", str(root), "origin", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    # branch close: 1 on protected branch
    assert cli.main(["branch", "close", str(root), "--branch", "main", "--mode", "merged", "--json"]) == 1
    capsys.readouterr()

    # install-skills: 2 bare, 0 with --target or --dir
    assert cli.main(["install-skills", "--json"]) == 2
    bare_skill = json.loads(capsys.readouterr().out)
    assert bare_skill["ok"] is False and bare_skill["needs_decision"] is True
    assert cli.main(["install-skills", "--target", "claude", "--project", str(tmp_path / "host"), "--json"]) == 0
    capsys.readouterr()
    assert (tmp_path / "host" / ".claude" / "skills" / "rtree-workflow" / "SKILL.md").is_file()
    custom_dir = tmp_path / "custom-skills"
    assert cli.main(["install-skills", "--dir", str(custom_dir), "--json"]) == 0
    capsys.readouterr()
    assert (custom_dir / "rtree-workflow" / "SKILL.md").is_file()


def test_removed_commands_and_flags_and_modules() -> None:
    """rtree mcp, rtree state, and v3 flags/modules are fully removed."""
    mcp_proc = run_cli(["mcp"])
    assert mcp_proc.returncode != 0
    for cmd in (["state", "fold"], ["publish", "--confirm-token"], ["publish", "--upstream-commit"], ["publish", "--strategy"], ["publish", "--allow-paths"]):
        with pytest.raises(SystemExit) as exc:
            cli.main(cmd)
        assert exc.value.code == 2

    for module_name in (
        "rtree_workflow.mcp_server",
        "rtree_workflow.history_policy",
    ):
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(module_name)
    assert not (REPO_ROOT / "mcp-config.example.json").exists()
    assert not (REPO_ROOT / "templates" / "policy" / "manifest-policy.schema.json").exists()


def test_skill_installer_idempotency_and_target_validation(
    tmp_path: Path,
) -> None:
    """Skill installer writes single host idempotently and rejects bad names."""
    empty = skill_installer.install_skills()
    assert empty["ok"] is False and empty["needs_decision"] is True

    first = skill_installer.install_skills(
        targets=["cursor"], project_root=tmp_path / "proj",
    )
    assert first["ok"] is True
    assert first["installed"][0]["status"] == "created"
    second = skill_installer.install_skills(
        targets=["cursor"], project_root=tmp_path / "proj",
    )
    assert second["ok"] is True
    assert second["installed"][0]["status"] == "unchanged"

    custom = skill_installer.install_skills(custom_dir=tmp_path / "skills")
    assert custom["ok"] is True
    assert (tmp_path / "skills" / "rtree-workflow" / "SKILL.md").is_file()

    bad = skill_installer.install_skills(targets=["unknown-host"])
    assert bad["ok"] is False and "Unsupported skill target" in bad["error"]


def test_cli_subprocess_module_entry_and_json_flag(tmp_path: Path) -> None:
    """python -m rtree_workflow supports --json before or after subcommand."""
    root = tmp_path / "sub"
    root.mkdir()
    proc2 = run_cli(["--json", "setup", str(root)])
    assert proc2.returncode == 0, proc2.stderr.decode()
    assert json.loads(proc2.stdout.decode("utf-8"))["ok"] is True
    assert cli.main(["inspect", str(root), "--json"]) == 0

def test_setup_preserves_existing_readme_and_skips_boilerplate_on_existing_repo(
    tmp_path: Path,
) -> None:
    """Existing README, scratch ignore, ADRs, and state docs are never overwritten."""
    root = tmp_path / "takeover"
    root.mkdir()
    run_git(root, "init", "-q", "-b", "main")
    write_file(root, "app.py", "print(\"real project\")\n")
    commit_all(root, "feat: existing application")

    custom_readme = "# Custom Product\n\nMy bespoke project overview.\n"
    custom_ignore = b"# custom ignore rules\n*.local.tmp\n"
    write_file(
        root, "AGENTS.md",
        "# Existing Agent Guide\n\nKeep this user rule verbatim.\n",
    )
    write_file(root, "README.md", custom_readme)
    ignore_path = root / ".rtree" / ".scratch" / ".gitignore"
    ignore_path.parent.mkdir(parents=True, exist_ok=True)
    ignore_path.write_bytes(custom_ignore)
    write_file(root, ".rtree/.state-files/M08-existing/_stage.md", "# Stage M08\n\n- [>] active\n")
    write_file(root, ".rtree/.decisions-files/0023-real.md", "# ADR-0023\n\nReal decision.\n")

    result = engine.rtree_setup(root, lang="zh", no_hooks=True)
    assert result["ok"] is True, result
    assert (root / "README.md").read_bytes() == custom_readme.encode("utf-8")
    assert (root / ".rtree" / ".scratch" / ".gitignore").read_bytes() == custom_ignore
    agents_after = (root / "AGENTS.md").read_text(encoding="utf-8")
    assert "Keep this user rule verbatim." in agents_after
    assert "# Existing Agent Guide" in agents_after
    assert not (root / ".rtree" / ".state-files" / "M01-foundation").exists()
    assert not (root / ".rtree" / ".decisions-files" / "0000-adr-template.md").exists()
    assert (root / ".rtree" / ".state-files" / "M08-existing" / "_stage.md").is_file()
    assert (root / ".rtree" / ".decisions-files" / "0023-real.md").is_file()


def test_cli_push_positional_argument_disambiguation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    """rtree push disambiguates positional remote names versus directory paths."""
    root = tmp_path / "repo"
    root.mkdir()
    assert engine.rtree_setup(root, no_hooks=True)["ok"] is True
    commit_all(root, "chore: initial setup")
    assert engine.rtree_publish(root, message="feat: initial\n\n- initial")["ok"] is True

    for name in ("origin", "upstream"):
        bare = tmp_path / f"{name}.git"
        run_git(tmp_path, "init", "--bare", "-q", str(bare))
        run_git(root, "remote", "add", name, str(bare))

    monkeypatch.chdir(root)

    assert cli.main(["push", "origin", "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True and data["remote"] == "origin"

    assert cli.main(["push", "upstream", "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True and data["remote"] == "upstream"

    assert cli.main(["push", "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True and data["remote"] == "origin"

    assert cli.main(["push", str(root), "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True and data["remote"] == "origin"

    assert cli.main(["push", str(root), "upstream", "--dry-run", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is True and data["remote"] == "upstream"

    assert cli.main(["push", "nonexistent/dir", "--dry-run", "--json"]) == 1
    failure = json.loads(capsys.readouterr().out)
    assert failure["ok"] is False
    assert "not an existing directory" in failure["error"].lower()

    with pytest.raises(SystemExit) as exc:
        cli.main(["push", str(root), "origin", "extra"])
    assert exc.value.code == 2
    capsys.readouterr()

