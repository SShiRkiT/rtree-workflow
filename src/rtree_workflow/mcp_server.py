"""Dependency-free MCP JSON-RPC server with two stdio transports."""

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, BinaryIO

from . import archive_branch, engine, publish
from .models import TEMPLATE_VERSION

_Json = dict[str, Any]
_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_MAX_FRAME_BYTES = 16 * 1024 * 1024
_PATH = {
    "type": "string",
    "minLength": 1,
    "description": "目标项目根目录 / Target project root directory.",
}
_MODE = {
    "type": "string",
    "enum": ["takeover", "non_invasive"],
    "default": "takeover",
}


@dataclass(frozen=True)
class Tool:
    """A public MCP tool backed by one typed engine operation."""

    action: Callable[..., _Json]
    description: str
    properties: dict[str, _Json]
    required: tuple[str, ...] = ("path",)

    def schema(self, name: str) -> _Json:
        """Return the advertised MCP descriptor and argument schema."""
        return {
            "name": name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": self.properties,
                "required": list(self.required),
                "additionalProperties": False,
            },
        }


_TOOLS = {
    "rtree_inspect": Tool(
        engine.rtree_inspect,
        "只读检查项目状态和双常驻分支。 / Inspect project and branch state.",
        {"path": _PATH},
    ),
    "rtree_plan": Tool(
        engine.rtree_plan,
        "只读预览双常驻分支的初始化或接管。 / "
        "Preview dual-branch setup and rule migration.",
        {"path": _PATH, "mode": _MODE},
    ),
    "rtree_apply": Tool(
        engine.rtree_apply,
        (
            "应用双常驻分支提案；存量规则需确认。先调用 rtree_plan，"
            "原样传入其 fingerprint，不要传空白或占位字符串。 / "
            "Apply a dual-branch plan; confirm existing rules first. Call "
            "rtree_plan and pass its exact fingerprint, not a placeholder."
        ),
        {
            "path": _PATH,
            "mode": _MODE,
            "init_git": {"type": "boolean", "default": True},
            "confirmed": {"type": "boolean", "default": False},
            "expected_fingerprint": {
                "type": "string",
                "minLength": 1,
                "description": (
                    "可选。建议先调用 rtree_plan 获取真实 fingerprint 并原样传入，"
                    "不要传空白或占位字符串。 / Optional. Pass the exact "
                    "fingerprint from rtree_plan, not a blank or placeholder."
                ),
            },
        },
    ),
    "rtree_validate": Tool(
        engine.rtree_validate,
        "只读校验双常驻分支拓扑、纯净发布和工作流门禁。 / "
        "Check branch topology, clean publishing, and workflow integrity.",
        {"path": _PATH},
    ),
    "rtree_upgrade": Tool(
        engine.rtree_upgrade,
        "预览或更新 v2 受管钩子和模板指纹；不改写 Git 历史。 / "
        "Preview or upgrade v2 hooks and hashes without rewriting history.",
        {
            "path": _PATH,
            "dry_run": {"type": "boolean", "default": False},
            "upgrade_root_agents": {"type": "boolean", "default": False},
        },
    ),
    "rtree_snapshot": Tool(
        engine.rtree_snapshot,
        "免切分支保存兼容性元数据快照；不作发布或日常研发留痕。 / "
        "Snapshot metadata for compatibility, not development or publishing.",
        {
            "path": _PATH,
            "message": {
                "type": "string",
                "minLength": 1,
                "default": engine.SNAPSHOT_MESSAGE,
            },
        },
    ),
    "rtree_publish": Tool(
        publish,
        "免切分支从 rtree-workflow 或授权热修源生成 repo-publish 纯净提交，"
        "支持成对版本 Tag 和上游纯净合并。 / Publish a filtered development "
        "or hotfix commit with paired tags and clean upstream merging.",
        {
            "path": _PATH,
            "source": {"type": "string"},
            "version": {"type": "string"},
            "upstream_commit": {"type": "string"},
            "strategy": {
                "type": "string",
                "enum": ["ff_only", "allow_clean_merge"],
                "default": "ff_only",
            },
            "dry_run": {"type": "boolean", "default": False},
        },
    ),
    "rtree_archive_branch": Tool(
        archive_branch,
        "经人工确认后，在合回提交上创建 archive/<branch> Tag 并原子删除分支。 / "
        "After confirmation, atomically tag the merge and delete the branch.",
        {
            "path": _PATH,
            "branch": {"type": "string", "minLength": 1},
            "merge_commit": {"type": "string", "minLength": 1},
            "confirmed": {"type": "boolean", "default": False},
        },
        required=("path", "branch", "merge_commit"),
    ),
}


