---
name: rtree-workflow
description: Working agreement for repositories managed by rtree-workflow (a `.rtree/` directory exists and AGENTS.md references this skill). Use it to start or resume tasks, update `.rtree/` state and ADRs as events happen, validate, set up or adopt repositories, close branches, publish a clean tree, push safely, and absorb external pull requests.
---

# rtree-workflow

Working agreement for repositories that track state under `.rtree/` and keep a clean publish branch beside the `rtree-workflow` development trunk. Load this skill before starting, resuming, or switching tasks, and before any direction change, milestone, commit, or release.

Install the CLI from GitHub with `uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git` (or `pipx`/`pip`). Run `rtree --help` for the full command tree. An optional MCP server with four tools is available via `rtree mcp` or `rtree-mcp`; every tool requires an explicit `path`.

## 1. Progressive Reading

Read only what the current task needs:

| When | Read |
| --- | --- |
| Task start, resume, or switch | `.rtree/STATE.md` always first, then follow its index |
| First time in the repo or crossing modules | `.rtree/OVERVIEW.md` |
| Direction or boundary choice | `.rtree/DECISION.md` and the cited ADR in `.rtree/.decisions-files/` |
| Ambiguous terms or entity boundaries | `.rtree/CONTEXT.md` |
| Current stage or leaf | The matching file in `.rtree/.state-files/` |

Do NOT load by default:

- The full `.rtree/.state-files/` history; open only the current stage and the task you are working on.
- Unrelated ADRs; read only decisions cited by the current task or by a direction change.
- `.rtree/.scratch/` drafts, notes, or logs unless the task explicitly concerns them.
- Folded old stages or archived decisions in `STATE.md` / `DECISION.md` unless auditing history.

### Minimal continuation after compaction or handoff

Compaction is not a restart. Confirm project, worktree, task, and constraints before continuing; when the task cannot be identified, recover from `STATE.md`.

| Event | Minimal action | Do not reuse directly |
| --- | --- | --- |
| New session, first contact, or project switch | Read target `STATE.md`; read `OVERVIEW.md` on first contact or cross-module; follow the index to the current leaf | Previous baselines, permissions, and verification conclusions |
| Ordinary fold within the same task | If context is complete and nothing changed, take the next step without reloading everything | Stale line numbers, tool references, earlier instructions |
| Summary is incomplete | Check goal, open items, and evidence; fill only gaps; recover from `STATE.md` if the task is unclear | Missing acceptance criteria must not be invented |
| Branch switch, merge, or file change | Check `HEAD` and uncommitted diff; re-read affected specs and sources | Changed files and tests that depend on them |
| Direction change or superseded ADR | Read `DECISION.md` and the related ADR; reconfirm dependencies and acceptance | Superseded decisions and downstream conclusions |
| Milestone, commit, or release | Run the current loading, sync, validation, and release gates | Old success notes in summaries |

Persist durable facts in the existing `.rtree/` files; keep handoff notes short and point to authoritative entries (`STATE.md`, task spec, ADRs) instead of copying dialogue. Never claim verification without current evidence.

## 2. Event-Driven Updates

Update the matching document when the event happens, not at the end of the session.

| Document | Trigger | Immediate write |
| --- | --- | --- |
| `.rtree/STATE.md`, `.rtree/.state-files/` | Node starts, blocks, completes, is cancelled, or rolls back | Update the task spec with status, blocker, evidence, or rollback baseline. Feature branches do not edit the root index; after merging back to `rtree-workflow`, sync `STATE.md` and clean Current Focus. |
| `.rtree/DECISION.md`, `.rtree/.decisions-files/` | Direction chosen, superseded, or rolled back | Add or update the ADR with rationale, impact, and rollback baseline; update the index. |
| `.rtree/CONTEXT.md` | Domain term added, renamed, or retired; entity boundary changes | Update the definition and boundary. |
| `.rtree/OVERVIEW.md` | Layout, module responsibilities, boundaries, or main path change | Update the affected sections. |

Status is explicit only: `[x]` done, `[>]` in progress, `[ ]` todo, `[-]` cancelled (or superseded). `[-]` is a cancellation, not acceptance.

- `STATE.md` holds at most 120 lines; `AGENTS.md` at most 85; `DECISION.md` at most 100.
- Keep Current Focus to active (`[>]`) or blocked nodes only. When a node finishes, ships, or is cancelled, move it out to the overview and Recent Updates.
- Run `rtree state fold` to merge completed stages at least `--keep-recent` stages behind the latest: each run of five consecutive `[x]` stages becomes one line and keeps every stage link. It never merges across an unfinished or cancelled stage.
- Cancelled specs keep fixed fields: status `[-]` cancelled, branch, non-empty reason, archive ref (planned if not executed), optional superseded-by ADR. Commit the cancellation record to the development trunk before closing the branch.

## 3. CLI First, Optional MCP

Default to the CLI; it prints a concise English summary, or machine-readable JSON with `--json`.

