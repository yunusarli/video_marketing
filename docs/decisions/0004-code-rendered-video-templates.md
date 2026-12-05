---
status: accepted
date: 2026-12-05
---

# ADR-0004: Code-rendered video with one Remotion template per format

## Context

Videos must be cheap, consistent with what the owner approved, and producible unattended every day.

## Options considered

- Fresh rendering code for every video
- One template per format, reused unchanged
- One template per format plus small per-video variations
- AI video generation models

## Decision

Videos are code-rendered with Remotion and encoded with FFmpeg. The video agent writes one template per format per profile during the fine-tune chat. Daily runs feed new content into it and may make small code variations within limits.

## Consequences

- Templates are versioned, and each video records the version it was rendered with.
- Visuals are drawn in code first. Generated images are used only when code cannot produce the result.
- Voiceover is ElevenLabs. Lip sync is basic and code-driven. Talking avatars are out of scope for now.
- Stock footage only from fully free sources. The music source is undecided.
