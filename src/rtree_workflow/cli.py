"""Command-line interface to the six core operations and stdio server."""

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from . import engine, mcp_server


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rtree-workflow")
    parser.add_argument("--json", action="store_true", help="输出原始 JSON")
    commands = parser.add_subparsers(dest="command", required=True)
    summaries = {
        "inspect": "检查目标目录、Git 和规则",
        "plan": "生成只读初始化或接管提案",
        "apply": "应用已预检的提案",
        "validate": "只读校验工作流规范",
        "upgrade": "无损更新受管钩子及清单",
        "snapshot": "免切分支提交工作流元数据",
    }
    for name, summary in summaries.items():
        sub = commands.add_parser(name, help=summary)
        sub.add_argument("path", nargs="?", default=".", help="项目根目录")
        sub.add_argument("--json", action="store_true",
            default=argparse.SUPPRESS,
                         help="输出原始 JSON")
        if name in ("plan", "apply"):
            sub.add_argument("--mode", choices=("takeover", "non_invasive"),
                             default="takeover")
        if name == "apply":
            sub.add_argument("--init-git",
                action=argparse.BooleanOptionalAction,
                             default=True)
            sub.add_argument("--confirmed", action="store_true")
            sub.add_argument("--expected-fingerprint", help="已确认提案的指纹")
        if name == "upgrade":
            sub.add_argument("--dry-run", action="store_true")
            sub.add_argument("--upgrade-root-agents", action="store_true")
        if name == "snapshot":
            sub.add_argument("--message", "-m",
                default=engine.SNAPSHOT_MESSAGE)
    commands.add_parser("mcp", help="启动只使用标准输入输出的 MCP 服务")
    return parser


def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    function = getattr(engine, f"rtree_{args.command}")
    values = vars(args).copy()
    values.pop("command")
    values.pop("json", None)
    result: dict[str, Any] = function(**values)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    """Run a CLI operation with stable, machine-readable exit codes."""
    args = _parser().parse_args(argv)
    if args.command == "mcp":
        return mcp_server.main()
    result = _dispatch(args)
    text = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
    stream = getattr(sys.stdout, "buffer", None)
    if args.json and stream is not None:
        stream.write((text + "\n").encode("utf-8"))
        stream.flush()
    else:
        try:
            if not args.json:
                outcome = "通过" if result.get("ok") else "需处理"
                print(f"{args.command}: {outcome}")
            print(text)
        except UnicodeEncodeError:
            print(json.dumps(result, indent=2, sort_keys=True))
    if result.get("needs_confirmation") and not result.get("ok"):
        return 2
    return 0 if result.get("ok") else 1
