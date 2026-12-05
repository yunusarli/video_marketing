---
status: accepted
date: 2026-12-05
---

# ADR-0005: Agents run on the Claude Agent SDK

## Context

The platform needs several agents that research, chat with the owner, write rendering code and review videos.

## Options considered

- Claude Agent SDK (Python)
- A hand-written loop on the Messages API

## Decision

All agents are built on the Claude Agent SDK in Python. They authenticate with the owner's Claude subscription through a `claude setup-token` token (`CLAUDE_CODE_OAUTH_TOKEN`).

## Consequences

- The auth method is a config switch, so an API key can replace the token without code changes.
- The system checks the token and raises a dashboard notice when it expires.
- Agents save findings through tools that write structured rows, never as free text.
- Each agent has one persistent chat session per scope (project, profile or format).
