"""Integration tests for clean publish, --merge-pr, messages, and safe push."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from rtree_workflow import cli, engine
from rtree_workflow.models import RTREE_BLOCK_BEGIN, RTREE_BLOCK_END
from helpers import commit_all, git_text, run_cli, run_git, write_file

STRUCTURED_MSG = (
    "feat(core): add release artifact\n\n"
    "- ship clean tree\n- keep branch state milestone notes private"
)


def _edit_manifest(root: Path, mutate) -> dict:
    path = root / ".rtree" / ".manifest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    return data


def _commit_parents(root: Path, oid: str) -> list[str]:
    return git_text(root, "rev-list", "--parents", "-n", "1", oid).split()[1:]


def _make_external_pr(
    root: Path, branch: str, filename: str, body: str,
) -> str:
    # Create PR commit via plumbing (3 git calls instead of 8) and keep HEAD on workflow.
    base_tree = git_text(root, "rev-parse", "main^{tree}")
    blob = git_text(root, "hash-object", "-w", "--stdin", input_text=body)
    tree = git_text(
        root, "mktree",
        input_text=f"100644 blob {blob}\t{filename}\n",
    )
    base_commit = git_text(root, "rev-parse", "main")
    oid = git_text(
        root, "commit-tree", tree, "-p", base_commit,
        "-m", f"feat: external {filename}",
    )
    run_git(root, "update-ref", f"refs/heads/{branch}", oid)
    return oid


def _init_bare(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    run_git(path.parent, "init", "--bare", "-q", str(path))


def test_fresh_setup_dry_run_publish_and_stripping(tmp_path: Path) -> None:
    """Dry-run keeps refs unchanged; real publish strips metadata cleanly."""
    root = tmp_path / "fresh"
    root.mkdir()
    assert engine.rtree_setup(root, lang="zh", no_hooks=True)["ok"] is True
    agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    write_file(root, "AGENTS.md", "# Team Guide\n\nKeep my custom rules.\n\n" + agents)
    write_file(root, "src/app.py", "VALUE = 42\n")
    write_file(root, "docs/secret/key.md", "internal key\n")
    _edit_manifest(
        root,
        lambda m: m["publish_policy"].update(deny_paths=["docs/secret/**"]),
    )
    commit_all(root, "chore: initial workflow setup")

    main_before = git_text(root, "rev-parse", "main")
    dry = engine.rtree_publish(root, dry_run=True)
    assert dry["ok"] is True and dry["dry_run"] is True and dry["changed"] is True
    assert git_text(root, "rev-parse", "main") == main_before
    assert dry["audit"]["excluded_paths"] == ["docs/secret/key.md"]

    published = engine.rtree_publish(root, message=STRUCTURED_MSG)
    assert published["ok"] is True, published
    assert published["message_warnings"] == []
    assert published["audit"]["excluded_paths"] == ["docs/secret/key.md"]
    assert published["audit"]["violations"] == []
    files = git_text(root, "ls-tree", "-r", "--name-only", "main").splitlines()
    assert ".rtree/.manifest.json" not in files
    assert "src/app.py" in files
    assert "docs/secret/key.md" not in files
    assert "AGENTS.md" in files
    public_agents = git_text(root, "show", "main:AGENTS.md")
    assert "Keep my custom rules." in public_agents
    assert RTREE_BLOCK_BEGIN not in public_agents
    assert RTREE_BLOCK_END not in public_agents
    assert published["publish_commit"] == git_text(root, "rev-parse", "main")


def test_publish_clean_tree_reports_publish_auto_push(
    published_repo: Path,
) -> None:
    """publish_clean_tree exposes manifest publish_auto_push on all paths."""
    default_dry = engine.rtree_publish(published_repo, dry_run=True)
    assert default_dry["ok"] is True and default_dry["publish_auto_push"] is False
    unchanged = engine.rtree_publish(
        published_repo, message=STRUCTURED_MSG, dry_run=True,
    )
    assert unchanged["ok"] is True
    assert unchanged["changed"] is False
    assert unchanged["publish_auto_push"] is False

    def enable(data: dict) -> None:
        data["publish_auto_push"] = True

    _edit_manifest(published_repo, enable)
    commit_all(published_repo, "chore: enable auto push")
    write_file(published_repo, "src/auto.py", "AUTO = True\n")
    commit_all(published_repo, "feat: auto push flag")
    dry_enabled = engine.rtree_publish(published_repo, dry_run=True)
    assert dry_enabled["ok"] is True and dry_enabled["publish_auto_push"] is True
    real_enabled = engine.rtree_publish(published_repo, message=STRUCTURED_MSG)
    assert real_enabled["ok"] is True
    assert real_enabled["publish_auto_push"] is True


def test_publish_requires_message_and_rejects_public_dead_links(
    published_repo: Path,
) -> None:
    """Formal publish needs a non-empty message and no public dead links."""
    missing = engine.rtree_publish(published_repo)
    assert missing["ok"] is False and "message" in missing["error"].lower()
    empty = engine.rtree_publish(published_repo, message="   \n  ")
    assert empty["ok"] is False

    write_file(published_repo, "README.md", "[missing](docs/missing.md)\n")
    commit_all(published_repo, "docs: add broken link")
    blocked = engine.rtree_publish(
        published_repo, message="docs: broken link",
    )
    assert blocked["ok"] is False
    assert "Publish admission failed" in blocked["error"]
    assert any(
        v["rule"] == "public_dead_link"
        for v in blocked["audit"]["violations"]
    )


def test_publish_dry_run_via_cli_reports_excluded_paths(
    published_repo: Path, capsys,
) -> None:
    """CLI dry-run reports excluded paths via --json and exits 0."""
    write_file(published_repo, "docs/internal/plan.md", "# Plan\n")
    _edit_manifest(
        published_repo,
        lambda m: m["publish_policy"].update(deny_paths=["docs/internal/**"]),
    )
    commit_all(published_repo, "docs: internal plan")
    assert cli.main(["publish", str(published_repo), "--dry-run"]) == 0
    assert "rtree publish: ok" in capsys.readouterr().out
    assert cli.main(["publish", str(published_repo), "--dry-run", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["audit"]["excluded_paths"] == ["docs/internal/plan.md"]


@pytest.mark.parametrize("strategy", ["cherry-pick", "squash", "merge"])
def test_merge_pr_single_across_integration_strategies(
    published_repo: Path, strategy: str,
) -> None:
    """Each Path A integration mode yields parents=[previous, pr_oid]."""
    root = published_repo
    pr_oid = _make_external_pr(root, f"pr-{strategy}", f"{strategy}.py", "X = 1\n")
    run_git(root, "checkout", "-q", "rtree-workflow")
    if strategy == "cherry-pick":
        run_git(root, "cherry-pick", pr_oid)
    elif strategy == "squash":
        run_git(root, "merge", "--squash", pr_oid)
        commit_all(root, f"feat: squash {strategy}")
    else:
        run_git(root, "merge", "--no-ff", "-m", "merge pr", pr_oid)

    previous = git_text(root, "rev-parse", "main")
    result = engine.rtree_publish(
        root, message=STRUCTURED_MSG, merge_prs=[pr_oid],
    )
    assert result["ok"] is True, result
    assert result["parents"] == [previous, pr_oid]
    assert result["merged_prs"] == [pr_oid]
    assert result["merged_pr"] == pr_oid
    commit_oid = result["publish_commit"]
    assert _commit_parents(root, commit_oid) == [previous, pr_oid]
    assert result["audit"]["violations"] == []
    files = git_text(root, "ls-tree", "-r", "--name-only", commit_oid).splitlines()
    assert f"{strategy}.py" in files
    assert all(not f.startswith(".rtree") for f in files)


def test_merge_pr_octopus_multiple_parents(published_repo: Path) -> None:
    """Repeated --merge-pr produces native Octopus parent list via CLI."""
    root = published_repo
    pr1 = _make_external_pr(root, "pr-1", "one.py", "ONE = 1\n")
    pr2 = _make_external_pr(root, "pr-2", "two.py", "TWO = 2\n")
    # Integrate both PR blobs into workflow tree via update-index only.
    pr1_blob1 = git_text(root, "rev-parse", f"{pr1}:one.py")
    run_git(
        root, "update-index", "--add", "--cacheinfo",
        f"100644,{pr1_blob1},one.py",
    )
    tree2_blob1 = git_text(root, "rev-parse", f"{pr2}:two.py")
    run_git(
        root, "update-index", "--add", "--cacheinfo",
        f"100644,{tree2_blob1},two.py",
    )
    merged_tree = git_text(root, "write-tree")
    parent_head = git_text(root, "rev-parse", "rtree-workflow")
    merged_commit = git_text(
        root, "commit-tree", merged_tree, "-p", parent_head,
        "-m", "feat: integrate pr-1 and pr-2",
    )
    run_git(root, "update-ref", "refs/heads/rtree-workflow", merged_commit, parent_head)
    run_git(root, "reset", "--hard", "-q", "HEAD")
    previous = git_text(root, "rev-parse", "main")
    completed = run_cli([
        "publish", str(root), "--json", "-m", "feat: octopus",
        "-m", "- integrate pr1 and pr2",
        "--merge-pr", "pr-1", "--merge-pr", "pr-2",
    ])
    assert completed.returncode == 0, completed.stderr.decode()
    result = json.loads(completed.stdout.decode("utf-8"))
    assert result["ok"] is True
    assert result["parents"] == [previous, pr1, pr2]
    assert result["merged_prs"] == [pr1, pr2]
    assert result["merged_pr"] is None
    assert _commit_parents(root, result["publish_commit"]) == [previous, pr1, pr2]
    assert set(result["audit"]["paths"]) >= {"one.py", "two.py"}


def test_merge_pr_rejections(published_repo: Path) -> None:
    """Reject workflow ancestors, already-merged previous, and dirty PRs."""
    root = published_repo
    on_workflow = engine.rtree_publish(
        root, message="x\n\ny", merge_pr="rtree-workflow",
    )
    assert on_workflow["ok"] is False and "is on rtree-workflow" in on_workflow["error"]

    repeat = engine.rtree_publish(root, message="x\n\ny", merge_pr="main")
    assert repeat["ok"] is False and "already on publish branch" in repeat["error"]

    # Dirty PR adding .rtree/ on a branch rooted at previous publish commit.
    base_tree = git_text(root, "rev-parse", "main^{tree}")
    leak_blob = git_text(root, "hash-object", "-w", "--stdin", input_text="leak\n")
    dirty_tree = git_text(
        root, "mktree",
        input_text=f"100644 blob {leak_blob}\t.rtree_leak\n",
    )
    dirty_oid = git_text(
        root, "commit-tree", dirty_tree, "-p", git_text(root, "rev-parse", "main"),
        "-m", "chore: leak",
    )
    # Build a tree containing .rtree/ dir entry via mktree.
    sub_tree = git_text(root, "mktree", input_text=f"100644 blob {leak_blob}\tleak.md\n")
    root_tree = git_text(
        root, "mktree",
        input_text=f"040000 tree {sub_tree}\t.rtree\n",
    )
    dirty_oid = git_text(
        root, "commit-tree", root_tree, "-p", git_text(root, "rev-parse", "main"),
        "-m", "chore: leak rtree",
    )
    dirty = engine.rtree_publish(root, message="x\n\ny", merge_pr=dirty_oid)
    assert dirty["ok"] is False
    assert "contains workflow metadata commits" in dirty["error"]

    agents_text = f"Hello\n{RTREE_BLOCK_BEGIN}\nleak\n{RTREE_BLOCK_END}\n"
    agents_blob = git_text(root, "hash-object", "-w", "--stdin", input_text=agents_text)
    agents_tree = git_text(
        root, "mktree",
        input_text=f"100644 blob {agents_blob}\tAGENTS.md\n",
    )
    agents_oid = git_text(
        root, "commit-tree", agents_tree, "-p", git_text(root, "rev-parse", "main"),
        "-m", "docs: add managed agents block",
    )
    agents_res = engine.rtree_publish(
        root, message="x\n\ny", merge_pr=agents_oid,
    )
    assert agents_res["ok"] is False
    assert "contains workflow metadata commits" in agents_res["error"]
    assert base_tree


def test_publish_warns_when_origin_tracking_is_ahead(
    published_repo: Path, tmp_path: Path,
) -> None:
    """A remote-tracking branch with extra commits triggers overwrite warning."""
    root = published_repo
    bare = tmp_path / "origin.git"
    _init_bare(bare)
    run_git(root, "remote", "add", "origin", str(bare))
    assert engine.rtree_push(root, "origin")["ok"] is True
    run_git(root, "fetch", "-q", "origin")

    main_tip = git_text(root, "rev-parse", "origin/main")
    blob = git_text(root, "hash-object", "-w", "--stdin", input_text="web merge\n")
    base_tree = git_text(root, "rev-parse", f"{main_tip}^{{tree}}")
    entries = git_text(root, "ls-tree", main_tip).splitlines() + [
        f"100644 blob {blob}\tweb.md",
    ]
    new_tree = git_text(root, "mktree", input_text="\n".join(entries) + "\n")
    assert base_tree
    web_commit = git_text(
        root, "commit-tree", new_tree, "-p", main_tip, "-m", "Merge PR via web",
    )
    run_git(root, "update-ref", "refs/remotes/origin/main", web_commit)

    result = engine.rtree_publish(root, dry_run=True)
    assert result["ok"] is True
    assert any("origin/main has commits not in local main" in w for w in result["warnings"])


def test_publish_messages_validation_and_pending_commits(
    published_repo: Path, tmp_path: Path, monkeypatch, capsys,
) -> None:
    """Only single-line gets 1 warning; multi-line gets 0; pending filters noise."""
    root = published_repo
    first_source = git_text(root, "rev-parse", "rtree-workflow")

    single = engine.rtree_publish(
        root, message="feat: single subject with branch state milestone", dry_run=True,
    )
    assert single["ok"] is True and len(single["message_warnings"]) == 1

    multi = engine.rtree_publish(
        root,
        message="fix: branch and state regression\n\n- milestone note\n- state sync",
        dry_run=True,
    )
    assert multi["message_warnings"] == []
    assert f"Rtree-Source: {first_source}" in multi["message"]

    msg_file = write_file(tmp_path, "msg.txt", "feat: from file\n\n- bullet\n")
    mutex = run_cli([
        "publish", str(root), "-m", "a", "-F", str(msg_file),
    ])
    assert mutex.returncode == 2

    from rtree_workflow import cli as _cli
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("feat: stdin\n\n- branch\n- state\n"))
    assert _cli.main(["publish", str(root), "--dry-run", "--json", "-F", str(msg_file)]) == 0
    assert json.loads(capsys.readouterr().out)["message_warnings"] == []
    assert _cli.main(["publish", str(root), "--dry-run", "--json", "-F", "-"]) == 0
    assert json.loads(capsys.readouterr().out)["message_warnings"] == []

    # Pending commits built via a single fast-import stream.
    def _fast_commit(files: dict[str, str], message: str, parent_mark: int | None) -> str:
        nonlocal stream_parts, mark_counter
        mark = mark_counter
        mark_counter += 1
        parts = [
            f"commit refs/heads/pchain-{mark}\nmark :{mark}\n"
            "committer Rtree Test <tests@localhost> 1700000000 +0000\n"
            f"data {len(message.encode('utf-8'))}\n{message}\n"
        ]
        if parent_mark is not None:
            parts.append(f"from :{parent_mark}\n")
        else:
            parts.append(f"from {first_source}\n")
        for rel, content in files.items():
            data = content.encode("utf-8")
            parts.append(f"M 100644 inline {rel}\ndata {len(data)}\n{content}\n")
        stream_parts.append("".join(parts))
        return f":{mark}"

    stream_parts: list[str] = []
    mark_counter = 100
    base_mark = _fast_commit({}, "base anchor", None)
    m1 = _fast_commit({".rtree/STATE.md": "updated state\n"}, "chore: state only", int(base_mark[1:]))
    agents_clean = git_text(root, "show", f"{first_source}:AGENTS.md")
    managed_only = agents_clean.replace("Do NOT load", "Managed tweak Do NOT load", 1)
    m2 = _fast_commit({"AGENTS.md": managed_only + "\n"}, "docs: tweak managed block", int(m1[1:]))
    m3 = _fast_commit({"src/real.py": "REAL = True\n"}, "feat: real code", int(m2[1:]))
    m4 = _fast_commit({"AGENTS.md": "# User prose changed\n\n" + managed_only + "\n"}, "docs: change user prose", int(m3[1:]))
    m5 = _fast_commit(
        {".rtree/STATE.md": "state plus code\n", "src/more.py": "MORE = 1\n"},
        "feat: state and code", int(m4[1:]),
    )
    # Delete .rtree/STATE.md override from branch after m5 not needed; reset branch tip to m5.
    proc = subprocess.run(
        ["git", "-C", str(root), "fast-import", "--quiet"],
        input=("".join(stream_parts) + "done\n").encode("utf-8"),
        capture_output=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr.decode()
    tip = git_text(root, "rev-parse", f"refs/heads/pchain-{m5[1:]}")
    run_git(root, "update-ref", "refs/heads/rtree-workflow", tip)
    run_git(root, "reset", "--hard", "-q", "HEAD")

    pending_result = engine.rtree_publish(root, dry_run=True)
    assert pending_result["ok"] is True, pending_result
    oids = [item["oid"] for item in pending_result["pending_commits"]]
    sha_of = lambda m: git_text(root, "rev-parse", f"refs/heads/pchain-{m[1:]}")
    assert sha_of(m1) not in oids
    assert sha_of(m2) not in oids
    assert sha_of(m3) in oids
    assert sha_of(m4) in oids
    assert sha_of(m5) in oids


def test_safe_push_remote_branch_version_tag_and_guards(
    published_repo: Path, tmp_path: Path,
) -> None:
    """Push only publish_remote_branch and requested tag, never force/tags."""
    root = published_repo
    _edit_manifest(root, lambda m: m.update(publish_remote_branch="public-main"))
    write_file(root, "CHANGELOG.md", "# Changelog\n\n## v4.0.0\n")
    commit_all(root, "chore: remote branch and changelog")
    versioned = engine.rtree_publish(
        root, message="chore(release): v4.0.0\n\n- release v4.0.0", version="v4.0.0",
    )
    assert versioned["ok"] is True, versioned

    bare = tmp_path / "bare.git"
    _init_bare(bare)
    run_git(root, "remote", "add", "origin", str(bare))
    run_git(root, "branch", "other-local", "rtree-workflow")
    run_git(root, "tag", "v9.9.9", "main")

    dry = engine.rtree_push(root, "origin", version="v4.0.0", dry_run=True)
    assert dry["ok"] is True and dry["pushed"] is False, dry
    assert dry["remote_branch"] == "public-main"
    assert dry["refspecs"] == [
        "refs/heads/main:refs/heads/public-main",
        "refs/tags/v4.0.0:refs/tags/v4.0.0",
    ]

    pushed = engine.rtree_push(root, "origin", version="v4.0.0")
    assert pushed["ok"] is True and pushed["pushed"] is True
    remote_refs = git_text(bare, "for-each-ref", "--format=%(refname)").splitlines()
    assert sorted(remote_refs) == [
        "refs/heads/public-main", "refs/tags/v4.0.0",
    ]

    _edit_manifest(root, lambda m: m.pop("publish_remote_branch", None))
    commit_all(root, "chore: drop remote branch override")
    default_target = engine.rtree_push(root, "origin", dry_run=True)
    assert default_target["ok"] is True
    assert default_target["remote_branch"] == "main"
    assert default_target["refspecs"] == ["refs/heads/main:refs/heads/main"]

    workflow_oid = git_text(root, "rev-parse", "rtree-workflow")
    run_git(root, "update-ref", "refs/heads/main", workflow_oid)
    leaked = engine.rtree_push(root, "origin", dry_run=True)
    assert leaked["ok"] is False and "is an ancestor" in leaked["error"]

    run_git(root, "update-ref", "refs/heads/main", versioned["publish_commit"])
    missing_tag = engine.rtree_push(root, "origin", version="v8.8.8")
    assert missing_tag["ok"] is False and "does not exist" in missing_tag["error"]


def test_safe_push_audits_only_new_commits_not_old_remote_history(
    published_repo: Path, tmp_path: Path,
) -> None:
    """Old commits already on the remote never block subsequent clean pushes."""
    root = published_repo
    bare = tmp_path / "remote.git"
    _init_bare(bare)
    run_git(root, "remote", "add", "origin", str(bare))
    assert engine.rtree_push(root, "origin")["ok"] is True

    # Push an old commit containing .rtree/ to remote (bypassing hook via --no-verify).
    blob = git_text(root, "hash-object", "-w", "--stdin", input_text="old\n")
    sub_tree = git_text(root, "mktree", input_text=f"100644 blob {blob}\tSTATE.md\n")
    dirty_tree = git_text(
        root, "mktree", input_text=f"040000 tree {sub_tree}\t.rtree\n",
    )
    old_remote = git_text(
        root, "commit-tree", dirty_tree, "-m", "chore: old metadata commit",
    )
    run_git(root, "push", "-q", "--no-verify", "origin", f"{old_remote}:refs/heads/legacy")
    run_git(root, "fetch", "-q", "origin")

    prev_main = git_text(root, "rev-parse", "main")
    pub_tree = git_text(root, "rev-parse", f"{prev_main}^{{tree}}")
    clean_commit = git_text(
        root, "commit-tree", pub_tree, "-p", prev_main, "-m", "chore: clean commit",
    )
    run_git(root, "update-ref", "refs/heads/main", clean_commit, prev_main)
    # Audit of new commits (relative to origin/main) contains no metadata even though
    # remote refs contain old_remote.
    res = engine.rtree_push(root, "origin", dry_run=True)
    assert res["ok"] is True, res
