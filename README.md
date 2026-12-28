# rtree-workflow

[中文文档](README.zh-CN.md) · [MIT License](LICENSE)

**Keep your AI's planning, state tree, and architecture decisions on a private development branch — ship an absolutely clean source tree to `main`.**

`rtree-workflow` (v3, CLI-first, zero runtime dependencies beyond Python 3.10+) gives coding agents a structured `.rtree/` memory (state, context, glossary, ADRs) and gives humans deterministic Git gates that stop `.rtree/` from ever leaking to public remotes.

```text
  Developer + AI coding agent                         Public remote (GitHub, etc.)
  ┌───────────────────────────────────────────┐       ┌──────────────────────────┐
  │ Branch: rtree-workflow (default checkout) │       │ Branch: main             │
  │                                           │       │                          │
  │  .rtree/  state · tasks · ADR · glossary  │       │  src/ · tests/ · docs/   │
  │  AGENTS.md  (managed <!-- rtree-begin --> │       │  LICENSE · README.md     │
  │            ... <!-- rtree-end --> block)  │       │  AGENTS.md (only if user │
  │  src/ · tests/ · docs/                    │       │  text exists outside     │
  └───────────────────┬───────────────────────┘       │  the managed block)      │
                      │                               └────────────▲─────────────┘
                      │ 1. rtree validate                            │
                      │ 2. git commit                                │
                      │ 3. rtree publish --dry-run  (review tree)    │
                      │ 4. rtree publish -m "feat: ..."              │
                      │    strips .rtree/ + managed block,           │
                      │    checks dead links & policy,               │
                      │    builds clean commit on main               │
                      │ 5. rtree push origin  (explicit refspecs,    │
                      └──────────────────────────────────────────────┘
                                           never --tags)

  Local safety net (installed by `rtree setup`):
    pre-push           blocks pushes of .rtree/, managed AGENTS.md blocks, archive tags,
                       and deny_paths to any remote NOT registered as a private backup
    pre-merge-commit   blocks merging rtree-workflow (or staged .rtree/) into main
```

## Install with your AI Agent

Paste the prompt below into Claude Code, Cursor, Codex, Gemini CLI, or any terminal-capable coding agent while inside your project repository:

```text
You are setting up rtree-workflow in this repository. Follow these steps carefully:

1. Install the CLI (requires Python >= 3.10 and Git):
   - Prefer `uv tool install rtree-workflow`, otherwise `pip install rtree-workflow`
     (use `pipx install rtree-workflow` if pip is externally managed).
   - Verify with `rtree --help`.
2. Install the rtree-workflow skill for your host agent:
   - Run `rtree install-skills --target all` (or `--target claude|cursor|codex|gemini`
     for your specific host; use `--project .` if skills should live in this repo,
     or `--dir <skills_root>` for a custom host directory).
   - Read the installed `rtree-workflow` SKILL.md and follow it from now on.
3. Initialize or adopt the repo with rtree:
   - Run `rtree setup . --lang en` (use `--lang zh` if this project's docs are Chinese).
   - First run `rtree setup . --dry-run` if you want to preview file changes.
   - If it exits with code 2 or reports `needs_decision: true` for existing root
     directories (.scratch, .state-files, .decisions-files, .misc, .tmp), ASK ME
     whether to `migrate` each one into `.rtree/<name>` or `exempt` it in place, then
     rerun with `--migrate-root <name>` or `--exempt-root <name>` (repeat per name).
4. Understand the codebase and fill in the workflow files (never overwrite my text):
   - In `AGENTS.md`, only edit inside the `<!-- rtree-begin -->` ... `<!-- rtree-end -->`
     block: read package.json / pyproject.toml / Cargo.toml / Makefile / CI configs
     and replace the `TBD` build, test, and lint commands with verified commands.
     Keep `AGENTS.md` <= 85 lines and keep its `Do NOT load` section.
   - Fill `.rtree/OVERVIEW.md` (module map & boundaries) and `.rtree/CONTEXT.md`
     (domain terms). Keep `DECISION.md` and its ADR files consistent.
   - Record the real current work in `.rtree/STATE.md` (<= 120 lines) and matching
     stage/leaf specs under `.rtree/.state-files/`, using ONLY explicit status
     markers `[x]` (done), `[>]` (in progress), `[ ]` (todo), `[-]` (cancelled).
     The status in `STATE.md` and in each detail file must match.
5. Verify and commit:
   - Run `rtree validate` and fix every reported error until it passes.
   - Ensure public docs such as `README.md` do NOT contain Markdown links to `.rtree/`
     or to the rtree-managed block of `AGENTS.md`.
   - Make sure you are on branch `rtree-workflow`, then run `git add -A` and commit
     the setup changes (`chore: adopt rtree-workflow`).
   - Do NOT push anything to remotes without asking me first.
```

