"""CLI entry, output modes, exit codes, and 4-tool MCP protocol tests."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from rtree_workflow import cli, mcp_server
from helpers import REPO_ROOT, git_text, run_cli, run_git


def test_cli_help_entry_points_and_removed_flags(capsys) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])
    assert excinfo.value.code == 0
    help_text = capsys.readouterr().out
    flat_help = " ".join(help_text.split())
    assert "rtree-workflow CLI" in help_text
    assert (
        "Exit codes: 0=ok, 1=failure, 2=confirmation or decision needed"
        in flat_help
    )
    for name in (
        "inspect", "setup", "validate", "publish", "push",
        "branch", "state", "install-skills", "mcp",
    ):
        assert name in help_text
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["validate", "--help"])
    assert excinfo.value.code == 0
    assert "--diff" not in capsys.readouterr().out
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["validate", "--diff"])
    assert excinfo.value.code == 2
    capsys.readouterr()
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["branch", "close", "--help"])
    assert excinfo.value.code == 0
    assert "--confirm-token" in capsys.readouterr().out
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["setup", "--converge-publish-branch"])
    assert excinfo.value.code == 2
    assert "--converge-publish-branch" in capsys.readouterr().err


def test_cli_json_human_output_and_exit_codes(
    clean_repo: Path, capsys
) -> None:
    repo = clean_repo
    code = cli.main(["state", "fold", str(repo), "--dry-run", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 0 and data["ok"] is True and data["dry_run"] is True
    assert data["changed"] is False and data["folded_stages"] == []

    code = cli.main(["state", "fold", str(repo), "--dry-run"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.splitlines()[0] == "OK  state fold"
    assert ".rtree/STATE.md" in out and "dry_run=True" in out
    assert not out.lstrip().startswith("{")

    code = cli.main(["--json", "state", "fold", str(repo), "--dry-run"])
    data = json.loads(capsys.readouterr().out)
    assert code == 0 and data["ok"] is True and data["dry_run"] is True

    code = cli.main(["publish", str(repo), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 1 and data["ok"] is False
    assert "non-empty commit message" in data["error"]

    code = cli.main([
        "branch", "close", str(repo), "--branch", "main",
        "--mode", "merged", "--json",
    ])
    data = json.loads(capsys.readouterr().out)
    assert code == 1 and data["ok"] is False
    assert "protected branch" in data["error"]

    run_git(repo, "checkout", "-q", "-b", "feat/exit-code-check")
    (repo / "tmp_ab.txt").write_text("x\n", encoding="utf-8")
    run_git(repo, "add", "tmp_ab.txt")
    run_git(repo, "commit", "-q", "-m", "wip")
    run_git(repo, "checkout", "-q", "rtree-workflow")
    code = cli.main([
        "branch", "close", str(repo), "--branch", "feat/exit-code-check",
        "--mode", "abandoned", "--reason", "not needed", "--dry-run", "--json",
    ])
    data = json.loads(capsys.readouterr().out)
    assert code == 0 and data["ok"] is True and data["dry_run"] is True
    assert data["needs_confirmation"] is True and data["confirm_token"]

    code = cli.main([
        "branch", "close", str(repo), "--branch", "feat/exit-code-check",
        "--mode", "abandoned", "--reason", "not needed", "--json",
    ])
    data = json.loads(capsys.readouterr().out)
    assert code == 2 and data["ok"] is False
    assert data["needs_confirmation"] is True and data["confirm_token"]


def test_cli_setup_conflict_non_tty_exit_2_and_tty_prompt(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    non_tty = tmp_path / "non_tty"
    (non_tty / ".tmp").mkdir(parents=True)
    (non_tty / ".tmp/data.txt").write_text("keep\n", encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    code = cli.main(["setup", str(non_tty), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 2
    assert data["ok"] is False and data["needs_decision"] is True
    assert [conflict["name"] for conflict in data["root_conflicts"]] == [".tmp"]
    assert data["required_resolutions"] == [".tmp"]
    assert not (non_tty / ".rtree/.manifest.json").exists()
    assert (non_tty / ".tmp/data.txt").read_text(encoding="utf-8") == "keep\n"

    class _TtyIn(io.StringIO):
        def isatty(self) -> bool:
            return True

    class _TtyOut(io.StringIO):
        def isatty(self) -> bool:
            return True

    tty = tmp_path / "tty"
    (tty / ".tmp").mkdir(parents=True)
    (tty / ".tmp/data.txt").write_text("keep\n", encoding="utf-8")
    stdout = _TtyOut()
    monkeypatch.setattr(sys, "stdin", _TtyIn("e\n"))
    monkeypatch.setattr(sys, "stdout", stdout)
    code = cli.main(["setup", str(tty), "--no-git"])
    output = stdout.getvalue()
    assert code == 0
    assert "Root entry '.tmp' conflicts with workspace hygiene." in output
    assert "[m]igrate into .rtree/ / [e]xempt in place / [a]bort:" in output
    assert "OK  setup" in output
    manifest = json.loads(
        (tty / ".rtree/.manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["workspace_hygiene"]["exempt_root_entries"] == [".tmp"]
    assert (tty / ".tmp/data.txt").read_text(encoding="utf-8") == "keep\n"


def test_mcp_stdio_json_rpc_four_tools_end_to_end(clean_repo: Path) -> None:
    repo = clean_repo
    run_git(repo, "branch", "chore/mcp-smoke", "rtree-workflow")
    requests = [
        {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "rtree_inspect", "arguments": {}},
        },
        {
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "rtree_validate", "arguments": {}},
        },
        {
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {"name": "rtree_publish", "arguments": {}},
        },
        {
            "jsonrpc": "2.0", "id": 6, "method": "tools/call",
            "params": {
                "name": "rtree_close_branch",
                "arguments": {"branch": "chore/mcp-smoke", "mode": "merged"},
            },
        },
        {
            "jsonrpc": "2.0", "id": 8, "method": "tools/call",
            "params": {
                "name": "rtree_close_branch",
                "arguments": {
                    "path": str(repo), "branch": "chore/mcp-smoke",
                    "mode": "merged",
                },
            },
        },
        {
            "jsonrpc": "2.0", "id": 9, "method": "tools/call",
            "params": {
                "name": "unknown_tool", "arguments": {"path": str(repo)},
            },
        },
    ]
    payload = "\n".join(json.dumps(request) for request in requests) + "\n"
    completed = subprocess.run(
        [sys.executable, "-B", "-m", "rtree_workflow", "mcp"],
        input=payload.encode("utf-8"),
        stdin=None,
        capture_output=True,
        cwd=str(REPO_ROOT),
        timeout=20,
    )
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    lines = [
        json.loads(line)
        for line in completed.stdout.decode("utf-8").splitlines()
        if line.strip()
    ]
    by_id = {item["id"]: item for item in lines}
    assert len(lines) == 8

    init = by_id[1]["result"]
    assert init["protocolVersion"] == "2025-06-18"
    assert init["serverInfo"] == {"name": "rtree-workflow", "version": "3.0.0"}
    assert "CLI-first" in init["instructions"]

    tools = by_id[2]["result"]["tools"]
    assert [tool["name"] for tool in tools] == [
        "rtree_inspect", "rtree_validate", "rtree_publish", "rtree_close_branch",
    ]
    schemas = {tool["name"]: tool for tool in tools}
    for name, tool in schemas.items():
        schema = tool["inputSchema"]
        assert schema["type"] == "object"
        assert schema["properties"]["path"]["type"] == "string"
        assert "path" in schema["required"]
        assert schema["additionalProperties"] is False
    assert set(schemas["rtree_inspect"]["inputSchema"]["properties"]) == {"path"}
    assert set(schemas["rtree_validate"]["inputSchema"]["properties"]) == {"path"}
    assert set(schemas["rtree_publish"]["inputSchema"]["properties"]) == {
        "path", "message", "source", "version", "upstream_commit",
        "strategy", "allow_dirty", "dry_run",
    }
    assert schemas["rtree_publish"]["inputSchema"]["properties"]["strategy"][
        "enum"
    ] == ["ff_only", "allow_clean_merge"]
    assert schemas["rtree_close_branch"]["inputSchema"]["required"] == [
        "path", "branch", "mode",
    ]
    assert set(
        schemas["rtree_close_branch"]["inputSchema"]["properties"]
    ) == {
        "path", "branch", "mode", "reason", "superseded_by", "keep_tag",
        "dry_run", "confirmed", "confirm_token",
    }
    description_chars = sum(len(tool["description"]) for tool in tools)
    assert 1200 <= description_chars <= 1600
    assert "warnings.warnings" not in schemas["rtree_validate"]["description"]

    for request_id in (3, 4, 5, 6):
        error = by_id[request_id]["error"]
        assert error["code"] == -32602
        assert "Missing required argument 'path'" in error["message"]
        assert '{"path": "/abs/path/to/project"}' in error["message"]
    assert by_id[6]["error"]["message"].count("path") >= 1

    closed = by_id[8]["result"]
    assert closed["isError"] is False
    closing = closed["structuredContent"]
    assert closing["ok"] is True and closing["deleted"] is True
    assert closing["executed"] is True
    assert (
        run_git(
            repo, "rev-parse", "--verify", "--quiet",
            "refs/heads/chore/mcp-smoke", check=False,
        ).returncode
        != 0
    )

    unknown = by_id[9]["error"]
    assert unknown["code"] == -32602
    assert "Unknown tool name" in unknown["message"]


def test_mcp_content_length_framing_and_bad_json() -> None:
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2024-11-05"},
    }).encode("utf-8")
    framed = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body
    sink = io.BytesIO()
    mcp_server.serve(io.BytesIO(framed), sink)
    output = sink.getvalue()
    header, _, payload = output.partition(b"\r\n\r\n")
    assert header.startswith(b"Content-Length: ")
    response = json.loads(payload.decode("utf-8"))
    assert response["result"]["protocolVersion"] == "2024-11-05"
    assert response["result"]["serverInfo"]["name"] == "rtree-workflow"

    sink2 = io.BytesIO()
    mcp_server.serve(io.BytesIO(b"{not-json\n"), sink2)
    parsed = json.loads(sink2.getvalue().decode("utf-8"))
    assert parsed["error"]["code"] == -32700


def test_mcp_config_example_is_valid() -> None:
    raw = (REPO_ROOT / "mcp-config.example.json").read_text(encoding="utf-8")
    assert "codegraph" not in raw.lower()
    data = json.loads(raw)
    assert data["mcpServers"]["rtree-workflow"] == {
        "command": "rtree-mcp", "args": [],
    }
    comment = data["_comment"]
    assert "python" in comment and "rtree_workflow" in comment
    assert "/absolute/path/to" not in raw
