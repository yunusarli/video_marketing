# Spec 001: Foundation

- **Status:** approved
- **Plan:** `plan.md` sections 8 (step 1), 4.1, 6, 7
- **Decisions:** ADR 0002, 0003, 0005, 0006, 0007, 0012, 0013

Written during the overnight build on the owner's instruction to build every feature without further questions. It was not interviewed; it follows `plan.md` and the accepted decisions.

## Goal

The monorepo exists and `just check` passes. The owner can log in, create a project, upload screenshots, and chat with the intake agent, which turns the app's description into a structured project profile.

## Non-goals

- Profiles, formats, videos and publishing (specs 002–005).
- Deployment to the VM beyond the files in `infra/`.
- Sign-up, password reset, more than one user.

## Behavior

- **Tooling.** `just setup`, `dev`, `check`, `test`, `lint`, `typecheck` work from the root on Windows and Linux. A compose file runs PostgreSQL for development and tests.
- **Settings.** One module reads the environment. A missing optional key disables its feature with a clear message; it does not crash the app.
- **Login.** One owner account from `OWNER_EMAIL` and `OWNER_PASSWORD`. A session cookie guards every API route except login and health.
- **Projects.** Create, list, read, update. A project stores the app's name, category, website, store links, free-text notes and the structured profile.
- **Assets.** Upload, list, delete screenshots and logos per project. Files go through the storage module (local folder in development, GCS bucket in production).
- **Job queue.** Jobs are stored in PostgreSQL and claimed with `SKIP LOCKED`, with retries, delayed runs and a dedupe key. A worker process runs handlers.
- **Agents.** `AgentRunner` wraps the Claude Agent SDK. Chats are persisted and resumed. The API streams replies as server-sent events.
- **Intake agent.** Reads the website and store pages, saves the structured profile through a tool, and answers follow-up corrections in chat.
- **Notifications.** A table and API for dashboard notices, used by later specs.
- **Web.** Login page, project list, project page (profile, assets, intake chat), notifications.

## Acceptance criteria

- [ ] `just check` runs format, lint, type check and tests for API and web, and passes.
- [ ] Logging in with the right password sets a session; a wrong password is refused; protected routes return 401 without a session.
- [ ] A project can be created, listed, read and updated through the API, and belongs to the owner's workspace.
- [ ] An uploaded screenshot is stored, listed with a URL, and removed from storage when deleted.
- [ ] A job enqueued twice with the same dedupe key runs once. A failing job is retried up to its limit, then marked failed. Two workers never run the same job.
- [ ] Sending a chat message stores it, runs the agent, streams events, stores the reply, and a later message resumes the same SDK session.
- [ ] When the intake agent calls `save_project_profile`, the project's structured profile is updated.
- [ ] An agent failure (auth, rate limit, crash) is reported in the chat stream and stored as a notification; it does not crash the API.
- [ ] Tests use a real PostgreSQL database and a fake `AgentRunner`.

## Edge cases

- The SDK session no longer exists: start a new session and say so in the chat.
- Upload of a non-image or oversized file: refused with a clear error.
- The Claude token is missing: chat returns a clear error and a notification is raised.

## Open questions

- None.
