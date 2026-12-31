"""Command-line interface for the rtree-workflow v4 toolchain."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import engine, install_skills
from .models import WorkflowError

_Json = dict[str, Any]


def _configure_stream(stream: Any) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def _configure_output_streams() -> None:
    _configure_stream(sys.stdout)
    _configure_stream(sys.stderr)


def _add_json_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json", action="store_true", default=argparse.SUPPRESS,
        help="Print a single machine-readable JSON document.",
    )


def _add_path_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "path", nargs="?", default=".",
        help="Target project root directory (default: current directory).",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the 8-leaf-command rtree v4 CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="rtree",
        description=(
            "rtree-workflow CLI: inspect, setup, validate, audit, publish, "
            "push, branch close, and install-skills. "
            "Exit codes: 0=ok, 1=failure, 2=confirmation/decision needed."
        ),
    )
    _add_json_flag(parser)
    commands = parser.add_subparsers(dest="command", required=True)

    p_inspect = commands.add_parser(
        "inspect", help="Inspect project, Git, manifest, and hook state."
    )
    _add_path_arg(p_inspect)
    _add_json_flag(p_inspect)

    p_setup = commands.add_parser(
        "setup", help="Initialize or refresh the two-branch R-Tree layout."
    )
    _add_path_arg(p_setup)
    p_setup.add_argument("--lang", choices=("en", "zh"), default="en")
    p_setup.add_argument("--dry-run", action="store_true")
    p_setup.add_argument("--no-hooks", action="store_true")
    p_setup.add_argument("--publish-branch", metavar="NAME", default=None)
    _add_json_flag(p_setup)

    p_validate = commands.add_parser(
        "validate", help="Run the read-only workflow validation gate."
    )
    _add_path_arg(p_validate)
    _add_json_flag(p_validate)

    p_audit = commands.add_parser(
        "audit",
        help="Collect deterministic hygiene facts for AI review.",
    )
    _add_path_arg(p_audit)
    p_audit.add_argument(
        "--limit", type=int, default=30, metavar="N",
        help="Max recent fix/revert/refactor/bug commits to list (default: 30).",
    )
    _add_json_flag(p_audit)

    p_publish = commands.add_parser(
        "publish",
        help="Project a clean public commit on the publish branch.",
    )
    _add_path_arg(p_publish)
    group = p_publish.add_mutually_exclusive_group()
    group.add_argument(
        "-m", "--message", action="append", default=None, metavar="TEXT",
        help=(
            "Public commit message (repeatable; segments joined by a blank line). "
            "Format: '<type>(<scope>): <summary>' then a blank line and '- <change>' bullets."
        ),
    )
    group.add_argument(
        "-F", "--file", default=None, metavar="PATH",
        help="Read the commit message from PATH, or from stdin when PATH is '-'.",
    )
    p_publish.add_argument("--version", default=None, help="Version tag vX.Y.Z.")
    p_publish.add_argument("--source", default=None, help="Source commit (default: rtree-workflow tip).")
    p_publish.add_argument(
        "--merge-pr", action="append", default=None, dest="merge_prs", metavar="REF",
        help=(
            "External PR commit/ref to mark as merged (repeatable for Octopus Merge). "
            "Adds the PR tip(s) as parent(s) of the public commit."
        ),
    )
    p_publish.add_argument("--allow-dirty", action="store_true")
    p_publish.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_publish)

    p_push = commands.add_parser(
        "push",
        help="Push only the publish branch and an optional version tag.",
    )
    p_push.add_argument("path", nargs="?", default=None, help="Target project root directory (default: current directory).")
    p_push.add_argument("remote", nargs="?", default=None, help="Git remote name (default: origin).")
    p_push.add_argument("--version", default=None)
    p_push.add_argument("--remote-branch", default=None)
    p_push.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_push)

    p_branch = commands.add_parser(
        "branch", help="Manage local development branches."
    )
    branch_sub = p_branch.add_subparsers(dest="branch_command", required=True)
    p_close = branch_sub.add_parser(
        "close", help="Close a merged or abandoned local branch."
    )
    _add_path_arg(p_close)
    p_close.add_argument("--branch", required=True, metavar="NAME")
    p_close.add_argument("--mode", required=True, choices=("merged", "abandoned"))
    p_close.add_argument("--reason", default=None)
    p_close.add_argument("--keep-tag", action="store_true")
    p_close.add_argument("--yes", action="store_true", help="Confirm abandonment without a second prompt.")
    p_close.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_close)

    p_skills = commands.add_parser(
        "install-skills", help="Install the bundled Skill for agent hosts."
    )
    p_skills.add_argument(
        "--target", nargs="+", action="extend",
        choices=("claude", "cursor", "codex", "gemini", "all"),
        default=[], metavar="TARGET",
        help="One or more of claude, cursor, codex, gemini.",
    )
    p_skills.add_argument("--project", metavar="PATH", default=None)
    p_skills.add_argument("--dir", metavar="PATH", default=None)
    p_skills.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_skills)
    return parser


def _read_publish_message(args: argparse.Namespace) -> str | None:
    if getattr(args, "file", None):
        if args.file == "-":
            return sys.stdin.read()
        try:
            return Path(args.file).read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise WorkflowError(f"Cannot read message file {args.file!r}: {exc}") from exc
    if getattr(args, "message", None):
        return "\n\n".join(args.message)
    return None


def _resolve_push_args(
    raw_path: str | None, raw_remote: str | None,
) -> tuple[str, str]:
    """Disambiguate optional positional [path] [remote] for rtree push."""
    if raw_path is None and raw_remote is None:
        return (".", "origin")
    if raw_remote is not None:
        return (raw_path or ".", raw_remote)
    assert raw_path is not None
    if (
        Path(raw_path).is_dir()
        or raw_path in {".", ".."}
        or "/" in raw_path
        or "\\" in raw_path
    ):
        return (raw_path, "origin")
    return (".", raw_path)


def _command_label(args: argparse.Namespace) -> str:
    if args.command == "branch":
        return f"branch {args.branch_command}"
    return args.command


def _emit(command: str, result: _Json, as_json: bool) -> int:
    if as_json:
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    elif result.get("ok"):
        sys.stdout.write(f"rtree {command}: ok\n")
        for key in ("changes", "warnings", "tips", "errors"):
            values = result.get(key)
            if isinstance(values, list):
                for item in values:
                    sys.stdout.write(f"  - {item}\n")
    else:
        sys.stderr.write(f"rtree {command}: {result.get('error') or result.get('errors') or 'failed'}\n")
        for item in result.get("errors") or []:
            sys.stderr.write(f"  - {item}\n")
        for item in result.get("warnings") or []:
            sys.stderr.write(f"  warning: {item}\n")
    if result.get("ok"):
        return 0
    if result.get("needs_confirmation") or result.get("needs_decision"):
        return 2
    return 1


def _dispatch(args: argparse.Namespace) -> int:
    command = _command_label(args)
    as_json = bool(getattr(args, "json", False))
    if command == "inspect":
        result = engine.rtree_inspect(args.path)
    elif command == "setup":
        kwargs: dict[str, Any] = {"lang": args.lang, "dry_run": args.dry_run}
        if args.no_hooks:
            kwargs["no_hooks"] = True
        if args.publish_branch:
            kwargs["publish_branch"] = args.publish_branch
        result = engine.rtree_setup(args.path, **kwargs)
    elif command == "validate":
        result = engine.rtree_validate(args.path)
    elif command == "audit":
        result = engine.rtree_audit(args.path, limit=args.limit)
    elif command == "publish":
        result = engine.rtree_publish(
            args.path, message=_read_publish_message(args),
            source=args.source, version=args.version,
            merge_prs=args.merge_prs,
            allow_dirty=args.allow_dirty, dry_run=args.dry_run,
        )
    elif command == "push":
        push_path, push_remote = _resolve_push_args(args.path, args.remote)
        result = engine.rtree_push(
            push_path, remote=push_remote,
            remote_branch=args.remote_branch, version=args.version,
            dry_run=args.dry_run,
        )
    elif command == "branch close":
        result = engine.rtree_close_branch(
            args.path, branch=args.branch, mode=args.mode,
            reason=args.reason, keep_tag=args.keep_tag,
            dry_run=args.dry_run, yes=args.yes,
        )
    elif command == "install-skills":
        result = install_skills(
            targets=args.target, project_root=args.project,
            custom_dir=args.dir, dry_run=args.dry_run,
        )
    else:
        raise WorkflowError(f"Unsupported command: {command}")
    return _emit(command, result, as_json)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the rtree CLI and return its process exit code."""
    _configure_output_streams()
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    command = _command_label(args)
    try:
        return _dispatch(args)
    except WorkflowError as exc:
        failure: _Json = {"ok": False, "error": str(exc)}
        return _emit(command, failure, bool(getattr(args, "json", False)))


__all__ = ["build_parser", "main"]
