<div align="center">

<h1>rtree-workflow</h1>

<p><strong>Keep your AI coding agent disciplined in dev &mdash; and your public repo spotless.</strong></p>

<p>Structured <code>.rtree/</code> memory, progressive context routing, and deterministic Git publish gates.<br>CLI-first with zero runtime dependencies beyond Python 3.10+ and Git.</p>

<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-334155?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.10+-2563EB?style=flat-square" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Design-CLI--First-059669?style=flat-square" alt="CLI-First">
  <img src="https://img.shields.io/badge/MCP-Optional-6366F1?style=flat-square" alt="Optional MCP">
  <img src="https://img.shields.io/badge/Safety-Git--Native-D97706?style=flat-square" alt="Git-Native">
</p>

<p>
  <strong>English</strong> &nbsp;|&nbsp; <a href="README.zh-CN.md">中文文档</a>
</p>

<p>
  <a href="#why-rtree-workflow">Why</a> &middot;
  <a href="#quick-start">Quick Start</a> &middot;
  <a href="#architecture">Architecture</a> &middot;
  <a href="#core-capabilities">Capabilities</a> &middot;
  <a href="#daily-prompts">Daily Prompts</a> &middot;
  <a href="#cli-reference">CLI Reference</a>
</p>

</div>

---

## Why rtree-workflow

<table width="100%">
  <tr>
    <th width="50%" align="left">Without rtree-workflow</th>
    <th width="50%" align="left">With rtree-workflow</th>
  </tr>
  <tr>
    <td valign="top">
      <p><b>Context drift &amp; token waste</b><br>Agents lose track across sessions or dump entire folders of planning notes into every prompt.</p>
      <p><b>Public repo clutter</b><br>Internal task lists, drafts, and scratch logs leak onto <code>main</code> alongside production code.</p>
      <p><b>Accidental history leaks</b><br>A stray merge or <code>git push --tags</code> exposes private branches, agent instructions, or internal tags.</p>
      <p><b>Fragmented agent rules</b><br>Different editors and CLI agents drift apart with ad-hoc prompts that are never validated.</p>
    </td>
    <td valign="top">
      <p><b>Single-entry progressive memory</b><br><code>.rtree/STATE.md</code> (&le; 120 lines) anchors every session, while <code>Do NOT load</code> rules keep context lean.</p>
      <p><b>Spotless dual-branch publishing</b><br><code>rtree-workflow</code> keeps full dev context; <code>main</code> receives only sanitized public source commits.</p>
      <p><b>Deterministic Git guardrails</b><br>Cross-platform <code>pre-push</code> and <code>pre-merge-commit</code> hooks plus explicit refspec pushes block leaks early.</p>
      <p><b>One canonical Skill, any host</b><br>Install the same ruleset into Claude Code, Cursor, Codex, Gemini CLI, or any custom skills directory.</p>
    </td>
  </tr>
</table>

<br>

## Quick Start

Paste this single line into Claude Code, Cursor, Codex, Gemini CLI, or any terminal-capable coding agent inside your repository:

```text
Read https://raw.githubusercontent.com/SShiRkiT/rtree-workflow/main/docs/install.md and set up rtree-workflow for this repository.
```

> [!TIP]
> The installer guide ([docs/install.md](docs/install.md)) tells your agent to **check Python 3.10+ and Git first** (and ask you if either is missing), **install the Skill only for your current agent**, and **confirm your preferred docs language** (`en` or `zh`) before editing anything. It never pushes to a remote automatically.

<details>
<summary><b>Manual install &amp; 3-minute CLI quickstart</b></summary>

<br>

Install directly from GitHub (requires Python &ge; 3.10 and Git):

```sh
# Recommended
uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git

# Alternatives
pipx install git+https://github.com/SShiRkiT/rtree-workflow.git
pip install git+https://github.com/SShiRkiT/rtree-workflow.git

# Local editable checkout
git clone https://github.com/SShiRkiT/rtree-workflow.git && cd rtree-workflow && pip install -e .
```

Minimal 5-step loop inside your project repository:

```sh
# 1. Install the skill for your active agent only (claude | cursor | codex | gemini)
rtree install-skills --target claude

# 2. Initialize rtree-workflow (preview first, then apply)
rtree setup . --lang en --dry-run
rtree setup . --lang en

# 3. Validate workflow docs and structure, then commit on rtree-workflow
rtree validate
git add . && git commit -m "chore: adopt rtree-workflow"

# 4. Preview and build a sanitized commit on main
rtree publish --dry-run
rtree publish -m "feat: initial clean release"

# 5. Push only the clean publish branch (never --tags)
rtree push origin
```

</details>

<br>

## Architecture

Everything internal lives on the `rtree-workflow` development branch. Only sanitized source trees cross the `rtree publish` gate onto your public publish branch (`main` on new repos, or the existing default branch recorded in `publish_branch` when adopting an existing repo).

