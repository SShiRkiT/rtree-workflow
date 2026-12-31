# ADR-0000 · [Decision title]

## 1. Decision Metadata

When copying this document to create a new ADR, assign the next number and replace the filename and title; `0000` is reserved for the template.

- **ADR:** [ADR-NNNN]
- **Title:** [Name one concrete direction choice]
- **Status:** [Proposed / Accepted / Deprecated / Rolled-Back / Superseded]
- **Date:** [YYYY-MM-DD]
- **Decision owner:** [Owner]
- **Baseline commit:** [Verifiable full commit hash before branching]
- **Related work:** [Stage, feature node, and relative link]
- **Superseded by:** [ADR-NNNN and relative link, or None]

## 2. Context and Problem

[What were you building? Where did the direction fork? List existing evidence, constraints shared by all options, and success criteria.]

## 3. Alternatives Compared

| Option | Core idea | Benefits and evidence | Cost / risk | Conditions for it to hold |
| --- | --- | --- | --- | --- |
| A: [Option name] | [How it solves the problem] | [Benefits, experiments, or data] | [Implementation, maintenance, or migration cost] | [Prerequisites] |
| B: [Option name] | [Key difference from A] | [Benefits, experiments, or data] | [Implementation, maintenance, or migration cost] | [Prerequisites] |
| C: [Third option or Not applicable] | [Alternative path or why it does not apply] | [Benefit or why not applicable] | [Cost or why not applicable] | [Prerequisites] |

## 4. Decision and Rationale

- Chosen direction: [Decision]; rejected direction: [Alternative].
- Why: [Explain why A over B; tie to tradeoff criteria, experiment results, and premises that would change the conclusion.]
- Accepted costs and follow-up: [Scope, ownership, and how to verify.]

## 5. Reversal Triggers and Rollback Guide

1. **Triggers:** [Measurable failure conditions, observation window, and decision owner.]
2. **Verify the baseline:** Check the commit hash above, confirm independent changes and data migration impact, and keep results and backups of the current approach.
3. **Retry from the baseline:** On a new isolated branch starting at that commit, verify the conditions for option B, record and replay the changes worth keeping; never rewrite shared branch history.
4. **Switch and re-verify:** [Record the switch order, verification commands or metrics, recovery path on failure, and the actual rollback commit.]
5. **Sync history:** Update this ADR's status (and current-boundary notes if later evidence narrows its scope), the related task spec, and [DECISION.md](../DECISION.md); if a new direction is adopted, add a new ADR and cross-link it.
