"""M06 存量公开历史基线策略验收。"""

import json
from pathlib import Path

import pytest

from rtree_workflow import policy
from rtree_workflow.history_policy import checked_history_baseline
from rtree_workflow.models import WorkflowError

_REPO = Path(__file__).resolve().parents[1]
_BASELINE = "A" * 40
_TIP = "b" * 40


def _manifest(history_baseline: object = None, *, include: bool = False) -> dict:
    sections = policy.default_sections()
    if include:
        sections["publish_policy"]["history_baseline"] = history_baseline
    return {"template_version": policy.POLICY_TEMPLATE_VERSION, **sections}


def _object_types(baseline: str = _BASELINE, tip: str = _TIP) -> dict[str, str]:
    return {baseline.lower(): "commit", tip.lower(): "commit"}


def _checked(
    manifest: dict,
    *,
    tip: str | None = _TIP,
    types: dict[str, str] | None = None,
    ancestor: object = True,
) -> str | None:
    object_types = types or _object_types()
    return checked_history_baseline(
        manifest,
        tip,
        object_type=lambda oid: object_types.get(oid),
        is_ancestor=lambda _ancestor, _tip: ancestor,
    )


def test_missing_history_baseline_is_backward_compatible() -> None:
    manifest = _manifest()

    assert _checked(manifest) is None


def test_uppercase_baseline_is_returned_as_lowercase() -> None:
    assert _checked(_manifest(_BASELINE, include=True)) == _BASELINE.lower()


@pytest.mark.parametrize(
    "value",
    [None, "", "a" * 39, "a" * 41, "a" * 40 + "\n", "refs/heads/main"],
)
def test_manifest_rejects_non_full_history_baseline(value: object) -> None:
    with pytest.raises(WorkflowError, match="40 位"):
        policy.validate_manifest(_manifest(value, include=True))


def test_checked_rejects_tip_none_and_non_commit_objects() -> None:
    with pytest.raises(WorkflowError, match="tip"):
        _checked(_manifest(_BASELINE, include=True), tip=None)

    for object_name in ("tree", "blob", "tag", None):
        types = _object_types()
        types[_BASELINE.lower()] = object_name
        with pytest.raises(WorkflowError, match="commit"):
            _checked(_manifest(_BASELINE, include=True), types=types)

    types = _object_types()
    types[_TIP.lower()] = "tree"
    with pytest.raises(WorkflowError, match="tip"):
        _checked(_manifest(_BASELINE, include=True), types=types)


def test_checked_rejects_non_ancestor_and_callback_errors() -> None:
    manifest = _manifest(_BASELINE, include=True)
    with pytest.raises(WorkflowError, match="祖先"):
        _checked(manifest, ancestor=False)

    with pytest.raises(WorkflowError, match="对象类型"):
        checked_history_baseline(
            manifest,
            _TIP,
            object_type=lambda _oid: (_ for _ in ()).throw(RuntimeError("cat-file")),
            is_ancestor=lambda _ancestor, _tip: True,
        )

    with pytest.raises(WorkflowError, match="祖先关系"):
        checked_history_baseline(
            manifest,
            _TIP,
            object_type=lambda _oid: "commit",
            is_ancestor=lambda _ancestor, _tip: (_ for _ in ()).throw(
                RuntimeError("merge-base")
            ),
        )


def test_checked_rejects_non_boolean_ancestor_result() -> None:
    with pytest.raises(WorkflowError, match="祖先"):
        _checked(_manifest(_BASELINE, include=True), ancestor=1)


def test_historical_exemption_skips_only_project_path_rules() -> None:
    manifest = _manifest()
    manifest["publish_policy"]["deny_paths"] = ["docs/zh/**"]
    manifest["publish_policy"]["allow_paths"] = ["lib/**"]
    paths = ["docs/zh/old.md", "src/old.py", ".scratch/old.md"]

    normal = policy.audit_paths(manifest, paths)
    historical = policy.audit_paths(manifest, paths, historical_exemption=True)

    assert {item["rule"] for item in normal} == {"docs/zh/**", "allow_paths", ".scratch"}
    assert historical == [
        {
            "path": ".scratch/old.md",
            "rule": ".scratch",
            "reason": "根条目命中 workspace_hygiene.forbidden_root_entries：.scratch",
        }
    ]


def test_schema_declares_optional_full_baseline() -> None:
    schema_path = _REPO / "templates/policy/manifest-policy.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    history_schema = schema["properties"]["publish_policy"]["properties"][
        "history_baseline"
    ]

    assert "history_baseline" not in schema["properties"]["publish_policy"]["required"]
    assert history_schema["type"] == "string"
    assert history_schema["minLength"] == 40
    assert history_schema["maxLength"] == 40
    assert history_schema["pattern"] == "^[0-9A-Fa-f]{40}$"
