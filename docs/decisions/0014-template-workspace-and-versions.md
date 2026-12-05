---
status: accepted
date: 2026-12-06
---

# ADR-0014: Templates live in profile workspaces as versioned folders

## Context

The video agent writes rendering code per format per profile (ADR-0004). That code is data produced at runtime, not part of this repository, and a video must be traceable to the code that rendered it.

Decided during the overnight build, under the owner's instruction to build without further questions. Open to review.

## Options considered

- Templates inside the repository
- A git repository per workspace
- Plain folders with frozen numbered copies

## Decision

Each format has a `template/` folder in its profile workspace, seeded from the starter template. Saving a version copies it to `versions/v<N>/` and records a `template_version` row with a content hash. A video is rendered from its own copy of a version, where the agent may make a small variation. Templates import shared components from the `@vmp/video-kit` package, and the render script resolves that package and Remotion from `packages/video-templates` wherever the template folder is.

## Consequences

- Rolling back is setting the format's current version to an earlier number.
- Improvements to the shared kit reach every template without touching them.
- Workspaces are runtime data: stored on the VM's disk, backed up to the bucket, never committed.
