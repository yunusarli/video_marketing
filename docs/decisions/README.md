# Architecture decisions

One record per durable architectural choice. Create new ones with `/adr`, from `TEMPLATE.md`.

- **accepted**: binding. Follow it, or raise the conflict with the owner.
- **proposed**: a recommendation waiting for the owner. Context only.
- **superseded by ADR-NNNN**: history. Follow the newer record.

| ADR | Decision | Status |
| --- | --- | --- |
| [0001](0001-use-decision-records.md) | Record architecture decisions as ADRs | accepted |
| [0002](0002-monorepo-and-stack.md) | Monorepo with FastAPI, Next.js, PostgreSQL and GCP | accepted |
| [0003](0003-developer-tooling.md) | Developer tooling | accepted |
| [0004](0004-code-rendered-video-templates.md) | Code-rendered video with one Remotion template per format | accepted |
| [0005](0005-claude-agent-sdk.md) | Agents run on the Claude Agent SDK | accepted |
| [0006](0006-project-profile-format-hierarchy.md) | Project → Profile → Format hierarchy with isolated profiles | accepted |
| [0007](0007-single-vm-postgres-queue.md) | Single GCP VM with a PostgreSQL-backed job queue | accepted |
| [0008](0008-publish-through-upload-post.md) | Publish and collect metrics through upload-post | accepted |
| [0009](0009-autonomy-and-review.md) | Autonomous publishing with a gate on new formats and an automated review | accepted |
| [0010](0010-relative-format-ranking.md) | Formats are judged by relative ranking on platform metrics | accepted |
| [0011](0011-research-evidence.md) | Research uses web search, scraping and video understanding | accepted |
| [0012](0012-sync-database-and-custom-queue.md) | Synchronous SQLAlchemy and a small custom job queue | accepted |
| [0013](0013-agent-runner-boundary.md) | Agents sit behind an AgentRunner boundary and return results through tools | accepted |
| [0014](0014-template-workspace-and-versions.md) | Templates live in profile workspaces as versioned folders | accepted |
| [0015](0015-research-services.md) | Apify for scraping, yt-dlp for downloads, ElevenLabs for transcripts | accepted |
| [0016](0016-youtube-and-direct-upload.md) | YouTube Shorts as a third platform; local files are uploaded directly | accepted |
| [0017](0017-repository-checkout.md) | Agents read the app's repository from a read-only checkout | accepted |
