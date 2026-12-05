---
status: accepted
date: 2026-12-06
---

# ADR-0013: Agents sit behind an AgentRunner boundary and return results through tools

## Context

Agent behavior cannot be tested against the live Claude API, and code that parses free-text replies is fragile.

Decided during the overnight build, under the owner's instruction to build without further questions. Open to review.

## Options considered

- Call the SDK directly from features
- One boundary with a scripted fake for tests
- Parse JSON out of the agent's reply
- Have the agent call a tool with structured arguments

## Decision

All agent use goes through `AgentRunner.run(request)`, which yields events. The real runner wraps the Claude Agent SDK; tests use a scripted fake. An agent delivers every structured result by calling a tool on an in-process MCP server named `vmp`; handlers validate the input and write rows.

## Consequences

- Tool handlers are plain async functions and are tested directly.
- Agents run with `setting_sources=[]`, so they do not load this repository's `CLAUDE.md` or the owner's personal settings.
- Agents that write files are confined to their workspace folder by a pre-tool check in the runner.
- Each role is defined in one place: prompt, built-in tools, custom tools and working folder.
