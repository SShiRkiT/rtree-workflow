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
_SECTION_NUMBER = re.compile(r"^(?:[一二三四五六七八九十\d]+[、.．]\s*)?")
_LIST_ITEM = re.compile(r"^\s*[-*+]\s+")
_GIT_TITLES = {
    "Git `workflow` 分支隔离",
    "Git `rtree-workflow` 分支隔离",
    "Git 客户主线隔离",
    "Git 分支与纯净发布",
}
_SYNC_TITLE = "持续同步与提交门禁（Definition of Done）"
_LEGACY_SYNC_TITLES = {
    "会话收尾同步门禁",
    "会话收尾同步门禁（Definition of Done）",
}
_CONTEXT_TITLES = {
    "渐进式上下文路由",
    "渐进式上下文路由表",
    "渐进式上下文路由表（Context Routing）",
}
_LEGACY_CONTEXT_INTRO = "新会话先读当前进度，其余按任务需要逐层打开。"
_CONTEXT_INTRO = "任务启动、恢复或切换前先读当前进度，其余按任务需要逐层打开。"
_LEGACY_STATE_CELLS = {
    "新会话先读": "任务启动、恢复或切换前先读",
    "新会话必读": "任务启动、恢复或切换前先读",
    "新会话必读，确认当前进度、阶段与阻塞": (
        "任务启动、恢复或切换前先读，确认当前进度、阶段与阻塞"
    ),
    "每次恢复会话先读": "任务启动、恢复或切换前先读",
}
_STATE_ROUTE = re.compile(r"\]\(<?\.rtree/STATE\.md>?\)")
_SKILL_PATH = "`.rtree/.misc/.skill/rtree-workflow/SKILL.md`"
_SCRATCH_LINK = re.compile(r"\[[^\[\]]+\]\(<?\.rtree/\.scratch/>?\)")
_SCRATCH_LABEL = "内部调研、内部维护说明、内部 Issue 等非公开资产"
_SCRATCH_RULE = "，正式状态和 ADR 仍走各自规范路径。"
_LEGACY_SCRATCH_LABELS = {
    "调研与草稿", "调研笔记与分析草稿", "临时推演", "临时",
}
_LEGACY_SCRATCH_NOTES = re.compile(
    r"（纯文本可跟踪(?:入 `rtree-workflow`)?，临时输出放 `\.scratch/\.tmp/`，"
    r"由 `\.scratch/\.gitignore` 忽略(?:，提交前自查敏感信息)?）"
)
_PUBLICATION_MARKERS = (
    "rtree_publish(dry_run=true)", "未登记运行态残留均为 error",
)
_LEGACY_GIT = {
    "- 仅在独立的 `rtree-workflow` 分支跟踪 `AGENTS.md` 与 `.rtree/` 内的工作流元数据，"
    "禁止混入产品分支或发布到客户远端。",
    "- 启用 `pre-merge-commit` 和 `pre-push` 硬拦截。前者拒绝包含工作流元数据改动的"
    "自动合并提交，并拦截 `rtree-workflow` 向 `main`、`master` 或 `release*` 的"
    "自动合并提交；后者拒绝推送 `rtree-workflow`，并检查待推送提交是否包含工作流元数据。",
    "- 本地钩子不是权限边界：快进合并及冲突后手动提交不会经过 `pre-merge-commit`。"
    "客户远端须另启分支保护和服务端路径校验。",
    "- **独立 `rtree-workflow` 分支 + 双钩子硬拦截**：只在 `rtree-workflow` 跟踪 "
    "`/AGENTS.md` 与 `/.rtree/` 下的工作流元数据；启用 `pre-merge-commit` 和 "
    "`pre-push`，在钩子覆盖范围内阻止元数据合入客户主线或推送到客户远端。",
    "- 本地钩子不是权限边界。检查暂存区、推送目的地和提交范围；团队环境同时启用远端"
    "分支保护与路径校验。若客户历史已包含工作流文件，停手核实，不擅自重写历史。",
}
_LEGACY_SYNC = (
    "每完成或取消一个功能节点，都必须在阶段 Commit 前同步更新 "
    "[STATE.md](.rtree/STATE.md) 与对应的 "
    "`.rtree/.state-files/<stage>/<feature>.md`，"
    "确保状态一致。完成时记录验收结果；取消时记录原因、是否回退及回退基线，涉及方向"
    "变更时一并关联 ADR。"
)