## 3-Minute Manual Quickstart

### 1. Install

```sh
pip install rtree-workflow
# or, with uv:
uv tool install rtree-workflow
# or, from a local source checkout:
pip install -e .
```

Python >= 3.10 is required. This installs the `rtree` command (plus the compatible alias `rtree-workflow` and the MCP entry `rtree-mcp`).

### 2. Initialize or adopt a repository

```sh
cd /path/to/your/project
rtree setup .                  # English .rtree/ + AGENTS.md templates (default)
# Chinese projects:
rtree setup . --lang zh
```

What `rtree setup` does:

- **Creates or adopts exactly two long-lived branches:** `rtree-workflow` (development trunk holding `.rtree/` and `AGENTS.md`) and the publish branch (`main` on new repos; the existing `main` or `master` on adopted repos, recorded in `publish_branch`). It switches `HEAD` to `rtree-workflow` automatically when the working tree is clean.
- **Never touches your existing rules or docs:** existing `.rtree/` files and `AGENTS.md` text outside `<!-- rtree-begin -->` / `<!-- rtree-end -->` are preserved. `CLAUDE.md`, `.cursorrules`, and `GEMINI.md` are left alone.
- **Installs cross-platform local hooks** (`pre-push` and `pre-merge-commit`, POSIX `sh`, compatible with macOS, Linux, Windows Git Bash, `venv`, `pipx`, and `uv`) and records your current Python interpreter in `git config --local rtree.python`. Use `--no-hooks` to opt out (recorded in the manifest).
- **Next step for your agent:** fill the `TBD` commands in `AGENTS.md` and flesh out `.rtree/` from your actual codebase, then run `rtree validate`.

### 3. Daily development and clean release loop

Run on `rtree-workflow` (or on short-lived `feat/*` / `fix/*` branches cut from it and merged back):

```sh
rtree validate                       # hard checks + gentle warnings (non-blocking warnings never fail)
git add -A && git commit -m "feat: ..."   # commit work + synced .rtree/ updates together

rtree publish --dry-run              # preview projected public tree, diff, violations, dead links
rtree publish -m "feat: clean public release"   # build clean commit on main (appends Rtree-Source trailer)
# optionally tag a release version during publish:
# rtree publish -m "feat: v1.2.0 release" --version v1.2.0

rtree push origin --dry-run          # preview exact refspecs
rtree push origin                    # push only <publish_branch>:<remote_branch> (and --version tag if given)
# with a version tag created by publish:
# rtree push origin --version v1.2.0
```

Why `rtree publish` is safe by default:

- Refuses to run on a dirty working tree (so uncommitted changes are never silently left out) unless you pass `--allow-dirty`.
- Strips `.rtree/` completely and strips the `<!-- rtree-begin -->`...`<!-- rtree-end -->` block from `AGENTS.md`.
- Blocks the release on policy violations or any public Markdown link pointing to `.rtree/`, denied paths, omitted files, or missing targets.
- Never merges `rtree-workflow` into `main`, and `rtree push` never runs `git push --tags`.

## Full CLI Reference

Run `rtree --help` or `rtree <command> --help` for details. Every command accepts `--json` (global or after the subcommand) for a single machine-readable JSON document, and `rtree-workflow` works as an alias for `rtree`. `[path]` defaults to the current directory.

**Exit codes:** `0` = success, `1` = failure (validation errors, policy refusal, etc.), `2` = needs decision or confirmation (`needs_decision` during setup, `needs_confirmation` for branch close).