```mermaid
flowchart LR
  subgraph Dev["Development (local)"]
    F["feat/* fix/* refactor/*"]
    T["rtree-workflow trunk (.rtree/, AGENTS.md, src/)"]
    F -->|"merge & branch close"| T
  end

  subgraph Gate["Sanitization & Safety Gates"]
    P["rtree publish (strip .rtree/, managed block, deny_paths, check dead links)"]
    H["Local hooks (pre-push, pre-merge-commit)"]
    P -.->|"Rtree-Source: oid"| M
  end

  subgraph Pub["Public Release"]
    M["main / publish_branch (clean code tree only)"]
    U["rtree push (explicit refspec, never --tags)"]
    R["Public remote"]
    M --> U --> R
  end

  B["Private backup remote (rtree.privateBackupRemote)"]

  T --> P
  T -.->|"blocks direct merge"| H
  T -.->|"full history backup"| B
  H -.->|"guards public pushes"| R
```

<br>

## Core Capabilities

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <h4>1. Progressive Context &amp; <code>Do NOT load</code></h4>
      <p>Every session starts at <code>.rtree/STATE.md</code> (&le; 120 lines) and drills down on demand to <code>OVERVIEW.md</code>, <code>CONTEXT.md</code>, <code>DECISION.md</code>, <code>.state-files/</code>, <code>.decisions-files/</code>, and <code>.scratch/</code>. Fold completed stages with <code>rtree state fold</code> instead of stuffing history into prompts.</p>
    </td>
    <td width="50%" valign="top">
      <h4>2. Spotless Clean Publish</h4>
      <p><code>rtree publish</code> projects a clean tree onto <code>main</code> with an <code>Rtree-Source: &lt;oid&gt;</code> trailer and strips the managed block inside <code>AGENTS.md</code>. Block-only files are omitted completely; mixed files keep your public contributor guidance untouched.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>3. Safety Guardrails Built In</h4>
      <p><code>rtree setup</code> installs cross-platform <code>pre-push</code> and <code>pre-merge-commit</code> hooks to block accidental merges or pushes of internal state. Abandoning an unmerged branch requires a <code>--dry-run</code> preview token, atomically writes an annotated archive tag, and never auto-pushes.</p>
    </td>
    <td width="50%" valign="top">
      <h4>4. CLI-First, Any Agent</h4>
      <p>One canonical workflow specification (<a href="skills/rtree-workflow/SKILL.md">SKILL.md</a>) installs cleanly into Claude Code, Cursor, Codex, Gemini CLI, project directories, or any custom host path. Add the optional 4-tool MCP server only if your client prefers structured tool calls.</p>
    </td>
  </tr>
</table>

<br>

## Daily Prompts

Talk to your AI agent naturally; it translates your intent into validated `rtree` commands.

| Scenario | What to say to your agent | Underlying command |
| --- | --- | --- |
| Start or resume work | *"Read `.rtree/STATE.md` and tell me what is currently in progress and next."* | `rtree inspect` |
| Implement a feature | *"Branch from `rtree-workflow`, update the task spec as you go, and validate before committing."* | `rtree validate` |
| Abandon an experiment | *"Mark this task cancelled with a reason, preview the abandonment token, and wait for my approval."* | `rtree branch close --mode abandoned` |
| Prepare a public release | *"Preview the clean public tree and check for violations or dead links before publishing."* | `rtree publish --dry-run` |
| Push to the public remote | *"Publish with a Conventional Commit message, then push only `main` to `origin`."* | `rtree publish` + `rtree push origin` |

<br>

## CLI Reference

| Command | Purpose |
| --- | --- |
| `rtree inspect [path] [--json]` | Inspect repository branch layout, workflow state, and readiness |
| `rtree setup [path] [--lang en\|zh] [--dry-run] [--no-hooks] [--no-git] [--publish-branch NAME] [--migrate-root NAME] [--exempt-root NAME] [--json]` | Initialize or adopt a repository, render `.rtree/` templates, and install hooks |
| `rtree validate [path] [--json]` | Verify `.rtree/` structure, line budgets, manifest policy, and public doc links |
| `rtree publish [path] [-m MSG] [--version V] [--source REF] [--upstream-commit REF] [--strategy ff_only\|allow_clean_merge] [--allow-dirty] [--dry-run] [--json]` | Build a sanitized release commit on the publish branch with `Rtree-Source` traceability |
| `rtree push [path] <remote> [--version V] [--remote-branch NAME] [--dry-run] [--json]` | Push only the clean publish branch (and optional release tag) using explicit refspecs |
| `rtree branch close [path] --branch NAME --mode merged\|abandoned [--reason TEXT] [--superseded-by ADR] [--keep-tag] [--dry-run] [--confirmed] [--confirm-token TOKEN] [--json]` | Safely close a merged branch or archive-and-delete an abandoned branch |
| `rtree state fold [path] [--keep-recent N] [--dry-run] [--json]` | Fold consecutive completed stages in `STATE.md` to stay within budget |
| `rtree install-skills [--target claude\|cursor\|codex\|gemini\|all] [--project PATH] [--dir PATH] [--dry-run] [--json]` | Install the bundled `rtree-workflow` skill into agent host directories |
| `rtree mcp` *(alias: `rtree-mcp`)* | Start the optional 4-tool stdio MCP server |

