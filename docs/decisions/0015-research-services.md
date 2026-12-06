---
status: accepted
date: 2026-12-06
---

# ADR-0015: Apify for scraping, yt-dlp for downloads, ElevenLabs for transcripts

## Context

ADR-0011 says research rests on scraped videos, frames and transcripts, and leaves the provider to the research spec. The research spec was built overnight without the owner, so the choice below was made by the builder and waits for the owner's decision.

## Options considered

- Apify actors for TikTok and Instagram, called through its synchronous run endpoint
- A dedicated social-data API (several exist, each with its own coverage and pricing)
- Scraping the platforms ourselves

## Decision

- **Scraping** goes through Apify: `clockworks~tiktok-scraper` for TikTok accounts and hashtags, `apify~instagram-scraper` and `apify~instagram-hashtag-scraper` for Instagram. One client module, `clients/scraper.py`, returns videos in one normalized shape. Without `APIFY_API_TOKEN` the tools report "not configured" and the agents use web search and pasted links.
- **Downloading one video for analysis** uses `yt-dlp` for TikTok, Instagram and YouTube page links, and a plain download for direct file links. Only public addresses are fetched.
- **Transcripts** come from ElevenLabs speech-to-text, which the owner already subscribes to.

## Consequences

- Swapping the scraping provider means rewriting one module and its tests; the agents' tools keep their shape.
- The Apify actors are third-party and their output fields can change. The normalizer reads several spellings of each field, and its tests pin the documented ones.
- `yt-dlp` needs regular updates as the platforms change.
- Scraping stays read-only and never touches the posting accounts (ADR-0011).