| Command | What it does | Key options |
| --- | --- | --- |
| `rtree inspect [path]` | Read-only check of directory/Git state, branches, manifest status (`missing`/`v2_legacy`/`v3`), hooks, and root conflicts. | `--json` |
| `rtree setup [path]` | Initialize a new repo, adopt an existing repo, refresh hooks, or migrate a v2 repo to v3. Non-destructive and idempotent. | `--lang en\|zh`, `--dry-run`, `--no-hooks`, `--no-git`, `--publish-branch NAME`, `--converge-publish-branch`, `--migrate-root NAME`, `--exempt-root NAME` |
| `rtree validate [path]` | Hard gates: required files, line limits (`AGENTS.md` <= 85, `STATE.md` <= 120, `DECISION.md` <= 100), broken links/placeholders, explicit `[x]`/`[>]`/`[-]`/`[ ]` state & ADR cross-checks, case-folding filename collisions, root hygiene, branch/hook integrity. Warnings: uncommitted files, code changed without `.rtree/` updates, stale focus items, foldable stages. | `--json` |
| `rtree publish [path]` | Build a clean public commit on `publish_branch` without switching branches. | `-m, --message MSG` (required for real publish), `--version VER`, `--source REF`, `--upstream-commit REF`, `--strategy ff_only\|allow_clean_merge`, `--allow-dirty`, `--dry-run` |
| `rtree push [path] <remote>` | Push only `refs/heads/<publish_branch>:refs/heads/<remote_branch>` and optionally the specified version tag. Never `--tags`. | `--version VER`, `--remote-branch NAME`, `--dry-run` |
| `rtree branch close [path]` | Close a branch (`rtree-workflow`, `publish_branch`, `main`, `master` are protected). `--mode merged` verifies the branch tip is an ancestor of `rtree-workflow` and deletes it (`--keep-tag` adds `archive/<branch>`). `--mode abandoned` requires `--reason` and keeps an annotated tag at `refs/tags/archive/abandoned/<branch>/<tip_oid>` before deleting. | `--branch NAME`, `--mode merged\|abandoned`, `--reason TEXT`, `--superseded-by REF`, `--keep-tag`, `--dry-run`, `--confirmed`, `--confirm-token TOKEN` |
| `rtree state fold [path]` | Fold runs of five consecutive completed `[x]` stages at least `keep_recent` stages behind the latest into one summary line, preserving links and never crossing unfinished/cancelled stages. | `--keep-recent N` (default 2), `--dry-run` |
| `rtree install-skills` | Install the bundled `rtree-workflow` skill into coding agent hosts. Idempotent and SHA-256 checked. | `--target claude\|cursor\|codex\|gemini\|all` (repeatable), `--project PATH`, `--dir PATH`, `--dry-run` |
| `rtree mcp` | Start the local stdio MCP server (same as `rtree-mcp` or `python -m rtree_workflow mcp`). | — |

### Optional: 4-tool MCP server

MCP is an **optional add-on**. The CLI plus the `rtree-workflow` skill is the primary interface and never needs MCP. Use MCP only for clients that prefer tool calls over shell commands.

All four tools require an explicit `path` (absolute path to the target project root — never defaulted from the server process working directory):

| MCP tool | Equivalent CLI | Parameters |
| --- | --- | --- |
| `rtree_inspect` | `rtree inspect` | `path` |
| `rtree_validate` | `rtree validate` | `path` |
| `rtree_publish` | `rtree publish` | `path` (required); `message`, `source`, `version`, `upstream_commit`, `strategy`, `allow_dirty`, `dry_run` (optional; `message` required when `dry_run=false`) |
| `rtree_close_branch` | `rtree branch close` | `path`, `branch`, `mode` (`"merged"` or `"abandoned"`); `reason`, `superseded_by`, `keep_tag`, `dry_run`, `confirmed`, `confirm_token` (optional) |

`setup`, `push`, `state fold`, and `install-skills` are intentionally CLI-only (MCP never auto-pushes to remotes).

Client configuration — copy from [mcp-config.example.json](mcp-config.example.json):

```json
{
  "mcpServers": {
    "rtree-workflow": {
      "command": "rtree-mcp"
    }
  }
}
```

