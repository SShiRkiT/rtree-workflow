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
  <img src="https://img.shields.io/badge/CLI--First-Optional_MCP-6366F1?style=flat-square" alt="CLI-First, Optional MCP">
</p>

<p>
  <strong>English</strong> &nbsp;|&nbsp; <a href="README.zh-CN.md">中文文档</a>
</p>

<p>
  <a href="#multiple-sessions-one-repo">Parallel work</a> &middot;
  <a href="#decisions-that-survive-new-sessions">Decision records</a> &middot;
  <a href="#clean-public-releases">Clean releases</a> &middot;
  <a href="#quick-start">Quick start</a> &middot;
  <a href="#everyday-flow">Everyday flow</a> &middot;
  <a href="#command-reference">Commands</a>
</p>

</div>

---

## Multiple sessions, one repo

Open multiple sessions on the same repo: check one shared status board, read only your own task file, and skip old notes.

<p align="center">
  <img src="docs/assets/collab-demo-en.gif" alt="Multiple sessions sharing one status board while each reads only its own task file" width="100%">
</p>

## Decisions that survive new sessions

Record why you picked A over B, the baseline commit before branching, and when to roll back in ADRs. New sessions check `DECISION.md` before changing direction, and superseded choices are archived instead of deleted.

<p align="center">
  <img src="docs/assets/adr-demo-en.gif" alt="Session 1 records ADR-0001 and a baseline commit, Session 2 checks DECISION.md first, and later supersedes it with ADR-0002 without deleting history" width="100%">
</p>

## Clean public releases

Dev notes and rules stay on your local branch. When you publish, one command strips them out and leaves only clean code for origin/main.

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
> [docs/install.md](docs/install.md) checks Python 3.10+ and Git first, installs the Skill only for your active agent instead of `--target all`, and asks you to confirm `--lang en|zh` before writing files. It never runs `git push` automatically.

<details>
<summary><b>Manual CLI install and 5-step setup</b></summary>

```sh
# Install (requires Python 3.10+ and Git, zero runtime dependencies)
uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git
# Alternatives: pipx install ... | pip install ... | git clone && pip install -e .

# 1. Install the Skill for your active agent (claude | cursor | codex | gemini)
rtree install-skills --target claude

# 2. Preview and initialize (existing README and AGENTS text is preserved)
rtree setup . --lang en --dry-run
rtree setup . --lang en

# 3. Validate structure and commit on the dev branch
rtree validate
git add . && git commit -m "chore: adopt rtree-workflow"

# 4. Preview and create a filtered commit on main
rtree publish --dry-run
rtree publish -m "feat: initial clean release"

# 5. Push only the public branch (explicit refspec, never --tags)
rtree push origin
```

</details>

## Everyday flow

Once set up, daily work stays hands-off: no commands to memorize, just talk to your agent.

<p align="center">
  <img src="docs/assets/cli-demo-en.gif" alt="Chat-driven daily flow: once rtree-workflow is applied and written into AGENTS.md, every subsequent session in this project follows .rtree/ automatically through development, validation, and release" width="100%">
</p>

- **Apply once to wire up `AGENTS.md`**: ask your agent to apply the rtree workflow once; setup writes the `rtree-workflow` instructions into the repo root `AGENTS.md` and creates `.rtree/`.
- **Automatic across every future session**: once the rtree workflow is applied, `AGENTS.md` keeps the rules in the repository, so **every subsequent session in this project** automatically reads them and develops along the `.rtree/` architecture—picking up progress and updating state and ADRs without mentioning it again.
- **Wrap up and ship**: when you ask to wrap up or release, the agent automatically finishes `.rtree/` updates, runs validation, cleans up merged branches, and previews the release list in the background for your approval.

## Command reference

Your agent runs these commands for you in the background; you can also invoke them directly in a terminal anytime.

| Command | What it does |
| --- | --- |
| `rtree setup` | Set up `.rtree/` and safety hooks |
| `rtree inspect` | Check current progress, branches, and tasks |
| `rtree validate` | Check line limits and doc links |
| `rtree state fold` | Fold old finished stages into one line |
| `rtree branch close` | Remove merged branches or archive dropped ones |
| `rtree publish` | Strip `.rtree/` and write a clean commit |
| `rtree push` | Push only the public branch |
| `rtree install-skills` | Install `SKILL.md` for your active agent |
| `rtree mcp` | Start the optional 4-tool MCP server |

<details>
<summary><b>Full CLI flags and exit codes</b></summary>

