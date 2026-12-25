"""Command-line interface to the workflow engine and stdio server."""

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from . import engine, mcp_server


def _configure_stream(stream: Any) -> None:
    """Configure a text stream for loss-tolerant UTF-8 output when possible."""
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            # Test doubles and non-standard streams may reject reconfiguration.
            pass


def _configure_output_streams() -> None:
    """Use UTF-8 for CLI diagnostics and command output."""
    _configure_stream(sys.stdout)
    _configure_stream(sys.stderr)


def _configure_input_stream() -> None:
    """Use UTF-8 for text input after selecting a non-MCP command."""
    _configure_stream(sys.stdin)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rtree-workflow")
    parser.add_argument("--json", action="store_true", help="输出原始 JSON")
    commands = parser.add_subparsers(dest="command", required=True)
    summaries = {
        "inspect": "检查目标目录、Git 和规则",
        "plan": "生成只读初始化或接管提案",
        "apply": "应用已预检的提案",
        "validate": "只读校验工作流规范",
        "sync-check": "只读诊断工作流同步提醒",
        "upgrade": "无损更新受管钩子及清单",
        "snapshot": "免切分支提交兼容性元数据快照",
        "publish": "生成 repo-publish 纯净发布提交",
        "archive-branch": "经确认归档并删除已合入的短期分支",
        "abandon-branch": "预览或确认归档未合入的废弃分支",
    }
    for name, summary in summaries.items():
        sub = commands.add_parser(name, help=summary)
        sub.add_argument("path", nargs="?", default=".", help="项目根目录")
        sub.add_argument(
            "--json", action="store_true", default=argparse.SUPPRESS,
            help="输出原始 JSON",
        )
        if name == "validate":
            sub.add_argument("--diff", action="store_true")
        if name in ("plan", "apply"):
            sub.add_argument(
                "--mode", choices=("takeover", "non_invasive"),
                default="takeover",
            )
        if name == "apply":
            sub.add_argument(
                "--init-git", action=argparse.BooleanOptionalAction,
                default=True,
            )
            sub.add_argument("--confirmed", action="store_true")
            sub.add_argument("--expected-fingerprint", help="已确认提案的指纹")
        if name == "upgrade":
            sub.add_argument("--dry-run", action="store_true")
            sub.add_argument("--upgrade-root-agents", action="store_true")
        if name == "snapshot":
            sub.add_argument(
                "--message", "-m", default=engine.SNAPSHOT_MESSAGE,
            )
        if name == "publish":
            sub.add_argument("--source", help="研发主线或授权的热修源")
            sub.add_argument("--version", help="纯净版本 Tag")
            sub.add_argument("--upstream-commit", help="上游纯净提交")
            sub.add_argument(
                "--strategy", choices=("ff_only", "allow_clean_merge"),
                default="ff_only",
            )
            sub.add_argument("--dry-run", action="store_true")
            sub.add_argument(
                "--message", "-m",
                help="对外公开的发布提交消息（dry-run 可选，正式发布必填）",
            )
        if name == "archive-branch":
            sub.add_argument("--branch", required=True, help="待归档短期分支")
            sub.add_argument("--merge-commit", required=True, help="合回提交")
            sub.add_argument("--confirmed", action="store_true")
        if name == "abandon-branch":
            sub.add_argument("--branch", required=True, help="待废弃短期分支")
            sub.add_argument("--reason", required=True, help="非空取消原因")
            sub.add_argument("--superseded-by", help="可选替代依据")
            sub.add_argument("--confirmed", action="store_true")
            sub.add_argument("--confirm-token", help="当前预览计划指纹")
    commands.add_parser("mcp", help="启动只使用标准输入输出的 MCP 服务")
    return parser


def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    values = vars(args).copy()
    command = values.pop("command")
    values.pop("json", None)
    if command == "publish":
        return engine.publish(values.pop("path"), **values)
    if command == "archive-branch":
        return engine.archive_branch(values.pop("path"), **values)
    if command == "abandon-branch":
        return engine.abandon_branch(values.pop("path"), **values)
    if command == "sync-check":
        return engine.rtree_sync_check(values.pop("path"))
    function = getattr(engine, f"rtree_{command}")
    result: dict[str, Any] = function(**values)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Run a CLI operation with stable, machine-readable exit codes."""
    _configure_output_streams()
    args = _parser().parse_args(argv)
    if args.command == "mcp":
        return mcp_server.main()
    _configure_input_stream()
    result = _dispatch(args)
    text = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
    stream = getattr(sys.stdout, "buffer", None)
    if args.json and stream is not None:
        stream.write((text + "\n").encode("utf-8"))
        stream.flush()
    else:
        output = ""
        if not args.json:
            outcome = "通过" if result.get("ok") else "需处理"
            output += f"{args.command}: {outcome}\n"
        output += text + "\n"
        try:
            sys.stdout.write(output)
            sys.stdout.flush()
        except UnicodeEncodeError:
            binary_stream = getattr(sys.stdout, "buffer", None)
            if binary_stream is None:
                raise
            binary_stream.write(output.encode("utf-8"))
            binary_stream.flush()
    if result.get("needs_confirmation") and not result.get("ok"):
        return 2
    return 0 if result.get("ok") else 1
