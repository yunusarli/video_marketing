---
status: accepted
date: 2026-12-06
---

# ADR-0017: Agents read the app's repository from a read-only checkout

## Context

The agents knew an app only from its website, its store listings, the owner's notes and uploaded screenshots. The app's own repository holds far more: what it does, its wording, its screens and its images. The owner wants every agent to have it. All app repositories are private and belong to one GitHub account.

## Options considered

- A GitHub connector that gives the agents GitHub tools
- A read-only checkout of the repository in the project's folder, read with the agents' file tools

## Decision

Each project may name one GitHub repository and branch. The platform keeps a shallow checkout of it in the project's folder, refreshed daily and on request, through one git client module and one read-only token (`GITHUB_TOKEN`). Every agent of the project may read the whole checkout with its file tools; none may change it. An agent that wants to use a file copies it into its own folder first.

## Consequences

- The agents get no GitHub tools, and the token never reaches them or the checkout.
- The checkout belongs to the project and is shared by its profiles, like uploaded assets (ADR-0006). No agent reads another project's checkout.
- Whatever is committed to a repository is sent to Claude when an agent reads it. Secrets stay out of the repositories.
- The agents see the state of the last fetch, at most a day old unless the owner fetches again.
- The checkout is runtime data in the workspace (ADR-0014): it can always be fetched again and needs no backup.
- GitHub is a new external boundary. Tests replace it with a local repository.
