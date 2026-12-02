"""Verify M07 archive identity gates without depending on the archive creator."""

import json
from pathlib import Path

import pytest

from rtree_workflow.git_ops import archive_branch, init_v2_repo, publish_clean_tree
from rtree_workflow.models import GIT_MODEL_V2, MANIFEST_PATH

from test_m05_gate import audit_repo, check, commit, git, manifest


MARKER = json.dumps({
    "kind": "rtree.branch-archive",
    "schema_version": 1,
    "status": "abandoned",
})
ARCHIVE_REF = "refs/tags/archive/abandoned/feat/retired"


def archive_tags(repo: Path, target: str = "HEAD") -> dict[str, str]:
    """Create the agreed object marker and aliases, without importing M07 core."""
    git(repo, "tag", "-am", MARKER, "archive/abandoned/feat/retired", target)
    oid = git(repo, "rev-parse", ARCHIVE_REF)
    git(repo, "update-ref", "refs/tags/v-alias", oid)
    git(repo, "tag", "-am", "Ordinary wrapper", "v-nested", oid)
    return {
        "short": "archive/abandoned/feat/retired",
        "full": ARCHIVE_REF,
        "alias": "refs/tags/v-alias",
        "raw": oid,
        "nested": "refs/tags/v-nested",
        "peeled_alias": "refs/tags/v-alias^{commit}",
    }


@pytest.mark.parametrize("ref_name", [
    "refs/tags/archive/merged",
    "refs/tags/archive/abandoned/feat/retired",
    "refs/tags/release-base/v1",
    "refs/archive/legacy",
])
def test_ci_rejects_internal_event_ref_on_clean_baseline(audit_repo, ref_name):
    head = git(audit_repo, "rev-parse", "HEAD")
    result = check(
        audit_repo, head, policy=manifest(history_baseline=head),
        ref_name=ref_name,
    )
    assert result.returncode == 1
    assert "目标引用" in result.stderr
    assert "内部归档或发布基线引用" in result.stderr
    assert "路径违反" not in result.stderr


@pytest.mark.parametrize("tag", ["alias", "raw", "nested"])
@pytest.mark.parametrize("ref_name", [None, "refs/tags/v1"])
def test_ci_rejects_archive_objects_without_private_refs(
    audit_repo, tag, ref_name,
):
    head = git(audit_repo, "rev-parse", "HEAD")
    tags = archive_tags(audit_repo)
    candidate = git(audit_repo, "rev-parse", tags[tag])
    git(audit_repo, "update-ref", "-d", ARCHIVE_REF)
    result = check(
        audit_repo, candidate, policy=manifest(history_baseline=head),
        ref_name=ref_name,
    )
    assert result.returncode == 1
    assert "废弃归档附注对象" in result.stderr
    assert "路径违反" not in result.stderr


@pytest.mark.parametrize("ref_name", [None, "refs/tags/v1"])
def test_ci_keeps_ordinary_tags_and_legacy_call_compatible(audit_repo, ref_name):
    head = git(audit_repo, "rev-parse", "HEAD")
    git(audit_repo, "tag", "archive/legacy", head)
    git(audit_repo, "tag", "-am", "Ordinary release", "v1", head)
    tag = git(audit_repo, "rev-parse", "refs/tags/v1")
    result = check(audit_repo, tag, policy=manifest(), ref_name=ref_name)
    assert result.returncode == 0, result.stderr


def test_ci_ordinary_tag_still_audits_removed_history(audit_repo):
    dirty = commit(audit_repo, "private/internal.md")
    git(audit_repo, "rm", "private/internal.md")
    git(audit_repo, "commit", "-m", "Remove private path")
    git(audit_repo, "tag", "-am", "Ordinary release", "v1")
    tag = git(audit_repo, "rev-parse", "refs/tags/v1")
    result = check(
        audit_repo, tag, policy=manifest(deny_paths=["private/**"]),
        ref_name="refs/tags/v1",
    )
    assert result.returncode == 1
    assert dirty in result.stderr
    assert "private/internal.md" in result.stderr


