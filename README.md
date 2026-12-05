# Marketing Video Platform

An internal platform that researches, renders and publishes TikTok and Instagram Reels videos for our own apps, every day, and replaces losing video formats every week. `plan.md` describes the product; `docs/` holds the decisions, the specs and the technical design.

## Run it locally

Needs Docker, [uv](https://docs.astral.sh/uv/), Node 22 with pnpm, ffmpeg and [just](https://just.systems).

```sh
cp .env.example .env     # fill in the owner login and the service keys
just setup               # dependencies and the development database
just migrate             # create the tables
just api                 # the API on http://localhost:8000
just worker              # the job worker (second terminal)
just web                 # the dashboard on http://localhost:3000 (third terminal)
```

Log in with `OWNER_EMAIL` and `OWNER_PASSWORD` from `.env`.

Agents need a Claude login: set `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`), or `CLAUDE_USE_LOCAL_LOGIN=true` to use the Claude Code login of your own machine during development.

## First steps in the dashboard

1. Create a project for an app, upload screenshots, and talk to the intake agent. Saving the app's profile starts the competitor research in the background.
2. Add a profile with the username of an existing upload-post profile whose TikTok and Instagram accounts are connected.
3. Get a format: ask the format research agent for proposals, or create one by hand and shape its template with the video agent.
4. Approve the format once its sample videos look right. From the next slot on it posts on its own.

Nothing is posted until a format is approved, and a paused profile or format posts nothing.

## Checks

```sh
just check               # format, lint, type check and tests for everything
just test-api -m slow    # the real Remotion renders (slower)
```

## Where things are

| Path | What |
| --- | --- |
| `apps/api` | Python: API, agents, video production, jobs, analytics |
| `apps/web` | Next.js dashboard |
| `packages/video-templates` | Remotion video kit, the starter template, the render script |
| `infra` | Dockerfiles and the compose file for the VM ([deployment notes](infra/README.md)) |
| `docs` | [Technical design](docs/architecture.md), [decisions](docs/decisions/README.md), [specs](docs/specs/README.md), [integrations](docs/integrations.md) |
