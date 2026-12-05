---
name: implement
description: Build an approved spec from docs/specs/, test-first, then have it reviewed against the spec. Use when the owner asks to build or continue a spec.
argument-hint: "[spec number or name]"
---

# Implement a spec

Implement spec: $ARGUMENTS

## Steps

1. Read the spec, its `tasks.md` if present, and the ADRs it links. If the spec's status is not `approved`, stop and ask.
2. Set the spec's status to `in progress` in `docs/specs/README.md`.
3. If `tasks.md` exists, continue from the first unchecked task. Otherwise plan the work and state the plan in a few lines before starting.
4. For each acceptance criterion, write the test first, see it fail, then write the code.
5. Run `just check` after each task. Tick the task in `tasks.md` only when it passes.
6. When every criterion is met, launch the `spec-reviewer` agent with the spec path. Fix what it finds, or explain to the owner why a finding does not apply.
7. Set the status to `done`, and report: what was built, the `just check` output, and each acceptance criterion with how it was verified.

## Rules

- Build what the spec says. If something outside the spec looks necessary, ask before adding it.
- If the spec turns out to be wrong or incomplete, stop and say so. Update the spec with the owner; do not silently diverge from it.
- If the work conflicts with an accepted ADR, stop and raise it.
- Do not edit existing tests to make them pass unless the spec changed that behavior.
- Do not commit unless the owner asks.
