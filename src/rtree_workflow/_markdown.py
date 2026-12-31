"""Deterministic Markdown block management, links, and placeholder checks."""

from __future__ import annotations

import html
import posixpath
import re
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import unquote, urlsplit

from .models import RTREE_BLOCK_BEGIN, RTREE_BLOCK_END, WorkflowError

RTREE_BEGIN = RTREE_BLOCK_BEGIN
RTREE_END = RTREE_BLOCK_END

_FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_INLINE_CODE = re.compile(r"(\x60+)(?!\x60)(?:(?!\1).)*?\1(?!\x60)")
_INLINE_LINK = re.compile(
    r"(?<!\\)\]\(\s*(?:<(?P<angle>[^>]+)>|"
    r"(?P<bare>(?:\\.|[^\s()\\]|\([^()]*\))+))"
    r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)"
)
_REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))")
_PLACEHOLDER = re.compile(r"\{\{[^{}\n]+\}\}")
_RTREE_MARKER = re.compile(r"<!--\s*rtree-(begin|end)\s*-->")
_RTREE_ANY = re.compile(r"<!--\s*rtree-(?:begin|end)\s*-->")
_RTREE_RAW_MARKER = re.compile(r"rtree-(?:begin|end)")
_BRACKET_HINT = re.compile(r"\[([^\[\]\n]{2,})\](?![\[(])")
_TBD_TOKEN = re.compile(r"\bTBD\b")
_REFERENCE_DEF = re.compile(r"^\s*\[[^\]]+\]:")


def _rtree_spans(text: str) -> list[tuple[int, int]]:
    """Validate marker pairing and return spans of complete rtree blocks."""
    spans: list[tuple[int, int]] = []
    start: int | None = None
    for match in _RTREE_MARKER.finditer(text):
        kind = match.group(1)
        if kind == "begin":
            if start is not None:
                raise WorkflowError(
                    "Malformed rtree block: nested begin marker found."
                )
            start = match.start()
        else:
            if start is None:
                raise WorkflowError(
                    "Malformed rtree block: end marker without a matching "
                    "begin marker."
                )
            spans.append((start, match.end()))
            start = None
    if start is not None:
        raise WorkflowError(
            "Malformed rtree block: begin marker without a matching end marker."
        )
    parts: list[str] = []
    last = 0
    for span_start, span_end in spans:
        parts.append(text[last:span_start])
        last = span_end
    parts.append(text[last:])
    if _RTREE_RAW_MARKER.search("".join(parts)):
        raise WorkflowError(
            "Malformed rtree block marker: expected exact "
            "<!-- rtree-begin --> and <!-- rtree-end --> comments."
        )
    return spans


def has_rtree_block(text: str) -> bool:
    """Return True when text still contains any rtree block marker text."""
    return bool(_RTREE_ANY.search(text)) or bool(
        _RTREE_RAW_MARKER.search(text)
    )


def managed_block_line_count(text: str) -> int:
    """Count managed block lines when present, otherwise all file lines."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    spans = _rtree_spans(normalized)
    if spans:
        return sum(
            len(normalized[start:end].splitlines()) for start, end in spans
        )
    return len(normalized.splitlines())


def strip_rtree_block(text: str) -> str | None:
    """Remove rtree blocks; return None when only whitespace remains."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    spans = _rtree_spans(normalized)
    if not spans:
        return text if text.strip() else None
    newline = "\r\n" if "\r\n" in text else "\n"
    parts: list[str] = []
    last = 0
    for start, end in spans:
        parts.append(normalized[last:start])
        last = end
    parts.append(normalized[last:])
    cleaned = "".join(parts)
    lines: list[str] = []
    blank_run = 0
    for line in cleaned.split("\n"):
        if line.strip() == "":
            blank_run += 1
            if blank_run <= 1:
                lines.append("")
        else:
            blank_run = 0
            lines.append(line)
    while lines and lines[0].strip() == "":
        lines.pop(0)
    while lines and lines[-1].strip() == "":
        lines.pop()
    if not lines:
        return None
    result = "\n".join(lines)
    if newline != "\n":
        result = result.replace("\n", newline)
    return result + newline


def _normalized_block_lines(block: str) -> list[str]:
    """Validate and wrap a block body in exactly one marker pair."""
    normalized = block.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    while lines and lines[0].strip() == "":
        lines.pop(0)
    while lines and lines[-1].strip() == "":
        lines.pop()
    if not lines:
        lines = [RTREE_BLOCK_BEGIN, RTREE_BLOCK_END]
    elif lines[0].strip() == RTREE_BLOCK_BEGIN and (
        lines[-1].strip() == RTREE_BLOCK_END
    ):
        spans = _rtree_spans(normalized)
        if len(spans) != 1:
            raise WorkflowError(
                "Block text must contain exactly one rtree block."
            )
    elif _RTREE_MARKER.search(normalized):
        raise WorkflowError(
            "Block text contains misplaced rtree block markers."
        )
    else:
        lines = [RTREE_BLOCK_BEGIN, *lines, RTREE_BLOCK_END]
    return [line.replace("\r", "") for line in lines]


