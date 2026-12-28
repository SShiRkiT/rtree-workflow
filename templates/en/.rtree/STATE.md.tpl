# {{PROJECT_NAME}} · Current Development State

Record only current progress, parallel boundaries, and active blockers here. Technical specs and verification evidence belong in the matching task spec. Replace the initial examples with the real plan.

## 1. Current Focus

<!-- Record only active ([>]) or currently blocked nodes here; if none, state that there is no active node. Once a node completes ([x]), ships, or is cancelled ([-]) and is synced back to rtree-workflow, move it out of this section; it stays in "3. Stages & Features Overview" and "5. Recent Updates". Keep STATE.md at or under 120 lines. `rtree state fold` merges completed stages that are at least two stages behind the latest into one line per five consecutive stages. -->

- Current stage: [M01 Foundation](.state-files/M01-foundation/_stage.md). No active node.
- Active feature nodes: none; register a node with `[>]` when work starts or blocks, and move it out as soon as it finishes.
- Related specs: [Sample feature spec](.state-files/M01-foundation/01-feature-template.md).

## 2. Parallel Work in Progress

| Task branch or agent | Node | Write Scope | Dependency / Status |
| --- | --- | --- | --- |
| None yet | — | — | Register when dispatching; write scopes must not overlap. |

## 3. Stages & Features Overview

Status symbols: `[x]` done / `[>]` in progress / `[ ]` todo / `[-]` cancelled (including superseded). `[-]` means cancelled, not accepted; delivered children do not mean the stage passed acceptance. For cancelled items, state the reason and link the task spec; the cancellation record must be committed to the development trunk first.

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

- Update this overview and the matching task spec before each stage commit.
- Move completed, shipped, or cancelled nodes out of "1. Current Focus" promptly.
- Completed stages at least two stages behind the latest: in this overview, drop the goal and module plan and mark the stage `[x]`. Merge each run of five consecutive completed stages into one line (for example M01–M05) while keeping each stage spec link; never merge across an unfinished or cancelled stage.
- Cancelled task specs use fixed fields: **Status:** `[-]` cancelled, **Branch:**, **Cancellation reason:** (non-empty), **Archive ref:** (planned ref before execution), optional **Superseded by:** `ADR-xxxx`.
- Archive refs look like `refs/tags/archive/abandoned/<branch>/<full tip_oid>`; the `rtree branch close --mode abandoned --dry-run` preview prints the exact ref before execution.
