---
status: accepted
date: 2026-12-05
---

# ADR-0008: Publish and collect metrics through upload-post

## Context

Videos must be posted to TikTok and Instagram on many accounts, and their metrics collected, without building against each platform's API.

## Options considered

- upload-post
- Direct platform APIs

## Decision

upload-post is the only publishing and analytics channel. The owner creates each profile and connects its accounts by hand in upload-post, then enters the profile's username in our platform. Our code never creates profiles or connects accounts; it only reads them.

## Consequences

- Finished videos are handed over as a signed bucket URL with their scheduled time and time zone.
- Each post's request ID and platform post ID are stored, and its metrics are polled on a schedule.
- Publishing is idempotent: a retried job must not post twice.
- Videos that use generated images are sent with the AI-content flag set.