def _section_kind(title: str) -> str:
    title = _SECTION_NUMBER.sub("", title)
    if title in _GIT_TITLES:
        return "git"
    if title == _SYNC_TITLE or title in _LEGACY_SYNC_TITLES:
        return "sync"
    return ""


def _managed_blocks(text: str) -> Iterator[tuple[str, int, int, str]]:
    """Locate known direct paragraphs while preserving custom subsections."""
    lines = text.splitlines(keepends=True)
    active = {
        index - 1: commands for index, line, commands in _entry_lines(text)
        if line.strip()
    }
    section = ""
    section_level = 0
    nested = False
    index = 0
    while index < len(lines):
        if index not in active or active[index]:
            index += 1
            continue
        heading = _HEADING.match(lines[index].rstrip("\r\n"))
        if heading:
            level = len(heading[1])
            if level <= section_level:
                section = ""
            kind = _section_kind(heading[2])
            if kind:
                section, section_level = kind, level
                yield section, index, index + 1, lines[index]
            nested = level > section_level
            index += 1
            continue
        if not section or nested or not lines[index].strip():
            index += 1
            continue
        end = index + 1
        while end < len(lines):
            line = lines[end]
            if (end not in active or active[end] or not line.strip()
                    or _HEADING.match(line.rstrip("\r\n"))
                    or _LIST_ITEM.match(line)):
                break
            end += 1
        yield section, index, end, "".join(lines[index:end])
        index = end


def _normalized_block(block: str) -> str:
    return " ".join(_branch_line(block.strip()).split())


def _scratch_route(line: str) -> bool:
    return bool(line.lstrip().startswith("|") and _SCRATCH_LINK.search(line))


def _upgrade_scratch_route(line: str) -> str:
    """Replace known scratch routing text while retaining project cells."""
    columns = _TABLE_CELL.split(line)
    if len(columns) < 3:
        return line
    label, destination = columns[1:3]
    link = _SCRATCH_LINK.search(destination)
    if link is None:
        return line
    old_label = label.strip() in _LEGACY_SCRATCH_LABELS
    old_note = _LEGACY_SCRATCH_NOTES.search(destination)
    if not old_label and old_note is None:
        return line
    if old_label:
        columns[1] = label.replace(label.strip(), _SCRATCH_LABEL, 1)
    if old_note:
        before = _LEGACY_SCRATCH_NOTES.sub("", destination[:link.start()])
        after = _LEGACY_SCRATCH_NOTES.sub("", destination[link.end():])
    else:
        before, after = destination[:link.start()], destination[link.end():]
    if _SCRATCH_RULE not in destination:
        if not before.rstrip().endswith("只放"):
            before += "只放 "
        after = _SCRATCH_RULE + after
    columns[2] = before + link[0] + after
    for index in range(3, len(columns)):
        cell = columns[index].strip()
        if cell in {"不提交草稿", "有临时调查才用，不提交草稿"}:
            columns[index] = columns[index].replace(cell, "按需")
    return "|".join(columns)


