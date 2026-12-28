"""Asset tests for MIT license, templates, the single Skill, and public docs."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from rtree_workflow._markdown import public_broken_links

REPO_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_TEXT = (
    "rtree_snapshot", "rtree_sync_check", "rtree_plan", "rtree_apply",
    "rtree_upgrade", "templates_sha256", "examples/ci", "policy_gate ci",
    "dsh-orchestrator-model", "release-base",
)
REQUIRED_TEMPLATES = (
    "AGENTS.md.tpl", "README.md.tpl", ".rtree/OVERVIEW.md.tpl",
    ".rtree/CONTEXT.md.tpl", ".rtree/STATE.md.tpl", ".rtree/DECISION.md.tpl",
    ".rtree/.state-files/M01-foundation/_stage.md.tpl",
    ".rtree/.state-files/M01-foundation/01-feature-template.md.tpl",
    ".rtree/.decisions-files/0000-adr-template.md.tpl",
)


def test_mit_license_project_metadata_and_no_examples_ci() -> None:
    license_text = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License")
    assert "Permission is hereby granted, free of charge" in license_text
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in license_text
    assert "Copyright (c)" in license_text or "Copyright (C)" in license_text

    assert not (REPO_ROOT / "examples").exists()
    metadata = tomllib.loads(
        (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]
    assert metadata["version"] == "3.0.0"
    assert metadata["license"] == {"text": "MIT"}
    assert metadata["dependencies"] == []
    assert metadata["scripts"] == {
        "rtree": "rtree_workflow.cli:main",
        "rtree-workflow": "rtree_workflow.cli:main",
        "rtree-mcp": "rtree_workflow.mcp_server:main",
    }


def test_templates_en_zh_complete_and_free_of_legacy_terms() -> None:
    for lang in ("en", "zh"):
        base = REPO_ROOT / "templates" / lang
        for relative in REQUIRED_TEMPLATES:
            assert (base / relative).is_file(), f"missing {lang}/{relative}"
        agents = (base / "AGENTS.md.tpl").read_text(encoding="utf-8")
        assert "### Do NOT load" in agents
        assert "<!-- rtree-begin -->" in agents
        assert "<!-- rtree-end -->" in agents
    assert (REPO_ROOT / "templates/shared/.scratch/.gitignore").is_file()
    schema = json.loads(
        (REPO_ROOT / "templates/policy/manifest-policy.schema.json")
        .read_text(encoding="utf-8")
    )
    assert isinstance(schema, dict) and schema

    for path in (REPO_ROOT / "templates").rglob("*"):
        if not path.is_file():
            continue
        low = path.read_text(encoding="utf-8").lower()
        assert "dsh" not in low, f"DSH term in {path}"
        assert "codegraph" not in low, f"CodeGraph term in {path}"
        for term in FORBIDDEN_TEXT:
            assert term not in low, f"legacy term {term!r} in {path}"


def test_single_canonical_skill_is_plain_english() -> None:
    skills = sorted((REPO_ROOT / "skills").rglob("*.md"))
    assert [p.relative_to(REPO_ROOT).as_posix() for p in skills] == [
        "skills/rtree-workflow/SKILL.md",
    ]
    assert list((REPO_ROOT / "templates").rglob("SKILL.md")) == []
    text = skills[0].read_text(encoding="utf-8")
    assert text.startswith("---\nname: rtree-workflow\n")
    assert "Do NOT load by default" in text
    assert re.search(r"[\u4e00-\u9fff]", text) is None
    low = text.lower()
    for term in ("dsh", "codegraph", *FORBIDDEN_TEXT):
        assert term not in low, term
    for tool in (
        "rtree_inspect", "rtree_validate", "rtree_publish", "rtree_close_branch",
    ):
        assert tool in text
    assert "four tools" in low


def test_readme_and_docs_have_no_dead_links_or_internal_jargon() -> None:
    public_paths = [
        "README.md", "README.zh-CN.md", "LICENSE", "mcp-config.example.json",
        "docs/install.md", "docs/integrations/codegraph.md",
        "skills/rtree-workflow/SKILL.md",
    ]
    public_files = {
        rel: (REPO_ROOT / rel).read_bytes()
        for rel in public_paths
        if (REPO_ROOT / rel).is_file()
    }
    assert len(public_files) == len(public_paths)
    assert public_broken_links(public_files, public_paths) == []
    for rel in ("README.md", "README.zh-CN.md", "docs/integrations/codegraph.md"):
        low = (REPO_ROOT / rel).read_text(encoding="utf-8").lower()
        for term in (
            "dsh", "deepseek", "母库", "m14", ".deja", "wt-", "opendesign",
        ):
            assert term not in low, (rel, term)
        for term in FORBIDDEN_TEXT:
            assert term not in low, (rel, term)
