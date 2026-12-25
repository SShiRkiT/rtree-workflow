"""Dependency-free MCP JSON-RPC server with two stdio transports."""

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, BinaryIO

from . import abandon_branch, archive_branch, engine, publish
from .models import TEMPLATE_VERSION

_Json = dict[str, Any]
_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_MAX_FRAME_BYTES = 16 * 1024 * 1024
# Keep these checks at runtime to conserve the MCP descriptor budget.
_NON_BLANK_ARGUMENTS = frozenset({
    "path", "expected_fingerprint", "message", "reason", "superseded_by",
    "confirm_token", "branch",
})
_PATH = {
    "type": "string",
}
_MODE = {
    "type": "string",
    "enum": ["takeover", "non_invasive"],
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
        "只读检查项目状态和分支。",
        {"path": _PATH},
    ),
    "rtree_plan": Tool(
        engine.rtree_plan,
        "预览初始化或接管。 / "
        "",
        {"path": _PATH, "mode": _MODE},
    ),
    "rtree_apply": Tool(
        engine.rtree_apply,
        (
            "应用已确认提案。"
            ""
            ""
            ""
        ),
        {
            "path": _PATH,
            "mode": _MODE,
            "init_git": {"type": "boolean"},
            "confirmed": {"type": "boolean"},
            "expected_fingerprint": {
                "type": "string",
            },
        },
    ),
    "rtree_validate": Tool(
        engine.rtree_validate,
        "校验工作流规范。"
        "",
        {"path": _PATH, "diff": {"type": "boolean", "default": False}},
    ),
    "rtree_upgrade": Tool(
        engine.rtree_upgrade,
        "预览或刷新受管钩子和指纹。"
        "",
        {
            "path": _PATH,
            "dry_run": {"type": "boolean"},
            "upgrade_root_agents": {"type": "boolean"},
        },
    ),
    "rtree_snapshot": Tool(
        engine.rtree_snapshot,
        "保存兼容性元数据快照。"
        "",
        {
            "path": _PATH,
            "message": {
                "type": "string",
            },
        },
    ),
    "rtree_publish": Tool(
        publish,
        "纯净发布。",
        {
            "path": _PATH,
            "message": {"type": "string"},
            "source": {"type": "string"},
            "version": {"type": "string"},
            "upstream_commit": {"type": "string"},
            # The string enum already constrains the type.
            "strategy": {"enum": ["ff_only", "allow_clean_merge"]},
            "dry_run": {"type": "boolean"},
        },
    ),
    "rtree_archive_branch": Tool(
        archive_branch,
        "确认后归档并删除分支。"
        "",
        {
            "path": _PATH,
            "branch": {"type": "string", "minLength": 1},
            "merge_commit": {"type": "string", "minLength": 1},
            "confirmed": {"type": "boolean"},
        },
        required=("path", "branch", "merge_commit"),
    ),
    "rtree_abandon_branch": Tool(
        abandon_branch,
        "废弃归档。",
        {
            "path": _PATH,
            "branch": {"type": "string"},
            "reason": {"type": "string"},
            "confirmed": {"type": "boolean"},
            "superseded_by": {"type": "string"},
            "confirm_token": {"type": "string"},
        },
        required=("path", "branch", "reason"),
    ),
    "rtree_sync_check": Tool(
        engine.rtree_sync_check,
        "诊断工作区同步提醒。",
        {"path": _PATH},
    ),
}


class RpcError(Exception):
    """An expected JSON-RPC error code and public message."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _validate_args(tool: Tool, arguments: Any) -> _Json:
    if not isinstance(arguments, dict):
        raise RpcError(-32602, "arguments.path is required")
    for key in tool.required:
        if key not in arguments:
            raise RpcError(-32602, f"arguments.{key} is required")
    for key, value in arguments.items():
        spec = tool.properties.get(key)
        if spec is None:
            raise RpcError(-32602, f"Unknown argument: {key}")
        value_type = spec.get("type")
        if value_type == "boolean" and not isinstance(value, bool):
            raise RpcError(-32602, f"{key} must be boolean")
        if value_type == "string" and not isinstance(value, str):
            raise RpcError(-32602, f"{key} must be a string")
        if "enum" in spec and value not in spec["enum"]:
            raise RpcError(-32602, f"Invalid option for {key}")
        if (
            (key in _NON_BLANK_ARGUMENTS or "minLength" in spec)
            and not value.strip()
        ):
            raise RpcError(-32602, f"{key} cannot be empty")
    return arguments


def _tool_call(params: _Json) -> _Json:
    name = params.get("name")
    if not isinstance(name, str) or name not in _TOOLS:
        raise RpcError(-32602, "未知工具 / Unknown tool")
    tool = _TOOLS[name]
    arguments = _validate_args(tool, params.get("arguments", {}))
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
            "instructions": "存在 .rtree/ 时先同步诊断，再校验。",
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
