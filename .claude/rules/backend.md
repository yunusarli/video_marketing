---
paths: ["apps/api/**"]
---

# Backend (FastAPI, agents, workers)

- Every table that belongs to a project, profile or format carries its owner's ID, and every query filters on it. See ADR-0006.
- Database changes go through a migration. Never change the schema by hand.
- Agents save research through their tools, as structured rows. Do not store findings as free text blobs. See ADR-0005.
- Calls to the Claude API, ElevenLabs, upload-post and the scraping service go through one client module each, so tests can replace them at that boundary.
- Secrets come from environment variables, loaded in one settings module. No other module reads the environment.
- Publishing code must be idempotent: a retried job must not post the same video twice. See ADR-0008.