class RpcError(Exception):
    """An expected JSON-RPC error code and public message."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _tool_call(params: _Json) -> _Json:
    name = params.get("name")
    if not isinstance(name, str) or name not in _TOOLS:
        raise RpcError(-32602, "未知工具 / Unknown tool")
    tool = _TOOLS[name]
    arguments = params.get("arguments", {})
    if not isinstance(arguments, dict):
        raise RpcError(-32602, "arguments.path is required")
    for key in tool.required:
        if key not in arguments:
            raise RpcError(-32602, f"arguments.{key} is required")
    for key, value in arguments.items():
        spec = tool.properties.get(key)
        if spec is None:
            raise RpcError(-32602, f"Unknown argument: {key}")
        if spec["type"] == "boolean" and not isinstance(value, bool):
            raise RpcError(-32602, f"{key} must be boolean")
        if spec["type"] == "string" and not isinstance(value, str):
            raise RpcError(-32602, f"{key} must be a string")
        if "enum" in spec and value not in spec["enum"]:
            raise RpcError(-32602, f"Invalid option for {key}")
        if "minLength" in spec and not value.strip():
            raise RpcError(-32602, f"{key} cannot be empty")
    options = {key: value for key, value in arguments.items() if key != "path"}
    result = tool.action(arguments["path"], **options)
    return {
        "content": [{
            "type": "text",
            "text": json.dumps(result, ensure_ascii=False),
        }],
        "structuredContent": result,
        "isError": not result.get("ok", False),
    }


def _dispatch(method: str, params: _Json) -> _Json:
    if method == "initialize":
        version = params.get("protocolVersion", _PROTOCOLS[0])
        if not isinstance(version, str):
            raise RpcError(-32602, "protocolVersion must be a string")
        selected = version if version in _PROTOCOLS else _PROTOCOLS[0]
        return {
            "protocolVersion": selected,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {
                "name": "rtree-workflow",
                "version": TEMPLATE_VERSION,
            },
        }
    if method in {"notifications/initialized", "ping"}:
        return {}
    if method == "tools/list":
        return {"tools": [tool.schema(name) for name, tool in _TOOLS.items()]}
    if method == "tools/call":
        return _tool_call(params)
    raise RpcError(-32601, "Method not found")


def _error(request_id: Any, code: int, message: str) -> _Json:
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}


def _one(request: Any) -> _Json | None:
    if not isinstance(request, dict):
        return _error(None, -32600, "Invalid Request")
    method = request.get("method")
    request_id = request.get("id")
    if request.get("jsonrpc") != "2.0" or not isinstance(method, str):
        return _error(None, -32600, "Invalid Request")
    if isinstance(request_id, bool) or not isinstance(
        request_id, (str, int, float, type(None))
    ):
        return _error(None, -32600, "Invalid Request id")
    if "id" not in request:
        # MCP needs no server-side state after the initialized notification.
        return None
    try:
        params = request.get("params", {})
        if not isinstance(params, dict):
            raise RpcError(-32602, "params must be an object")
        return {"jsonrpc": "2.0", "id": request_id,
                "result": _dispatch(method, params)}
    except RpcError as exc:
        return _error(request_id, exc.code, str(exc))
    except Exception:
        return _error(request_id, -32603, "Internal error")


def _handle(payload: bytes) -> _Json | list[_Json] | None:
    try:
        request = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError):
        return _error(None, -32700, "Parse error")
    if isinstance(request, list):
        if not request:
            return _error(None, -32600, "Invalid Request")
        responses = [result for item in request if (
            result := _one(item)) is not None]
        return responses or None
    return _one(request)


def _frame(first: bytes, source: BinaryIO) -> bytes:
    headers: dict[bytes, bytes] = {}
    line = first
    for _ in range(32):
        name, delimiter, value = line.partition(b":")
        if not delimiter or name.lower() in headers:
            raise ValueError("Malformed transport header")
        headers[name.strip().lower()] = value.strip()
        line = source.readline(8192)
        if line in (b"\n", b"\r\n"):
            break
    else:
        raise ValueError("Malformed transport headers")
    length = int(headers.get(b"content-length", b"-1"))
    if not 0 <= length <= _MAX_FRAME_BYTES:
        raise ValueError("Invalid Content-Length")
    payload = source.read(length)
    if len(payload) != length:
        raise ValueError("Incomplete message")
    return payload


def serve(source: BinaryIO, sink: BinaryIO) -> None:
    """Process MCP JSON-RPC until EOF, echoing each request's transport."""
    for line in source:
        if not line.strip():
            continue
        framed = line.lower().startswith(
            (b"content-length:", b"content-type:")
        )
        response: _Json | list[_Json] | None
        try:
            payload = _frame(line, source) if framed else line
        except ValueError:
            response = _error(None, -32700, "Parse error")
        else:
            response = _handle(payload)
        if response is None:
            continue
        encoded = json.dumps(
            response, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        if framed:
            size = len(encoded)
            sink.write(f"Content-Length: {size}\r\n\r\n".encode("ascii"))
            sink.write(encoded)
        else:
            sink.write(encoded + b"\n")
        sink.flush()


def main() -> int:
    """Start the local MCP server using only byte-mode stdio."""
    try:
        serve(sys.stdin.buffer, sys.stdout.buffer)
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
