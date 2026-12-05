---
status: accepted
date: 2026-12-05
---

# ADR-0003: Developer tooling

## Context

A coding agent needs fast, deterministic checks and one obvious way to run them. These tools were proposed alongside the stack and confirmed by the owner.

## Options considered

- `uv`, `ruff`, `pyright`, `pytest` for Python; `pnpm`, `eslint`, `prettier`, `vitest` for TypeScript; `just` as the task runner
- `pip` + `black` + `mypy`; `npm`; `make`

## Decision

`uv`, `ruff`, `pyright` and `pytest` for Python; `pnpm`, `eslint`, `prettier` and `vitest` for TypeScript; SQLAlchemy with Alembic migrations; a root `justfile` with `setup`, `dev`, `test`, `lint`, `typecheck` and `check`.

## Consequences

- `just check` is the single command that decides whether work is done.
- `just` runs the same on Windows (development) and Linux (production).
- Spec 001 installs and configures these tools.
