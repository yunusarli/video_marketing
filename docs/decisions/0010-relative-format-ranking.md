---
status: accepted
date: 2026-12-05
---

# ADR-0010: Formats are judged by relative ranking on platform metrics

## Context

The weekly loop must decide on its own which formats to drop. There is no install tracking.

## Options considered

- Fixed thresholds
- Install-driven judgement
- Relative ranking within a profile

## Decision

Every Sunday the formats on a profile are ranked against each other on views per video, plus completion rate on TikTok and skip rate on Instagram where available. The bottom format is replaced only with enough posts to judge and after being clearly behind for 2 weeks in a row.

## Consequences

- Hooks inside a format are ranked the same way.
- When no format is marked for replacement, a new test format is added every 2 weeks.
- Call-to-action style is part of a format's definition and is compared using profile views and profile activity.
- The exact numbers and the split of posting slots are undecided and will be tuned.
