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
    services.py           The external boundaries in one container, replaced by fakes in tests
    notifications.py      Dashboard notices, one per open problem
    formats.py            The life of a format: create, build, approve, reject, retire, limits
    clients/              One module per external service
      elevenlabs.py       Speech with character timings, transcripts, music and sound effects
      uploadpost.py       Publish, schedule, profile lookup, post metrics
      scraper.py          Scraping service (Apify)
      repository.py       GitHub: fetches a read-only copy of a branch (ADR-0017)
    agents/
      runner.py           AgentRunner boundary around the Claude Agent SDK
      roles.py            The six chat agents: prompt, tools, scope, working folder
      tools.py            Tool handlers that write structured rows
      chat.py             Chat sessions and message history
      oneshot.py          Runs an agent once to the end, outside a chat
      skills.py           Which skills each role gets, and their text for a system prompt (ADR-0018)
    skills/               One folder per skill (`SKILL.md`), and `SOURCES.md`: what they were written from
    video/
      workspace.py        Profile workspace folders, template versions
      audio.py            A format's music and sound files, and its allowance (ADR-0019)
      speech.py           Timings: characters → words → captions and mouth shapes
      render.py           Renderer boundary around the Remotion CLI script
      media.py            ffprobe checks and frame extraction
      agents.py           One-off agent requests of production: script, variation, review, fix
      review.py           Automated review before posting
      pipeline.py         Production of one video: script → voice → render → review
      publish.py          Hand-over to upload-post, post status
      preview.py          Still previews of a working template
      build.py            Building a proposed format: hooks, template, sample videos
    jobs/
      queue.py            PostgreSQL job queue (SKIP LOCKED)
      handlers.py         Job kinds → functions
      scheduler.py        Slots per profile, enqueueing due work
      worker.py           Worker loop (`python -m vmp.jobs.worker`)
    analytics/
      metrics.py          Polling post metrics from upload-post
      ranking.py          Relative ranking of formats and hooks
      weekly.py           The Sunday loop and the replacement rule
    api/                  FastAPI routers, one per resource
    main.py               App factory
  tests/                  Mirrors src; real PostgreSQL, fakes at service boundaries
  migrations/             Alembic (`just migrate`); a test checks they match the models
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
| `intake` | project | the project's assets folder (the uploaded files) | web, read files, `save_project_profile` (the first save starts the competitor research) |
| `competitor` | project | project research folder | web, `scrape_account`, `scrape_hashtag`, `analyze_video` (frames and transcript), `save_finding`, `list_findings` |
| `format_research` | profile | profile research folder | the same research tools, `list_project_formats`, `propose_format` |
| `analytics` | profile | profile research folder | `get_metrics`, `save_weekly_report`, `save_hooks`, `save_finding` |
| `hook_research` | format | format folder | research tools, `save_hooks`, `list_hooks`, `retire_hook` |
| `video` | format | the format's template folder (and `preview/`; not saved versions or videos) | read/write/edit files, `render_preview`, `save_template_version`, `produce_sample`, `make_music`, `make_sound`, `list_audio`, `delete_audio` |

Each role's system prompt ends with its skills (`agents/skills.py`, ADR-0018): `format-research` for the two research agents, `hook-craft` for hook research and analytics, `motion-design`, `remotion-craft`, `sound-design` and `quality-bar` for the video agent, `motion-design` and `remotion-craft` for the variation step, `short-video-script` for the script writer, `quality-bar` for the reviewer.

When a project has a fetched repository copy (`<project>/repo/`, ADR-0017), every role above, and each production agent below, is told where it is, may read it with Read, Glob and Grep, may not change it, and gets `copy_repo_file` to copy a file into its own folder. `repository.py` owns the address, the fetch job (`fetch_repository`, daily and on request) and the copy's state; `agents/repo_access.py` attaches the copy to a request.

Production also runs agents that are not chats (`video/agents.py`), each returning through one tool:

| Role | Does | Returns through |
| --- | --- | --- |
| `scriptwriter` | Script, on-screen text, caption and hashtags for one video | `submit_script` |
| `video_variation` | A small change to the video's own copy of the template | file edits |
| `reviewer` | Looks at frames of the rendered video (read only) | `submit_review` |
| `video_fix` | After a failed render or review: a turn in the format's own video agent chat, which fixes the format's template or asks for a new script | the video agent's tools and `decide` |

