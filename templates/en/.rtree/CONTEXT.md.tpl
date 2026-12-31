# {{PROJECT_NAME}} · Domain Model and Glossary

Record only domain concepts, identity boundaries, and shared vocabulary. Leave implementation plans, progress, and technology choices elsewhere. Pick one standard term per concept and define what it is in one or two sentences. Update it when a domain term is added, renamed, or retired, or an entity boundary changes.

## 1. Shared Vocabulary

| Standard term | English or code identifier | Definition | Confusing terms to avoid |
| --- | --- | --- | --- |
| [Term] | [English or identifier] | [Definition and how it differs from neighboring concepts] | [Deprecated alias, or None] |

## 2. Core Domain Entities and Boundaries

| Entity | Business identity and ownership boundary | Relationships and invariants |
| --- | --- | --- |
| [Entity term] | [What identifies it; which boundary owns it] | [Relationships to other terms; constraints that always hold] |

[Use one boundary case to show when two easily confused concepts cannot be substituted for each other.]

## 3. External Dependencies and System Boundary Terms

| External concept | Term in this domain | Authoritative source and boundary |
| --- | --- | --- |
| [Name in an external system] | [Standard term here, or note that none exists] | [Which system defines it; which semantics are not interchangeable] |
