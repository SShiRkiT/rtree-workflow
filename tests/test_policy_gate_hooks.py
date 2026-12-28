"""Integration tests for the portable hooks and policy gate."""

from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path

import pytest

from rtree_workflow import engine, policy_gate
from helpers import commit_all, git_text, run_git, write_file

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOKS = REPO_ROOT / "templates/git/hooks"


def test_hook_templates_are_portable_posix_scripts() -> None:
    for name in ("pre-push", "pre-merge-commit"):
        raw = (HOOKS / name).read_bytes()
        assert b"\r\n" not in raw
        text = raw.decode("utf-8")
        assert text.startswith("#!/bin/sh\n")
        assert "PYTHONSAFEPATH=1\nexport PYTHONSAFEPATH" in text
        assert "git config --local --get rtree.python" in text
        assert '"$py" -X utf8 -c "import rtree_workflow.policy_gate"' in text
        assert '"$candidate" -X utf8 -c "import rtree_workflow.policy_gate"' in text
        assert "python -I" not in text
        assert "for candidate in python3 python; do" in text
    pre_push = (HOOKS / "pre-push").read_text(encoding="utf-8")
    assert (
        'exec "$usable" -X utf8 -m rtree_workflow.policy_gate pre-push -- "$@"'
        in pre_push
    )
    pre_merge = (HOOKS / "pre-merge-commit").read_text(encoding="utf-8")
    assert (
        'exec "$usable" -X utf8 -m rtree_workflow.policy_gate pre-merge-commit'
        in pre_merge
    )


def test_setup_installs_canonical_hooks_and_records_python(
    clean_repo: Path,
) -> None:
    hooks_dir = clean_repo / ".git" / "hooks"
    for name in ("pre-push", "pre-merge-commit"):
        assert (hooks_dir / name).read_bytes() == (HOOKS / name).read_bytes()
    configured = git_text(clean_repo, "config", "--local", "--get", "rtree.python")
    assert Path(configured).resolve() == Path(sys.executable).resolve()


def test_setup_preserves_custom_hooks_and_updates_managed_hooks(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "hooks"
    repo.mkdir()
    assert engine.rtree_setup(repo)["ok"] is True
    hooks_dir = repo / ".git" / "hooks"
    custom = hooks_dir / "pre-push"
    custom_text = "#!/bin/sh\n# user custom hook\necho custom\n"
    custom.write_text(custom_text, encoding="utf-8", newline="\n")
    blocked = engine.rtree_setup(repo)
    assert blocked["ok"] is False
    assert "Hook content conflict" in blocked["error"]
    assert custom.read_text(encoding="utf-8") == custom_text

    previous = b"#!/bin/sh\n# previous managed rtree hook\n"
    custom.write_bytes(previous)
    manifest_path = repo / ".rtree" / ".manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["hooks_sha256"]["pre-push"] = hashlib.sha256(previous).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    refreshed = engine.rtree_setup(repo)
    assert refreshed["ok"] is True, refreshed
    assert refreshed["hooks"]["installed"] == ["pre-push"]
    assert custom.read_bytes() == (HOOKS / "pre-push").read_bytes()


def _gate(monkeypatch, capsys, argv: list[str], stdin_text: str) -> tuple[int, str]:
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_text))
    code = policy_gate.main(argv)
    return code, capsys.readouterr().err


def test_pre_push_private_bypass_public_block_and_clean_allow(
    published_repo: Path, monkeypatch, capsys
) -> None:
    root = published_repo
    monkeypatch.chdir(root)
    main_oid = git_text(root, "rev-parse", "main")
    workflow_oid = git_text(root, "rev-parse", "rtree-workflow")
    zeros = "0" * 40
    leak_line = (
        f"refs/heads/feat/demo {workflow_oid} refs/heads/feat/demo {zeros}\n"
    )
    internal_line = (
        f"refs/heads/rtree-workflow {workflow_oid} "
        f"refs/heads/rtree-workflow {zeros}\n"
    )
    clean_line = f"refs/heads/main {main_oid} refs/heads/main {zeros}\n"
    deletion_line = (
        f"(delete) {zeros} refs/heads/rtree-workflow {workflow_oid}\n"
    )

    run_git(root, "config", "--local", "--add", "rtree.privateBackupRemote", "origin")
    code, err = _gate(
        monkeypatch, capsys,
        ["pre-push", "origin", "https://example.invalid/x.git"],
        leak_line + internal_line,
    )
    assert code == 0 and err == ""

    run_git(root, "config", "--local", "--unset-all", "rtree.privateBackupRemote")

    code, err = _gate(
        monkeypatch, capsys,
        ["pre-push", "public", "https://github.invalid/x.git"], leak_line,
    )
    assert code == 1
    assert "Push blocked:" in err
    assert "git config --local --add rtree.privateBackupRemote public" in err
    assert "rtree publish && rtree push public" in err



def test_pre_merge_commit_blocks_workflow_and_allows_clean_hotfix(
    published_repo: Path, monkeypatch, capsys
) -> None:
    root = published_repo
    main_oid = git_text(root, "rev-parse", "main")
    workflow_oid = git_text(root, "rev-parse", "rtree-workflow")
    run_git(root, "checkout", "-q", "main")
    monkeypatch.chdir(root)
    merge_head = root / ".git" / "MERGE_HEAD"
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))

    merge_head.write_text(workflow_oid + "\n", encoding="utf-8")
    try:
        trunk_code = policy_gate.main(["pre-merge-commit"])
    finally:
        merge_head.unlink()
    trunk_err = capsys.readouterr().err
    assert trunk_code == 1
    assert "Merge blocked" in trunk_err
    assert "development trunk 'rtree-workflow'" in trunk_err


def test_policy_gate_cli_exposes_only_the_two_hooks(capsys) -> None:
    assert not hasattr(policy_gate, "_ci")
    with pytest.raises(SystemExit) as excinfo:
        policy_gate.main(["--help"])
    assert excinfo.value.code == 0
    help_text = capsys.readouterr().out
    assert "pre-push" in help_text and "pre-merge-commit" in help_text
    assert "ci" not in help_text.lower().split()
    with pytest.raises(SystemExit) as excinfo:
        policy_gate.main(["ci"])
    assert excinfo.value.code == 2
    assert "invalid choice" in capsys.readouterr().err
