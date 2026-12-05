---
status: accepted
date: 2026-12-06
---

# ADR-0012: Synchronous SQLAlchemy and a small custom job queue

## Context

ADR-0007 puts the job queue in PostgreSQL and leaves the library open. Development is on Windows and production on Linux, and the queue must behave the same on both.

Decided during the overnight build, under the owner's instruction to build without further questions. Open to review.

## Options considered

- A queue library on PostgreSQL (Procrastinate, PGQueuer)
- A small queue of our own on one table with `FOR UPDATE SKIP LOCKED`
- Async SQLAlchemy with asyncpg
- Sync SQLAlchemy with psycopg 3

## Decision

Database access is synchronous SQLAlchemy 2 with psycopg 3. The job queue is our own: one `job` table claimed with `FOR UPDATE SKIP LOCKED`, with attempts, delayed runs and a unique dedupe key.

## Consequences

- No event-loop differences between Windows and Linux, and no extra dependency to track.
- The queue is about 150 lines and fully covered by tests against a real database.
- Agent code is async; it calls the synchronous database layer directly, which is acceptable at this scale.
- Recurring work is driven by one `schedule_tick` job that re-enqueues itself.
