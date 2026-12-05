---
status: accepted
date: 2026-12-05
---

# ADR-0009: Autonomous publishing with a gate on new formats and an automated review

## Context

Videos publish without the owner watching. Bad videos must not go out, and the owner must keep control over what kind of content an account posts.

## Options considered

- Fully autonomous
- Owner approves every video
- Autonomous, with approval only for new formats

## Decision

Daily videos, new hooks and new ideas inside an approved format publish on their own. A new format always waits for the owner's approval of sample videos; other formats keep posting meanwhile. Every video passes an automated review before posting.

## Consequences

- The reviewer inspects extracted frames and audio, and sends specific problems back to the video agent, which fixes and re-renders or regenerates.
- After two failed attempts the slot is skipped and flagged. A profile never gets stuck: retry, then skip.
- A recurring problem is fixed in the template itself.
- The dashboard is the only notification channel for now.
