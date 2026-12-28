<!-- rtree-begin -->
# {{PROJECT_NAME}} · Agent Entry

This is the managed entry point for AI coding agents working in this repository; the customer-facing product guide is `README.md`.

Before starting, resuming, or switching tasks, load the `rtree-workflow` skill (install it with `rtree install-skills` if needed) and follow its sync and verification gates.

## 1. Progressive Context Routing

Read only what the current task needs. Start from [.rtree/STATE.md](.rtree/STATE.md) on every task start, resume, or switch, and open deeper files through its index.

| When | Read |
| --- | --- |
| Task start, resume, or switch | [.rtree/STATE.md](.rtree/STATE.md) |
| Continuing the same task or handing off across sessions | Use the `rtree-workflow` skill to pick the smallest missing context; fall back to [STATE.md](.rtree/STATE.md) when the task is unclear. |
| First time in the repository or crossing modules | [.rtree/OVERVIEW.md](.rtree/OVERVIEW.md) |
| Ambiguous terminology or entity boundaries | [.rtree/CONTEXT.md](.rtree/CONTEXT.md) |
| Choosing or changing direction | [.rtree/DECISION.md](.rtree/DECISION.md) and the relevant ADR |
| Stage trees and task specs | [.rtree/.state-files/](.rtree/.state-files/) on demand |
| Decision rationale and alternatives | [.rtree/.decisions-files/](.rtree/.decisions-files/) on demand |
| Non-public research, maintenance notes, and internal issues | [.rtree/.scratch/](.rtree/.scratch/) only; formal state and ADRs use their canonical paths. |

### Do NOT load

- Do not load the full `.rtree/.state-files/` history by default; open only the current stage and the task spec you are working on.
- Do not load unrelated ADRs under `.rtree/.decisions-files/`; read only the decisions cited by the current task or by a direction change.
- Do not load `.rtree/.scratch/` drafts or logs unless the task explicitly concerns them.
- Do not load folded old stages or archived decisions listed in `STATE.md` / `DECISION.md` unless you are auditing history.

## 2. Git Branches and Clean Release

- `rtree-workflow` is the full development trunk tracking the project, this `AGENTS.md`, and `.rtree/`. The publish branch (default `main` on new repos; the existing `main`/`master` on adopted repos, recorded as `publish_branch`) carries only the public product tree and maps to the public remote.
- Branch short-lived work (`feat/*`, `fix/*`, `refactor/*`) from `rtree-workflow`; update only its own spec under `.rtree/.state-files/` while in flight and let the integration step sync the root indexes. Close branches with `rtree branch close` (`--mode merged` or `--mode abandoned`).
- Never merge `rtree-workflow` into the publish branch or the public `main`. Publish with `rtree publish` (preview first with `rtree publish --dry-run`) and push with `rtree push <remote>`; never run `git push --tags`.
- Keep the local hooks (`pre-push`, `pre-merge-commit`) enabled. They guard against accidents; real enforcement still relies on remote branch and tag protection.
- Keep runtime scratch under `.rtree/.scratch/.tmp/` or outside the repository. Only `.rtree/`-rooted directories are protected; do not create root-level `.scratch/`, `.state-files/`, `.decisions-files/`, `.misc/`, or `.tmp/`.

## 3. Common Commands

Replace `TBD` with commands verified against this project after reading its build files; never guess.

| Purpose | Command |
| --- | --- |
| Build | `TBD` |
| Test | `TBD` |
| Lint | `TBD` |
| Workflow check | `rtree validate` |

## 4. Continuous Sync and Definition of Done

Follow the `rtree-workflow` skill. Update `.rtree/` as events happen, run `rtree validate` before committing, and keep `STATE.md` within 120 lines (`rtree state fold` merges old completed stages). When a task is cancelled, commit the `[-]` status with its cancellation reason first; `rtree branch close --mode abandoned` requires a `--dry-run` preview and a `confirm_token` confirmation.
<!-- rtree-end -->