| Command | Full syntax |
| --- | --- |
| `setup` | `rtree setup [path] [--lang en\|zh] [--dry-run] [--no-hooks] [--no-git] [--publish-branch NAME] [--migrate-root NAME] [--exempt-root NAME] [--json]` |
| `inspect` | `rtree inspect [path] [--json]` |
| `validate` | `rtree validate [path] [--json]` |
| `state fold` | `rtree state fold [path] [--keep-recent N] [--dry-run] [--json]` |
| `branch close` | `rtree branch close [path] --branch NAME --mode merged\|abandoned [--reason TEXT] [--superseded-by ADR] [--keep-tag] [--dry-run] [--confirmed] [--confirm-token TOKEN] [--json]` |
| `publish` | `rtree publish [path] [-m MSG] [--version V] [--source REF] [--upstream-commit REF] [--strategy ff_only\|allow_clean_merge] [--allow-dirty] [--dry-run] [--json]` |
| `push` | `rtree push [path] <remote> [--version V] [--remote-branch NAME] [--dry-run] [--json]` |
| `install-skills` | `rtree install-skills [--target claude\|cursor\|codex\|gemini\|all] [--project PATH] [--dir PATH] [--dry-run] [--json]` |
| `mcp` | `rtree mcp` *(alias: `rtree-mcp`)* |

Exit codes:

- `0`: success, including `--dry-run` when no decision is needed.
- `1`: failure or check error.
- `2`: decision or confirmation needed (CLI syntax errors also exit `2`; scripts should read `needs_decision` or `needs_confirmation` in `--json`).

</details>

<details>
<summary><b>Advanced: custom filtering, private backups, and edge cases</b></summary>

**Filtering `AGENTS.md` and extra paths**

By default, publishing removes only text between `<!-- rtree-begin -->` and `<!-- rtree-end -->` in `AGENTS.md`; if nothing else remains, the file is omitted, otherwise your own text stays intact. To exclude `AGENTS.md` entirely or hide other internal paths from the projected public tree, add globs to `publish_policy.deny_paths` (defaults to `[]`) in `.rtree/.manifest.json`:

```json
{
  "publish_policy": {
    "deny_paths": ["docs/internal/**"]
  }
}
```

**Private backup remotes**

`pre-push` blocks internal refs on every remote by default. Register a private remote once locally to back up `rtree-workflow` (`rtree push <remote>` always sends only `<publish_branch>:<remote_branch>` and an optional `--version` tag):

```sh
git config --local --add rtree.privateBackupRemote backup
git push backup rtree-workflow
```

**Root folder conflicts and abandoned branches**

If `.scratch`, `.state-files`, `.decisions-files`, `.misc`, or `.tmp` already exists at repo root, `rtree setup` stops with exit code `2` (`needs_decision: true`) so you can pick `--migrate-root` or `--exempt-root`:

```sh
rtree setup . --lang en --migrate-root .tmp     # move into .rtree/.tmp
rtree setup . --lang en --exempt-root .scratch  # keep at repo root
```

To drop an unmerged branch, commit `[-]` with the reason on `rtree-workflow` first, preview with `--dry-run` to get `confirm_token`, then confirm (writes `refs/tags/archive/abandoned/<branch>/<tip_oid>` and deletes the branch; any new commit on `rtree-workflow` invalidates the token):

```sh
rtree branch close --branch feat/old --mode abandoned --reason "simpler path" --dry-run
rtree branch close --branch feat/old --mode abandoned --reason "simpler path" --confirmed --confirm-token <token>
```

</details>

<details>
<summary><b>Optional: MCP server, Skill paths, and code graph</b></summary>

**MCP server** ([mcp-config.example.json](mcp-config.example.json)): every tool takes an explicit `path`. `push` is intentionally omitted so agents cannot push silently.

| Tool | Purpose |
| --- | --- |
| `rtree_inspect(path)` | Inspect repo and workflow state |
| `rtree_validate(path)` | Check `.rtree/` structure and publish rules |
| `rtree_publish(path, message?, source?, version?, upstream_commit?, strategy?, allow_dirty?, dry_run?)` | Preview or write a filtered publish commit |
| `rtree_close_branch(path, branch, mode, reason?, superseded_by?, keep_tag?, dry_run?, confirmed?, confirm_token?)` | Close a merged or abandoned branch |

**Skill paths** (source: [skills/rtree-workflow/SKILL.md](skills/rtree-workflow/SKILL.md)):

| `--target` | Global path | With `--project PATH` |
| --- | --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` | `<PATH>/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` | `<PATH>/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex` | `~/.agents/skills/rtree-workflow/SKILL.md` | `<PATH>/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` | `<PATH>/.gemini/skills/rtree-workflow/SKILL.md` |
| `--dir <path>` | `<path>/rtree-workflow/SKILL.md` | Custom skills folder |

**Code graph**: see the [Code graph integration guide](docs/integrations/codegraph.md) to pair with an external symbol-index MCP (not bundled or required).

</details>

---

<div align="center">
  <p>Released under the <a href="LICENSE">MIT License</a>.</p>
  <p><sub>CLI-first &middot; Python 3.10+ &middot; Zero runtime dependencies</sub></p>
</div>
