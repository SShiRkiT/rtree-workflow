# 01 · [Feature name]

**Status:** `[ ]` todo\
**Stage:** [M01 Foundation](_stage.md)\
**Owner / Agent:** [Owner and verifier]\
**Related ADR:** [ADR number and link, or None]\
**Baseline Commit:** [Full commit hash before work starts; explain if no baseline exists]

## Goal and Scope

- Goal: [Which user problem this solves and what becomes observable when done.]
- In scope: [Included behavior, deliverables, and affected entry points.]
- Out of scope: [Explicitly excluded work, boundaries, and known constraints.]

## Allowed Write Scope (Write Scope)

| File or path pattern | Allowed operations | Owner |
| --- | --- | --- |
| [Path or pattern relative to the repository root] | [Add / Modify / Delete] | [Owner or Agent] |

Paths not listed here are read-only. If scope must change, update this table first and confirm there is no overlap with parallel work.

### Do NOT load

- Do not load unrelated ADRs, other in-flight task specs, or `.scratch/` drafts unless they directly affect this task.
- Do not treat folded old stages or archived decisions as current requirements; read the current stage and this spec first.

## R-Tree Execution Steps and Verification

| Node | Depends on | Implementation step | Verification command or action | Expected result / observed evidence |
| --- | --- | --- | --- | --- |
| 01.1 | [None or node id] | [Smallest end-to-end path] | [Command and working directory] | [Expected; append actual result when done] |
| 01.2 | 01.1 | [Boundary and regression checks] | [Command and working directory] | [Expected; append actual result when done] |

## Direction Change / Cancellation Record

Write "None" if nothing happened. For a cancellation or refactor, add a row explaining why the direction was dropped and which commit was used to roll back; state explicitly when no rollback happened.

| Date | Previous and new direction, or cancellation reason | Triggering evidence and impact | Rollback commit or why none | Related ADR |
| --- | --- | --- | --- | --- |

When a task is cancelled, add these fixed readable fields and commit this record to the development trunk before closing the branch; never leave it only on a branch that will be deleted:

- **Status:** `[-]` cancelled
- **Branch:** `feat/...` (the actual short-lived branch name)
- **Cancellation reason:** non-empty reason
- **Archive ref:** `refs/tags/archive/abandoned/<branch>/<full tip_oid>` (the planned ref from `rtree branch close --mode abandoned --dry-run` before execution)
- **Superseded by:** `ADR-xxxx` (optional; link the ADR when the direction was replaced)

After completion or cancellation, sync this spec before the stage commit. Feature branches update only their own specs; the root index [STATE.md](../../STATE.md) is synced after merging back to `rtree-workflow`.
