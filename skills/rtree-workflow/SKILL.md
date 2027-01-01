---
name: rtree-workflow
description: Working agreement for repositories managed by rtree-workflow (a `.rtree/` directory exists and AGENTS.md references this skill). Use it to start or resume tasks, update `.rtree/` state and ADRs as events happen, validate, set up or adopt repositories, close branches, publish a clean tree, push safely, and absorb external pull requests.
---

# rtree-workflow

Working agreement for repositories that track state in `.rtree/` on `rtree-workflow` and publish a clean product tree from a separate publish branch (default `main`). Load this skill before starting, resuming, or switching tasks, and before direction changes, milestones, commits, or releases.

Install the CLI from GitHub with `uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git` (or `pipx`/`pip`). Run `rtree --help` for the full command tree.

## 1. Progressive Disclosure & Continuity

1. Start or resume any task from `.rtree/STATE.md`, opening only the active stage/feature doc needed.
2. Check `.rtree/DECISION.md` and the relevant ADR before changing architecture or direction.
3. After compaction or a new session, run `git status` to verify workspace reality and continue from `.rtree/STATE.md`—never reconstruct state from memory.

Do NOT load by default:

- The full `.rtree/.state-files/` history; open only the current stage and active task spec.
- Unrelated ADRs under `.rtree/.decisions-files/` or drafts under `.rtree/.scratch/`.

Read `OVERVIEW.md` on first contact or cross-module work, and `CONTEXT.md` when domain terms are ambiguous.

## 2. Daily Hygiene

- Update `.rtree/.state-files/` specs at meaningful state transitions (start, blocked, done, cancelled) and sync `STATE.md` when merging back to `rtree-workflow` or handing off sessions—do not make empty `.rtree/` edits for trivial one-line fixes.
- Status markers: `[x]` done, `[>]` in progress, `[ ]` todo, `[-]` cancelled. Keep Current Focus to active (`[>]`) or blocked nodes only.
- For cancellation, mark `[-]` with a reason in the spec and archive with `rtree branch close --mode abandoned --reason "..." --yes`.
- Soft line guidelines (warnings, not hard errors): `AGENTS.md` managed block `<=85`, `STATE.md` `<=120`, `DECISION.md` `<=100`.
- Never delete ADR history; mark superseded ADRs and cross-link successors. Update `DECISION.md`, `OVERVIEW.md`, or `CONTEXT.md` when direction, boundaries, or domain terms change.
- Keep short-lived branches (`feat/*`, `fix/*`, `refactor/*`) rooted at `rtree-workflow`. Never merge `rtree-workflow` into the publish branch.
- Keep `pre-push` and `pre-merge-commit` hooks enabled. Put scratch work in `.rtree/.scratch/.tmp/` or outside the repo.

## 3. Commit & Publish Messages

For both development `git commit` and public `rtree publish`, the Agent automatically drafts and applies a structured message grounded in the task and actual diff (for publish, based on `pending_commits` and public diff):

- Line 1: `<=72`-char Conventional Commit summary (`<type>(<scope>): <summary>`).
- Blank line + 2–6 `- <change>` bullet points (public release messages describe user-facing changes only and never expose internal `.rtree/` metadata).
- Pass multi-line messages to `rtree publish` via repeated `-m "<subject>" -m "- <change>"` or `-F -` (HEREDOC/stdin).

## 4. Exact v4.0.0 CLI Reference

Pass `--json` for machine-readable output. Exit codes: `0` ok (including `--dry-run`), `1` error, `2` confirmation or target selection required.

