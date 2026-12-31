# {{PROJECT_NAME}} · Current Development State

Record only current progress, parallel boundaries, and active blockers here. Technical specs and verification evidence belong in the matching task spec. Replace the initial examples with the real plan. Soft line guideline: keep this file at or under 120 lines (warnings, not hard errors).

## 1. Current Focus

<!-- Record only active ([>]) or currently blocked nodes here; if none, state that there is no active node. Once a node completes ([x]), ships, or is cancelled ([-]) and is synced back to rtree-workflow, move it out of this section; it stays in "3. Stages & Features Overview" and "5. Recent Updates". -->

- Current stage: [M01 Foundation](.state-files/M01-foundation/_stage.md). No active node.
- Active feature nodes: none; register a node with `[>]` when work starts or blocks, and move it out as soon as it finishes.
- Related specs: [Sample feature spec](.state-files/M01-foundation/01-feature-template.md).

## 2. Parallel Work in Progress

Maintained by the main agent on `rtree-workflow` when coordinating parallel work. While working on feature branches in parallel, edit only your own spec under `.state-files/` and leave this board to the main agent; the main agent syncs this board and `STATE.md` when merging branches back to `rtree-workflow` or handing off sessions.

| Task branch or agent | Node | Write Scope | Dependency / Status |
| --- | --- | --- | --- |
| None yet | — | — | Register when dispatching; write scopes must not overlap. |

## 3. Stages & Features Overview

Status symbols: `[x]` done / `[>]` in progress / `[ ]` todo / `[-]` cancelled (including superseded). `[-]` means cancelled, not accepted; delivered children do not mean the stage passed acceptance. For cancelled items, mark `[-]` with a concise reason and link the task spec; archive the branch with `rtree branch close --mode abandoned --reason "..." --yes` after a `--dry-run` preview.

### `[ ]` M01 · Foundation

Goal: [Describe the stage deliverables and expected outcome.] See [M01 stage tree](.state-files/M01-foundation/_stage.md).

- `[ ]` Module: Core engineering
  - `[ ]` [01 Sample feature](.state-files/M01-foundation/01-feature-template.md)
  - `[ ]` 02 Next feature (add its spec link after decomposition)
  - `[ ]` 03 Next feature (add its spec link after decomposition)

### `[ ]` M02 · Core Product Features

Goal: [Describe the stage deliverables; link the stage spec once planned.]

- `[ ]` Module: Main product flow
  - `[ ]` 01 Core feature (add its spec link after decomposition)

## 4. Blockers & Risks

| Type | Issue and impact | Owner | Next step / exit condition |
| --- | --- | --- | --- |
| None yet | — | — | — |

## 5. Recent Updates

- None yet. After a node completes (`[x]`), ships, or is cancelled (`[-]`) and leaves Current Focus, keep a short record here.

---

- Update `.state-files/` specs at meaningful transitions (start, blocked, done, cancelled); skip empty `.rtree/` edits for trivial one-line fixes.
- Move completed, shipped, or cancelled nodes out of "1. Current Focus" promptly and sync `STATE.md` on `rtree-workflow` at merge-back or session handoff.
- Keep completed stages compact in this overview (title marked `[x]` plus the stage spec link) so Current Focus stays readable.
- Cancelled task specs state: **Status:** `[-]` cancelled, **Branch:**, **Cancellation reason:** (non-empty), and optional **Superseded by:** `ADR-xxxx`. The archive tag ref is created by `rtree branch close --mode abandoned --reason "..." --yes` (preview it first with `--dry-run`).
