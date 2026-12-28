# {{PROJECT_NAME}} · Engineering Overview

For developers and AI agents. The customer-facing guide is `README.md` at the repository root; keep the two audiences separate.

## 1. Purpose and Core Problem

- Target users and scenarios: [Who uses it, current pain points, and success metrics.]
- Core problem and approach: [Core capability and value.]
- Non-goals and constraints: [Out of scope, compliance requirements, and runtime conditions.]

## 2. Architecture and Module Boundaries

[Describe runtime units, dependency directions, and internal or external boundaries; add a diagram if helpful.]

| Module | Responsibilities and outputs | Public interface or dependencies | Out of scope |
| --- | --- | --- | --- |
| [Module] | [Responsibilities] | [Boundary or contract] | [Non-responsibilities] |

## 3. Directory Layout

`file-repo.` means the root of this Git repository, not a directory to create. Keep source, tests, and build entry points near the root as flat as the project allows. The layout below is an example; do not create sample directories.

```text
file-repo.
├── README.md    # customer-facing product guide
├── src/         # source code (replace with the real layout)
└── tests/       # tests (replace with the real layout)
```

[Describe top-level entry points, generated artifacts, and boundaries that must not be crossed.]

- Keep non-public research, maintenance notes, and internal issues only in [.scratch/](<.scratch/>); reviewed plain text may be tracked on `rtree-workflow`. Formal state and ADRs use their canonical paths.
- Keep runtime scratch in `.rtree/.scratch/.tmp/` or outside the repository and clean it up when done. Root-level `.scratch/`, `.state-files/`, `.decisions-files/`, `.misc/`, and `.tmp/` are blocked unless explicitly exempted.

## 4. Core Data Flow and Main Path

[Walk through one typical path: input, validation, domain processing, storage or external calls, and output. List failure branches and the responsible modules.]

```text
entry → input validation → domain logic → storage or external dependency → result
```

## 5. Development Environment, Debugging, and Conventions

- Environment and dependencies: [Language and runtime versions, how to install dependencies, sample config, local services.]
- Commands: after inspecting the project, replace the `TBD` build, test, and lint commands in `AGENTS.md` with verified commands.
- Debugging: [Start command, typical breakpoints, logs, or a reproduction path; how to verify a change.]
- Style: Python follows PEP 8; other languages follow existing project conventions; keep indentation, naming, and structure readable.

## 6. rtree-workflow Sync and Responsibilities

The working agreement lives in the `rtree-workflow` skill, distributed by `rtree install-skills`. Update `.rtree/` as events happen instead of batching updates before a commit. Run `rtree validate` before committing, preview releases with `rtree publish --dry-run`, and publish only after confirmation; allowed paths still need human review of their content.

| Document | When to read | When to write |
| --- | --- | --- |
| `STATE.md` / `.state-files/` | On task start, resume, or switch; read the relevant spec when working on a stage or leaf. | Immediately when a node starts, blocks, completes, is cancelled, or rolls back; feature branches leave the root index unchanged and sync `STATE.md` after merging back to `rtree-workflow`. |
| `DECISION.md` / `.decisions-files/` | Before choosing or changing direction; when tracing why a decision was made. | Immediately add or update the ADR and index when a direction is decided, superseded, or rolled back. |
| `CONTEXT.md` | When terminology or entity boundaries are unclear. | Immediately when a domain term is added, renamed, or retired, or an entity boundary changes. |
| `OVERVIEW.md` | On first contact or when crossing modules. | Immediately when directory layout, module responsibilities, boundaries, or the main path change. |

The main agent assigns a single writer per document and includes `.rtree/` updates in each task's Definition of Done; subagents update only their authorized scope and report evidence back.
