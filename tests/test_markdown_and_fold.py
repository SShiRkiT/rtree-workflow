"""Pure tests for Markdown blocks, link checks, status parsing, and folding."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from rtree_workflow import engine
from rtree_workflow import _markdown as md
from rtree_workflow.models import RTREE_BLOCK_BEGIN, RTREE_BLOCK_END, WorkflowError

BLOCK = f"{RTREE_BLOCK_BEGIN}\n# Managed\nBody\n{RTREE_BLOCK_END}"


def test_block_inject_strip_idempotent_and_malformed() -> None:
    block_only = md.inject_rtree_block(None, BLOCK)
    assert block_only == BLOCK + "\n"
    assert md.has_rtree_block(block_only)
    assert md.has_rtree_block("plain text rtree-begin marker") is True
    assert md.has_rtree_block("# Plain") is False
    assert md.strip_rtree_block(block_only) is None

    wrapped = md.inject_rtree_block(None, "# Managed\nBody")
    assert wrapped == (
        f"{RTREE_BLOCK_BEGIN}\n# Managed\nBody\n{RTREE_BLOCK_END}\n"
    )
    mixed = md.inject_rtree_block("# Mine\n\nKeep this.\n", BLOCK)
    assert mixed.startswith("# Mine\n\nKeep this.\n\n<!-- rtree-begin -->")
    updated = md.inject_rtree_block(mixed, "# Managed v2")
    assert updated.startswith("# Mine\n\nKeep this.\n\n<!-- rtree-begin -->")
    assert "# Managed v2" in updated
    assert "# Managed\n" not in updated
    assert md.inject_rtree_block(updated, "# Managed v2") == updated
    assert md.strip_rtree_block(updated) == "# Mine\n\nKeep this.\n"

    crlf = md.inject_rtree_block("# Mine\r\n\r\n", BLOCK)
    assert crlf.startswith("# Mine\r\n\r\n<!-- rtree-begin -->\r\n")
    assert b"\n" not in crlf.encode("utf-8").replace(b"\r\n", b"")
    assert md.strip_rtree_block("# Plain\n") == "# Plain\n"

    with pytest.raises(WorkflowError):
        md.strip_rtree_block(f"{RTREE_BLOCK_BEGIN}\nno end")
    with pytest.raises(WorkflowError):
        md.strip_rtree_block(f"no begin\n{RTREE_BLOCK_END}")
    with pytest.raises(WorkflowError):
        md.strip_rtree_block(f"{RTREE_BLOCK_BEGIN}\n{RTREE_BLOCK_BEGIN}\nx")
    with pytest.raises(WorkflowError):
        md.strip_rtree_block("rtree-begin is not allowed raw")
    with pytest.raises(WorkflowError):
        md.inject_rtree_block(BLOCK + "\n" + BLOCK, "# New")
    with pytest.raises(WorkflowError):
        md.inject_rtree_block(None, f"{RTREE_BLOCK_BEGIN}\nmissing end")


def test_relative_link_detection_in_project(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    root.mkdir()
    (root / "docs").mkdir()
    (root / "docs/guide.md").write_text("# Guide\n", encoding="utf-8")
    (root / "ents").mkdir()
    (root / ".rtree/.scratch").mkdir(parents=True)
    (root / ".rtree/.scratch/notes.md").write_text("# Notes\n", encoding="utf-8")
    (root / ".rtree/.misc").mkdir()
    (root / ".rtree/.misc/keep.md").write_text("# Keep\n", encoding="utf-8")
    readme = root / "README.md"
    text = "\n".join([
        "# Demo",
        "[guide](docs/guide.md)",
        "[missing](docs/missing.md)",
        "[web](https://example.com/x)",
        "[anchor](#section)",
        "[abs](/docs/guide.md)",
        "[opt](.rtree/.scratch/notes.md)",
        "[misc](.rtree/.misc/keep.md)",
        "[opt-missing](.rtree/other.md)",
        "`[inline](nope.md)`",
        "```",
        "[fenced](fenced-nope.md)",
        "```",
        "<!-- [commented](comment-nope.md) -->",
        "[ref]: reference-nope.md",
    ])
    assert md.broken_links(root, readme, text) == [
        (3, "docs/missing.md"),
        (9, ".rtree/other.md"),
        (15, "reference-nope.md"),
    ]


def test_public_tree_broken_links_and_fences() -> None:
    public_files = {
        "README.md": (
            "[state](.rtree/STATE.md) [agents](AGENTS.md) "
            "[guide](docs/a.md) [docs-dir](docs/) "
            "[web](https://example.test/x) [anchor](#top) "
            "[license](LICENSE) [dup](missing.md) [dup](missing.md)\n"
            "`[inline](inline-missing.md)`\n"
            "```md\n[fenced](fenced-missing.md)\n```\n"
            "<!-- [hidden](hidden-missing.md) -->\n"
        ).encode("utf-8"),
        "docs/a.md": b"# A\n\n[back](../README.md) [gone](../gone.md)\n",
        "docs/deep/b.md": b"# B\n",
    }
    public_paths = ["README.md", "docs/a.md", "docs/deep/b.md", "LICENSE"]
    broken = md.public_broken_links(public_files, public_paths)
    assert broken == [
        ("README.md", 1, ".rtree/STATE.md"),
        ("README.md", 1, "AGENTS.md"),
        ("README.md", 1, "missing.md"),
        ("docs/a.md", 3, "../gone.md"),
    ]


def test_case_folding_collisions() -> None:
    pairs = md.case_folding_collisions(
        ["README.md", "readme.md", "SRC\\App.py", "src/app.py", "unique.md"]
    )
    assert {frozenset(pair) for pair in pairs} == {
        frozenset(("README.md", "readme.md")),
        frozenset(("SRC\\App.py", "src/app.py")),
    }
    assert md.case_folding_collisions(
        ["a.md", "b.md", "x/A.md", "y/a.md", "."]
    ) == []


def test_case_folding_collisions_scales_linearly() -> None:
    paths = [
        f".rtree/.scratch/.tmp/cache/bucket_{index // 100}/entry_{index}.tmp"
        for index in range(6000)
    ]
    paths.extend(["Root/Sub/File.py", "root/sub/file.py"])
    started = time.perf_counter()
    pairs = md.case_folding_collisions(paths)
    elapsed = time.perf_counter() - started
    assert elapsed < 0.2, elapsed
    assert {frozenset(pair) for pair in pairs} == {
        frozenset(("Root/Sub/File.py", "root/sub/file.py")),
    }


def test_validate_skips_runtime_scratch_tmp_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "runtime"
    root.mkdir()
    assert engine.rtree_setup(root, init_git=False)["ok"] is True
    cache = root / ".rtree/.scratch/.tmp/cache"
    for bucket in range(5):
        directory = cache / f"bucket_{bucket:02d}"
        directory.mkdir(parents=True)
        for item in range(40):
            (directory / f"entry_{item:03d}.bin").write_bytes(b"x")
    (cache / "notes.md").write_text(
        "[broken](missing.md)\n", encoding="utf-8"
    )
    (root / ".rtree/.tmp").mkdir(parents=True)
    (root / ".rtree/.tmp/notes.md").write_text(
        "[broken](missing.md)\n", encoding="utf-8"
    )
    (root / ".rtree/.misc").mkdir(parents=True)
    (root / ".rtree/.misc/keep.md").write_text("# Keep\n", encoding="utf-8")
    seen: list[str] = []
    original = md.case_folding_collisions

    def record(paths: list[str]) -> list[tuple[str, str]]:
        seen.extend(paths)
        return original(paths)

    monkeypatch.setattr(engine._markdown, "case_folding_collisions", record)
    started = time.perf_counter()
    validated = engine.rtree_validate(root)
    elapsed = time.perf_counter() - started
    assert validated["ok"] is True, validated
    assert validated["errors"] == []
    assert elapsed < 5.0, elapsed
    assert seen
    assert ".rtree/.misc/keep.md" in seen
    assert all(
        ".scratch" not in path and "/.tmp/" not in path for path in seen
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[x] done", "completed"),
        ("[X] DONE", "completed"),
        ("[>] in progress", "active"),
        ("[ ] todo", "pending"),
        ("[-] cancelled", "cancelled"),
        ("- [x] list item", "completed"),
        ("* [>] list item", "active"),
        ("+ [ ] list item", "pending"),
        ("`[x]` with ticks", "completed"),
        ("  [ ] indented", "pending"),
        ("[-]", "cancelled"),
        ("Completed: done", None),
        ("[done]", None),
        ("status [x]", None),
        ("", None),
    ],
)
def test_parse_explicit_state(text: str, expected: str | None) -> None:
    assert md.parse_explicit_state(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Accepted", "accepted"),
        ("Accepted; superseded by ADR-0002", "superseded"),
        ("Accepted; supersedes ADR-0001", "accepted"),
        ("Superseded by ADR-0002", "superseded"),
        ("Accepted (implemented)", "accepted"),
        ("Proposed", "proposed"),
        ("Deprecated", "deprecated"),
        ("Rolled back", "rolled-back"),
        ("已被 ADR-0002 取代", "superseded"),
        ("已由 ADR-0013 取代", "superseded"),
        ("已采纳（取代 ADR-0001）", "accepted"),
        ("已采纳", "accepted"),
        ("提议", "proposed"),
        ("废弃", "deprecated"),
        ("回滚", "rolled-back"),
        ("Draft", None),
    ],
)
def test_parse_decision_status_terminal_first(text: str, expected: str | None) -> None:
    assert md.parse_decision_status(text) == expected


def _stage(mid: str, marker: str, ordinal: int) -> str:
    return "\n".join([
        f"### [{marker}] {mid} — Stage {ordinal}",
        "",
        f"See [stage](.rtree/.state-files/{mid}/{mid}_stage.md).",
    ])


def test_fold_state_md_merges_chunks_and_is_idempotent() -> None:
    state = "# State\n\n## Stages\n\n" + "\n\n".join([
        _stage("M01", "x", 1),
        _stage("M02", "x", 2),
        _stage("M03", "x", 3),
        _stage("M04", "x", 4),
        _stage("M05", ">", 5),
    ]) + "\n\n## Updates\n\n- none\n"
    folded, changed, stages = md.fold_state_md(state, keep_recent=2)
    assert changed is True
    assert stages == ["M01", "M02", "M03"]
    assert "**M01–M03** (folded)" in folded
    assert "[M03](.rtree/.state-files/M03/M03_stage.md)" in folded
    assert "[x] M04 — Stage 4" in folded
    assert "[>] M05 — Stage 5" in folded
    assert folded.count("(folded)") == 1
    assert len(folded.splitlines()) < len(state.splitlines())
    again, changed2, stages2 = md.fold_state_md(folded, keep_recent=2)
    assert changed2 is False and stages2 == [] and again == folded

    chunked_input = "# State\n\n## Stages\n\n" + "\n\n".join(
        [_stage(f"M{n:02d}", "x", n) for n in range(1, 9)]
        + [_stage("M09", ">", 9)]
    ) + "\n"
    chunked, changed3, stages3 = md.fold_state_md(chunked_input, keep_recent=1)
    assert changed3 is True
    assert stages3 == [f"M{n:02d}" for n in range(1, 9)]
    assert "**M01–M05** (folded)" in chunked
    assert "**M06–M08** (folded)" in chunked
    assert chunked.count("(folded)") == 2

    separated_input = "# State\n\n## Stages\n\n" + "\n\n".join([
        _stage("M01", "x", 1),
        _stage("M02", "-", 2),
        _stage("M03", "x", 3),
        _stage("M04", "x", 4),
        _stage("M05", ">", 5),
    ]) + "\n"
    separated, _, stages4 = md.fold_state_md(separated_input, keep_recent=1)
    assert stages4 == ["M01", "M03", "M04"]
    assert "**M01** (folded)" in separated
    assert "**M03–M04** (folded)" in separated
    assert "[-] M02 — Stage 2" in separated
    assert separated.count("(folded)") == 2

    focused_input = (
        "# State\n\n## Current Focus\n\n"
        + _stage("M01", "x", 1)
        + "\n\n## Stages\n\n"
        + _stage("M04", ">", 4)
        + "\n"
    )
    _, changed5, stages5 = md.fold_state_md(focused_input, keep_recent=1)
    assert changed5 is False and stages5 == []

    with pytest.raises(ValueError):
        md.fold_state_md(state, keep_recent=-1)
    with pytest.raises(ValueError):
        md.fold_state_md(state, keep_recent=True)