def _upgrade_publication_rules(text: str, canonical: str) -> str:
    """Add the new rules at the existing Git section heading."""
    sections = [
        (start, end, block)
        for kind, start, end, block in _managed_blocks(text) if kind == "git"
    ]
    if not sections or not _HEADING.match(sections[0][2].rstrip("\r\n")):
        return text
    canonical_blocks = [
        block.strip() for kind, _, _, block in _managed_blocks(canonical)
        if kind == "git" and _LIST_ITEM.match(block)
    ]
    current_rules = [block for _, _, block in sections if _LIST_ITEM.match(block)]
    missing = [
        block for marker in _PUBLICATION_MARKERS
        if not any(marker in rule for rule in current_rules)
        for block in canonical_blocks if marker in block
    ]
    if not missing:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    _, end, _ = sections[0]
    if not lines[end - 1].endswith(("\r", "\n")):
        lines[end - 1] += newline
    if end < len(lines) and not lines[end].strip():
        end += 1
    else:
        lines.insert(end, newline)
        end += 1
    lines.insert(end, newline.join(missing) + 2 * newline)
    return "".join(lines)


def _legacy_context_route(line: str) -> bool:
    """Detect the old session-only context routing wording."""
    return (
        _LEGACY_CONTEXT_INTRO in line
        or any(old in line for old in _LEGACY_STATE_CELLS)
    )


def _v2_drift(text: str) -> list[str]:
    codes: list[str] = []
    for kind, _, _, block in _managed_blocks(text):
        heading = _HEADING.match(block.rstrip("\r\n"))
        if kind == "git" and (
            (heading and _SECTION_NUMBER.sub("", heading[2])
             != "Git 分支与纯净发布")
            or _normalized_block(block) in _LEGACY_GIT
        ):
            if "legacy_git_isolation" not in codes:
                codes.append("legacy_git_isolation")
        if kind == "sync" and (
            (heading and _SECTION_NUMBER.sub("", heading[2])
             in _LEGACY_SYNC_TITLES)
            or _normalized_block(block) == _LEGACY_SYNC
        ):
            if "legacy_session_sync" not in codes:
                codes.append("legacy_session_sync")
    if any(
        _scratch_route(line) and _upgrade_scratch_route(line) != line
        for _, line, commands in _entry_lines(text) if not commands
    ):
        codes.append("legacy_scratch_route")
    if any(
        _legacy_context_route(line) and not commands
        for _, line, commands in _entry_lines(text)
    ):
        codes.append("legacy_context_route")
    return codes