| Task | CLI | MCP (optional) |
| --- | --- | --- |
| Inspect state | `rtree inspect [path]` | `rtree_inspect(path)` |
| Set up or adopt a repo | `rtree setup [path] [--lang en\|zh] [--dry-run] [--no-hooks] [--no-git] [--publish-branch NAME] [--migrate-root NAME] [--exempt-root NAME]` | — |
| Validate | `rtree validate [path]` | `rtree_validate(path)` |
| Publish clean tree | `rtree publish [path] -m MSG [--version V] [--source REF] [--upstream-commit REF] [--strategy ff_only\|allow_clean_merge] [--allow-dirty] [--dry-run]` | `rtree_publish(path, message?, source?, version?, upstream_commit?, strategy?, allow_dirty?, dry_run?)` |
| Push safely | `rtree push [path] <remote> [--version V] [--remote-branch NAME] [--dry-run]` | — (never auto-push) |
| Close a branch | `rtree branch close [path] --branch NAME --mode merged\|abandoned [--reason TEXT] [--superseded-by ADR] [--keep-tag] [--dry-run] [--confirmed] [--confirm-token TOKEN]` | `rtree_close_branch(path, branch, mode, reason?, superseded_by?, keep_tag?, dry_run?, confirmed?, confirm_token?)` |
| Fold old stages | `rtree state fold [path] [--keep-recent N] [--dry-run]` | — |
| Install this skill | `rtree install-skills [--target claude\|cursor\|codex\|gemini\|all] [--project PATH] [--dir PATH] [--dry-run]` | — |

Exit codes: `0` success (including successful `--dry-run` previews that need no user decision), `1` failure or validation error, `2` needs decision or confirmation (check `needs_decision` / `needs_confirmation` in `--json` output). All write operations support `dry_run`. Only irreversible branch abandonment keeps `confirmed=true` plus `confirm_token`.

## 4. Branches, Setup, and Publishing

- Two long-lived local branches: `rtree-workflow` (full development trunk with `.rtree/` and `AGENTS.md`) and the publish branch (default `main` on new repos; the existing `main`/`master` on adopted repos, recorded as `publish_branch`). Never merge `rtree-workflow` into the publish branch.
- Short-lived branches (`feat/*`, `fix/*`, `refactor/*`) branch from `rtree-workflow` and update only their own spec. Close them with `rtree branch close`:
  - `--mode merged`: verifies the branch tip is an ancestor of `rtree-workflow`, then deletes the branch; `--keep-tag` also creates `archive/<branch>`.
  - `--mode abandoned`: requires a non-empty `--reason`, a `--dry-run` preview, and `--confirmed --confirm-token TOKEN`; atomically creates an annotated `refs/tags/archive/abandoned/<branch>/<tip_oid>` tag, then deletes the branch.
- `rtree setup` initializes or adopts a repository, renders `.rtree/` templates in `en` or `zh`, installs the cross-platform `pre-push` and `pre-merge-commit` hooks, and records `rtree.python`. If setup returns `needs_decision: true` for root directories such as `.scratch`, `.state-files`, `.decisions-files`, `.misc`, or `.tmp`, ask the user for each: migrate it into `.rtree/<name>` or exempt it in place, then rerun with `--migrate-root NAME` or `--exempt-root NAME` (JSON: `root_resolutions`).
- Publish SOP: before publishing, even when the user only says "release" or "push", proactively check whether recent work still needs wrap-up: record durable facts in `.rtree/` (`STATE.md`, task specs, and ADRs), run `rtree state fold` when old completed stages exceed the limit, close merged short-lived branches (`rtree branch close --mode merged`), commit to `rtree-workflow`, and confirm `rtree validate` passes. Then run `rtree publish --dry-run` and review the public tree, `excluded_paths`, violations, file counts, `pending_commits`, and `message_warnings`; paths configured in `publish_policy.deny_paths` (including an explicitly listed `AGENTS.md`) are automatically excluded from the projected public tree. Write a Conventional Commit message for public readers; after approval run `rtree publish -m MSG` (add `--version V` to tag). Never rewrite public history; the publish commit carries `Rtree-Source: <source_oid>`.
- Push SOP: after approval run `rtree push <remote> --version V`. It pushes only `<publish_branch>:<remote_branch>` and the selected tag, never `--tags`. Private backup remotes registered in `rtree.privateBackupRemote` accept the full development history; any other remote is treated as public and audited.
- Hotfix SOP: branch `hotfix/*` from the public publish commit (or its `Rtree-Source` commit), fix, publish with `--source hotfix/...`, then merge the fix back into `rtree-workflow`.
- External pull request absorption: keep public history linear; absorb the change as a source commit on `rtree-workflow` (or a short-lived branch), then generate a fresh clean publish commit with `--upstream-commit` when clean upstream history must be preserved; never merge an external branch directly into the publish branch.

## 5. Gates

- Before commits and milestones run `rtree validate`; fix errors instead of bypassing hooks or force-pushing.
- Keep hooks enabled; they stop accidents, while remote branch and tag protection remain the real boundary.
- Keep scratch work in `.rtree/.scratch/.tmp/` or outside the repo, and clean it up.
- Report what changed, which commands ran, their results, and any unverified items.
