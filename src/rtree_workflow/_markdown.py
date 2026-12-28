"""Deterministic Markdown analysis, block management, and STATE folding."""

from __future__ import annotations

import html
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import unquote, urlsplit

from .models import RTREE_BLOCK_BEGIN, RTREE_BLOCK_END, WorkflowError

_FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_INLINE_CODE = re.compile(r"(\x60+)(?!\x60)(?:(?!\1).)*?\1(?!\x60)")
_INLINE_LINK = re.compile(
    r"(?<!\\)\]\(\s*(?:<(?P<angle>[^>]+)>|"
    r"(?P<bare>(?:\\.|[^\s()\\]|\([^()]*\))+))"
    r"(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?\s*\)"
)
_REFERENCE = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))")
_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_PLACEHOLDER = re.compile(r"\{\{[^{}\n]+\}\}")
_RTREE_MARKER = re.compile(r"<!--\s*rtree-(begin|end)\s*-->")
_RTREE_ANY = re.compile(r"<!--\s*rtree-(?:begin|end)\s*-->")
_RTREE_RAW_MARKER = re.compile(r"rtree-(?:begin|end)")
_STATE_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?(?:\x60{1,3})?\[([ xX>-])\]"
)
_STATE_MAP = {
    " ": "pending",
    ">": "active",
    "x": "completed",
    "X": "completed",
    "-": "cancelled",
}
_DECISION_TERMINAL = (
    (
        "superseded",
        re.compile(
            r"\bsuperseded\b|被[^。；;\n]{0,120}取代|"
            r"已由[^。；;\n]{0,120}取代|被取代"
        ),
    ),
    (
        "rolled-back",
        re.compile(r"\broll(?:ed)?[\s_-]*back\b|回滚"),
    ),
    ("deprecated", re.compile(r"\bdeprecat(?:e|ed|es|ing|ion)\b|废弃")),
)
_DECISION_ACCEPTED = re.compile(
    r"\baccept(?:ed|s|ing)?\b|\bimplement(?:ed|s|ing)?\b|采纳|接受"
)
_DECISION_PROPOSED = re.compile(
    r"\bpropos(?:e|ed|es|ing|al|als)\b|提议"
)
_STAGE_ID_RE = re.compile(r"(?<![A-Za-z0-9])M(\d+)(?![A-Za-z0-9])")
_STAGE_LINK_RE = re.compile(
    r"\]\((?:<)?([^)>]*?_stage\.md(?:#[^)>]*)?)(?:>)?\)"
)
_FOCUS_HEADING_RE = re.compile(r"current\s+focus|当前(?:研发)?焦点", re.I)
_FOLDED_RE = re.compile(r"\(folded\)", re.I)
_LEGACY_FOLDED_RE = re.compile(
    r"^\s*[-*+]\s+`?\[x\]`?\s+\*\*M(\d+)\s*[–—-]\s*M(\d+)"
)
_TICK = chr(96)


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
            "Malformed rtree block: begin marker without a matching "
            "end marker."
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


def _unescape_target(target: str) -> str:
    return html.unescape(re.sub(r"\\([()\[\] ])", r"\1", target))


def broken_links(root: Path, file: Path, text: str) -> list[tuple[int, str]]:
    """Report missing relative paths from Markdown links and definitions."""
    errors: list[tuple[int, str]] = []
    for index, line in _unfenced(_without_comments(text)):
        for raw_target in _link_targets(line):
            target = _unescape_target(raw_target)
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
                    root / ".rtree/.misc",
                    root / ".rtree/.scratch",
                )
                if resolved not in optional and not resolved.exists():
                    errors.append((index, target))
            except (OSError, RuntimeError, ValueError):
                errors.append((index, target))
    return errors


def _normalize_public_path(value: str) -> str:
    normalized = value.replace("\\", "/")
    normalized = posixpath.normpath(normalized)
    if normalized == ".":
        return ""
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def public_broken_links(
    public_files: dict[str, bytes],
    all_public_paths: Iterable[str] | None = None,
) -> list[tuple[str, int, str]]:
    """Report broken relative Markdown links inside a public tree projection.

    When all_public_paths is provided, it is the target existence universe
    (which may include non-Markdown files and directories); otherwise the keys
    of public_files are used.
    """
    target_paths: set[str] = set()
    if all_public_paths is None:
        target_paths = {
            path for key in public_files
            if (path := _normalize_public_path(key))
        }
    else:
        target_paths = {
            path for key in all_public_paths
            if (path := _normalize_public_path(key))
        }
    broken: list[tuple[str, int, str]] = []
    for source_key in sorted(public_files):
        if not source_key.lower().endswith(".md"):
            continue
        data = public_files[source_key]
        if isinstance(data, bytes):
            text = data.decode("utf-8-sig", errors="replace")
        else:
            text = str(data)
        source_norm = _normalize_public_path(source_key)
        parent = posixpath.dirname(source_norm)
        seen_targets: set[tuple[int, str]] = set()
        for index, line in _unfenced(_without_comments(text)):
            for raw_target in _link_targets(line):
                target = _unescape_target(raw_target)
                if (index, target) in seen_targets:
                    continue
                try:
                    pieces = urlsplit(target)
                except ValueError:
                    seen_targets.add((index, target))
                    broken.append((source_key, index, target))
                    continue
                if pieces.scheme or pieces.netloc or not pieces.path:
                    continue
                name = unquote(pieces.path).replace("\\", "/")
                if name.startswith("/"):
                    continue
                joined = (
                    posixpath.join(parent, name) if parent else name
                )
                resolved = posixpath.normpath(joined)
                while resolved.startswith("./"):
                    resolved = resolved[2:]
                exists = False
                if resolved in ("", "."):
                    exists = bool(target_paths)
                elif resolved in target_paths:
                    exists = True
                else:
                    prefix = resolved.rstrip("/") + "/"
                    exists = any(
                        path.startswith(prefix) for path in target_paths
                    )
                if not exists:
                    seen_targets.add((index, target))
                    broken.append((source_key, index, target))
    return broken


