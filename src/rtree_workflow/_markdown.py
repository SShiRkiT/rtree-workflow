"""Read-only Markdown gates and focused root-entry upgrades."""

import html
import re
from pathlib import Path
from typing import Iterator
from urllib.parse import unquote, urlsplit

from .models import WORKFLOW_BRANCH

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_INLINE_CODE = re.compile(r"(`+)(?!`)(?:(?!\1).)*?\1(?!`)")
_INLINE_LINK = re.compile(
    r"(?<!\\)\]\(\s*(?:<(?P<angle>[^>]+)>|"
    r"(?P<bare>(?:\\.|[^\s()\\]|\([^()]*\))+))"
    r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)"
)
_REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))")
_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_OLD_RULE = re.compile(r"^(?:[一二三四五六七八九十\d]+[、.．]\s*)?"
                       r"R-Tree 核心工作流铁律$")
_OLD_REF = re.compile(r"(?<![\w./-])workflow(?![\w./-])")
_ISOLATION = re.compile(r"分支|钩子|远端|branches?|hooks?|refs/", re.I)
_MISC = ".rtree/.misc/"
_COMMAND_SECTION = re.compile(r"命令|\bcommands?\b", re.I)
_TABLE_CELL = re.compile(r"(?<!\\)\|")
_PLACEHOLDER = re.compile(r"\{\{[^{}\n]+\}\}")


def _without_comments(text: str) -> str:
    return _COMMENT.sub(lambda match: "\n" * match[0].count("\n"), text)


def _unfenced(text: str) -> Iterator[tuple[int, str]]:
    fence = ""
    for index, line in enumerate(text.splitlines(), 1):
        opening = _FENCE.match(line)
        if opening:
            delimiter = opening[1]
            if not fence:
                fence = delimiter
                continue
            if delimiter.startswith(fence) and not line[
                opening.end():].strip():
                fence = ""
                continue
        if not fence:
            yield index, line


def broken_links(root: Path, file: Path, text: str) -> list[tuple[int, str]]:
    """Report missing relative paths from Markdown links and definitions."""
    errors: list[tuple[int, str]] = []
    for index, line in _unfenced(_without_comments(text)):
        # Preserve columns because an inline-code label may belong to a link.
        cleaned = _INLINE_CODE.sub(lambda match: " " * len(match[0]), line)
        targets = [
            match["angle"] or match["bare"]
            for match in _INLINE_LINK.finditer(cleaned)
        ]
        ref = _REFERENCE.match(cleaned)
        if ref:
            targets.append(ref[1] or ref[2])
        for target in targets:
            target = html.unescape(re.sub(r"\\([()\[\] ])", r"\1", target))
            try:
                pieces = urlsplit(target)
            except ValueError:
                errors.append((index, target))
                continue
            if pieces.scheme or pieces.netloc or not pieces.path:
                continue
            name = unquote(pieces.path)
            if name.startswith("/"):
                continue
            try:
                resolved = (file.parent / name).resolve()
                optional = (
                    root / ".rtree/.misc", root / ".rtree/.scratch"
                )
                if resolved not in optional and not resolved.exists():
                    errors.append((index, target))
            except (OSError, RuntimeError, ValueError):
                errors.append((index, target))
    return errors


def placeholders(text: str) -> list[tuple[int, str]]:
    """Find unresolved double-brace placeholders outside comments/fences."""
    return [
        (index, match[0])
        for index, line in _unfenced(_without_comments(text))
        for match in _PLACEHOLDER.finditer(line)
    ]


def _branch_line(line: str) -> str:
    if not _ISOLATION.search(line):
        return line
    if not _HEADING.match(line) and not re.match(r"^\s*[-*+]\s+", line):
        if not re.search(r"`workflow`\s*(?:分支|branch)|分支\s*`workflow`", line):
            return line
    line = line.replace("refs/heads/workflow", f"refs/heads/{WORKFLOW_BRANCH}")
    return _OLD_REF.sub(WORKFLOW_BRANCH, line)


def _misc_route(line: str) -> bool:
    return _MISC in line and bool(re.match(r"^\s*[|*+-]", line))


def _entry_lines(text: str) -> Iterator[tuple[int, str, bool]]:
    command_level = 0
    for index, line in _unfenced(_without_comments(text)):
        heading = _HEADING.match(line)
        if heading:
            level = len(heading[1])
            if command_level and level <= command_level:
                command_level = 0
            if _COMMAND_SECTION.search(heading[2]):
                command_level = level
        yield index, line, bool(command_level)


def agents_drift(text: str) -> list[str]:
    """Identify obsolete work rules, missing optional routes, and old refs."""
    lines = list(_entry_lines(text))
    codes: list[str] = []
    if any(
        (match := _HEADING.match(line)) and _OLD_RULE.match(match[2])
        for _, line, _ in lines
    ):
        codes.append("legacy_rules_section")
    if not any(_misc_route(line) for _, line, _ in lines):
        codes.append("missing_misc_route")
    if any(_branch_line(line) != line for _, line, commands in lines
           if not commands):
        codes.append("legacy_workflow_branch")
    return codes


def upgrade_agents(text: str, canonical: str) -> str:
    """Apply only the three supported, targeted entry-point migrations."""
    changes = agents_drift(text)
    if not changes and text.count(_MISC) < 2:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    active = {index: commands for index, _, commands in _entry_lines(text)}
    found_route = False
    remove_level = 0
    result: list[str] = []
    for index, line in enumerate(text.splitlines(keepends=True), 1):
        stripped = line.rstrip("\r\n")
        heading = _HEADING.match(stripped) if index in active else None
        if remove_level and heading and len(heading[1]) <= remove_level:
            remove_level = 0
        if remove_level:
            continue
        if heading and _OLD_RULE.match(heading[2]):
            remove_level = len(heading[1])
            continue
        if index in active:
            if _misc_route(stripped):
                duplicate = re.search(r"\]\(<?\.rtree/\.misc/", stripped)
                if found_route and duplicate:
                    continue
                found_route = True
            if not active[index]:
                line = _branch_line(stripped) + line[len(stripped):]
        result.append(line)

    if not found_route:
        route = next(
            line for line in canonical.splitlines()
            if line.startswith("|") and _MISC in line
        )
        anchor = next(
            (index for index, line in enumerate(result)
             if "[.scratch/]" in line and line.lstrip().startswith("|")),
            None,
        )
        if anchor is not None:
            if not result[anchor].endswith(("\r", "\n")):
                result[anchor] += newline
            width = len(_TABLE_CELL.split(result[anchor].strip().strip("|")))
            columns = _TABLE_CELL.split(route.strip("|"))
            if width > len(columns):
                columns.extend([" 按需 "] + [" — "] * (width - len(columns) - 1))
            result.insert(anchor + 1, "|" + "|".join(columns) + "|" + newline)
        else:
            if result and not result[-1].endswith(("\r", "\n")):
                result[-1] += newline
            link = re.search(r"\[.*?\]\(\.rtree/\.misc/\).*?(?=\s*\|$)", route)
            if link:
                result.append(f"{newline}- {link[0]}{newline}")
    return "".join(result)