def test_ci_example_audits_raw_tag_and_passes_event_ref():
    example = (
        Path(__file__).resolve().parents[1]
        / "examples/ci/github-public-policy.yml"
    ).read_text(encoding="utf-8")
    assert '--ref-name "$GITHUB_REF"' in example
    assert 'AFTER="$tag_oid"' in example
    binding = example.index('if [[ "$event_after" != "$tag_oid" ]]')
    assert example.index('tag_oid=$(git ') < binding
    assert binding < example.index('AFTER="$tag_oid"')
    assert example.index('AFTER="$tag_oid"') < example.index(' ci --repo ')
    assert 'tag_tip=$(git ' not in example
    assert 'ref: ${{ vars.RTREE_AUDITOR_COMMIT }}' in example
    assert 'RTREE_PUBLISH_POLICY_JSON: ${{ secrets.' in example
    assert 'refs/tags/archive/' not in example


@pytest.fixture
def publish_repo(audit_repo):
    initialized = init_v2_repo(audit_repo)
    assert initialized["ok"], initialized
    git(audit_repo, "switch", "rtree-workflow")
    policy = json.loads(manifest())
    policy["git_model"] = GIT_MODEL_V2
    commit(audit_repo, MANIFEST_PATH, json.dumps(policy))
    return audit_repo


@pytest.mark.parametrize("parameter", ["source", "upstream_commit"])
@pytest.mark.parametrize("tag", [
    "short", "full", "alias", "raw", "nested", "peeled_alias",
])
def test_publish_rejects_archive_inputs_before_commit_peeling(
    publish_repo, parameter, tag,
):
    tags = archive_tags(publish_repo, "main")
    before = git(publish_repo, "show-ref")
    result = publish_clean_tree(
        publish_repo, dry_run=True, **{parameter: tags[tag]},
    )
    assert not result["ok"], result
    assert "废弃归档" in result["error"]
    assert result["publish_commit"] is None
    assert result["audit"]["violations"] == []
    assert git(publish_repo, "show-ref") == before


@pytest.mark.parametrize("parameter", ["source", "upstream_commit"])
def test_publish_marker_alias_still_rejected_after_internal_ref_removed(
    publish_repo, parameter,
):
    tags = archive_tags(publish_repo, "main")
    git(publish_repo, "update-ref", "-d", ARCHIVE_REF)
    result = publish_clean_tree(
        publish_repo, dry_run=True, **{parameter: tags["nested"]},
    )
    assert not result["ok"], result
    assert "废弃归档附注对象" in result["error"]


@pytest.mark.parametrize("parameter", ["source", "upstream_commit"])
def test_publish_rejects_abandoned_ref_without_marker(publish_repo, parameter):
    git(publish_repo, "update-ref", ARCHIVE_REF, "main")
    result = publish_clean_tree(
        publish_repo, dry_run=True, **{parameter: ARCHIVE_REF},
    )
    assert not result["ok"], result
    assert "废弃归档引用" in result["error"]


def test_publish_allows_reaccepted_commit_and_ordinary_historical_version(
    publish_repo,
):
    archive_tags(publish_repo, "main")
    commit_oid = git(publish_repo, "rev-parse", "main")
    git(publish_repo, "tag", "-am", "Prior release", "v-old", commit_oid)
    for source in (commit_oid, "refs/tags/v-old"):
        result = publish_clean_tree(
            publish_repo, source=source, upstream_commit=source, dry_run=True,
        )
        assert result["ok"], result
        assert result["source_commit"] == commit_oid


@pytest.mark.parametrize("gate", ["branch_tip", "workflow_ancestor", "accepted"])
def test_merged_archive_keeps_both_ancestor_gates(publish_repo, gate):
    base = git(publish_repo, "rev-parse", "main")
    workflow = git(publish_repo, "rev-parse", "rtree-workflow")
    tree = git(publish_repo, "rev-parse", "main^{tree}")
    outside = git(publish_repo, "commit-tree", tree, "-p", base, "-m", "Outside")
    branch_tip = outside if gate == "branch_tip" else base
    merge = outside if gate == "workflow_ancestor" else workflow
    git(publish_repo, "branch", "feat/legacy", branch_tip)
    result = archive_branch(
        publish_repo, branch="feat/legacy", merge_commit=merge, confirmed=True,
    )
    if gate == "branch_tip":
        assert not result["ok"]
        assert "合并提交不包含待归档分支尖端" in result["error"]
    elif gate == "workflow_ancestor":
        assert not result["ok"]
        assert "合并提交不在 rtree-workflow 历史上" in result["error"]
    else:
        assert result["ok"], result
        published = publish_clean_tree(
            publish_repo, source="archive/feat/legacy", dry_run=True,
        )
        assert published["ok"], published
        assert published["source_commit"] == workflow
