---
status: accepted
date: 2026-12-13
---

# ADR-0018: Agent skills are written and kept in this repository

## Context

The agents made videos that worked but were lifeless: static scenes, no sound, scripts with no pull. Their prompts said what to produce, not how to make it good. Public "skills" for coding agents hold that kind of craft knowledge, and the owner wants the agents to use it without opening them to instructions planted in someone else's text.

## Options considered

- Install public skills as they are and let the agents load them
- Let agents fetch skills or guidance from the web while they work
- Write our own skills in this repository, from public ones read line by line

## Decision

A skill is a Markdown file in `apps/api/src/vmp/skills/<name>/SKILL.md`, written for this platform in our own words. Each agent role has a fixed list of skills, and their text is part of the agent's system prompt. Skills change only through a commit. Nothing is fetched or installed while an agent runs, and no public skill is used verbatim. `skills/SOURCES.md` records what was read, what was kept as ideas and what was left out. A test checks every skill file on each run: no links, no commands, no hidden characters, no text addressed to the model, and nothing but Markdown in the folder.

## Consequences

- An agent's instructions hold only text that was reviewed. A public skill that changes upstream changes nothing here.
- Public skills are a source of ideas, never a dependency. Taking in a new one means reading it and writing our version.
- Skills are fitted to our kit, tools and formats, so they must be kept in step with them: a change to the kit or to a tool may need a change to a skill.
- Every agent run carries its skills in the prompt. The video agent's prompt grows by a few thousand words.
- Agents still run with `setting_sources=[]` (ADR-0013): the SDK's own skill loading stays off.
