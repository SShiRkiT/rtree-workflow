"""Unit tests for v4 models, publication policy, and Markdown helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from rtree_workflow import policy
from rtree_workflow._markdown import (
    broken_links,
    inject_rtree_block,
    managed_block_line_count,
    placeholders,
    public_broken_links,
    strip_rtree_block,
    template_placeholders,
)
from rtree_workflow.models import (
    MANIFEST_PATH,
    RTREE_BLOCK_BEGIN,
    RTREE_BLOCK_END,
    TEMPLATE_VERSION,
    WORKFLOW_BRANCH,
    WORKFLOW_REF,
    Manifest,
    WorkflowError,
)
from rtree_workflow.policy import validate_manifest


def test_manifest_v4_defaults_and_serialization() -> None:
    """Default manifest is minimal v4 and omits unset remote branch."""
    manifest = Manifest()
    assert manifest.template_version == "4.0.0" == TEMPLATE_VERSION
    assert manifest.lang == "en"
    assert manifest.publish_branch == "main"
    assert manifest.publish_remote_branch is None
    assert manifest.publish_auto_push is False
    assert manifest.publish_policy == {"deny_paths": []}
    assert manifest.hooks_enabled is True
    assert manifest.hooks_sha256 == {}
    data = manifest.to_dict()
    assert "publish_remote_branch" not in data
    assert MANIFEST_PATH == ".rtree/.manifest.json"
    assert WORKFLOW_BRANCH == "rtree-workflow"
    assert WORKFLOW_REF == "refs/heads/rtree-workflow"

    assert "publish_auto_push" not in data
    manifest.publish_remote_branch = "public-main"
    assert manifest.to_dict()["publish_remote_branch"] == "public-main"
    manifest.publish_auto_push = True
    assert manifest.to_dict()["publish_auto_push"] is True
    assert Manifest.from_dict({"publish_auto_push": True}).publish_auto_push is True
    for non_bool in ("true", 1, 0, None):
        assert Manifest.from_dict({"publish_auto_push": non_bool}).publish_auto_push is False


def test_publish_auto_push_manifest_validation() -> None:
    """publish_auto_push accepts booleans only and rejects strings/ints."""
    for good in (True, False):
        validate_manifest({"template_version": "4.0.0", "publish_auto_push": good})
    for bad in ("true", 1, 0, None, "false"):
        with pytest.raises(WorkflowError, match="publish_auto_push must be a boolean"):
            validate_manifest({"template_version": "4.0.0", "publish_auto_push": bad})


def test_manifest_from_dict_tolerates_v3_legacy_keys() -> None:
    """v3 extra keys are silently ignored and dropped on serialization."""
    raw = {
        "template_version": "3.0.0",
        "lang": "zh",
        "publish_branch": "trunk",
        "publish_remote_branch": "origin-trunk",
        "git_model": "v3",
        "branch": "develop",
        "workspace_hygiene": {"exempt_root_entries": [".tmp"]},
        "history_baseline": "a" * 40,
        "allow_paths": ["README.md"],
        "publish_policy": {
            "deny_paths": ["docs/private/**"],
            "allow_paths": ["docs/**"],
            "history_baseline": "b" * 40,
        },
    }
    manifest = Manifest.from_dict(raw)
    assert manifest.lang == "zh"
    assert manifest.publish_branch == "trunk"
    assert manifest.publish_remote_branch == "origin-trunk"
    assert manifest.publish_policy == {"deny_paths": ["docs/private/**"]}
    dumped = manifest.to_dict()
    for legacy in (
        "git_model", "branch", "workspace_hygiene", "allow_paths",
        "history_baseline",
    ):
        assert legacy not in dumped
    validate_manifest(dumped)


@pytest.mark.parametrize("version", ["3.0.0", "4.0.0"])
def test_validate_manifest_accepts_supported_versions_and_v3_extras(
    version: str,
) -> None:
    """Both 3.0.0 and 4.0.0 template_version values pass validation."""
    validate_manifest({
        "template_version": version,
        "git_model": "v3",
        "workspace_hygiene": {"exempt_root_entries": []},
        "allow_paths": ["**"],
        "publish_policy": {
            "deny_paths": ["secrets/**"],
            "history_baseline": "c" * 40,
        },
    })


@pytest.mark.parametrize(
    "bad_manifest,",
    [
        {"template_version": "2.0.0"},
        {"template_version": "4.1.0"},
        {"template_version": "4.0.0", "publish_policy": "bad"},
        {"template_version": "4.0.0", "publish_policy": {"deny_paths": "x"}},
        {"template_version": "4.0.0", "publish_branch": "  "},
    ],
)
def test_validate_manifest_rejects_invalid_shapes(bad_manifest: dict) -> None:
    """Unsupported versions and invalid field shapes raise WorkflowError."""
    with pytest.raises(WorkflowError):
        policy.validate_manifest(bad_manifest)


@pytest.mark.parametrize(
    "pattern", ["../secret", "/abs/path", "a\\b", "a//b", "a/./b", "", "C:/x"],
)
def test_validate_manifest_rejects_unsafe_deny_patterns(pattern: str) -> None:
    """Absolute, parent-escaping, and backslash globs are rejected."""
    with pytest.raises(WorkflowError):
        policy.validate_manifest({
            "template_version": "4.0.0",
            "publish_policy": {"deny_paths": [pattern]},
        })


def test_matches_deny_paths_and_audit_paths_only_check_deny_rules() -> None:
    """Audit matches deny_paths globs and ignores allow_paths semantics."""
    manifest = {
        "template_version": "4.0.0",
        "publish_policy": {
            "deny_paths": ["docs/internal/**", "*.secret", "private/*.md"],
            "allow_paths": ["nothing/allowed"],
        },
    }
    assert policy.matches_deny_paths(manifest, "docs/internal/a/b.md") is True
    assert policy.matches_deny_paths(manifest, "api.secret") is True
    assert policy.matches_deny_paths(manifest, "private/x.md") is True
    assert policy.matches_deny_paths(manifest, "private/nested/x.md") is False
    assert policy.matches_deny_paths(manifest, "src/main.py") is False

    violations = policy.audit_paths(
        manifest, ["README.md", "src/main.py", "docs/internal/x.md", "a.secret"],
    )
    assert [v["path"] for v in violations] == ["docs/internal/x.md", "a.secret"]
    assert policy.audit_paths(manifest, ["README.md"]) == []
    assert policy.default_sections() == {"publish_policy": {"deny_paths": []}}
    metadata = policy.metadata_violations([".rtree/STATE.md"])
    assert metadata[0]["kind"] == "metadata"


def test_inject_and_strip_rtree_block_preserves_user_prose() -> None:
    """Managed block injection and stripping leave surrounding prose intact."""
    prose = "# User Guide\n\nUser intro stays.\n"
    block = f"{RTREE_BLOCK_BEGIN}\n# Managed\nRule 1\n{RTREE_BLOCK_END}"
    injected = inject_rtree_block(prose, block)
    assert "User intro stays." in injected
    assert injected.count(RTREE_BLOCK_BEGIN) == 1
    assert strip_rtree_block(injected) == prose

    replaced = inject_rtree_block(
        injected,
        f"{RTREE_BLOCK_BEGIN}\n# Managed v2\n{RTREE_BLOCK_END}",
    )
    assert "Rule 1" not in replaced
    assert "# Managed v2" in replaced
    assert "User intro stays." in replaced
    assert strip_rtree_block(replaced) == prose

    only_block = inject_rtree_block(None, block)
    assert strip_rtree_block(only_block) is None
    assert strip_rtree_block("   \n  ") is None
    assert strip_rtree_block("plain text\n") == "plain text\n"


def test_rtree_block_rejects_malformed_markers() -> None:
    """Unpaired or nested markers raise WorkflowError."""
    with pytest.raises(WorkflowError):
        strip_rtree_block(f"{RTREE_BLOCK_BEGIN}\nunclosed")
    with pytest.raises(WorkflowError):
        strip_rtree_block(f"{RTREE_BLOCK_END}\norphan")
    with pytest.raises(WorkflowError):
        managed_block_line_count(f"{RTREE_BLOCK_BEGIN}\na\n{RTREE_BLOCK_BEGIN}\n{RTREE_BLOCK_END}")


def test_managed_block_line_count_counts_only_managed_block() -> None:
    """Only managed lines are counted when markers exist; else all lines."""
    user_lines = "\n".join(f"user line {i}" for i in range(200))
    block = f"{RTREE_BLOCK_BEGIN}\nline a\nline b\n{RTREE_BLOCK_END}"
    text = user_lines + "\n\n" + block + "\n\nmore user text\n"
    assert managed_block_line_count(text) == 4
    assert managed_block_line_count("a\nb\nc\n") == 3


def test_template_placeholders_detects_hints_and_ignores_todos_links_code() -> None:
    """[hint] and TBD are flagged; todos, links, and code spans are not."""
    clean = "\n".join([
        "- [x] done",
        "- [ ] todo",
        "- [>] doing",
        "- [-] cancelled",
        "[docs link](https://example.com/page)",
        "[local link](./other.md)",
        "Inline code `[hint]` stays literal.",
    ])
    assert template_placeholders(clean) == []

    dirty = "\n".join([
        "Replace [Describe the architecture] here.",
        "Command is TBD right now.",
    ])
    found = template_placeholders(dirty)
    assert found == [(1, "[Describe the architecture]"), (2, "TBD")]
    assert placeholders("a {{PROJECT_NAME}} b\n```\n{{IGNORED}}\n```") == [(1, "{{PROJECT_NAME}}")]


def test_broken_links_ignores_external_and_optional_scratch(tmp_path: Path) -> None:
    """Only missing local relative links are reported with line numbers."""
    doc = tmp_path / ".rtree" / "STATE.md"
    doc.parent.mkdir(parents=True)
    (tmp_path / "README.md").write_text("ok\n", encoding="utf-8")
    text = "\n".join([
        "See [readme](../README.md).",
        "See [web](https://example.com/missing).",
        "See [anchor](#section).",
        "Fenced block below is ignored.",
        "```",
        "[fake](also-missing.md)",
        "```",
        "Missing [link](missing-target.md).",
    ])
    assert broken_links(tmp_path, doc, text) == [(8, "missing-target.md")]


def test_public_broken_links_resolves_files_and_directories() -> None:
    """Public tree links must resolve to projected public files or dirs."""
    public_files = {
        "README.md": b"[guide](docs/guide.md) and [dir](docs) and [bad](secret.md)\n",
        "docs/guide.md": b"[root](../README.md)\n",
    }
    all_paths = ["README.md", "docs/guide.md", "src/app.py"]
    broken = public_broken_links(public_files, all_paths)
    assert broken == [("README.md", 1, "secret.md")]
    assert public_broken_links({"a.md": b"[b](b.md)\n"}, ["a.md", "b.md"]) == []
