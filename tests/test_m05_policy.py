"""M05 发布策略与工作区卫生策略验收。"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from rtree_workflow import policy
from rtree_workflow.models import WorkflowError


def _manifest(**overrides: object) -> dict:
    sections = policy.default_sections()
    sections.update(overrides)
    return {"template_version": policy.POLICY_TEMPLATE_VERSION, **sections}


def second_manifest() -> dict:
    return _manifest()


def test_default_sections_are_independent_and_include_default_deny() -> None:
    first = policy.default_sections()
    second = policy.default_sections()

    first["publish_policy"]["deny_paths"].append("private/**")
    first["workspace_hygiene"]["registered_root_entries"].append(".worktrees")

    assert second["publish_policy"]["deny_paths"] == ["docs/zh/**", ".codegraph/**"]
    assert second["workspace_hygiene"]["registered_root_entries"] == []
    assert "docs/adr/0001.md" not in policy.audit_paths(second_manifest(), ["docs/adr/0001.md"])
    assert "lib/core.py" not in policy.audit_paths(second_manifest(), ["lib/core.py"])


_SCHEMA = (
    Path(__file__).resolve().parents[1]
    / "templates/policy/manifest-policy.schema.json"
)


def test_schema_covers_runtime_defaults_without_optional_validator() -> None:
    schema = json.loads(_SCHEMA.read_text(encoding="utf-8"))
    defaults = second_manifest()

    assert schema["properties"]["template_version"]["const"] == (
        policy.POLICY_TEMPLATE_VERSION
    )
    assert set(schema["required"]) == {
        "template_version", "publish_policy", "workspace_hygiene"
    }
    for section in ("publish_policy", "workspace_hygiene"):
        assert section in defaults
        assert set(schema["properties"][section]["required"]).issubset(
            defaults[section]
        )
    root_pattern = re.compile(schema["$defs"]["rootEntry"]["pattern"])
    for entry in defaults["workspace_hygiene"]["forbidden_root_entries"]:
        assert root_pattern.fullmatch(entry)
    assert root_pattern.fullmatch(".worktrees")
    assert not root_pattern.fullmatch(".")
    assert not root_pattern.fullmatch("..")

    policy.validate_manifest(defaults)
    assert policy.audit_paths(defaults, ["docs/zh/a.md"])[0]["rule"] == "docs/zh/**"


@pytest.mark.parametrize("manifest", [
    {},
    {"template_version": "2.0.0"},
    {"template_version": policy.POLICY_TEMPLATE_VERSION},
])
def test_validate_manifest_requires_current_sections(manifest: dict) -> None:
    with pytest.raises(WorkflowError, match="rtree_upgrade"):
        policy.validate_manifest(manifest)


def test_validate_manifest_rejects_weaker_hygiene_and_bad_globs() -> None:
    manifest = _manifest()
    manifest["workspace_hygiene"]["forbidden_root_entries"].remove(".scratch")
    with pytest.raises(WorkflowError, match="只能加严"):
        policy.validate_manifest(manifest)

    manifest = _manifest()
    manifest["publish_policy"]["deny_paths"] = ["/absolute/**"]
    with pytest.raises(WorkflowError, match="绝对路径"):
        policy.validate_manifest(manifest)

    manifest = _manifest()
    manifest["publish_policy"]["deny_paths"] = ["docs//zh/**"]
    with pytest.raises(WorkflowError, match="空段"):
        policy.validate_manifest(manifest)

    manifest = _manifest(publish_policy={"deny_paths": [], "allow_paths": []})
    policy.validate_manifest(manifest)
    assert policy.audit_paths(manifest, ["src/main.py"])[0]["rule"] == "allow_paths"

    manifest = _manifest(publish_policy={"deny_paths": [], "allow_paths": None})
    with pytest.raises(WorkflowError, match="不能为 null"):
        policy.validate_manifest(manifest)

    manifest = _manifest(publish_policy={"deny_paths": [], "unexpected": []})
    with pytest.raises(WorkflowError, match="未知字段"):
        policy.validate_manifest(manifest)


def test_codegraph_is_denied_even_when_project_policy_is_empty() -> None:
    manifest = _manifest(
        publish_policy={"deny_paths": [], "allow_paths": ["**"]},
    )
    violations = policy.audit_paths(
        manifest, [".codegraph/index.db", ".codegraph/cache/nodes.json"]
    )

    assert [(item["path"], item["rule"]) for item in violations] == [
        (".codegraph/index.db", ".codegraph/**"),
        (".codegraph/cache/nodes.json", ".codegraph/**"),
    ]


def test_audit_paths_uses_segment_globs_and_deny_precedence() -> None:
    manifest = _manifest(
        publish_policy={
            "deny_paths": ["docs/zh/**", "secrets/*"],
            "allow_paths": ["**/*.md", "secrets/public.txt"],
        }
    )

    violations = policy.audit_paths(
        manifest,
        [
            "docs/zh/guide.md",
            "docs/adr/0001.md",
            "docs/adr/deep/0002.md",
            "secrets/public.txt",
            "secrets/private.txt",
            "lib/core.py",
        ],
    )

    assert [(item["path"], item["rule"]) for item in violations] == [
        ("docs/zh/guide.md", "docs/zh/**"),
        ("secrets/public.txt", "secrets/*"),
        ("secrets/private.txt", "secrets/*"),
        ("lib/core.py", "allow_paths"),
    ]
    assert all(set(item) == {"path", "rule", "reason"} for item in violations)


@pytest.mark.parametrize("path", [
    "/tmp/file",
    "../file",
    "a/../file",
    "a\\b",
    "a//b",
    "",
])
def test_audit_paths_rejects_invalid_public_paths(path: str) -> None:
    with pytest.raises(WorkflowError):
        policy.audit_paths(second_manifest(), [path])


def test_scan_root_ignores_git_exemptions_and_gitignore(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("cache/\n", encoding="utf-8")
    (tmp_path / ".rtree").mkdir()
    (tmp_path / ".codegraph").mkdir()
    (tmp_path / ".scratch").mkdir()
    (tmp_path / ".ignored-runtime").mkdir()
    (tmp_path / "cache").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("pass\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "zh").mkdir()
    (tmp_path / "docs" / "zh" / "guide.md").write_text("x\n", encoding="utf-8")

    violations = policy.scan_root(tmp_path, second_manifest())
    paths_and_rules = {(item["path"], item["rule"]) for item in violations}

    assert (".scratch", ".scratch") in paths_and_rules
    assert (".ignored-runtime", "registered_root_entries") in paths_and_rules
    assert ("cache", "registered_root_entries") in paths_and_rules
    assert all(not item["path"].startswith(".git") for item in violations)
    assert all(not item["path"].startswith(".rtree") for item in violations)
    assert all(item["path"] != ".codegraph" for item in violations)
    assert all(item["path"] != "src/main.py" for item in violations)


@pytest.mark.skipif(shutil.which("git") is None, reason="需要 Git 可执行文件")
def test_scan_root_enforces_registration_for_staged_runtime_dirs(
    tmp_path: Path,
) -> None:
    runtime_dirs = (".cache", ".pytest_cache")
    paths = [f"{name}/entry.txt" for name in runtime_dirs]
    paths.append(".github/CI.md")
    for name in paths:
        path = tmp_path / name
        path.parent.mkdir()
        path.write_text("sample\n", encoding="utf-8")

    git = ["git", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "--quiet"], check=True, capture_output=True)
    subprocess.run(
        [*git, "add", "-f", "--", *paths], check=True, capture_output=True
    )
    tracked = subprocess.run(
        [*git, "ls-files", "--", *paths],
        check=True,
        capture_output=True,
        text=True,
    )
    assert set(tracked.stdout.splitlines()) == set(paths)

    manifest = second_manifest()
    violations = policy.scan_root(tmp_path, manifest)
    assert [(item["path"], item["rule"]) for item in violations] == [
        (name, "registered_root_entries") for name in runtime_dirs
    ]

    registered = manifest["workspace_hygiene"]["registered_root_entries"]
    registered.extend(runtime_dirs)
    assert policy.scan_root(tmp_path, manifest) == []

    registered.append(".scratch")
    with pytest.raises(WorkflowError, match="不能豁免硬禁根条目"):
        policy.scan_root(tmp_path, manifest)


def test_scan_root_skips_registered_isolation_container(tmp_path: Path) -> None:
    registered = second_manifest()
    registered["workspace_hygiene"]["registered_root_entries"] = [".worktrees"]
    (tmp_path / ".worktrees" / "suspicious" / ".scratch").mkdir(parents=True)
    (tmp_path / ".worktrees" / "suspicious" / ".scratch" / "data").write_text(
        "x", encoding="utf-8"
    )

    assert policy.scan_root(tmp_path, registered) == []


def test_scan_root_does_not_follow_symlinked_directory(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    (target / "nested.txt").write_text("x", encoding="utf-8")
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前平台无法创建目录符号链接")

    violations = policy.scan_root(tmp_path, second_manifest())
    assert all(item["path"] != "link/nested.txt" for item in violations)
