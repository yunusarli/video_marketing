---
status: accepted
date: 2026-12-05
---

# ADR-0001: Record architecture decisions as ADRs

## Context

The project is built almost entirely by a coding agent across many sessions. Without a record, a later session cannot tell a deliberate choice from an accident, and may reverse it.

## Options considered

- MADR-style records in `docs/decisions/`
- Decisions kept only in `plan.md`
- No record

## Decision

Short MADR-style records in `docs/decisions/`, numbered `NNNN-title.md`, with status `proposed`, `accepted` or `superseded by ADR-NNNN`.

## Consequences

- `plan.md` says what the product does; ADRs say how it is built and why.
- Accepted ADRs are binding on every session. A decision changes only through a new ADR that supersedes the old one.
- Each ADR stays on one screen and states the decision in force, not the debate.
