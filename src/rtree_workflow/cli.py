"""Command-line interface for the rtree-workflow v3 toolchain."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from . import engine, install_skills, mcp_server
from .models import WorkflowError

_Json = dict[str, Any]


def _configure_stream(stream: Any) -> None:
    """Configure a text stream for loss-tolerant UTF-8 output."""
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def _configure_output_streams() -> None:
    """Use UTF-8 for CLI diagnostics and command output."""
    _configure_stream(sys.stdout)
    _configure_stream(sys.stderr)


def _add_json_flag(parser: argparse.ArgumentParser) -> None:
    """Attach a --json flag that works globally and per subcommand."""
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Print a single machine-readable JSON document.",
    )


def _add_path_arg(parser: argparse.ArgumentParser) -> None:
    """Attach the optional target project path argument."""
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Target project root directory (default: current directory).",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the full rtree CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="rtree",
        description=(
            "rtree-workflow CLI: setup, inspect, validate, publish, push, "
            "archive local branches, fold state, and install Skills. "
            "Exit codes: 0=ok, 1=failure, 2=confirmation or decision needed "
            "(argparse usage errors also exit 2). --json is accepted globally "
            "and on every subcommand."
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
        "setup", help="Initialize, adopt, refresh, or migrate a project."
    )
    _add_path_arg(p_setup)
    p_setup.add_argument("--lang", choices=("en", "zh"), default="en")
    p_setup.add_argument("--dry-run", action="store_true")
    p_setup.add_argument("--no-hooks", action="store_true")
    p_setup.add_argument(
        "--no-git", action="store_true", help="Do not initialize Git."
    )
    p_setup.add_argument("--publish-branch", metavar="NAME", default=None)
    p_setup.add_argument("--converge-publish-branch", action="store_true")
    p_setup.add_argument(
        "--migrate-root",
        nargs="+",
        action="extend",
        default=[],
        metavar="NAME",
        help="Move conflicting root entry into .rtree/<name>.",
    )
    p_setup.add_argument(
        "--exempt-root",
        nargs="+",
        action="extend",
        default=[],
        metavar="NAME",
        help="Keep root entry in place and register as exempt.",
    )
    _add_json_flag(p_setup)

    p_validate = commands.add_parser(
        "validate", help="Run the read-only workflow validation gate."
    )
    _add_path_arg(p_validate)
    _add_json_flag(p_validate)

    p_publish = commands.add_parser(
        "publish",
        help="Create a clean public commit on the publish branch.",
    )
    _add_path_arg(p_publish)
    p_publish.add_argument("-m", "--message", default=None)
    p_publish.add_argument("--version", default=None)
    p_publish.add_argument("--source", default=None)
    p_publish.add_argument("--upstream-commit", default=None)
    p_publish.add_argument(
        "--strategy",
        choices=("ff_only", "allow_clean_merge"),
        default="ff_only",
    )
    p_publish.add_argument("--allow-dirty", action="store_true")
    p_publish.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_publish)

    p_push = commands.add_parser(
        "push",
        help="Push only the publish branch and an optional version tag.",
    )
    _add_path_arg(p_push)
    p_push.add_argument("remote", help="Git remote name, e.g. origin.")
    p_push.add_argument("--version", default=None)
    p_push.add_argument("--remote-branch", default=None)
    p_push.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_push)

    p_branch = commands.add_parser(
        "branch", help="Manage local development branches."
    )
    branch_sub = p_branch.add_subparsers(
        dest="branch_command", required=True
    )
    p_close = branch_sub.add_parser(
        "close", help="Close a merged or abandoned local branch."
    )
    _add_path_arg(p_close)
    p_close.add_argument("--branch", required=True, metavar="NAME")
    p_close.add_argument(
        "--mode", required=True, choices=("merged", "abandoned")
    )
    p_close.add_argument("--reason", default=None)
    p_close.add_argument("--superseded-by", default=None)
    p_close.add_argument("--keep-tag", action="store_true")
    p_close.add_argument("--dry-run", action="store_true")
    p_close.add_argument("--confirmed", action="store_true")
    p_close.add_argument("--confirm-token", default=None)
    _add_json_flag(p_close)

    p_state = commands.add_parser("state", help="Maintain .rtree/STATE.md.")
    state_sub = p_state.add_subparsers(
        dest="state_command", required=True
    )
    p_fold = state_sub.add_parser(
        "fold", help="Fold completed STATE.md stages older than keep-recent."
    )
    _add_path_arg(p_fold)
    p_fold.add_argument(
        "--keep-recent", type=int, default=2, metavar="N"
    )
    p_fold.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_fold)

    p_skills = commands.add_parser(
        "install-skills", help="Install the bundled Skill for agent hosts."
    )
    p_skills.add_argument(
        "--target",
        nargs="+",
        action="extend",
        choices=("claude", "cursor", "codex", "gemini", "all"),
        default=[],
        metavar="TARGET",
        help="One or more of claude, cursor, codex, gemini, all.",
    )
    p_skills.add_argument(
        "--project",
        metavar="PATH",
        default=None,
        help="Install host target directories under this project root.",
    )
    p_skills.add_argument(
        "--dir",
        metavar="PATH",
        default=None,
        help="Extra custom directory receiving rtree-workflow/SKILL.md.",
    )
    p_skills.add_argument("--dry-run", action="store_true")
    _add_json_flag(p_skills)

    p_mcp = commands.add_parser(
        "mcp", help="Run the 4-tool stdio MCP server on stdin/stdout."
    )
    _add_json_flag(p_mcp)
    return parser


def _build_root_resolutions(
    migrate_roots: Sequence[str],
    exempt_roots: Sequence[str],
) -> dict[str, str] | None:
    """Combine --migrate-root and --exempt-root into a resolution map."""
    resolutions: dict[str, str] = {}
    owners: dict[str, str] = {}
    for flag, names in (
        ("--migrate-root", migrate_roots),
        ("--exempt-root", exempt_roots),
    ):
        for name in names:
            key = name.casefold()
            if key in owners:
                raise WorkflowError(
                    f"Conflicting root resolution for {name!r}: passed to "
                    f"{owners[key]} and {flag} (or repeated). Pass each root "
                    "name only once."
                )
            owners[key] = flag
            resolutions[name] = (
                "migrate" if flag == "--migrate-root" else "exempt"
            )
    return resolutions or None


def _prompt_root_resolutions(
    conflicts: list[Any],
) -> dict[str, str] | None:
    """Interactively resolve conflicting root entries on a TTY."""
    chosen: dict[str, str] = {}
    for item in conflicts:
        if not isinstance(item, dict) or "name" not in item:
            continue
        name = str(item["name"])
        while True:
            sys.stdout.write(
                f"Root entry '{name}' conflicts with workspace hygiene.\n"
                "  [m]igrate into .rtree/ / [e]xempt in place / [a]bort: ",
            )
            sys.stdout.flush()
            answer = sys.stdin.readline()
            if not answer:
                sys.stdout.write("\n")
                return None
            token = answer.strip().casefold()
            if token in ("m", "migrate"):
                chosen[name] = "migrate"
                break
            if token in ("e", "exempt"):
                chosen[name] = "exempt"
                break
            if token in ("a", "abort"):
                return None
            sys.stdout.write("Please enter m, e, or a.\n")
    return chosen


def _exit_code(result: _Json) -> int:
    """Map an engine result dict to exit code 0, 1, or 2."""
    if result.get("needs_decision"):
        return 2
    if result.get("needs_confirmation") and not (
        result.get("dry_run") and result.get("ok")
    ):
        return 2
    return 0 if result.get("ok") else 1


def _short(oid: object) -> str:
    """Shorten a commit OID for readable output."""
    text = str(oid or "")
    return text[:10] if text else "(none)"


def _lines(title: str, items: Sequence[Any]) -> list[str]:
    """Render a labeled bullet list when non-empty."""
    if not items:
        return []
    return [f"{title}:", *(f"  - {item}" for item in items)]


def _common_notes(result: _Json) -> list[str]:
    """Render error, warnings, and tips blocks shared by commands."""
    out: list[str] = []
    if result.get("error"):
        out.append(f"ERROR: {result['error']}")
    out.extend(_lines("Warnings", result.get("warnings") or []))
    out.extend(_lines("Tips", result.get("tips") or []))
    out.extend(
        _lines("Message warnings", result.get("message_warnings") or [])
    )
    return out


def _next_steps(command: str, result: _Json) -> list[str]:
    """Suggest concise follow-up commands for the given command."""
    path = result.get("path", ".")
    if result.get("needs_decision"):
        return [
            "Next:",
            "  rtree setup " + str(path) + " --exempt-root <NAME>",
            "  # or use --migrate-root instead",
            "  (re-run with --json for machine-readable conflicts)",
        ]
    if result.get("needs_confirmation") and command == "branch close":
        token = result.get("confirm_token", "<TOKEN>")
        branch = result.get("branch", "<BRANCH>")
        reason = result.get("reason") or "<REASON>"
        return [
            "Next (review plan above, then confirm):",
            f"  rtree branch close {path} --branch {branch} --mode abandoned",
            f"    --reason \"{reason}\" --confirmed --confirm-token {token}",
        ]
    if not result.get("ok"):
        return []
    if command == "setup":
        return [
            "Next:",
            f"  rtree validate {path}",
            "  rtree install-skills --target all   # optional agent Skill",
        ]
    if command == "validate" and result.get("warnings"):
        return ["Next: review warnings; fold old stages: rtree state fold"]
    if command == "publish" and result.get("dry_run"):
        return ['Next: run rtree publish with -m "<message>" to publish.']
    if command == "publish" and result.get("ok"):
        return [
            "Next (explicit push, MCP never pushes):",
            f"  rtree push {path} origin --dry-run",
        ]
    return []


def _format_inspect(result: _Json) -> list[str]:
    """Format human-readable inspect summary lines."""
    git = result.get("git") or {}
    manifest = result.get("manifest") or {}
    hooks = result.get("hooks") or {}
    status = manifest.get("status")
    current = git.get("current_branch")
    pub_branch = git.get("publish_branch")
    out = [
        f"Path:           {result.get('path', '')}",
        f"State:          {result.get('state')} (manifest: {status})",
        f"Branch:         current={current} publish={pub_branch}",
        f"Dirty files:    {git.get('dirty_count', 0)}",
        f"Hooks:          {hooks.get('status')}",
    ]
    conflicts = [
        c.get("name")
        for c in result.get("root_conflicts") or []
        if isinstance(c, dict)
    ]
    out.extend(_lines("Unresolved root conflicts", conflicts))
    return out


def _format_setup(result: _Json) -> list[str]:
    """Format human-readable setup summary lines."""
    if result.get("needs_decision"):
        out = [str(result.get("message", "Decision required."))]
        names = [
            c.get("name")
            for c in result.get("root_conflicts") or []
            if isinstance(c, dict)
        ]
        out.extend(_lines("Conflicting root entries", names))
        return out
    dry = " (dry-run)" if result.get("dry_run") else ""
    out = [
        f"Path:           {result.get('path', '')}{dry}",
        f"Publish branch: {result.get('publish_branch')}",
        f"Hooks:          {(result.get('hooks') or {}).get('status')}",
    ]
    label = "Planned changes" if result.get("dry_run") else "Changes"
    out.extend(_lines(label, result.get("changes") or []))
    files = result.get("files") or {}
    created = files.get("create") or []
    updated = files.get("update") or []
    if created or updated:
        out.append(
            f"Files:          create={len(created)} update={len(updated)}"
        )
    return out


def _format_validate(result: _Json) -> list[str]:
    """Format human-readable validate summary lines."""
    metrics = result.get("metrics") or {}
    md_count = metrics.get("markdown_files", "")
    out = [
        f"Path:           {result.get('path', '')}",
        f"State:          {result.get('state', '')} files={md_count}",
    ]
    out.extend(_lines("Errors", result.get("errors") or []))
    violations = [
        f"{v.get('path')}: {v.get('reason')}"
        for v in result.get("violations") or []
        if isinstance(v, dict)
    ]
    out.extend(_lines("Policy violations", violations))
    return out


def _format_publish(result: _Json) -> list[str]:
    """Format human-readable publish summary lines."""
    dry = " (dry-run)" if result.get("dry_run") else ""
    audit = result.get("audit") or {}
    pub_commit = _short(result.get("publish_commit"))
    changed = result.get("changed")
    out = [
        f"Publish branch: {result.get('publish_branch')}{dry}",
        f"Source commit:  {_short(result.get('source_commit'))}",
        f"Publish commit: {pub_commit} (changed={changed})",
        f"Pending commits: {len(result.get('pending_commits') or [])}",
    ]
    out.extend(_lines("Audit violations", audit.get("violations") or []))
    out.extend(_lines("Dirty files", result.get("dirty_files") or []))
    if result.get("tags"):
        out.append(f"Tags:           {result['tags']}")
    return out


def _format_simple(command: str, result: _Json) -> list[str]:
    """Format human-readable summary for push/close/fold/skills."""
    if command == "push":
        dry = " (dry-run)" if result.get("dry_run") else ""
        branch = result.get("remote_branch") or result.get("publish_branch")
        out = [
            f"Remote:         {result.get('remote')} branch={branch}{dry}",
            f"Pushed:         {result.get('pushed')}",
        ]
        out.extend(_lines("Refspecs", result.get("refspecs") or []))
        if result.get("output"):
            text = str(result["output"]).strip()
            out.append(f"Git output:     {text}")
        return out
    if command == "branch close":
        branch_name = result.get("branch")
        mode = result.get("mode")
        executed = result.get("executed")
        deleted = result.get("deleted")
        dry_flag = result.get("dry_run")
        out = [
            f"Branch:         {branch_name} mode={mode}",
            f"Executed:       {executed} deleted={deleted} dry_run={dry_flag}",
        ]
        if result.get("confirm_token"):
            out.append(f"Confirm token:  {result['confirm_token']}")
        if result.get("archive_ref"):
            out.append(f"Archive tag:    {result['archive_ref']}")
        if result.get("message"):
            out.append(str(result["message"]))
        return out
    if command == "state fold":
        file_name = result.get("file", ".rtree/STATE.md")
        changed = result.get("changed")
        written = result.get("written")
        before = result.get("lines_before")
        after = result.get("lines_after")
        return [
            f"File:           {file_name} dry_run={result.get('dry_run')}",
            f"Changed:        {changed} written={written}",
            f"Lines:          {before} -> {after}",
            *_lines("Folded stages", result.get("folded_stages") or []),
        ]
    if command == "install-skills":
        entries = [
            f"{i.get('target')}: {i.get('status')} -> {i.get('path')}"
            for i in result.get("installed") or []
            if isinstance(i, dict)
        ]
        return [
            f"Dry-run:        {result.get('dry_run')}",
            *_lines("Skill targets", entries),
        ]
    return []


def _format_human(command: str, result: _Json) -> str:
    """Render a concise grouped English summary for a command result."""
    code = _exit_code(result)
    tag = "OK" if code == 0 else ("WARN" if code == 2 else "FAIL")
    out = [f"{tag}  {command}"]
    if command == "inspect":
        out.extend(_format_inspect(result))
    elif command == "setup":
        out.extend(_format_setup(result))
    elif command == "validate":
        out.extend(_format_validate(result))
    elif command == "publish":
        out.extend(_format_publish(result))
    else:
        out.extend(_format_simple(command, result))
    out.extend(_common_notes(result))
    out.extend(_next_steps(command, result))
    return "\n".join(out)


def _emit(command: str, result: _Json, as_json: bool) -> int:
    """Write either pure JSON or a readable summary and return exit code."""
    if as_json:
        sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(_format_human(command, result) + "\n")
    sys.stdout.flush()
    return _exit_code(result)


def _run_setup(args: argparse.Namespace, as_json: bool) -> int:
    """Run setup, optionally resolving root conflicts on a TTY."""
    resolutions = _build_root_resolutions(
        args.migrate_root, args.exempt_root
    )
    kwargs: dict[str, Any] = {
        "lang": args.lang,
        "dry_run": args.dry_run,
        "init_git": not args.no_git,
        "no_hooks": args.no_hooks,
        "publish_branch": args.publish_branch,
        "root_resolutions": resolutions,
        "converge_publish_branch": args.converge_publish_branch,
    }
    result = engine.rtree_setup(args.path, **kwargs)
    is_tty = sys.stdin.isatty() and sys.stdout.isatty()
    if result.get("needs_decision") and not as_json and is_tty:
        sys.stdout.write(_format_human("setup", result) + "\n")
        chosen = _prompt_root_resolutions(result.get("root_conflicts") or [])
        if chosen is None:
            abort_result: _Json = {
                "ok": False,
                "needs_decision": True,
                "path": result.get("path", args.path),
                "aborted": True,
                "message": "Setup aborted by user before resolving conflicts.",
                "root_conflicts": result.get("root_conflicts", []),
            }
            return _emit("setup", abort_result, False)
        merged: dict[str, str] = dict(resolutions or {})
        merged.update(chosen)
        kwargs["root_resolutions"] = merged
        result = engine.rtree_setup(args.path, **kwargs)
    return _emit("setup", result, as_json)


def _command_label(args: argparse.Namespace) -> str:
    """Resolve nested subcommands to a readable command label."""
    if args.command == "branch":
        return "branch close"
    if args.command == "state":
        return "state fold"
    return str(args.command)


def _dispatch_command(args: argparse.Namespace, command: str) -> int:
    """Execute a non-MCP CLI subcommand and emit its result."""
    as_json = bool(getattr(args, "json", False))
    if command == "inspect":
        return _emit(command, engine.rtree_inspect(args.path), as_json)
    if command == "setup":
        return _run_setup(args, as_json)
    if command == "validate":
        return _emit(command, engine.rtree_validate(args.path), as_json)
    if command == "publish":
        result = engine.rtree_publish(
            args.path,
            message=args.message,
            version=args.version,
            source=args.source,
            upstream_commit=args.upstream_commit,
            strategy=args.strategy,
            allow_dirty=args.allow_dirty,
            dry_run=args.dry_run,
        )
        return _emit(command, result, as_json)
    if command == "push":
        result = engine.rtree_push(
            args.path,
            args.remote,
            version=args.version,
            remote_branch=args.remote_branch,
            dry_run=args.dry_run,
        )
        return _emit(command, result, as_json)
    if command == "branch close":
        result = engine.rtree_close_branch(
            args.path,
            branch=args.branch,
            mode=args.mode,
            reason=args.reason,
            superseded_by=args.superseded_by,
            keep_tag=args.keep_tag,
            dry_run=args.dry_run,
            confirmed=args.confirmed,
            confirm_token=args.confirm_token,
        )
        return _emit(command, result, as_json)
    if command == "state fold":
        result = engine.rtree_state_fold(
            args.path,
            keep_recent=args.keep_recent,
            dry_run=args.dry_run,
        )
        return _emit(command, result, as_json)
    if command == "install-skills":
        result = install_skills(
            targets=args.target,
            project_root=args.project,
            custom_dir=args.dir,
            dry_run=args.dry_run,
        )
        return _emit(command, result, as_json)
    raise WorkflowError(f"Unsupported command: {command}")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the rtree CLI and return its process exit code."""
    _configure_output_streams()
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "mcp":
        return mcp_server.main([])
    command = _command_label(args)
    try:
        return _dispatch_command(args, command)
    except WorkflowError as exc:
        failure: _Json = {"ok": False, "error": str(exc)}
        return _emit(command, failure, bool(getattr(args, "json", False)))


__all__ = ["build_parser", "main"]
