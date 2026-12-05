---
status: accepted
date: 2026-12-05
---

# ADR-0011: Research uses web search, scraping and video understanding

## Context

Format, hook and competitor research must rest on what actually performs on the platforms, not on second-hand articles.

## Options considered

- Web search only
- Web search plus scraping
- Web search, scraping and video understanding

## Decision

Research agents use web search, a scraping service that returns real videos with view counts, captions and transcripts, and video understanding by extracting frames with FFmpeg and reading them with the transcript.

## Consequences

- The owner can paste links to videos or accounts into any research chat.
- Scraping is read-only and goes through a service. The platform never automates the posting accounts outside upload-post.
- The scraping provider is chosen in the research spec.
