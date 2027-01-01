<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-banner-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-banner-en-light.svg">
  <img src="docs/assets/hero-banner-en-dark.svg" alt="rtree-workflow hero banner showing the expanded .rtree file layout separated from project files" width="100%">
</picture>

<div align="center">
<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-334155?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.10+-2563EB?style=flat-square" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Runtime_Deps-0-059669?style=flat-square" alt="Zero Runtime Dependencies">
  <img src="https://img.shields.io/badge/Pure_CLI-v4.0.0-6366F1?style=flat-square" alt="Pure CLI v4.0.0">
</p>

<p>
  <strong>English</strong> &nbsp;|&nbsp; <a href="README.zh-CN.md">中文文档</a>
</p>

<p>
  <a href="#decisions-that-survive-new-sessions">Decision records</a> &middot;
  <a href="#multiple-sessions-one-repo">Parallel work</a> &middot;
  <a href="#clean-public-releases">Clean releases</a> &middot;
  <a href="#quick-start">Quick start</a> &middot;
  <a href="#everyday-flow">Everyday flow</a> &middot;
  <a href="#command-reference">Commands</a>
</p>

</div>

---

## Decisions that survive new sessions

Record why you picked A over B, the baseline commit before branching, and when to roll back in ADRs. New sessions check `DECISION.md` before changing direction, and superseded choices are archived instead of deleted.

<p align="center">
  <img src="docs/assets/adr-demo-en.gif" alt="Session 1 records ADR-0001 and a baseline commit, Session 2 checks DECISION.md first, and later supersedes it with ADR-0002 without deleting history" width="100%">
</p>

## Multiple sessions, one repo

Open multiple sessions on the same repo: check one shared status board, read only your own task file, and skip old notes.

<p align="center">
  <img src="docs/assets/collab-demo-en.gif" alt="Multiple sessions sharing one status board while each reads only its own task file" width="100%">
</p>

## Clean public releases

Dev notes and rules stay on your local branch. When you publish, one command strips them out and leaves only clean code for `origin/main`.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/publish-compare-en-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/publish-compare-en-light.svg">
  <img alt="Before and after publishing: dev notes and rules on the left, clean code for origin/main on the right" src="docs/assets/publish-compare-en-light.svg" width="100%">
</picture>

## Quick start

Paste this line into Claude Code, Cursor, Codex, Gemini CLI, or another coding agent inside your repo:

```text
Read https://raw.githubusercontent.com/SShiRkiT/rtree-workflow/main/docs/install.md and set up rtree-workflow for this repository.
```

> [!TIP]
> [docs/install.md](docs/install.md) checks Python 3.10+ and Git first, installs the single Skill only for your active agent, and asks you to confirm `--lang en|zh` before writing files. It never runs `git push` automatically.

<details>
<summary><b>Manual CLI install and 5-step setup</b></summary>

```sh
# Install (Python 3.10+ and Git, zero runtime dependencies, single rtree CLI)
uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git
# Alternatives: pipx install ... | pip install ... | git clone && pip install -e .

# 1. Install the Skill for your active agent (claude | cursor | codex | gemini)
rtree install-skills --target claude

# 2. Preview and initialize (preserves text outside the managed AGENTS.md block)
rtree setup . --lang en --dry-run
rtree setup . --lang en

# 3. Validate structure and commit on the dev branch
rtree validate
git add . && git commit -m "chore: adopt rtree-workflow"

# 4. Preview and project a clean commit onto the publish branch
rtree publish --dry-run
rtree publish -m "feat: initial clean release"

# 5. Push only the publish branch (never --force or --tags)
rtree push origin
```

</details>

## Everyday flow

Once set up, daily work stays hands-off: no commands to memorize, just talk to your agent.

<p align="center">
  <img src="docs/assets/cli-demo-en.gif" alt="Chat-driven daily flow: once rtree-workflow is applied and written into AGENTS.md, every subsequent session in this project follows .rtree/ automatically through development, validation, and release" width="100%">
</p>

- **Apply once to wire up `AGENTS.md`**: setup creates `.rtree/`, injects a managed block into `AGENTS.md` (preserving any existing text outside it), and installs extensible `pre-push` and `pre-merge-commit` hooks.
- **Automatic across every future session**: `AGENTS.md` keeps the rules in the repo, so every later session automatically picks up progress, updates state and ADRs, and checks only what it needs.
- **Audit and reverse-prune drift**: periodically run `rtree audit` with the Skill's 4-step reverse-pruning SOP to spot over-limit docs, orphan ADRs, broken links, stale states, pitfall commits, and revised decisions.
- **Wrap up and ship**: ask to release and your agent validates, closes finished branches, previews clean projection (including `--merge-pr` for external PRs), and waits for your approval before pushing.

## Command reference

Your agent runs these 8 leaf commands for you in the background; you can also invoke them directly in a terminal.

