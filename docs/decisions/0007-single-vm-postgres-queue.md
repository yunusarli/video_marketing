---
status: accepted
date: 2026-12-05
---

# ADR-0007: Single GCP VM with a PostgreSQL-backed job queue

## Context

Daily videos and the Sunday loop are scheduled background work, at a scale of about 9 profiles and 1–2 posts a day each.

## Options considered

- One VM running everything, queue in PostgreSQL
- Managed services (Cloud Run, Cloud Tasks) with Redis

## Decision

One GCP virtual machine runs the API, the web app, the workers, the agents and the renders. The job queue is stored in PostgreSQL.

## Consequences

- No extra service such as Redis to run.
- Jobs run in parallel across profiles, with a cap on simultaneous renders.
- Profile workspaces live on the VM's disk and are backed up to the bucket.
- The specific queue library is chosen in the spec that introduces the queue.
