"""Millisecond tests for v3 models, manifest policy, and root hygiene."""

from __future__ import annotations

from pathlib import Path

import pytest

from rtree_workflow import policy
from rtree_workflow.detector import detect_state, project_root
from rtree_workflow.history_policy import checked_history_baseline
from rtree_workflow.models import (
    DEFAULT_PUBLISH_BRANCH,
    GIT_MODEL_V3,
    TEMPLATE_VERSION,
    WORKFLOW_BRANCH,
    Manifest,
    WorkflowError,
)

CORE_ROOT_ENTRIES = (
    ".scratch", ".state-files", ".decisions-files", ".misc", ".tmp",
)
BASELINE = "A" * 40
TIP = "b" * 40


def _valid_manifest() -> dict:
    return {
        "template_version": TEMPLATE_VERSION,
        **policy.default_sections(),
    }


def test_manifest_defaults_round_trip_and_copies() -> None:
    manifest = Manifest()
    assert manifest.template_version == TEMPLATE_VERSION == "3.0.0"
    assert manifest.git_model == GIT_MODEL_V3 == "v3"
    assert manifest.branch == WORKFLOW_BRANCH == "rtree-workflow"
    assert manifest.publish_branch == DEFAULT_PUBLISH_BRANCH == "main"
    assert manifest.lang == "en" and manifest.hooks_enabled is True
    assert manifest.publish_policy == {"deny_paths": []}
    assert (
        tuple(manifest.workspace_hygiene["forbidden_root_entries"])
        == CORE_ROOT_ENTRIES
    )
    assert manifest.workspace_hygiene["exempt_root_entries"] == []
    restored = Manifest.from_dict(manifest.to_dict())
    assert restored.to_dict() == manifest.to_dict()

    data = manifest.to_dict()
    data["publish_policy"]["deny_paths"].append("docs/**")
    data["workspace_hygiene"]["exempt_root_entries"].append(".tmp")
    data["hooks_sha256"]["pre-push"] = "0" * 64
    assert manifest.publish_policy == {"deny_paths": []}
    assert manifest.workspace_hygiene["exempt_root_entries"] == []
    assert manifest.hooks_sha256 == {}

    loose = Manifest.from_dict(
        {
            "lang": "fr",
            "publish_policy": None,
            "workspace_hygiene": "x",
        }
    )
    assert loose.lang == "en"
    assert loose.publish_policy == {"deny_paths": []}
    assert (
        tuple(loose.workspace_hygiene["forbidden_root_entries"])
        == CORE_ROOT_ENTRIES
    )


def test_default_manifest_is_valid_and_allows_dev_roots() -> None:
    manifest = _valid_manifest()
    policy.validate_manifest(manifest)
    assert manifest["publish_policy"]["deny_paths"] == []
    assert policy.audit_paths(
        manifest, ["README.md", "src/app.py", ".github/ci.yml"]
    ) == []
    allowed = [
        ".agents/a.md",
        "node_modules/x/index.js",
        ".venv/bin/a",
        ".vscode/s.json",
        ".dsh-isolated/c.json",
    ]
    assert policy.audit_paths(manifest, allowed) == []


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (lambda m: m.update(template_version="2.4.0"), "template_version"),
        (lambda m: m.update(template_version="3.0.1"), "template_version"),
        (lambda m: m.update(git_model="v2"), "git_model"),
        (lambda m: m.pop("publish_policy"), "publish_policy"),
        (lambda m: m.pop("workspace_hygiene"), "workspace_hygiene"),
        (lambda m: m["publish_policy"].update(extra=1), "unknown fields"),
        (lambda m: m["workspace_hygiene"].update(extra=1), "unknown fields"),
        (lambda m: m["publish_policy"].update(deny_paths=["/abs/**"]), "absolute"),
        (lambda m: m["publish_policy"].update(deny_paths=["a\\b"]), "backslashes"),
        (lambda m: m["publish_policy"].update(deny_paths=["../x"]), "segments"),
        (lambda m: m["publish_policy"].update(deny_paths=[None]), "non-empty"),
        (lambda m: m["publish_policy"].update(deny_paths="docs/**"), "list"),
        (lambda m: m["publish_policy"].update(allow_paths=None), "not null"),
        (lambda m: m["publish_policy"].update(history_baseline="a" * 39), "40 ASCII"),
        (
            lambda m: m["workspace_hygiene"].update(
                forbidden_root_entries=[".scratch", ".tmp"]
            ),
            "must include all core",
        ),
        (
            lambda m: m["workspace_hygiene"].update(
                forbidden_root_entries=[*CORE_ROOT_ENTRIES, "a/b"]
            ),
            "single POSIX root entry",
        ),
        (
            lambda m: m["workspace_hygiene"].update(exempt_root_entries=["*.tmp"]),
            "illegal root entry",
        ),
    ],
)
def test_manifest_validation_rejects_bad_schema(mutate, match: str) -> None:
    manifest = _valid_manifest()
    mutate(manifest)
    with pytest.raises(WorkflowError, match=match):
        policy.validate_manifest(manifest)


