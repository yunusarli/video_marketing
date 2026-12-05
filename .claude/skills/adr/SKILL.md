---
name: adr
description: Record an architecture decision in docs/decisions/. Use when a durable architectural choice is made or changed, such as a new dependency, service, data-model rule or cross-cutting pattern.
argument-hint: "[decision title]"
---

# Record a decision

Record this decision: $ARGUMENTS

## Steps

1. Read `docs/decisions/README.md` and check whether an existing ADR already covers the topic.
2. Pick the next free four-digit number and create `docs/decisions/NNNN-short-title.md` from `docs/decisions/TEMPLATE.md`.
3. Fill it in: the problem, the options that were really considered, the decision, and its consequences.
4. Set the status:
   - `accepted` if the owner made or confirmed the decision in this conversation.
   - `proposed` if it is your recommendation and the owner has not confirmed it.
5. If it replaces an earlier ADR, change that ADR's status to `superseded by ADR-NNNN` and change nothing else in it.
6. Add a row to the index in `docs/decisions/README.md`.

## Rules

- One decision per ADR, on one screen.
- State the decision in force, not the history of the debate.
- Never rewrite the decision of an accepted ADR. Write a new one that supersedes it.
- If a proposed ADR is waiting on the owner, say so in your reply.