def placeholders(text: str) -> list[tuple[int, str]]:
    """Find unresolved double-brace placeholders outside comments/fences."""
    return [
        (index, match[0])
        for index, line in _unfenced(_without_comments(text))
        for match in _PLACEHOLDER.finditer(line)
    ]


def case_folding_collisions(paths: Iterable[str]) -> list[tuple[str, str]]:
    """Detect path pairs that collide under Unicode case folding."""
    variants: dict[str, dict[str, list[str]]] = {}
    pairs: list[tuple[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()

    def add_pair(first: str, second: str) -> None:
        if first == second:
            return
        dedupe_key = (
            (first, second) if first <= second else (second, first)
        )
        if dedupe_key in seen_pairs:
            return
        seen_pairs.add(dedupe_key)
        pairs.append((first, second))

    for raw in paths:
        if not isinstance(raw, str) or not raw:
            continue
        normalized = raw.replace("\\", "/")
        norm = posixpath.normpath(normalized)
        if norm in ("", "."):
            continue
        parts = [part for part in norm.split("/") if part != ""]
        prefix = ""
        for part in parts:
            prefix = f"{prefix}/{part}" if prefix else part
            folded = prefix.casefold()
            bucket = variants.setdefault(folded, {})
            for other_prefix, other_paths in list(bucket.items()):
                if other_prefix == prefix:
                    continue
                for other_path in other_paths:
                    add_pair(other_path, raw)
            current = bucket.setdefault(prefix, [])
            if raw not in current:
                current.append(raw)
    return pairs


def parse_explicit_state(value: str) -> str | None:
    """Parse a leading explicit [x]/[>]/[-]/[ ] marker into canonical state.

    Returns one of "completed", "active", "cancelled", "pending", or None.
    Natural-language status text is intentionally ignored.
    """
    if not isinstance(value, str):
        return None
    match = _STATE_RE.match(value)
    if match is None:
        return None
    return _STATE_MAP.get(match.group(1))


def parse_decision_status(value: str) -> str | None:
    """Parse an ADR status, checking terminal states before acceptance."""
    if not isinstance(value, str):
        return None
    text = value.casefold()
    for status, pattern in _DECISION_TERMINAL:
        if pattern.search(text):
            return status
    if _DECISION_ACCEPTED.search(text):
        return "accepted"
    if _DECISION_PROPOSED.search(text):
        return "proposed"
    return None


@dataclass
class _StageEntry:
    start: int
    end: int
    stage_id: str
    ordinal: int
    status: str | None
    links: list[str]
    heading: bool = False


def _extract_stage_links(text: str) -> list[str]:
    links: list[str] = []
    for match in _STAGE_LINK_RE.finditer(text):
        target = match.group(1)
        if target not in links:
            links.append(target)
    return links


def _focus_lines(lines: list[str]) -> set[int]:
    focused: set[int] = set()
    focus_level = 0
    for index, line in enumerate(lines):
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if focus_level and level <= focus_level:
                focus_level = 0
            if _FOCUS_HEADING_RE.search(heading.group(2)):
                focus_level = level
        if focus_level:
            focused.add(index)
    return focused


def fold_state_md(
    text: str, *, keep_recent: int = 2
) -> tuple[str, bool, list[str]]:
    """Fold old completed stage entries of STATE.md into summary lines.

    Stage entries may be level-3 (or other heading level) headings containing
    an explicit marker and an Mxx id, or top-level list lines. Completed
    stages at least keep_recent stages behind the latest stage are merged in
    consecutive chunks of at most five while preserving their _stage.md links.
    """
    if isinstance(keep_recent, bool) or not isinstance(keep_recent, int) or (
        keep_recent < 0
    ):
        raise ValueError("keep_recent must be a non-negative integer")
    if not text:
        return text, False, []
    newline = "\r\n" if "\r\n" in text else "\n"
    ends_with_newline = text.endswith(("\n", "\r"))
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if ends_with_newline and lines and lines[-1] == "":
        lines.pop()
    active = {number for number, _ in _unfenced(normalized)}
    focus = _focus_lines(lines)
    entries: list[_StageEntry] = []
    covered: set[int] = set()
    for index, line in enumerate(lines):
        if index in covered or index in focus or index + 1 not in active:
            continue
        heading = _HEADING.match(line)
        if heading is None or _FOLDED_RE.search(line):
            continue
        title = heading.group(2)
        id_match = _STAGE_ID_RE.search(title)
        if id_match is None:
            continue
        status = parse_explicit_state(title)
        if status is None:
            continue
        level = len(heading.group(1))
        end = index + 1
        while end < len(lines):
            next_heading = _HEADING.match(lines[end])
            if (
                next_heading is not None
                and len(next_heading.group(1)) <= level
            ):
                break
            end += 1
        block = "\n".join(lines[index:end])
        entries.append(
            _StageEntry(
                start=index,
                end=end,
                stage_id=id_match.group(0),
                ordinal=int(id_match.group(1)),
                status=status,
                links=_extract_stage_links(block),
                heading=True,
            )
        )
        covered.update(range(index, end))
    for index, line in enumerate(lines):
        if index in covered or index in focus or index + 1 not in active:
            continue
        if _FOLDED_RE.search(line) or _LEGACY_FOLDED_RE.match(line):
            continue
        list_match = re.match(r"^[-*+]\s+(.*)$", line)
        if list_match is None:
            continue
        body = list_match.group(1)
        id_match = _STAGE_ID_RE.search(body)
        if id_match is None:
            continue
        status = parse_explicit_state(body)
        if status is None:
            continue
        entries.append(
            _StageEntry(
                start=index,
                end=index + 1,
                stage_id=id_match.group(0),
                ordinal=int(id_match.group(1)),
                status=status,
                links=_extract_stage_links(line),
            )
        )
    entries.sort(key=lambda item: item.start)
    if not entries:
        return text, False, []
    folded_ordinals: list[int] = []
    for line in lines:
        if _FOLDED_RE.search(line):
            folded_ordinals.extend(
                int(number) for number in _STAGE_ID_RE.findall(line)
            )
        legacy_range = _LEGACY_FOLDED_RE.match(line)
        if legacy_range:
            folded_ordinals.append(int(legacy_range.group(2)))
    latest_ordinal = max(
        [entry.ordinal for entry in entries] + folded_ordinals,
        default=0,
    )
    groups: list[list[_StageEntry]] = []
    current: list[_StageEntry] = []
    for entry in entries:
        eligible = (
            entry.status == "completed"
            and latest_ordinal - entry.ordinal >= keep_recent
        )
        if not eligible:
            if current:
                groups.append(current)
                current = []
            continue
        if current and entry.ordinal != current[-1].ordinal + 1:
            groups.append(current)
            current = []
        current.append(entry)
    if current:
        groups.append(current)
    chunks: list[list[_StageEntry]] = []
    for group in groups:
        for offset in range(0, len(group), 5):
            chunks.append(group[offset:offset + 5])
    if not chunks:
        return text, False, []

    def summary_line(chunk: list[_StageEntry]) -> str:
        ids = [item.stage_id for item in chunk]
        label = (
            f"**{ids[0]}**"
            if len(ids) == 1
            else f"**{ids[0]}–{ids[-1]}**"
        )
        result = f"- {_TICK}[x]{_TICK} {label} (folded)"
        parts: list[str] = []
        for item in chunk:
            for target in item.links:
                parts.append(f"[{item.stage_id}]({target})")
        if parts:
            result += ": " + " · ".join(parts)
        return result

    edits: dict[int, tuple[int, str, bool]] = {}
    folded_ids: list[str] = []
    for chunk in chunks:
        for offset, entry in enumerate(chunk):
            if offset == 0:
                edits[entry.start] = (
                    entry.end, summary_line(chunk), entry.heading
                )
            else:
                edits[entry.start] = (entry.end, "", False)
            folded_ids.append(entry.stage_id)
    output: list[str] = []
    index = 0
    while index < len(lines):
        if index in edits:
            end, replacement, is_heading = edits[index]
            if replacement:
                output.append(replacement)
                if is_heading:
                    output.append("")
            index = end
        else:
            output.append(lines[index])
            index += 1
    compact: list[str] = []
    blank = False
    for line in output:
        if line.strip() == "":
            if blank:
                continue
            blank = True
            compact.append("")
        else:
            blank = False
            compact.append(line)
    while compact and compact[0].strip() == "":
        compact.pop(0)
    while compact and compact[-1].strip() == "":
        compact.pop()
    result = "\n".join(compact)
    if ends_with_newline:
        result += "\n"
    if newline == "\r\n":
        result = result.replace("\n", "\r\n")
    return result, True, folded_ids


__all__ = [
    "broken_links",
    "case_folding_collisions",
    "fold_state_md",
    "has_rtree_block",
    "inject_rtree_block",
    "parse_decision_status",
    "parse_explicit_state",
    "placeholders",
    "public_broken_links",
    "strip_rtree_block",
]