You can also use `"command": "rtree", "args": ["mcp"]` or `"command": "python", "args": ["-m", "rtree_workflow", "mcp"]`. Restart your client after changing MCP settings.

## Configuration Guide

The project manifest lives at `.rtree/.manifest.json` on the `rtree-workflow` branch. Commit manifest changes on `rtree-workflow` so hooks and `rtree publish` read the same policy.

### 1. Excluding internal files from public releases: `publish_policy.deny_paths`

`publish_policy.deny_paths` defaults to `[]` (nothing extra is excluded beyond `.rtree/` and the managed block). Both `rtree setup` and `rtree publish --dry-run` gently remind you about this in their `tips` output — it is a reminder, not an error.

Add internal-only paths if you track drafts, internal design docs, or single-language internal notes in the development tree and do not want them in the public tree:

```json
{
  "publish_policy": {
    "deny_paths": [
      "docs/internal/**",
      "notes/drafts/**"
    ]
  }
}
```

- These paths stay normal files on `rtree-workflow`, but `rtree publish` and `rtree push` reject any public commit that contains them, and `rtree publish` also blocks public Markdown links pointing to them.
- Optional `publish_policy.allow_paths` acts as an allowlist when set. Avoid publishing secrets in `README.md` or code comments even in allowed paths — path rules filter paths, not arbitrary prose.

### 2. How `AGENTS.md` is sanitized (`<!-- rtree-begin -->` / `<!-- rtree-end -->`)

- On `rtree setup`, the workflow guidance block is wrapped between `<!-- rtree-begin -->` and `<!-- rtree-end -->`. Any text you write **outside** those markers is never modified and never removed by `publish`.
- During `rtree publish`:
  - **Block-only `AGENTS.md`** (typical for a freshly initialized project): after stripping the block only whitespace remains, so `AGENTS.md` is omitted from the public tree entirely.
  - **Mixed `AGENTS.md`** (your repo already had public contributor guidance): the managed block is removed and the public tree keeps your cleaned `AGENTS.md`.
- Because `AGENTS.md` may be omitted in the public tree, public documents like `README.md` should refer to workflow rules in prose or never link to `AGENTS.md` as a hard dependency. Plain repository-level contributor docs without the rtree block are allowed in history and public trees.

### 3. Backing up full development history to a private remote

By default, `pre-push` treats every remote as public: pushing `rtree-workflow`, feature branches containing `.rtree/`, or internal archive tags is blocked. To use a private remote (for example a private GitHub repo or team NAS) as a full backup, register it once per clone:

```sh
git config --local --add rtree.privateBackupRemote backup
# repeat to register more remotes; value may match remote name or remote URL
```

- A push to a registered name or URL **skips content audit completely**, so you can back up `rtree-workflow`, `feat/*`, and `archive/*` tags with ordinary `git push backup rtree-workflow`.
- Any remote **not** registered stays strictly audited. When a push is blocked, the hook prints this exact command so you can tell backup from public remotes intentionally.
- `rtree push <remote>` always pushes only the clean `<publish_branch>` refspec (and an optional release tag), even to a private backup remote. Use `git push <backup> rtree-workflow` when you want to mirror the full development branch.

### 4. Installing the skill across agent hosts

The single canonical skill (`skills/rtree-workflow/SKILL.md` in source, bundled into the wheel) is distributed with `rtree install-skills` — it is never copied into your project's `.rtree/`.

```sh
# Preview without writing:
rtree install-skills --target all --dry-run

# Global (user home) install for specific hosts:
rtree install-skills --target claude --target cursor

# Install for all four built-in hosts (default when no --target/--dir is given):
rtree install-skills --target all

# Project-level install inside a specific repository:
rtree install-skills --target codex --project /path/to/project

# Custom host skills root (writes <dir>/rtree-workflow/SKILL.md):
rtree install-skills --dir /path/to/custom/skills

# Combine custom directory with built-in targets:
rtree install-skills --target gemini --dir /path/to/custom/skills
```

