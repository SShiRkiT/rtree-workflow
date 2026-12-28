"""Pure tests for Skill installation targets, idempotency, and safety guards."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from rtree_workflow import skill_installer
from rtree_workflow.cli import main as cli_main
from rtree_workflow.skill_installer import (
    SUPPORTED_TARGETS,
    canonical_skill_path,
    install_skills,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL = REPO_ROOT / "skills/rtree-workflow/SKILL.md"


def _payload() -> bytes:
    text = CANONICAL.read_text(encoding="utf-8")
    return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def _statuses(result: dict) -> dict[str, str]:
    return {entry["target"]: entry["status"] for entry in result["installed"]}


def test_canonical_skill_path_resolves_bundled_skill() -> None:
    path = canonical_skill_path()
    assert path.is_file()
    assert path == CANONICAL.resolve()
    assert path.read_bytes() == CANONICAL.read_bytes()
    assert "name: rtree-workflow" in path.read_text(encoding="utf-8")


def test_custom_dir_dry_run_create_update_unchanged(tmp_path: Path) -> None:
    custom = tmp_path / "skills-root"
    payload = _payload()
    preview = install_skills(custom_dir=custom, dry_run=True)
    assert preview["ok"] is True and preview["dry_run"] is True
    assert _statuses(preview) == {"custom": "would_create"}
    assert not custom.exists()
    assert Path(preview["source"]) == CANONICAL.resolve()
    assert preview["source_sha256"] == hashlib.sha256(payload).hexdigest()

    created = install_skills(custom_dir=custom)
    assert created["ok"] is True and _statuses(created) == {"custom": "created"}
    target = custom / "rtree-workflow" / "SKILL.md"
    assert target.read_bytes() == payload
    assert b"\r" not in target.read_bytes()
    again = install_skills(custom_dir=custom)
    assert _statuses(again) == {"custom": "unchanged"}

    target.write_bytes(b"# tampered\r\n")
    would_update = install_skills(custom_dir=custom, dry_run=True)
    assert _statuses(would_update) == {"custom": "would_update"}
    assert target.read_bytes() == b"# tampered\r\n"
    updated = install_skills(custom_dir=custom)
    assert _statuses(updated) == {"custom": "updated"}
    assert target.read_bytes() == payload


def test_all_targets_and_forms_under_project_root(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    result = install_skills(targets=["all"], project_root=project)
    assert result["ok"] is True
    assert _statuses(result) == {name: "created" for name in SUPPORTED_TARGETS}
    expected = {
        "claude": project / ".claude/skills/rtree-workflow/SKILL.md",
        "cursor": project / ".cursor/skills/rtree-workflow/SKILL.md",
        "codex": project / ".agents/skills/rtree-workflow/SKILL.md",
        "gemini": project / ".gemini/skills/rtree-workflow/SKILL.md",
    }
    by_target = {entry["target"]: entry["path"] for entry in result["installed"]}
    for name, expected_path in expected.items():
        assert Path(by_target[name]) == expected_path.resolve()
        assert expected_path.is_file()

    csv_project = tmp_path / "csv"
    csv_result = install_skills(targets="Claude, CURSOR", project_root=csv_project)
    assert csv_result["ok"] is True
    assert _statuses(csv_result) == {"claude": "created", "cursor": "created"}

    combo = install_skills(
        targets=["gemini"], project_root=project, custom_dir=tmp_path / "custom"
    )
    assert combo["ok"] is True
    assert _statuses(combo) == {"gemini": "unchanged", "custom": "created"}


def test_invalid_targets_fail_before_any_write(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    bad = install_skills(targets=["claude", "bogus"], project_root=project)
    assert bad["ok"] is False
    assert "Unsupported skill target 'bogus'" in bad["error"]
    assert not project.exists()
    not_str = install_skills(targets=[123], project_root=project)
    assert not_str["ok"] is False
    assert "must be strings" in not_str["error"]


def test_redirects_and_destination_conflicts_rejected(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    original = skill_installer.is_redirect
    skill_installer.is_redirect = lambda p: Path(p) == project / ".claude"
    try:
        blocked = install_skills(targets=["claude"], project_root=project)
    finally:
        skill_installer.is_redirect = original
    assert blocked["ok"] is False
    assert "symlink or junction" in blocked["error"]
    assert not (project / ".claude").exists()

    as_file = tmp_path / "not-a-dir"
    as_file.write_text("x", encoding="utf-8")
    root_rejected = install_skills(custom_dir=as_file)
    assert root_rejected["ok"] is False and "not a directory" in root_rejected["error"]

    custom = tmp_path / "custom"
    (custom / "rtree-workflow" / "SKILL.md").mkdir(parents=True)
    occupied = install_skills(custom_dir=custom)
    assert occupied["ok"] is False
    assert "non-regular file" in occupied["error"]

    project2 = tmp_path / "proj2"
    project2.mkdir()
    (project2 / ".claude").write_text("blocking", encoding="utf-8")
    bad_parent = install_skills(targets=["claude"], project_root=project2)
    assert bad_parent["ok"] is False
    assert "parent is not a directory" in bad_parent["error"]
    assert (project2 / ".claude").read_text(encoding="utf-8") == "blocking"


def test_cli_install_skills_dry_run_json(tmp_path: Path, capsys) -> None:
    project = tmp_path / "proj"
    custom = tmp_path / "custom"
    code = cli_main([
        "install-skills", "--target", "all", "--project", str(project),
        "--dir", str(custom), "--dry-run", "--json",
    ])
    data = json.loads(capsys.readouterr().out)
    assert code == 0 and data["ok"] is True and data["dry_run"] is True
    assert _statuses(data) == {
        "claude": "would_create",
        "cursor": "would_create",
        "codex": "would_create",
        "gemini": "would_create",
        "custom": "would_create",
    }
    assert not project.exists() and not custom.exists()
    code2 = cli_main(["install-skills", "--dir", str(custom), "--dry-run", "--json"])
    data2 = json.loads(capsys.readouterr().out)
    assert code2 == 0 and _statuses(data2) == {"custom": "would_create"}
