---
name: spec
description: Write a feature spec in docs/specs/ by interviewing the owner. Use when starting a new feature or a build step from plan.md, before any code is written.
argument-hint: "[feature name or build step]"
---

# Write a spec

Write a spec for: $ARGUMENTS

A spec is for a feature, not for a bug fix or a small change. If the request is small, say so and skip the spec.

## Steps

1. Read `plan.md`, `docs/specs/README.md` and `docs/decisions/README.md`. Read the ADRs and earlier specs that touch this feature.
2. Interview the owner. Ask one question at a time, each with your recommended answer first. Ask only what `plan.md` and the ADRs do not already answer. Stop when you could write every acceptance criterion without guessing.
3. Pick the next free number and create `docs/specs/NNN-short-name/spec.md` from `docs/specs/TEMPLATE.md`.
4. If the work will take more than one session, add `tasks.md` next to it: an ordered checklist where each task leaves `just check` passing.
5. Add the spec to the table in `docs/specs/README.md` with status `draft`.
6. If the interview produced a durable architectural choice, record it with `/adr`. If it changed what the product does, update `plan.md`.
7. Show the owner the spec and ask for approval. Set the status to `approved` only when they give it.

## Rules

- Keep the spec to about one screen. Link to `plan.md` sections and ADRs; do not copy them.
- Acceptance criteria must be checkable: each one can become a test or a concrete thing to observe.
- State non-goals. They are what stops the build from growing.
- Do not write code in this skill. The build happens in a fresh session with `/implement`.