def test_reverse_root_hygiene_blocks_only_core_five(tmp_path: Path) -> None:
    manifest = _valid_manifest()
    blocked = [f"{name}/data.txt" for name in CORE_ROOT_ENTRIES]
    violations = policy.audit_paths(manifest, blocked)
    assert [(v["path"], v["rule"]) for v in violations] == [
        (f"{name}/data.txt", name) for name in CORE_ROOT_ENTRIES
    ]
    assert policy.audit_paths(manifest, [".TMP/cached.txt"])[0]["rule"] == ".tmp"

    manifest["workspace_hygiene"]["exempt_root_entries"] = [".tmp"]
    exempted = policy.audit_paths(
        manifest, [".tmp/keep.txt", ".scratch/drop.txt"]
    )
    assert [(v["path"], v["rule"]) for v in exempted] == [
        (".scratch/drop.txt", ".scratch")
    ]

    root = tmp_path / "hygiene"
    for name in (
        ".tmp", ".scratch", ".agents", "node_modules", ".venv",
        ".vscode", ".dsh-isolated",
    ):
        (root / name).mkdir(parents=True)
    assert policy.detect_confusing_root_entries(root) == [".scratch", ".tmp"]
    scanned = policy.scan_root(root, manifest)
    assert [v["path"] for v in scanned] == [".scratch"]
    manifest["workspace_hygiene"]["exempt_root_entries"] = [".scratch"]
    assert [v["path"] for v in policy.scan_root(root, manifest)] == [".tmp"]


def test_path_policy_deny_and_allow_matching() -> None:
    manifest = _valid_manifest()
    manifest["publish_policy"] = {
        "deny_paths": [
            "docs/zh/**", "*.secret", "secrets/**", "internal/*/draft.md",
        ],
        "allow_paths": ["lib/**", "docs/en/**", "docs/zh/**", "src/*.py"],
    }
    paths = [
        "lib/a.py", "docs/en/guide.md", "src/app.py",
        "src/sub/app.py", "README.md",
        "docs/zh/inner.md", "root.secret", "secrets/key.txt",
        "internal/v1/draft.md",
    ]
    found = {(v["path"], v["rule"]) for v in policy.audit_paths(manifest, paths)}
    assert found == {
        ("src/sub/app.py", "allow_paths"),
        ("README.md", "allow_paths"),
        ("docs/zh/inner.md", "docs/zh/**"),
        ("root.secret", "*.secret"),
        ("secrets/key.txt", "secrets/**"),
        ("internal/v1/draft.md", "internal/*/draft.md"),
    }
    historical = policy.audit_paths(
        manifest,
        ["docs/zh/old.md", "README.md", ".scratch/x.md"],
        historical_exemption=True,
    )
    assert [(v["path"], v["rule"]) for v in historical] == [
        (".scratch/x.md", ".scratch")
    ]