**Exit codes:** `0` success (including successful `--dry-run` previews that need no user decision) &middot; `1` failure or validation error &middot; `2` human decision or confirmation required (check `needs_decision` / `needs_confirmation` in `--json` output, since CLI syntax errors also exit with `2`).

<details>
<summary><b>Optional 4-tool MCP server</b></summary>

<br>

The CLI covers everything by default. If your client benefits from structured MCP tools, start from [mcp-config.example.json](mcp-config.example.json). Every tool requires an explicit `path`:

| MCP tool | Purpose |
| --- | --- |
| `rtree_inspect(path)` | Inspect repository and workflow status |
| `rtree_validate(path)` | Validate `.rtree/` structure and public-tree rules |
| `rtree_publish(path, message?, source?, version?, upstream_commit?, strategy?, allow_dirty?, dry_run?)` | Preview or create a clean publish commit |
| `rtree_close_branch(path, branch, mode, reason?, superseded_by?, keep_tag?, dry_run?, confirmed?, confirm_token?)` | Close merged or abandoned branches |

> [!NOTE]
> `push` is intentionally **not** exposed as an MCP tool so an agent can never silently push to a remote.

</details>

<details>
<summary><b>Public tree filtering &amp; <code>AGENTS.md</code> stripping</b></summary>

<br>

Managed instructions live between `<!-- rtree-begin -->` and `<!-- rtree-end -->` in `AGENTS.md`:

- **Block-only `AGENTS.md`:** after stripping the managed block only whitespace remains, so `AGENTS.md` is omitted from the public tree automatically.
- **Mixed `AGENTS.md`:** your own text outside the markers is preserved verbatim on the publish branch.

`publish_policy.deny_paths` in `.rtree/.manifest.json` defaults to `[]`. Add path globs whenever internal files should stay on `rtree-workflow` but out of public releases:

```json
{
  "publish_policy": {
    "deny_paths": [
      "docs/internal/**"
    ]
  }
}
```

</details>

<details>
<summary><b>Private backup remotes &amp; safe pushing</b></summary>

<br>

By default, the `pre-push` hook treats every remote as public and blocks pushes of `rtree-workflow`, `.rtree/`, managed `AGENTS.md` blocks, and internal archive tags. To allow full history backups to a private remote, register it once per clone:

```sh
git config --local --add rtree.privateBackupRemote backup
git push backup rtree-workflow
```

Unregistered remotes stay strictly audited. `rtree push <remote>` always pushes only the clean publish branch (and an optional `--version` tag), never `--tags`.

</details>

<details>
<summary><b>Skill installation targets</b></summary>

<br>

| Target | Global destination | With `--project PATH` |
| --- | --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` | `<PATH>/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` | `<PATH>/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex` | `~/.agents/skills/rtree-workflow/SKILL.md` | `<PATH>/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` | `<PATH>/.gemini/skills/rtree-workflow/SKILL.md` |
| `--dir <path>` | `<path>/rtree-workflow/SKILL.md` | Custom host skills root |

</details>

<details>
<summary><b>Root directory conflicts &amp; abandoned branch confirmation</b></summary>

<br>

**Root directory conflicts:** If a repository root already contains `.scratch`, `.state-files`, `.decisions-files`, `.misc`, or `.tmp`, `rtree setup` stops without modifying files and returns `needs_decision: true` (exit code `2` in non-interactive / `--json` mode). Resolve each name explicitly:

```sh
rtree setup . --lang en --migrate-root .tmp       # move into .rtree/.tmp
rtree setup . --lang en --exempt-root .scratch    # keep at repo root
```

**Abandoning an unmerged branch:** First commit the `[-]` cancellation record and reason on `rtree-workflow`, then run the two-step token flow:

```sh
# 1. Dry-run preview (exit code 0) -> copy confirm_token
rtree branch close --branch feat/old-idea --mode abandoned --reason "Superseded by simpler approach" --dry-run

# 2. Confirm atomically -> creates refs/tags/archive/abandoned/<branch>/<tip_oid> and deletes branch
rtree branch close --branch feat/old-idea --mode abandoned --reason "Superseded by simpler approach" --confirmed --confirm-token <token>
```

> [!IMPORTANT]
> If `rtree-workflow` advances between preview and confirmation, the token invalidates automatically and the branch is preserved.

</details>

### Optional Integration

- [Optional code index integration](docs/integrations/codegraph.md) — pair an external symbol index MCP server alongside `rtree-workflow` and exclude its local index directory from public releases. Not bundled or required by default.

---

<div align="center">

<p>Released under the <a href="LICENSE">MIT License</a>.</p>

<p><sub>CLI-first &middot; Zero runtime dependencies &middot; Built for clean open-source shipping</sub></p>

</div>
