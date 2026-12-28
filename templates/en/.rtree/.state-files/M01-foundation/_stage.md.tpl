# M01 · Foundation

**Status:** `[ ]` todo\
**Goal:** [Describe the observable result this stage delivers and the verifiable finish line.]

## Stage Goal

To achieve [project capability or user outcome], this stage delivers [observable result]. The finish line is [verifiable completion criteria]; this stage does not include [non-goals].

## Prerequisites

| Prerequisite stage, decision, or resource | Owner | Condition to start |
| --- | --- | --- |
| [Dependency, or None] | [Owner] | [How to confirm it and what evidence is needed] |

## R-Tree Task Tree

[Replace module and feature names. Each leaf maps one-to-one to a task spec; mark prerequisites, and only leaves with no dependencies and disjoint write scopes may run in parallel.]

- **Root goal:** [Acceptable outcome of M01]
  - **Branch A:** [Infrastructure]
    - **Leaf A1:** [01 Task spec](01-feature-template.md) · Depends on: [None or node id]
    - **Leaf A2:** [Next feature; add its relative link after creating the spec] · Depends on: [None or node id]
  - **Branch B:** [Quality gates]
    - **Leaf B1:** [Verification capability; add its relative link after creating the spec] · Depends on: [None or node id]

## Stage Definition of Done

- [ ] Every required leaf is complete with verification evidence; cancelled or deferred items note impact, reason, and follow-up.
- [ ] Run the stage verification checklist: [commands or steps, expected results, and where evidence lives].
- [ ] When a direction choice was made, a new ADR is added and [DECISION.md](../../DECISION.md) is updated.
- [ ] Before the stage commit, [STATE.md](../../STATE.md) and every task spec agree on status.
