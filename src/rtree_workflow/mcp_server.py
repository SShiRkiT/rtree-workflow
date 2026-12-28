"""Dependency-free 4-tool stdio MCP server for rtree-workflow v3."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, BinaryIO

from . import engine
from .models import TEMPLATE_VERSION

_Json = dict[str, Any]
_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_MAX_FRAME_BYTES = 16 * 1024 * 1024
_NON_BLANK_ARGUMENTS = frozenset({
    "path",
    "branch",
    "mode",
    "reason",
    "confirm_token",
    "message",
})

_INSTRUCTIONS = (
    "rtree-workflow is CLI-first: prefer the `rtree` shell command for setup, "
    "push, state fold, and Skill installation. Use these 4 MCP tools when "
    "shell access is unavailable. Always pass the target project root in `path`."
)

_PATH_PROP = {
    "type": "string",
    "description": "Absolute path to the target project root (required).",
}


@dataclass(frozen=True)
class Tool:
    """A public MCP tool backed by one typed engine operation."""

    action: Callable[..., _Json]
    description: str
    properties: dict[str, _Json]
    example: _Json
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
        (
            "Read-only project overview before any mutation. Reports state "
            "(Empty, LocalCodeNoGit, or GitRepo), current and publish "
            "branches, dirty file count, manifest status, Git hook status, "
            "and unresolved root_conflicts. Never writes files or refs. Use "
            "this first to understand an unfamiliar checkout."
        ),
        {"path": dict(_PATH_PROP)},
        {"path": "/abs/path/to/project"},
    ),
    "rtree_validate": Tool(
        engine.rtree_validate,
        (
            "Read-only workflow validation gate to run after editing .rtree/ "
            "and before committing or publishing. Checks required files, "
            "line limits, broken Markdown links, template placeholders, "
            "STATE/ADR status consistency, manifest schema, branch topology, "
            "and hook integrity. Returns ok, errors, and non-blocking "
            "warnings. Has no diff option; always read-only."
        ),
        {"path": dict(_PATH_PROP)},
        {"path": "/abs/path/to/project"},
    ),
    "rtree_publish": Tool(
        engine.rtree_publish,
        (
            "Create a clean public commit from a development source commit, "
            "excluding workflow metadata. Never pushes to any remote; push "
            "explicitly via `rtree push` in the shell. Safety flow: always "
            "run with dry_run=true first to review changed files, audit "
            "violations, and pending commits. A formal run (dry_run=false) "
            "requires a non-empty `message`. A dirty worktree blocks formal "
            "publishing unless allow_dirty=true."
        ),
        {
            "path": dict(_PATH_PROP),
            "message": {
                "type": "string",
                "description": (
                    "Commit message: required when dry_run is false, "
                    "optional for dry_run previews."
                ),
            },
            "source": {
                "type": "string",
                "description": (
                    "Source commit or branch ref; defaults to the tip of "
                    "the rtree-workflow development branch."
                ),
            },
            "version": {
                "type": "string",
                "description": (
                    "Optional release version tag name (e.g. v1.2.0)."
                ),
            },
            "upstream_commit": {
                "type": "string",
                "description": (
                    "Optional upstream source commit SHA recorded in the "
                    "commit trailer for traceability."
                ),
            },
            "strategy": {
                "enum": ["ff_only", "allow_clean_merge"],
                "default": "ff_only",
                "description": (
                    "Merge strategy onto publish branch; prefer ff_only and "
                    "use allow_clean_merge only if fast-forward is impossible."
                ),
            },
            "allow_dirty": {
                "type": "boolean",
                "default": False,
                "description": (
                    "Publish committed content even when the worktree has "
                    "uncommitted changes (default false)."
                ),
            },
            "dry_run": {
                "type": "boolean",
                "default": False,
                "description": (
                    "true = preview plan only (recommended first); false = "
                    "write the clean commit (requires message)."
                ),
            },
        },
        {"path": "/abs/path/to/project", "dry_run": True},
    ),
    "rtree_close_branch": Tool(
        engine.rtree_close_branch,
        (
            "Close one local development branch and delete its ref; never "
            "closes protected branches or touches remotes. For mode=merged: "
            "branch tip is in rtree-workflow; call once directly with no "
            "merge_commit or token needed (keep_tag optionally keeps archive). "
            "For mode=abandoned: pass a non-empty reason, call dry_run=true to "
            "get confirm_token, then repeat with confirmed=true and that token."
        ),
        {
            "path": dict(_PATH_PROP),
            "branch": {
                "type": "string",
                "description": (
                    "Short local branch name to close, e.g. feat/login."
                ),
            },
            "mode": {
                "enum": ["merged", "abandoned"],
                "description": (
                    "merged for already-integrated branches; abandoned for "
                    "unmerged branches being dropped."
                ),
            },
            "reason": {
                "type": "string",
                "description": (
                    "Cancellation reason; required and non-empty when "
                    "mode is abandoned."
                ),
            },
            "superseded_by": {
                "type": "string",
                "description": (
                    "Optional replacement branch or ref recorded when "
                    "abandoning work in favor of another approach."
                ),
            },
            "keep_tag": {
                "type": "boolean",
                "default": False,
                "description": (
                    "In merged mode, also create archive/<branch> tag at the "
                    "branch tip before deleting the branch."
                ),
            },
            "dry_run": {
                "type": "boolean",
                "default": False,
                "description": (
                    "Preview the close plan without deleting anything; "
                    "returns confirm_token for abandoned mode."
                ),
            },
            "confirmed": {
                "type": "boolean",
                "default": False,
                "description": (
                    "Set true together with confirm_token to execute an "
                    "abandoned branch close after reviewing its preview."
                ),
            },
            "confirm_token": {
                "type": "string",
                "description": (
                    "Exact token returned by the dry_run abandoned preview."
                ),
            },
        },
        {
            "path": "/abs/path/to/project",
            "branch": "feat/x",
            "mode": "merged",
        },
        required=("path", "branch", "mode"),
    ),
}


class RpcError(Exception):
    """An expected JSON-RPC error code and public message."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _missing_message(tool_name: str, key: str) -> str:
    """Build a self-explanatory -32602 missing-argument message."""
    if key == "path":
        return (
            "Missing required argument 'path' (absolute path to target "
            "project root). Example: {\"path\": \"/abs/path/to/project\"}"
        )
    example = json.dumps(
        _TOOLS[tool_name].example, separators=(",", ":")
    )
    return f"Missing required argument '{key}'. Example: {example}"