def inject_rtree_block(existing: str | None, block: str) -> str:
    """Insert or replace the managed block without altering outside text."""
    newline = "\r\n" if existing and "\r\n" in existing else "\n"
    block_lines = _normalized_block_lines(block)
    block_text = newline.join(block_lines) + newline
    if existing is None or not existing.strip():
        return block_text
    spans = _rtree_spans(existing)
    if spans:
        if len(spans) > 1:
            raise WorkflowError(
                "Existing text contains multiple rtree blocks; expected one."
            )
        start, end = spans[0]
        replacement = newline.join(block_lines)
        suffix = existing[end:]
        if not suffix:
            replacement += newline
        return existing[:start] + replacement + suffix
    if existing.endswith(("\n\n", "\r\n\r\n")):
        separator = ""
    elif existing.endswith(("\n", "\r\n")):
        separator = newline
    else:
        separator = newline * 2
    return existing + separator + block_text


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
                opening.end():
            ].strip():
                fence = ""
                continue
        if not fence:
            yield index, line


def _link_targets(line: str) -> list[str]:
    cleaned = _INLINE_CODE.sub(lambda match: " " * len(match[0]), line)
    targets = [
        match["angle"] or match["bare"]
        for match in _INLINE_LINK.finditer(cleaned)
    ]
    reference = _REFERENCE.match(cleaned)
    if reference:
        targets.append(reference[1] or reference[2])
    return targets


def _relative_link_targets(text: str) -> Iterator[tuple[int, str, str]]:
    """Yield (line, raw_target, relative_path) for local relative links."""
    for index, line in _unfenced(_without_comments(text)):
        for raw_target in _link_targets(line):
            target = html.unescape(
                re.sub(r"\\([()\[\] ])", r"\1", raw_target)
            )
            try:
                pieces = urlsplit(target)
            except ValueError:
                yield index, target, ""
                continue
            if pieces.scheme or pieces.netloc or not pieces.path:
                continue
            name = unquote(pieces.path).replace("\\", "/")
            if name.startswith("/"):
                continue
            yield index, target, name


def broken_links(root: Path, file: Path, text: str) -> list[tuple[int, str]]:
    """Report missing relative paths from Markdown links and definitions."""
    errors: list[tuple[int, str]] = []
    optional = (root / ".rtree/.misc", root / ".rtree/.scratch")
    for index, target, name in _relative_link_targets(text):
        if not name:
            errors.append((index, target))
            continue
        try:
            resolved = (file.parent / name).resolve()
            if resolved not in optional and not resolved.exists():
                errors.append((index, target))
        except (OSError, RuntimeError, ValueError):
            errors.append((index, target))
    return errors


def _normalize_public_path(value: str) -> str:
    normalized = posixpath.normpath(value.replace("\\", "/"))
    if normalized == ".":
        return ""
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def public_broken_links(
    public_files: dict[str, bytes],
    all_public_paths: Iterable[str] | None = None,
) -> list[tuple[str, int, str]]:
    """Report broken relative Markdown links inside a public tree projection."""
    keys = public_files if all_public_paths is None else all_public_paths
    target_paths = {
        path for key in keys if (path := _normalize_public_path(key))
    }
    broken: list[tuple[str, int, str]] = []
    for source_key in sorted(public_files):
        if not source_key.lower().endswith(".md"):
            continue
        data = public_files[source_key]
        text = (
            data.decode("utf-8-sig", errors="replace")
            if isinstance(data, bytes) else str(data)
        )
        parent = posixpath.dirname(_normalize_public_path(source_key))
        seen: set[tuple[int, str]] = set()
        for index, target, name in _relative_link_targets(text):
            if (index, target) in seen:
                continue
            joined = posixpath.normpath(
                posixpath.join(parent, name) if parent else name
            )
            while joined.startswith("./"):
                joined = joined[2:]
            if not name:
                exists = False
            elif joined in ("", "."):
                exists = bool(target_paths)
            else:
                exists = joined in target_paths or any(
                    item.startswith(joined.rstrip("/") + "/")
                    for item in target_paths
                )
            if not exists:
                seen.add((index, target))
                broken.append((source_key, index, target))
    return broken


def placeholders(text: str) -> list[tuple[int, str]]:
    """Find unresolved double-brace placeholders outside comments/fences."""
    return [
        (index, match[0])
        for index, line in _unfenced(_without_comments(text))
        for match in _PLACEHOLDER.finditer(line)
    ]


def template_placeholders(text: str) -> list[tuple[int, str]]:
    """Find residual template hints like [...] or TBD (excluding links/todos)."""
    found: list[tuple[int, str]] = []
    for index, line in _unfenced(_without_comments(text)):
        for match in _TBD_TOKEN.finditer(line):
            found.append((index, match[0]))
        if _REFERENCE_DEF.match(line):
            continue
        cleaned = _INLINE_CODE.sub("", line)
        for match in _BRACKET_HINT.finditer(cleaned):
            inner = match.group(1)
            if inner.casefold() in {"yes/no", "x", " ", ">", "-", "..."}:
                continue
            found.append((index, match[0]))
    return found


__all__ = [
    "RTREE_BEGIN",
    "RTREE_END",
    "broken_links",
    "has_rtree_block",
    "inject_rtree_block",
    "managed_block_line_count",
    "placeholders",
    "public_broken_links",
    "strip_rtree_block",
    "template_placeholders",
]
