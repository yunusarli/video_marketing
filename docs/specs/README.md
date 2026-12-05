# Specs

One spec per feature, in `NNN-short-name/spec.md`, written with `/spec` and built with `/implement`. Multi-session work also has a `tasks.md` checklist in the same folder. Bug fixes and small changes do not need a spec.

Status values: `not written`, `draft`, `approved`, `in progress`, `done`.

The specs below follow the build order in `plan.md` section 8.

| Spec | Scope | Status |
| --- | --- | --- |
| 001 Foundation | Monorepo scaffolding and tooling, database schema, login, projects, the chat interface, the intake agent | not written |
| 002 One video by hand | One profile and one format: template written in chat, render, ElevenLabs voiceover, automated review, publish through upload-post with a button | not written |
| 003 Daily automation | Job queue, scheduling by country, retry then skip, dashboard notifications | not written |
| 004 Research | Scraping, video understanding, and the competitor, format and hook research agents | not written |
| 005 Weekly loop | Metric collection, the Sunday analytics agent, format replacement, the approval gate | not written |

A build step can be split into several specs when it is written, if it is too large for one.
