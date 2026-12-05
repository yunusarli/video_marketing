---
status: accepted
date: 2026-12-05
---

# ADR-0002: Monorepo with FastAPI, Next.js, PostgreSQL and GCP

## Context

The platform needs an API with background agents, a dashboard with chat, video rendering, a database and file storage. The owner already runs PostgreSQL and uses GCP.

## Options considered

- One monorepo
- Separate repositories per part

## Decision

One monorepo. Backend in Python with FastAPI, frontend in Next.js, the owner's existing PostgreSQL instance, Google Cloud Storage for files, deployed on GCP.

## Consequences

- Layout: `apps/api` (API, agents, workers), `apps/web` (dashboard), `packages/video-templates` (Remotion), `infra/` (deployment), `docs/`.
- One change can span API, web and templates, and is checked by one command.
- The data model is workspace-shaped (a workspace owns projects) although there is a single owner. Sign-up and billing are out of scope.
