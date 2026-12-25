"""End-to-end subprocess checks for CLI and both MCP wire transports."""

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[1]


def _call(*args: str, data: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env.update(PYTHONPATH=str(_REPO / "src"), PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "rtree_workflow", *args], env=env,
        input=data, capture_output=True, cwd=_REPO, timeout=30, check=False,
    )


def _rpc(method: str, id_: int | None = None, **params: Any) -> bytes:
    request: dict[str, Any] = {"jsonrpc": "2.0",
        "method": method, "params": params}
    if id_ is not None:
        request["id"] = id_
    return json.dumps(request, ensure_ascii=False).encode("utf-8")


def _frame(payload: bytes) -> bytes:
    return f"Content-Length: {len(payload)}\r\n\r\n".encode() + payload


class ProtocolTests(unittest.TestCase):
    """Drive the actual subprocess with UTF-8 requests and assert replies."""

    def _requests(self, root: str) -> list[bytes]:
        return [
            _rpc("initialize", 1, protocolVersion="2024-11-05",
                capabilities={},
                 clientInfo={"name": "中文客户端", "version": "1"}),
            _rpc("notifications/initialized"),
            _rpc("tools/list", 2),
            _rpc("tools/call", 3, name="rtree_inspect",
                arguments={"path": root}),
            _rpc("ping", 4),
            _rpc("tools/call", 5, name="rtree_sync_check",
                 arguments={"path": root}),
        ]

    def _assert_responses(self, replies: list[dict[str, Any]]) -> None:
        self.assertEqual([reply["id"] for reply in replies], [1, 2, 3, 4, 5])
        init = replies[0]["result"]
        self.assertEqual(init["protocolVersion"], "2024-11-05")
        self.assertEqual(init["serverInfo"]["name"], "rtree-workflow")
        self.assertTrue(init["instructions"].strip())
        tool_list = replies[1]["result"]["tools"]
        self.assertEqual(len(tool_list), 10)
        tools = {tool["name"]: tool for tool in tool_list}
        self.assertEqual(set(tools), {f"rtree_{name}" for name in (
            "inspect", "plan", "apply", "validate", "upgrade", "snapshot",
            "publish", "archive_branch", "abandon_branch", "sync_check",
        )})
        self.assertEqual(tools["rtree_apply"]["inputSchema"]["required"],
                         ["path"])
        self.assertEqual(tools["rtree_publish"]["inputSchema"]["required"],
                         ["path"])
        self.assertIn(
            "message",
            tools["rtree_publish"]["inputSchema"]["properties"],
        )
        self.assertEqual(
            tools["rtree_archive_branch"]["inputSchema"]["required"],
            ["path", "branch", "merge_commit"],
        )
        self.assertEqual(
            tools["rtree_abandon_branch"]["inputSchema"]["required"],
            ["path", "branch", "reason"],
        )
        result = replies[2]["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(result["structuredContent"]["state"], "Empty")
        self.assertEqual(json.loads(result["content"][0]["text"]),
                         result["structuredContent"])
        self.assertEqual(replies[3]["result"], {})
        sync = replies[4]["result"]
        self.assertFalse(sync["isError"])
        self.assertTrue(sync["structuredContent"]["ok"])
        self.assertEqual(sync["structuredContent"]["suggestions"], [])
        self.assertEqual(json.loads(sync["content"][0]["text"]),
                         sync["structuredContent"])

    def _assert_token_budget(self, text: str) -> None:
        # ADR-0012：rtree_publish 新增 message 参数带来额外 JSON 标点开销。
        self.assertLess(len(re.findall(
            r"[A-Za-z0-9_]+|[\u4e00-\u9fff]|[^\sA-Za-z0-9_\u4e00-\u9fff]", text,
        )), 180)
        self.assertLess(len(text.encode("utf-8")) // 3, 150)

    def test_mcp_wire_descriptors_and_instructions_fit_token_budget(self) -> None:
        requests = b"\n".join([_rpc("initialize", 1), _rpc("tools/list", 2), b""])
        result = _call("mcp", data=requests)
        self.assertEqual(result.returncode, 0, result.stderr)
        initialize, listing = map(json.loads, result.stdout.splitlines())
        instructions = initialize["result"]["instructions"]
        self.assertIsInstance(instructions, str)
        self.assertTrue(instructions.strip())
        self._assert_token_budget(instructions)
        tools = listing["result"]["tools"]
        self.assertEqual(len(tools), 10)
        for tool in tools:
            with self.subTest(tool=tool["name"]):
                self.assertTrue(tool["description"].strip())
                self.assertIs(tool["inputSchema"]["additionalProperties"], False)
                descriptor = json.dumps(
                    tool, ensure_ascii=False, separators=(",", ":"),
                )
                self._assert_token_budget(descriptor)

    def test_ndjson_stdio_and_notification_silence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rtree 中文 ") as root:
            requests = b"\n".join(self._requests(root)) + b"\n"
            result = _call("mcp", data=requests)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        self._assert_responses([json.loads(
            line) for line in result.stdout.splitlines()])

    def test_content_length_frames_preserve_byte_boundaries(self) -> None:
        with tempfile.TemporaryDirectory(prefix="rtree 中文 ") as root:
            result = _call("mcp", data=b"".join(map(_frame,
                self._requests(root))))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        stream = io.BytesIO(result.stdout)
        replies = []
        while header := stream.readline():
            self.assertTrue(header.startswith(b"Content-Length: "))
            size = int(header.split(b":", 1)[1])
            self.assertEqual(stream.readline(), b"\r\n")
            replies.append(json.loads(stream.read(size)))
        self._assert_responses(replies)

    def test_json_rpc_errors_do_not_stop_server(self) -> None:
        data = b"\n".join([
            b"{bad json}", _rpc("missing", 8), _rpc("tools/call", 9,
                name="rtree_apply", arguments={"path": ".",
                    "confirmed": "false"}),
            _rpc("ping", 10), b"",
        ])
        result = _call("mcp", data=data)
        self.assertEqual(result.returncode, 0, result.stderr)
        bad, missing, arguments, ping = map(json.loads,
            result.stdout.splitlines())
        self.assertEqual(bad["error"]["code"], -32700)
        self.assertEqual(missing["error"]["code"], -32601)
        self.assertEqual(arguments["error"]["code"], -32602)
        self.assertEqual(ping["result"], {})

    def test_cli_json_and_confirmation_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "AGENTS.md").write_text("custom",
                encoding="utf-8")
            result = _call("apply", directory, "--json")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertTrue(json.loads(result.stdout)["needs_confirmation"])
            self.assertFalse((Path(directory) / ".rtree").exists())
            result = _call("--json", "apply", directory,
                "--confirmed", "--no-init-git")
            self.assertEqual(result.returncode, 0,
                result.stdout + result.stderr)
            self.assertTrue(json.loads(result.stdout)["ok"])
            check = _call("validate", directory, "--json")
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            payload = json.loads(check.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["info"], [])

            sync = _call("sync-check", directory, "--json")
            self.assertEqual(sync.returncode, 0, sync.stdout + sync.stderr)
            sync_payload = json.loads(sync.stdout)
            self.assertTrue(sync_payload["ok"])
            self.assertEqual(sync_payload["suggestions"], [])

            diff = _call("validate", directory, "--diff", "--json")
            self.assertEqual(diff.returncode, 0, diff.stdout + diff.stderr)
            diff_payload = json.loads(diff.stdout)
            self.assertEqual(diff_payload, {
                **payload,
                "info": {"messages": payload["info"], "sync_check": sync_payload},
            })

            text_check = _call("validate", directory)
            self.assertEqual(text_check.returncode, 0, text_check.stderr)
            status, body = text_check.stdout.decode("utf-8").split("\n", 1)
            self.assertEqual(status.rstrip(), "validate: 通过")
            self.assertEqual(json.loads(body), payload)


if __name__ == "__main__":
    unittest.main()
