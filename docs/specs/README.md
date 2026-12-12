# Specs

One spec per feature, in `NNN-short-name/spec.md`, written with `/spec` and built with `/implement`. Multi-session work also has a `tasks.md` checklist in the same folder. Bug fixes and small changes do not need a spec.

Status values: `not written`, `draft`, `approved`, `in progress`, `done`.

The specs below follow the build order in `plan.md` section 8.

| Spec | Scope | Status |
| --- | --- | --- |
| [001 Foundation](001-foundation/spec.md) | Monorepo scaffolding and tooling, database schema, login, projects, the chat interface, the intake agent | done |
| [002 One video by hand](002-one-video/spec.md) | One profile and one format: template written in chat, render, ElevenLabs voiceover, automated review, publish through upload-post with a button | done |
| [003 Daily automation](003-daily-automation/spec.md) | Job queue, scheduling by country, retry then skip, dashboard notifications | done |
| [004 Research](004-research/spec.md) | Scraping, video understanding, and the competitor, format and hook research agents | done |
| [005 Weekly loop](005-weekly-loop/spec.md) | Metric collection, the Sunday analytics agent, format replacement, the approval gate | done |
| [006 YouTube and direct upload](006-youtube-and-direct-upload/spec.md) | YouTube Shorts as a third platform; videos in local storage are uploaded as files | done |
| [007 Repository checkout](007-repository-checkout/spec.md) | A read-only copy of the app's GitHub repository in each project, readable by every agent | done |
| [008 Skills and sound](008-skills-and-sound/spec.md) | Craft skills for the agents, kept in this repository; a music bed and sound effects per format; a review that fails lifeless videos | done |

A build step can be split into several specs when it is written, if it is too large for one.