def _validate_args(
    tool_name: str, tool: Tool, arguments: Any
) -> _Json:
    """Validate required keys and primitive argument shapes."""
    if not isinstance(arguments, dict):
        raise RpcError(-32602, _missing_message(tool_name, "path"))
    if "path" not in arguments or arguments.get("path") is None:
        raise RpcError(-32602, _missing_message(tool_name, "path"))
    for key in tool.required:
        if key not in arguments:
            raise RpcError(-32602, _missing_message(tool_name, key))
    for key, value in arguments.items():
        spec = tool.properties.get(key)
        if spec is None:
            raise RpcError(-32602, f"Unknown argument: '{key}'")
        value_type = spec.get("type")
        if value_type == "boolean" and not isinstance(value, bool):
            raise RpcError(
                -32602, f"Argument '{key}' must be a boolean."
            )
        if value_type == "string" and not isinstance(value, str):
            raise RpcError(
                -32602, f"Argument '{key}' must be a string."
            )
        if "enum" in spec and value not in spec["enum"]:
            options = ", ".join(repr(item) for item in spec["enum"])
            raise RpcError(
                -32602, f"Invalid value for '{key}'; expected {options}."
            )
        if key in _NON_BLANK_ARGUMENTS and not value.strip():
            if key == "path":
                raise RpcError(
                    -32602, _missing_message(tool_name, "path")
                )
            raise RpcError(
                -32602, f"Argument '{key}' cannot be empty or blank."
            )
    return arguments


def _tool_call(params: _Json) -> _Json:
    """Dispatch a tools/call request to its engine facade."""
    name = params.get("name")
    if not isinstance(name, str) or name not in _TOOLS:
        raise RpcError(
            -32602,
            "Unknown tool name. Call tools/list to inspect the 4 tools.",
        )
    tool = _TOOLS[name]
    arguments = _validate_args(
        name, tool, params.get("arguments", {})
    )
    options = {
        key: value for key, value in arguments.items() if key != "path"
    }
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
    """Dispatch MCP protocol methods."""
    if method == "initialize":
        version = params.get("protocolVersion", _PROTOCOLS[0])
        if not isinstance(version, str):
            raise RpcError(-32602, "protocolVersion must be a string")
        selected = version if version in _PROTOCOLS else _PROTOCOLS[0]
        return {
            "protocolVersion": selected,
            "instructions": _INSTRUCTIONS,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {
                "name": "rtree-workflow",
                "version": TEMPLATE_VERSION,
            },
        }
    if method in {"notifications/initialized", "ping"}:
        return {}
    if method == "tools/list":
        return {
            "tools": [
                tool.schema(name) for name, tool in _TOOLS.items()
            ]
        }
    if method == "tools/call":
        return _tool_call(params)
    raise RpcError(-32601, "Method not found")


def _error(request_id: Any, code: int, message: str) -> _Json:
    """Build a JSON-RPC error response object."""
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def _one(request: Any) -> _Json | None:
    """Handle one decoded JSON-RPC request or notification."""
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
        return None
    try:
        params = request.get("params", {})
        if not isinstance(params, dict):
            raise RpcError(-32602, "params must be an object")
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": _dispatch(method, params),
        }
    except RpcError as exc:
        return _error(request_id, exc.code, str(exc))
    except Exception:
        return _error(request_id, -32603, "Internal error")


def _handle(payload: bytes) -> _Json | list[_Json] | None:
    """Parse a payload and return its JSON-RPC response."""
    try:
        request = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError):
        return _error(None, -32700, "Parse error")
    if isinstance(request, list):
        if not request:
            return _error(None, -32600, "Invalid Request")
        responses = [
            result for item in request if (
                result := _one(item)
            ) is not None
        ]
        return responses or None
    return _one(request)


def _frame(first: bytes, source: BinaryIO) -> bytes:
    """Read one Content-Length framed payload."""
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
    """Process MCP JSON-RPC until EOF, echoing each transport."""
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
            sink.write(
                f"Content-Length: {size}\r\n\r\n".encode("ascii")
            )
            sink.write(encoded)
        else:
            sink.write(encoded + b"\n")
        sink.flush()


def main(argv: Sequence[str] | None = None) -> int:
    """Start the local MCP server using only byte-mode stdio."""
    parser = argparse.ArgumentParser(
        prog="rtree-mcp",
        description=(
            "Run the rtree-workflow stdio MCP server "
            "(rtree_inspect, rtree_validate, rtree_publish, "
            "rtree_close_branch)."
        ),
    )
    parser.parse_args(list(argv) if argv is not None else None)
    try:
        serve(sys.stdin.buffer, sys.stdout.buffer)
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
