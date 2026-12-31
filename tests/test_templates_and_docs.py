"""Stable contract tests for v4 templates, Skill, assets, and public docs."""

from __future__ import annotations

import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlsplit

from rtree_workflow._markdown import public_broken_links

REPO_ROOT = Path(__file__).resolve().parents[1]
RETIRED_TERMS = (
    "rtree mcp",
    "mcp_server",
    "state fold",
    "confirm_token",
    "--confirm-token",
    "allow_paths",
    "history_baseline",
    "--migrate-root",
    "--upstream-commit",
    "mcp-config.example.json",
    "manifest-policy.schema.json",
    "rtree state",
)
PUBLIC_VISUAL_ASSETS = (
    "docs/assets/hero-banner-en-dark.svg",
    "docs/assets/hero-banner-en-light.svg",
    "docs/assets/hero-banner-zh-dark.svg",
    "docs/assets/hero-banner-zh-light.svg",
    "docs/assets/collab-demo-en.gif",
    "docs/assets/collab-demo-zh.gif",
    "docs/assets/adr-demo-en.gif",
    "docs/assets/adr-demo-zh.gif",
    "docs/assets/cli-demo-en.gif",
    "docs/assets/cli-demo-zh.gif",
    "docs/assets/publish-compare-en-dark.svg",
    "docs/assets/publish-compare-en-light.svg",
    "docs/assets/publish-compare-zh-dark.svg",
    "docs/assets/publish-compare-zh-light.svg",
)
ALLOWED_SVG_NAMESPACES = (
    "http://www.w3.org/2000/svg",
    "http://www.w3.org/1999/xlink",
)
HTML_MEDIA_RE = re.compile(r"<(?:img|source)\b[^>]*>", re.IGNORECASE)
HTML_ATTR_RE = re.compile(
    r"\b(src|srcset)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')",
    re.IGNORECASE,
)
LINK_TARGET_RE = re.compile(r"\]\(\s*<?([^\s)>]+)>?")


def _relative_targets(text: str) -> list[str]:
    """Yield local relative link targets from Markdown and HTML media."""
    targets: list[str] = []
    for raw in LINK_TARGET_RE.findall(text):
        target = raw.strip()
        parts = urlsplit(target)
        if parts.scheme or parts.netloc or target.startswith(("#", "//")):
            continue
        if parts.path:
            targets.append(unquote(parts.path))
    for tag in HTML_MEDIA_RE.findall(text):
        for attr in HTML_ATTR_RE.finditer(tag):
            value = attr.group(2) if attr.group(2) is not None else attr.group(3)
            for item in (value.split(",") if attr.group(1).lower() == "srcset" else [value]):
                piece = item.strip().split()[0] if item.strip() else ""
                parts = urlsplit(piece)
                if piece and not parts.scheme and not parts.netloc and piece != "#":
                    targets.append(unquote(parts.path))
    return targets