- Inspect: `rtree inspect [path] --json`
- Setup or adopt: `rtree setup [path] [--lang en|zh] [--dry-run] --json`
- Validate: `rtree validate [path] --json`
- Reverse audit: `rtree audit [path] [--limit N] --json`
- Publish preview: `rtree publish [path] --dry-run --json` → after user approval: `rtree publish [path] -m "<subject>" -m "- <item>" [--merge-pr <ref>]... [--version vX.Y.Z]` (or `-F <file|->`; `--merge-pr` is repeatable for Octopus merge; second confirmation is skipped only when this repo's `publish_auto_push` is `true` and `--dry-run` reports `ok: true` with 0 violations).
- Push: `rtree push [path] <remote> [--remote-branch BRANCH] [--version vX.Y.Z]` (ask user first unless `publish_auto_push` is `true` and `--dry-run` had 0 violations; never `--force` or `--tags`).
- Close branch (merged): `rtree branch close [path] <branch> --mode merged [--keep-tag]`
- Close branch (abandoned): `rtree branch close [path] <branch> --mode abandoned --reason "..." --dry-run` → rerun with `--yes`.
- Install skill: `rtree install-skills --target <claude|cursor|codex|gemini>` (install for the active agent host only; never default to `--target all`).

## 5. Publish & Push SOP

1. **Gate 1 (always required):** keep every change local until the user has reviewed it and explicitly initiates wrap-up/release. Never publish or push on your own initiative. Before previewing, close merged short-lived branches with `rtree branch close --mode merged`, commit on `rtree-workflow`, and run `rtree validate`.
2. **Gate 2 (per-repo `publish_auto_push`, default `false`):** run `rtree publish --dry-run --json` and inspect `publish_auto_push`, the public tree, `excluded_paths`, `violations`, and `pending_commits` (the managed block in `AGENTS.md` is stripped automatically; prose outside it is preserved).
3. When `publish_auto_push` is `false` (default): stop for user confirmation before `rtree publish` and `rtree push`, and end the preview prompt with a brief opt-in note: *"For this repo only, reply if you want `publish_auto_push: true` saved to `.rtree/.manifest.json` so future releases you trigger proceed straight to `publish + push` whenever `--dry-run` has 0 violations."* If the user agrees, write `"publish_auto_push": true` to this repo's `.rtree/.manifest.json`.
4. When `publish_auto_push` is `true` (and the user has already initiated release): if `--dry-run` reports `ok: true` and 0 violations, proceed straight through `rtree publish` (structured `<=72`-char subject plus 2–6 `- <change>` bullets, optional `--version vX.Y.Z`) and `rtree push <remote>` without a second confirmation; abort immediately on any violation, broken link, or error. Never use `--force`, `git push --tags`, or rewrite public history.

## 6. External PR Absorption

Both paths preserve GitHub's purple `Merged` badge on the pull request:

- **Path A (Review/edit/test locally first):** fetch the PR (`gh pr checkout <N>` or `git fetch origin pull/<N>/head:pr-<N>`), integrate the code onto `rtree-workflow` (`cherry-pick`, `merge --squash`, or `merge`), verify tests, then publish with `rtree publish --merge-pr <pr-ref> -m "..." -m "- ..."` and `rtree push origin` → GitHub automatically marks the PR purple `Merged`. `--merge-pr` can be repeated (e.g., `--merge-pr pr-42 --merge-pr pr-43`): a single PR creates a two-parent merge commit, multiple PRs create a native Git Octopus merge, and one push marks all corresponding PRs purple `Merged`.
- **Path B (Merge directly in GitHub UI):** click Merge on GitHub (PR turns purple `Merged`), then locally `git fetch origin`, fast-forward the local publish branch to `origin/<remote_branch>`, and sync the diff (`cherry-pick`) back onto `rtree-workflow` before the next publish.

Boundary cases: if an external PR carries `.rtree/` so Path A cannot be used, a maintainer may delete `.rtree/` on the PR branch first (if maintainer edits are allowed) and then click Squash and merge on GitHub; on dual-branch public repos, if someone opens a PR accidentally based on `rtree-workflow`, simply change the PR's base branch to `rtree-workflow` and merge.

## 7. Reverse Audit & Prune

Trigger at milestone completion, after fixing a non-trivial pitfall, or when the user asks to audit/prune `.rtree/`.

1. Run `rtree audit --json` to gather line counts, unindexed ADRs, broken links, stale state docs, recent `fix`/`revert`/`refactor` commits, `.scratch/` notes, and revised ADRs.
2. Cross-check recent pitfalls and newer decisions against older ADR bodies; add current-boundary notes or mark superseded clauses so new sessions are not misled.
3. Trim stale entries in `STATE.md` and align `OVERVIEW.md` / `CONTEXT.md` with current code reality.
4. Present a concise delete/supersede/update table for user confirmation before committing (never silently erase decision history).