def test_matches_deny_paths_helper() -> None:
    manifest = _valid_manifest()
    assert policy.matches_deny_paths(manifest, "AGENTS.md") is False
    manifest["publish_policy"] = {
        "deny_paths": [
            "AGENTS.md", "docs/internal/**", "*.secret",
            "internal/*/draft.md",
        ],
    }
    assert policy.matches_deny_paths(manifest, "AGENTS.md") is True
    assert policy.matches_deny_paths(manifest, "AGENTS.md.bak") is False
    assert policy.matches_deny_paths(manifest, "docs/internal/a.md") is True
    assert policy.matches_deny_paths(
        manifest, "docs/internal/nested/a b.md"
    ) is True
    assert policy.matches_deny_paths(manifest, "docs/public/a.md") is False
    assert policy.matches_deny_paths(manifest, "root.secret") is True
    assert policy.matches_deny_paths(
        manifest, "sub/root.secret"
    ) is False
    assert policy.matches_deny_paths(
        manifest, "internal/v1/draft.md"
    ) is True
    assert policy.matches_deny_paths(
        manifest, "internal/v1/other.md"
    ) is False
    assert policy.matches_deny_paths({}, "AGENTS.md") is False
    assert policy.matches_deny_paths(
        {"publish_policy": None}, "AGENTS.md"
    ) is False
    assert policy.matches_deny_paths(
        {"publish_policy": {"deny_paths": [None]}}, "AGENTS.md"
    ) is False


def test_history_baseline_helper_boundaries() -> None:
    manifest = _valid_manifest()
    types = {BASELINE.lower(): "commit", TIP: "commit"}
    calls: list[tuple[str, str]] = []

    def is_ancestor(base: str, tip: str) -> bool:
        calls.append((base, tip))
        return True

    assert (
        checked_history_baseline(
            manifest, TIP, object_type=types.get, is_ancestor=is_ancestor
        )
        is None
    )
    manifest["publish_policy"]["history_baseline"] = BASELINE
    assert (
        checked_history_baseline(
            manifest, TIP, object_type=types.get, is_ancestor=is_ancestor
        )
        == BASELINE.lower()
    )
    assert calls == [(BASELINE.lower(), TIP)]

    with pytest.raises(WorkflowError, match="tip"):
        checked_history_baseline(
            manifest, None, object_type=types.get, is_ancestor=is_ancestor
        )
    wrong_type = {BASELINE.lower(): "tree", TIP: "commit"}
    with pytest.raises(WorkflowError, match="commit"):
        checked_history_baseline(
            manifest, TIP, object_type=wrong_type.get, is_ancestor=is_ancestor
        )
    with pytest.raises(WorkflowError, match="ancestor"):
        checked_history_baseline(
            manifest, TIP, object_type=types.get,
            is_ancestor=lambda base, tip: False,
        )
    with pytest.raises(WorkflowError, match="ancestor"):
        checked_history_baseline(
            manifest, TIP, object_type=types.get,
            is_ancestor=lambda base, tip: 1,
        )
    with pytest.raises(WorkflowError, match="object type"):
        checked_history_baseline(
            manifest, TIP, object_type=lambda oid: _boom(),
            is_ancestor=is_ancestor,
        )


def _boom() -> None:
    raise RuntimeError("cat-file unavailable")


def test_detector_states_without_command_guessing(tmp_path: Path) -> None:
    from rtree_workflow import detector

    assert detector.__all__ == ["detect_state", "project_root"]
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / ".DS_Store").write_text("junk", encoding="utf-8")
    assert detect_state(empty) == "Empty"
    local = tmp_path / "local"
    local.mkdir()
    (local / "app.py").write_text("print(1)\n", encoding="utf-8")
    assert detect_state(local) == "LocalCodeNoGit"
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    assert detect_state(repo) == "GitRepo"
    assert project_root(empty) == empty.resolve()
    with pytest.raises(WorkflowError, match="not an existing directory"):
        project_root(tmp_path / "missing")