A profile's agents read the project's findings and their own profile's, never another profile's. The format research agent learns only the names and statuses of the other profiles' formats.

Chat: one `agent_session` per role and scope. The SDK session ID is stored and resumed. Messages are stored in `message` and streamed to the browser as server-sent events.

## Workspaces

```text
<WORKSPACES_DIR>/<project_id>/
  research/                         competitor agent's files
  profiles/<profile_id>/
    research/                       downloaded videos, frames
    formats/<format_id>/
      template/                     the working template (Remotion entry + components)
      preview/                      still previews and KIT.md, a reference copy of the kit's source
      versions/v<N>/                frozen copies; a video records the version it used
      videos/<video_id>/            props.json, audio.mp3, template copy, out.mp4, frames/
```

Folder names are the first 12 hex digits of each row's ID, because full UUIDs four levels deep exceed the Windows path limit.

A template is a folder with `index.tsx` that registers one composition named `Video`. It imports shared components from `@vmp/video-kit` and receives everything as input props. The render script bundles it from wherever it lives, resolving `remotion`, `react` and the kit from `packages/video-templates`.

## Jobs

One table, claimed with `FOR UPDATE SKIP LOCKED`. A job has a kind, a JSON payload, `run_at`, attempts and a unique `dedupe_key` so the scheduler can enqueue idempotently.

| Kind | Does |
| --- | --- |
| `schedule_tick` | Every five minutes: enqueue `produce_slot` for slots that are due within the lead time, `poll_metrics`, the Sunday `weekly_loop`, `check_health`, and the next tick |
| `produce_slot` | Produce the video of one posting slot and hand it to upload-post. Retried, then the slot is skipped with a notice |
| `produce_video` | Produce one video that has no slot: a sample, or a retry asked for by the owner. Never posts |
| `check_post_status` | Ask upload-post whether a video's posts are out; asks again every ten minutes while pending |
| `poll_metrics` | Store a metric snapshot for each recent post of a profile |
| `weekly_loop` | The Sunday analysis for one profile and week |
| `run_research` | The competitor research of a project, in the background |
| `build_format` | Hook research, template build and sample videos for a proposed format |
| `check_health` | Claude login present, upload-post accounts connected; one notice per open problem |

Handlers receive `_attempt` and `_max_attempts` with the payload, so a handler knows when it is on its last try.

## Production of one video (`video/pipeline.py`)

1. `produce_slot` picks the format for the slot (rotation across live formats; every Nth slot goes to the test format) and creates the video row. The pipeline picks the hook used least recently.
2. The scriptwriter writes the script, on-screen text, caption and hashtags → `submit_script`.
3. ElevenLabs voices it; character timings become word timings, captions and mouth shapes.
4. The current template version is copied into the video folder. Every few videos the video agent makes a small variation there.
5. Render with Remotion. A render error goes to the video agent once.
6. Technical checks (ffprobe), then the reviewer looks at extracted frames → `submit_review`. On failure the problems go to the video agent, which fixes its template copy or asks for a new script. A fix that would recur becomes the format's next template version.
7. The file is saved to storage. `produce_slot` then hands the video to upload-post (the file itself from local storage, a signed URL from a bucket) with the slot time (or at once when the slot has just passed), stores the request ID and enqueues `check_post_status`.

## Weekly loop (`analytics/weekly.py`)

For one profile and week, in this order, each step safe to repeat:

1. Rank the formats that have measured videos in the week (`analytics/ranking.py`).
2. Apply the rule: the bottom normal format is behind when its score is under `RANKING_BEHIND_RATIO` of the leader's and it has `RANKING_MIN_POSTS` posts; after `RANKING_WEEKS_BEHIND` weeks in a row it is retired. A test format that ranks first becomes a normal format when there is room.
3. When a format was retired, ask the format research agent for a replacement; otherwise, every `TEST_FORMAT_EVERY_DAYS`, for a test format. The proposal is built (`build_format`) and waits for the owner's approval.
4. The analytics agent writes the summary and adds hooks. Rankings and decisions are stored in `weekly_report` before any agent runs.

## Deployment

`infra/` holds one image for the API and the worker (Python, Node, ffmpeg, Chrome's libraries), one for the dashboard, and a compose file with Caddy in front for HTTPS. See `infra/README.md`.

## Configuration

All in environment variables, read only by `settings.py`. Names are listed in `.env.example`.
