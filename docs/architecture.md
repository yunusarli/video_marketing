# Technical design

How the plan in `plan.md` is implemented. Decisions are in `docs/decisions/`; this file is the map of the code. Keep it current when the structure changes.

## Repository layout

```text
apps/api/                 Python package `vmp`: API, agents, workers
  src/vmp/
    settings.py           The only module that reads the environment
    db.py, models.py      SQLAlchemy 2 (sync, psycopg 3), all tables
    security.py           Owner login, session cookie
    storage.py            File storage: local folder or GCS bucket
    clients/              One module per external service
      elevenlabs.py       Text to speech with character timings
      uploadpost.py       Publish, schedule, profile lookup, post metrics
      scraper.py          Scraping service (Apify)
    agents/
      runner.py           AgentRunner boundary around the Claude Agent SDK
      roles.py            The six agent roles: prompt, tools, scope
      tools.py            Tool handlers that write structured rows
      chat.py             Chat sessions and message history
    video/
      workspace.py        Profile workspace folders, template versions
      speech.py           Timings: characters → words → captions and mouth shapes
      render.py           Renderer boundary around the Remotion CLI script
      media.py            ffprobe checks and frame extraction
      review.py           Automated review before posting
      pipeline.py         The daily production pipeline
    jobs/
      queue.py            PostgreSQL job queue (SKIP LOCKED)
      handlers.py         Job kinds → functions
      scheduler.py        Slots per profile, enqueueing due work
      worker.py           Worker loop (`python -m vmp.jobs.worker`)
    analytics/
      metrics.py          Polling post metrics from upload-post
      ranking.py          Relative ranking and the replacement rule
      weekly.py           The Sunday loop
    api/                  FastAPI routers, one per resource
    main.py               App factory
  tests/                  Mirrors src; real PostgreSQL, fakes at service boundaries
  migrations/             Alembic
apps/web/                 Next.js dashboard
packages/video-templates/ Remotion: shared video kit, starter template, render script
infra/                    Dockerfiles, compose file for the VM, deployment notes
workspaces/               Profile workspaces in development (not committed)
```

## Data model

`workspace` → `user`, `project` → `project_asset`, `finding`, `profile` → `format` → `hook`, `template_version`, `video` → `post` → `metric_snapshot`. Also `weekly_report` (per profile), `agent_session` + `message` (chat), `job`, `notification`.

- Every row below `project` carries `project_id`; every row below `profile` also carries `profile_id`. Queries filter on them (ADR-0006).
- `format.status`: `candidate` → `building` → `awaiting_approval` → `live` → `retired`; also `rejected`. `format.is_test` marks the test slot.
- `video.status`: `planned` → `scripted` → `voiced` → `rendered` → `reviewed` → `scheduled` → `published`; or `failed`, `skipped`.

## Agents

Every agent runs through `AgentRunner.run(AgentRequest) -> AsyncIterator[AgentEvent]`. The real runner wraps the Claude Agent SDK; tests use a scripted fake. Agents return structured results by calling tools (an in-process MCP server named `vmp`), never by free text that the code parses.

| Role | Scope | Works in | Tools beyond chat |
| --- | --- | --- | --- |
| `intake` | project | no folder | web fetch/search, `save_project_profile` |
| `competitor` | project | project research folder | web, scraping, video analysis, `save_finding` |
| `format_research` | profile | profile workspace | web, scraping, video analysis, `list_project_formats`, `propose_format`, `save_finding` |
| `hook_research` | format | profile workspace | web, scraping, `save_hook` |
| `video` | format | format folder | read/write/edit files, `render_preview`, `submit_script`, `save_template_version` |
| `reviewer` | video | video folder (read only) | read frames, `submit_review` |
| `analytics` | profile | profile workspace | `get_metrics`, `save_weekly_report`, `save_hook`, `propose_format` |

Chat: one `agent_session` per role and scope. The SDK session ID is stored and resumed. Messages are stored in `message` and streamed to the browser as server-sent events.

## Workspaces

```text
<WORKSPACES_DIR>/<project_id>/
  research/                         competitor agent's files
  profiles/<profile_id>/
    research/                       downloaded videos, frames
    formats/<format_id>/
      template/                     the working template (Remotion entry + components)
      versions/v<N>/                frozen copies; a video records the version it used
      videos/<video_id>/            props.json, audio.mp3, template copy, out.mp4, frames/
```

Folder names are the first 12 hex digits of each row's ID, because full UUIDs four levels deep exceed the Windows path limit.

A template is a folder with `index.tsx` that registers one composition named `Video`. It imports shared components from `@vmp/video-kit` and receives everything as input props. The render script bundles it from wherever it lives, resolving `remotion`, `react` and the kit from `packages/video-templates`.

## Jobs

One table, claimed with `FOR UPDATE SKIP LOCKED`. A job has a kind, a JSON payload, `run_at`, attempts and a unique `dedupe_key` so the scheduler can enqueue idempotently.

| Kind | Does |
| --- | --- |
| `schedule_tick` | Every few minutes: enqueue `produce_video` for slots that are due soon, `poll_metrics`, and the Sunday `weekly_loop` |
| `produce_video` | The daily pipeline for one slot of one profile |
| `poll_metrics` | Fetch metrics for a profile's recent posts |
| `weekly_loop` | The Sunday analysis for one profile |
| `run_research` | A background research run for one agent and scope |
| `build_format` | Hook research, template build and sample videos for a new format |
| `check_health` | Claude token validity, upload-post account status |

## Daily pipeline (`produce_video`)

1. Choose the format for the slot (rotation across live and test formats) and a hook (least recently used, weighted by performance).
2. Video agent writes the script, on-screen text, caption and hashtags → `submit_script`.
3. ElevenLabs voices it; character timings become word timings, captions and mouth shapes.
4. Copy the current template version into the video folder. The video agent may make a small variation there.
5. Render with Remotion.
6. Technical checks (ffprobe), then the reviewer agent looks at extracted frames → `submit_review`. On failure the problems go back to the video agent, which fixes or regenerates. Two failed attempts → `skipped`, with a notification.
7. Upload the file to storage and hand a signed URL to upload-post with the slot time. Store the request ID.

## Configuration

All in environment variables, read only by `settings.py`. Names are listed in `.env.example`.
