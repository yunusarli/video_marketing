---
status: accepted
date: 2026-12-05
---

# ADR-0006: Project → Profile → Format hierarchy with isolated profiles

## Context

One app is marketed through several account pairs, each running its own video formats. Their content must not mix, yet they must not all converge on the same formats.

## Options considered

- Everything at project level
- A shared format catalog per project
- Format research per profile, with read-only awareness of other profiles

## Decision

The hierarchy is Project (an app) → Profile (one upload-post profile: an Instagram + TikTok pair) → Format. App info, competitor research and app assets such as screenshots live on the project. Format research, schedule and analytics live on the profile. Chat, hooks, template and videos live on the format.

## Consequences

- Each profile has a private workspace folder. Code never reads across profiles.
- A profile's format agent can read the list of formats other profiles in the project run or have tried, and nothing else of theirs.
- A profile runs at most two live formats plus one test format.
- Agents: intake and competitor research (project), format research and analytics (profile), hook research and video (format).
