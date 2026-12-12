# Marketing Video Platform

Internal platform that researches, renders and publishes TikTok and Instagram Reels videos for our own apps, then replaces losing video formats every week. Single owner, hobby scale.

## Where things are

- `plan.md` is the product plan and the source of truth for what the system does.
- `docs/decisions/` holds the architecture decisions (ADRs). Read the index in `docs/decisions/README.md` before making a structural choice.
- `docs/specs/` holds one spec per feature. `docs/specs/README.md` lists them and their status.
- `docs/README.md` indexes all documentation.

## Current state

Specs 001 to 008 are built: the API, the agents and their skills, video production with music and sound, the job worker, the weekly loop and the dashboard. See `docs/architecture.md` for the map of the code.

## Commands

Run from the repository root with `just`:

- `just setup` installs all dependencies
- `just dev` runs the API, the web app and the workers locally
- `just check` runs format, lint, type check and tests for everything. Run it before saying work is done.
- `just test-api <path>` runs a subset of the API tests
- `just test-slow` runs the real Remotion renders, which `just check` leaves out
- `just migrate` applies database migrations

## How we work

- Feature work starts from a spec. Use `/spec` to write one, `/implement` to build it. Bug fixes and small changes do not need a spec.
- Accepted ADRs are binding. Proposed ADRs are context. Superseded ADRs are history.
- If a task conflicts with an accepted ADR, stop and say so. Do not work around it.
- A durable architectural choice gets a new ADR (`/adr`). Never edit the decision of an accepted ADR; supersede it.
- When a change makes `plan.md` wrong, update `plan.md` in the same change.

## Testing

- For a bug, write the failing test first. For a spec, turn each acceptance criterion into a test.
- Mock only external boundaries: the Claude API, ElevenLabs, upload-post, the scraping service, and video rendering. Use a real Postgres and the real job queue in tests.
- Do not edit, skip or delete an existing test to make it pass unless the task says the behavior changed. Say so explicitly when you do.
- Report results with evidence: the command you ran and its output.

## Boundaries

- Never read, print or commit `.env`. Variable names are listed in `.env.example`.
- Nothing publishes to a real social account from tests or local development unless the owner asks for it in that session.
- Each profile's files stay inside its own workspace folder. Code must not read across profiles.
- The owner's shell is PowerShell on Windows; production is a Linux VM on GCP. Scripts and paths must work on both.
