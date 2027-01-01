<!-- rtree-begin -->
# {{PROJECT_NAME}} · Agent Entry

Managed entry point for AI coding agents in this repository; the customer-facing product guide is `README.md`. On publish, the managed block between the rtree-begin and rtree-end markers is stripped automatically, while user-owned prose outside the markers is preserved unchanged.

Before starting, resuming, or switching tasks, load the `rtree-workflow` skill (install it for your host only with `rtree install-skills --target <claude|cursor|codex|gemini>`) and follow its sync and verification gates.

## 1. Progressive Context Routing

Read only what the current task needs. Start from [.rtree/STATE.md](.rtree/STATE.md) on every task start, resume, or switch, and open deeper files through its index.

| When | Read |
| --- | --- |
| Task start, resume, or switch | [.rtree/STATE.md](.rtree/STATE.md) |
| Continuing the same task or handing off across sessions | Follow the `rtree-workflow` skill; run `git status` and recover from [STATE.md](.rtree/STATE.md) when the task is unclear. |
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
- Do not load archived or superseded stages and decisions listed in `STATE.md` / `DECISION.md` unless you are auditing history.

## 2. Git Branches and Clean Release

- `rtree-workflow` is the full development trunk tracking the project, this `AGENTS.md`, and `.rtree/`. The publish branch (default `main` on new repos; the existing `main`/`master` on adopted repos, recorded as `publish_branch`) carries only the public product tree and maps to the public remote.
- Branch short-lived work (`feat/*`, `fix/*`, `refactor/*`) from `rtree-workflow`; update only its own spec under `.rtree/.state-files/` while in flight and let the integration step on `rtree-workflow` sync `STATE.md`.
- Never merge `rtree-workflow` into the publish branch or the public `main`. After the user reviews the work and confirms a release, run `rtree publish --dry-run --json` first; unless this repo's `.rtree/.manifest.json` has `publish_auto_push: true` and the preview reports 0 violations, stop for a second confirmation before `rtree publish` and `rtree push <remote>`. Never run `git push --tags` or `--force`.
- Close branches with `rtree branch close`: `--mode merged` after merging into `rtree-workflow`, or `--mode abandoned --reason "..." --dry-run` previewed before rerunning with `--yes`. Mark cancelled specs `[-]` with a reason.
- Keep the local hooks (`pre-push`, `pre-merge-commit`) enabled. They guard against accidents; real enforcement still relies on remote branch and tag protection.
- Keep runtime scratch under `.rtree/.scratch/.tmp/` or outside the repository and clean it up when done.

## 3. Common Commands

Replace `TBD` with commands verified against this project after reading its build files; never guess.

| Purpose | Command |
| --- | --- |
| Build | `TBD` |
| Test | `TBD` |
| Lint | `TBD` |
| Workflow validation | `rtree validate` |
| Reverse audit | `rtree audit` |
| Clean release preview / publish | `rtree publish --dry-run` / `rtree publish -m "<subject>" -m "- <change>"` |
| Safe push (ask user first) | `rtree push <remote>` |
| Branch close | `rtree branch close <branch> --mode merged` or `--mode abandoned --reason "..."` |

## 4. Continuous Sync and Definition of Done

Follow the `rtree-workflow` skill. Update `.state-files/` specs at meaningful state transitions (start, blocked, done, cancelled), run `rtree validate` before committing, and run `rtree audit` at milestones or after non-trivial pitfalls. Soft line guidelines: this managed block `<=85`, `STATE.md` `<=120`, `DECISION.md` `<=100` (warnings, not hard errors). Sync `STATE.md` when merging back to `rtree-workflow` or handing off sessions—skip empty `.rtree/` edits for trivial one-line fixes. The `<=85` guideline applies only inside the managed block; prose outside the markers is user-owned and unrestricted.
<!-- rtree-end -->