| Target | Global destination | With `--project PATH` |
| --- | --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` | `<PATH>/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` | `<PATH>/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex` (and generic agentskills-compatible hosts) | `~/.agents/skills/rtree-workflow/SKILL.md` | `<PATH>/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` | `<PATH>/.gemini/skills/rtree-workflow/SKILL.md` |

Existing identical files report `unchanged`; modified copies are updated to match the bundled version.

### 5. Migrating an existing v2 repository to v3

Upgrade the package first (`pip install -U rtree-workflow`), then run `rtree setup .` inside the v2 repo (preferably from a clean working tree):

- **Lossless and in-place:** your `.rtree/` history, specs, ADRs, custom `publish_policy` (`deny_paths`, `allow_paths`, `history_baseline`), and branch history are kept. Legacy bookkeeping fields are cleaned up and hooks are replaced with the cross-platform versions.
- **Keeps `publish_branch`:** a v2 repo using `repo-publish` keeps `publish_branch: "repo-publish"` (and `rtree push` maps `repo-publish` to remote `main` unless `--remote-branch` is given). Pass `rtree setup . --converge-publish-branch` to converge the publish branch to `main` when `main` already exists and convergence is clean.
- **Old default `deny_paths`:** if your old `deny_paths` is exactly the old default list, setup resets it to `[]` and tells you in `tips` (custom entries are kept verbatim).
- **Root directory conflicts (`needs_decision`):** v3 protects only five root names — `.scratch`, `.state-files`, `.decisions-files`, `.misc`, `.tmp` — and ignores normal build/IDE directories like `node_modules`, `dist`, `.venv`, `.vscode`, `.idea`, `.claude`, `.cursor`. If your repo root already contains any of the five names, `rtree setup` writes nothing and reports `needs_decision` (exit code `2` in non-interactive or `--json` mode; interactive terminal prompts in plain TTY mode). Ask the user and resolve each one:

  ```sh
  # Move existing directory into .rtree/<name> (never overwrites collisions):
  rtree setup . --migrate-root .tmp

  # Keep it at the root and record an exemption in workspace_hygiene.exempt_root_entries:
  rtree setup . --exempt-root .tmp

  # Mix choices for different directories (repeat flags as needed):
  rtree setup . --migrate-root .state-files --exempt-root .scratch
  ```

- **`AGENTS.md` with prior rtree content:** existing plain `AGENTS.md` files in git history are allowed; only `.rtree/` or leftover `<!-- rtree-begin -->` markers block adoption onto a public baseline.

### 6. Safe flow for irreversible actions: closing an abandoned branch

Merged branches are closed without a token once ancestry is verified:

```sh
rtree branch close --branch feat/login --mode merged --dry-run
rtree branch close --branch feat/login --mode merged            # deletes branch; add --keep-tag to tag archive/feat/login
```

Closing an **unmerged** branch with `--mode abandoned` permanently deletes its branch ref (preserving commits under an annotated `refs/tags/archive/abandoned/...` tag). It always uses a three-step preview-token confirmation flow so neither a human nor an AI can delete it by accident. First commit the `[-]` cancellation record and reason into `.rtree/` on `rtree-workflow`, then:

```sh
# Step 1: read-only preview; prints unique commits, archive_ref, and confirm_token (exit code 0 with --dry-run):
rtree branch close --branch feat/old-idea --mode abandoned --reason "Superseded by simpler cache design" --dry-run

# Optional: non-dry-run without --confirmed also returns exit code 2 (needs_confirmation) and confirm_token without changing refs.

# Step 2: execute with the exact token from step 1 (token binds branch, tip, rtree-workflow tip, reason, superseded-by):
rtree branch close --branch feat/old-idea --mode abandoned --reason "Superseded by simpler cache design" --confirmed --confirm-token <TOKEN_FROM_STEP_1>
```

If `rtree-workflow` advances after the preview, the old token is rejected and the branch is kept — just run `--dry-run` again. Archive tags and branch refs are local until explicitly pushed; internal archive tags are blocked from public remotes by `pre-push` and `rtree push`.

## Optional Extensions

- [Optional code-intelligence integration](docs/integrations/codegraph.md) — add external code-graph MCP tooling and exclude its local index directory from public releases. Not installed or required by default.

## License

Released under the [MIT License](LICENSE).