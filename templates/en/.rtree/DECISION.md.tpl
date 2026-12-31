# {{PROJECT_NAME}} · Product and Architecture Decision Index

## 1. How to Use This Index

Before choosing a direction (why A instead of B), or before reversing a direction and restarting from a baseline, check both the active and archived tables. Confirm the premises, rejected alternatives, and rollback baseline of similar decisions, then read the linked ADR.

Create each new decision as a numbered ADR under `.decisions-files/` and register it with a relative link. ADRs in the active table should be `Accepted`; when a decision is superseded, deprecated, or rolled back, update the ADR status, move the index row to the archive table, and record the successor ADR (if any). Never delete decision history; add current-boundary notes to old ADRs if later evidence narrows their scope. Keep this index within 100 lines (soft guideline, warnings only).

## 2. Active Decisions

| ADR | Topic | Chosen direction (A) | Rejected direction (B) | Related stage or feature | Baseline Commit | Spec link |
| --- | --- | --- | --- | --- | --- | --- |
<!-- Append one row when an ADR is accepted; example link: [ADR-0001](.decisions-files/0001-topic.md). -->

## 3. Superseded / Rolled-back Decisions

| ADR | Direction tried and dropped | Status | Reason and triggering evidence | Rollback baseline Commit | Successor ADR | Spec link |
| --- | --- | --- | --- | --- | --- | --- |
<!-- When no rollback happened, write "No rollback" and explain the follow-up; record supersession and actual rollback separately. -->