def _upgrade_v2(text: str, canonical: str) -> str:
    changes = _v2_drift(text)
    if not changes:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    canonical_blocks = list(_managed_blocks(canonical))
    git_blocks = [
        block for kind, _, _, block in canonical_blocks if kind == "git"
    ]
    sync_blocks = [
        block for kind, _, _, block in canonical_blocks
        if kind == "sync" and not _HEADING.match(block.rstrip("\r\n"))
    ]
    replacements: dict[int, tuple[int, str]] = {}
    for kind, start, end, block in _managed_blocks(text):
        heading = _HEADING.match(block.rstrip("\r\n"))
        if kind == "git" and "legacy_git_isolation" in changes and git_blocks:
            if heading:
                canonical_heading = _HEADING.match(
                    git_blocks[0].rstrip("\r\n")
                )
                assert canonical_heading is not None
                content = [f"{heading[1]} {canonical_heading[2]}"]
                content.extend(item.strip() for item in git_blocks[1:])
                replacements[start] = (
                    end, (newline * 2).join(content) + newline
                )
            elif _normalized_block(block) in _LEGACY_GIT or any(
                _normalized_block(block) == _normalized_block(item)
                for item in git_blocks[1:]
            ):
                replacements[start] = (end, "")
        elif kind == "sync" and heading and (
            _SECTION_NUMBER.sub("", heading[2]) in _LEGACY_SYNC_TITLES
        ):
            replacements[start] = (
                end, f"{heading[1]} {_SYNC_TITLE}{newline}"
            )
        elif kind == "sync" and _normalized_block(block) == _LEGACY_SYNC:
            if sync_blocks:
                content = (newline * 2).join(
                    item.strip() for item in sync_blocks
                )
                replacements[start] = (end, content + newline)
    if "legacy_context_route" in changes:
        for index, line, commands in _entry_lines(text):
            if commands or not _legacy_context_route(line):
                continue
            updated = line.replace(_LEGACY_CONTEXT_INTRO, _CONTEXT_INTRO)
            for old, new in _LEGACY_STATE_CELLS.items():
                updated = updated.replace(old, new)
            if updated != line:
                replacements[index - 1] = (index, updated + newline)
    if "legacy_scratch_route" in changes:
        for index, line, commands in _entry_lines(text):
            if commands or not _scratch_route(line):
                continue
            original = lines[index - 1].rstrip("\r\n")
            updated = _upgrade_scratch_route(original)
            if updated != original:
                replacements[index - 1] = (index, updated + newline)
    result: list[str] = []
    index = 0
    while index < len(lines):
        if index in replacements:
            index, replacement = replacements[index]
            result.append(replacement)
        else:
            result.append(lines[index])
            index += 1
    upgraded = "".join(result)
    if not {"legacy_session_sync", "legacy_context_route"}.intersection(changes):
        return upgraded
    active = list(_entry_lines(upgraded))
    if any(_SKILL_PATH in line for _, line, _ in active):
        return upgraded
    directive = next(
        (line for _, line, _ in _entry_lines(canonical) if _SKILL_PATH in line),
        None,
    )
    if directive is None:
        return upgraded
    heading = next(
        (number for number, line, _ in active if re.match(r"^#\s", line)), 0,
    )
    lines = upgraded.splitlines(keepends=True)
    paragraph = f"{newline}{directive}{newline}"
    if heading and not lines[heading - 1].endswith(("\r", "\n")):
        paragraph = newline + paragraph
    if heading == len(lines) or lines[heading].strip():
        paragraph += newline
    lines.insert(heading, paragraph)
    return "".join(lines)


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
    # Keep the public drift codes compatible with existing engine labels.
    if _v2_drift(text) and "legacy_workflow_branch" not in codes:
        codes.append("legacy_workflow_branch")
    return codes


def upgrade_agents(text: str, canonical: str) -> str:
    """Migrate known managed blocks while retaining project-owned content."""
    text = _sync_marked_block(text, canonical, "codegraph-begin", "codegraph-end")
    text = _upgrade_publication_rules(_upgrade_v2(text, canonical), canonical)
    changes = agents_drift(text)
    if not changes and text.count(_MISC) < 2:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    active = {
        index: commands for index, line, commands in _entry_lines(text)
        if line.strip()
    }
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


def _sync_marked_block(
    text: str, canonical: str, start_marker: str, end_marker: str,
) -> str:
    start = f"<!-- {start_marker} -->"
    end = f"<!-- {end_marker} -->"
    canonical_lines = canonical.splitlines()
    canonical_start = _find_unfenced_line(canonical, start)
    if canonical_start is None:
        return text
    canonical_end = _find_unfenced_line(canonical, end, canonical_start)
    if canonical_end is None:
        return text
    block_lines = canonical_lines[canonical_start:canonical_end + 1]
    newline = "\r\n" if "\r\n" in text else "\n"
    block = newline.join(block_lines)
    current_start = _find_unfenced_line(text, start)
    if current_start is None:
        trimmed = text.rstrip("\r\n")
        if not trimmed:
            return block + newline
        return trimmed + (newline * 2) + block + newline
    current_end = _find_unfenced_line(text, end, current_start)
    if current_end is None:
        return text
    lines = text.splitlines(keepends=True)
    current_block = [line.rstrip("\r\n") for line in lines[current_start:current_end + 1]]
    if current_block == block_lines:
        return text
    ending = lines[current_end][len(lines[current_end].rstrip("\r\n")):]
    lines[current_start:current_end + 1] = [block + ending]
    return "".join(lines)


def _find_unfenced_line(text: str, target: str, after: int = 0) -> int | None:
    for index, line in _unfenced(text):
        zero_based = index - 1
        if zero_based >= after and line == target:
            return zero_based
    return None