def test_pyproject_v4_metadata_and_mit_license() -> None:
    """Package metadata is v4.0.0, single rtree script, zero dependencies."""
    metadata = tomllib.loads(
        (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]
    assert metadata["version"] == "4.0.0"
    assert metadata["dependencies"] == []
    assert metadata["scripts"] == {"rtree": "rtree_workflow.cli:main"}
    license_text = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License")
    assert not (REPO_ROOT / "examples").exists()


def test_templates_en_zh_symmetry_and_no_retired_terms() -> None:
    """en and zh templates mirror 1:1, clean placeholders, no top ADR table."""
    en_root = REPO_ROOT / "templates" / "en"
    zh_root = REPO_ROOT / "templates" / "zh"
    en_files = sorted(
        p.relative_to(en_root).as_posix() for p in en_root.rglob("*") if p.is_file()
    )
    zh_files = sorted(
        p.relative_to(zh_root).as_posix() for p in zh_root.rglob("*") if p.is_file()
    )
    assert en_files == zh_files and len(en_files) >= 9
    assert (REPO_ROOT / "templates/shared/.scratch/.gitignore").is_file()

    token_pattern = re.compile(r"\{\{[^{}]+\}\}")
    for lang, base in (("en", en_root), ("zh", zh_root)):
        for rel in en_files:
            path = base / rel
            text = path.read_text(encoding="utf-8")
            # Every {{...}} token must be a known template token.
            for token in token_pattern.findall(text):
                assert token == "{{PROJECT_NAME}}", f"bad placeholder {token} in {path}"
            assert "{" + "{" not in token_pattern.sub("", text)
            low = text.lower()
            for term in RETIRED_TERMS:
                assert term.lower() not in low, f"retired {term!r} in {path}"
            if "0000-adr-template" in rel:
                for line in text.splitlines()[:12]:
                    assert not line.lstrip().startswith("|"), f"top table in ADR {path}"


def test_skill_is_english_and_documents_full_v4_cli() -> None:
    """Single canonical SKILL.md covers v4 CLI, --merge-pr, and 4-step audit."""
    skills = sorted((REPO_ROOT / "skills").rglob("*.md"))
    assert [p.relative_to(REPO_ROOT).as_posix() for p in skills] == [
        "skills/rtree-workflow/SKILL.md",
    ]
    text = skills[0].read_text(encoding="utf-8")
    assert text.startswith("---\nname: rtree-workflow\n")
    assert "Do NOT load by default" in text
    assert re.search(r"[\u4e00-\u9fff]", text) is None
    low = text.lower()
    for term in RETIRED_TERMS:
        assert term.lower() not in low, term
    for sub in ("inspect", "setup", "validate", "audit", "publish", "push", "branch close", "install-skills"):
        assert f"rtree {sub}" in text, f"missing rtree {sub}"
    assert "--merge-pr" in text
    assert "cherry-pick" in text and "merge --squash" in text
    # Reverse audit section enumerates exactly 4 numbered steps.
    audit_section = text.split("## 7. Reverse Audit", 1)[1]
    numbered = re.findall(r"(?m)^[1-4]\. ", audit_section)
    assert numbered == ["1. ", "2. ", "3. ", "4. "]
    assert "rtree audit --json" in audit_section


def test_install_doc_contract_and_single_agent_rule() -> None:
    """docs/install.md exists, has single-agent rule, no retired terms."""
    install = REPO_ROOT / "docs/install.md"
    assert install.is_file()
    text = install.read_text(encoding="utf-8")
    assert "rtree install-skills --target claude" in text
    assert "Never default to `--target all`" in text
    assert "rtree setup" in text and "rtree validate" in text
    low = text.lower()
    for term in RETIRED_TERMS:
        assert term.lower() not in low, term


def test_readmes_links_public_scope_and_assets() -> None:
    """README files have no broken links, never link .rtree/ or AGENTS.md."""
    public_paths = [
        "README.md", "README.zh-CN.md", "LICENSE", "docs/install.md",
        "docs/integrations/codegraph.md",
        "skills/rtree-workflow/SKILL.md", *PUBLIC_VISUAL_ASSETS,
    ]
    public_files = {
        rel: (REPO_ROOT / rel).read_bytes()
        for rel in public_paths if (REPO_ROOT / rel).is_file()
    }
    assert all(rel in public_files for rel in public_paths)
    for rel in ("README.md", "README.zh-CN.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for target in _relative_targets(text):
            clean = target.lstrip("./")
            assert not clean.startswith(".rtree"), f"{rel} links .rtree: {target}"
            assert clean != "AGENTS.md" and not clean.endswith("/AGENTS.md"), (rel, target)
            normalized = target.lstrip("./")
            if normalized.startswith("docs/assets/"):
                assert (REPO_ROOT / normalized).is_file(), f"missing asset {target} in {rel}"
    assert public_broken_links(public_files, public_paths) == []


def test_public_svgs_safe_and_gifs_looping() -> None:
    """14 visual assets exist; SVGs safe; GIFs compact and looping."""
    assert len(PUBLIC_VISUAL_ASSETS) == 14
    for rel in PUBLIC_VISUAL_ASSETS:
        path = REPO_ROOT / rel
        assert path.is_file(), f"missing {rel}"
        if rel.endswith(".svg"):
            text = path.read_text(encoding="utf-8")
            root = ET.fromstring(text)
            assert root.tag.endswith("svg")
            low = text.lower()
            assert "<script" not in low and "<foreignobject" not in low
            stripped = text
            for ns in ALLOWED_SVG_NAMESPACES:
                stripped = stripped.replace(ns, "")
            assert "http://" not in stripped.lower()
            assert "https://" not in stripped.lower()
        else:
            raw = path.read_bytes()
            assert raw[:6] in (b"GIF89a", b"GIF87a")
            assert len(raw) <= 1_258_291
            assert b"NETSCAPE2.0" in raw
