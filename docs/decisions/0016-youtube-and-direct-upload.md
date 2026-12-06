---
status: accepted
date: 2026-12-06
---

# ADR-0016: YouTube Shorts as a third platform; local files are uploaded directly

## Context

The first real post through upload-post went to a profile whose only connected account was YouTube. The platform knew only TikTok and Instagram, so that profile could not post from the dashboard. The same test showed that a machine without a public address cannot publish: upload-post was given a link to the video, and a `localhost` link cannot be fetched from outside.

## Options considered

- Keep TikTok and Instagram only, and require a public address for every installation
- Add YouTube, and upload the file itself whenever it is on the machine's own disk

## Decision

A profile posts to any of TikTok, Instagram and YouTube, taken from the accounts connected in upload-post. A video kept in local storage is sent to upload-post as a file. A video kept in a bucket is still handed over as a signed link.

This extends ADR-0008; upload-post stays the only publishing and analytics channel.

## Consequences

- A YouTube post needs a title: the first line of the caption without hashtags, cut to 100 characters.
- Publishing works in local development and on a VM without a bucket, with no public file address needed for it.
- Uploading a file takes longer than passing a link, so that call has a longer timeout.
- Research scraping stays on TikTok and Instagram (ADR-0015).
- Ranking counts YouTube views; completion rate and skip rate still come from TikTok and Instagram.
