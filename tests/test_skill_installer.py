"""Pure tests for Skill installation targets, idempotency, and safety guards."""

from __future__ import annotations

import hashlib
import json
import os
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


def _make_directory_redirect(link: Path, target: Path) -> None:
    """Create a directory symlink on POSIX or a junction on Windows."""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def _make_file_redirect(monkeypatch, link: Path, target: Path) -> None:
    """Create a file symlink, or simulate one where it needs privilege."""
    if os.name != "nt":
        link.symlink_to(target)
        return
    link.write_text("placeholder", encoding="utf-8")
    original = skill_installer.is_redirect

    def redirected(candidate: Path) -> bool:
        return Path(candidate) == link or original(Path(candidate))

    monkeypatch.setattr(skill_installer, "is_redirect", redirected)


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


def test_user_host_redirect_to_directory_is_allowed(
    tmp_path: Path, monkeypatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    real_host = tmp_path / "real-claude"
    real_host.mkdir()
    _make_directory_redirect(home / ".claude", real_host)
    monkeypatch.setattr(skill_installer, "_home_directory", lambda: home)
    payload = _payload()

    preview = install_skills(targets=["claude"], dry_run=True)
    assert preview["ok"] is True
    assert _statuses(preview) == {"claude": "would_create"}
    assert not (real_host / "skills").exists()

    created = install_skills(targets=["claude"])
    assert created["ok"] is True
    assert _statuses(created) == {"claude": "created"}
    installed = real_host / "skills/rtree-workflow/SKILL.md"
    assert installed.read_bytes() == payload
    visible = home / ".claude/skills/rtree-workflow/SKILL.md"
    assert visible.read_bytes() == payload
    again = install_skills(targets=["claude"])
    assert _statuses(again) == {"claude": "unchanged"}


def test_user_host_redirect_rejects_redirects_below_root(
    tmp_path: Path, monkeypatch
) -> None:
    def prepare(name: str) -> tuple[Path, Path]:
        home = tmp_path / name / "home"
        home.mkdir(parents=True)
        real_host = tmp_path / name / "real-claude"
        real_host.mkdir()
        _make_directory_redirect(home / ".claude", real_host)
        monkeypatch.setattr(
            skill_installer, "_home_directory", lambda: home
        )
        return home, real_host

    _, real_host = prepare("skills-level")
    elsewhere = tmp_path / "elsewhere-skills"
    elsewhere.mkdir()
    _make_directory_redirect(real_host / "skills", elsewhere)
    blocked = install_skills(targets=["claude"])
    assert blocked["ok"] is False
    assert "symlink or junction" in blocked["error"]
    assert not (elsewhere / "rtree-workflow").exists()

    home, real_host = prepare("workflow-level")
    (real_host / "skills").mkdir()
    elsewhere = tmp_path / "elsewhere-workflow"
    elsewhere.mkdir()
    _make_directory_redirect(
        real_host / "skills/rtree-workflow", elsewhere
    )
    blocked = install_skills(targets=["claude"])
    assert blocked["ok"] is False
    assert "symlink or junction" in blocked["error"]
    assert not (elsewhere / "SKILL.md").exists()

    home, real_host = prepare("skill-file-level")
    (real_host / "skills/rtree-workflow").mkdir(parents=True)
    decoy = tmp_path / "decoy-skill.md"
    decoy.write_text("decoy", encoding="utf-8")
    visible_skill = home / ".claude/skills/rtree-workflow/SKILL.md"
    _make_file_redirect(monkeypatch, visible_skill, decoy)
    blocked = install_skills(targets=["claude"])
    assert blocked["ok"] is False
    assert "symlink or junction" in blocked["error"]
    assert decoy.read_text(encoding="utf-8") == "decoy"


def test_user_host_redirect_rejects_dangling_and_file_targets(
    tmp_path: Path, monkeypatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(skill_installer, "_home_directory", lambda: home)
    vanished = tmp_path / "vanished"
    vanished.mkdir()
    _make_directory_redirect(home / ".claude", vanished)
    vanished.rmdir()
    dangling = install_skills(targets=["claude"])
    assert dangling["ok"] is False
    assert "symlink or junction" in dangling["error"]

    file_home = tmp_path / "file-home"
    file_home.mkdir()
    decoy = tmp_path / "decoy.txt"
    decoy.write_text("file", encoding="utf-8")
    _make_file_redirect(monkeypatch, file_home / ".claude", decoy)
    monkeypatch.setattr(
        skill_installer, "_home_directory", lambda: file_home
    )
    file_target = install_skills(targets=["claude"])
    assert file_target["ok"] is False
    assert "symlink or junction" in file_target["error"]


def test_project_host_redirect_still_rejected(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    _make_directory_redirect(project / ".claude", outside)
    blocked = install_skills(targets=["claude"], project_root=project)
    assert blocked["ok"] is False
    assert "symlink or junction" in blocked["error"]
    assert not (outside / "skills").exists()


def test_custom_dir_redirect_allowed_children_rejected(
    tmp_path: Path, monkeypatch
) -> None:
    real_custom = tmp_path / "real-custom"
    real_custom.mkdir()
    custom = tmp_path / "custom"
    _make_directory_redirect(custom, real_custom)
    created = install_skills(custom_dir=custom)
    assert created["ok"] is True
    assert _statuses(created) == {"custom": "created"}
    installed = real_custom / "rtree-workflow/SKILL.md"
    assert installed.read_bytes() == _payload()

    real_custom2 = tmp_path / "real-custom-2"
    real_custom2.mkdir()
    custom2 = tmp_path / "custom-2"
    _make_directory_redirect(custom2, real_custom2)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _make_directory_redirect(
        real_custom2 / "rtree-workflow", elsewhere
    )
    blocked = install_skills(custom_dir=custom2)
    assert blocked["ok"] is False
    assert "symlink or junction" in blocked["error"]
    assert not (elsewhere / "SKILL.md").exists()

    real_custom3 = tmp_path / "real-custom-3"
    real_custom3.mkdir()
    custom3 = tmp_path / "custom-3"
    _make_directory_redirect(custom3, real_custom3)
    (real_custom3 / "rtree-workflow").mkdir()
    decoy = tmp_path / "decoy-custom.md"
    decoy.write_text("decoy", encoding="utf-8")
    visible_skill = custom3 / "rtree-workflow/SKILL.md"
    _make_file_redirect(monkeypatch, visible_skill, decoy)
    blocked_file = install_skills(custom_dir=custom3)
    assert blocked_file["ok"] is False
    assert "symlink or junction" in blocked_file["error"]
    assert decoy.read_text(encoding="utf-8") == "decoy"