| Command | What it does |
| --- | --- |
| `rtree inspect` | Read-only check of branches, manifest, and config |
| `rtree setup` | Initialize a new repo or adopt an existing one |
| `rtree validate` | Hard-block broken state; soft-warn limits and drift |
| `rtree audit` | Collect evidence for 4-step reverse pruning |
| `rtree publish` | Project a clean public commit (supports `--merge-pr`) |
| `rtree push` | Push only the publish branch and version tag |
| `rtree branch close` | Delete a merged branch or archive an abandoned one |
| `rtree install-skills` | Install the single `SKILL.md` for one agent |

<details>
<summary><b>Full CLI flags and exit codes</b></summary>

| Command | Full syntax (all commands accept `--json`) |
| --- | --- |
| `inspect` | `rtree inspect [path] [--json]` |
| `setup` | `rtree setup [path] [--lang en\|zh] [--dry-run] [--json]` |
| `validate` | `rtree validate [path] [--json]` |
| `audit` | `rtree audit [path] [--limit N] [--json]` |
| `publish` | `rtree publish [path] [--dry-run] [-m MSG ...] [-F FILE\|-] [--merge-pr REF ...] [--version vX.Y.Z] [--json]` |
| `push` | `rtree push [path] <remote> [--remote-branch BRANCH] [--version vX.Y.Z] [--json]` |
| `branch close` | `rtree branch close [path] <branch> --mode merged [--keep-tag] [--json]` / `--mode abandoned --reason "..." --dry-run` → `--yes` |
| `install-skills` | `rtree install-skills --target <claude\|cursor\|codex\|gemini>` (or `--dir <path>`) `[--json]` |

Exit codes:

- `0`: success, including `--dry-run` when no action is blocked.
- `1`: error or hard validation failure.
- `2`: confirmation or target selection needed (e.g. bare `rtree install-skills` without `--target` or `--dir`).

</details>

<details>
<summary><b>Advanced: filtering, external PRs, hooks, and branches</b></summary>

**Filtering `AGENTS.md` and `publish_policy.deny_paths`**

`rtree publish` strips `.rtree/`, the managed `AGENTS.md` block, and any glob in `publish_policy.deny_paths` (`.rtree/.manifest.json`), then checks public-tree links for 404s. Extra project text outside the managed block stays intact:

```json
{
  "publish_policy": {
    "deny_paths": ["docs/internal/**"]
  }
}
```

**Multi-paragraph messages and external PRs (purple `Merged`)**

Repeat `-m` or pass `-F FILE` / `-F -` (stdin) for multi-paragraph release notes. Two paths keep GitHub PR badges purple `Merged`:

- **Path A (review/edit/test locally first)**: fetch the PR → merge it into `rtree-workflow` (`cherry-pick`, `squash`, or `merge`) → project with `rtree publish --merge-pr <ref>` (repeat `--merge-pr` for a native Octopus Merge) → `rtree push origin`.
- **Path B (merge on GitHub UI)**: click Merge or Squash and merge on GitHub → locally `fetch` to align your publish branch and sync the change back into `rtree-workflow`.

```sh
rtree publish -m "feat: release v4.0.0" -m "Details line" --merge-pr refs/pull/12/head --merge-pr refs/pull/15/head
```

**Extensible hooks and private backup remotes**

Both `pre-push` and `pre-merge-commit` wrap rtree checks between `# rtree-managed-begin` and `# rtree-managed-end`; append custom commands freely below the block. `pre-merge-commit` protects `main`, `master`, `publish_branch`, and `release/*`. To back up full dev history privately:

```sh
git config --local --add rtree.privateBackupRemote backup
git push backup rtree-workflow
```

**Closing merged or abandoned branches**

Use `--mode merged [--keep-tag]` for merged branches. For abandoned branches, preview first, then re-run with `--yes` (creates a plain-text annotated tag `refs/tags/archive/abandoned/<branch>` and atomically deletes the branch):

```sh
rtree branch close feat/old --mode abandoned --reason "simpler path" --dry-run
rtree branch close feat/old --mode abandoned --reason "simpler path" --yes
```

</details>

<details>
<summary><b>Skill paths, manifest schema, and optional code graph</b></summary>

**Single-agent Skill paths** (source: [skills/rtree-workflow/SKILL.md](skills/rtree-workflow/SKILL.md); bare call exits `2`):

| `--target` | Installed path |
| --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex` | `~/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` |
| `--dir <path>` | `<path>/rtree-workflow/SKILL.md` |

**Minimal `.rtree/.manifest.json` keys**: `template_version` (`"4.0.0"`), `lang`, `publish_branch`, optional `publish_remote_branch` / `publish_auto_push`, `publish_policy: {"deny_paths": []}`, `hooks_enabled`, and `hooks_sha256` (tolerates legacy v3 fields).

**Code graph**: see the [Code graph integration guide](docs/integrations/codegraph.md) to pair with an external symbol-index MCP (not bundled or required).

</details>

---

<div align="center">
  <p>Released under the <a href="LICENSE">MIT License</a>.</p>
  <p><sub>Pure CLI v4.0.0 &middot; Python 3.10+ &middot; Zero runtime dependencies</sub></p>
</div>
