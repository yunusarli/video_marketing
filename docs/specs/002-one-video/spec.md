# Spec 002: One video by hand

- **Status:** approved
- **Plan:** `plan.md` sections 8 (step 2), 4.2–4.4, 5
- **Decisions:** ADR 0004, 0006, 0008, 0009, 0014

Written during the overnight build on the owner's instruction to build every feature without further questions. It was not interviewed; it follows `plan.md` and the accepted decisions.

## Goal

For one profile and one format, the owner can build a template in chat with the video agent, produce a video (script, ElevenLabs voice, Remotion render, automated review) and publish it through upload-post with a button.

## Non-goals

- Scheduling and unattended daily production (spec 003).
- Research agents that propose formats and hooks (spec 004). Here formats and hooks are entered by hand.
- AI image generation and music, which are undecided.

## Behavior

- **Profiles.** Add a profile to a project by upload-post username, country (time zone) and posts per day. The username is checked against upload-post.
- **Formats and hooks.** Create a format on a profile by hand (name, description, call-to-action style). Add hooks by hand.
- **Video kit.** `packages/video-templates` provides shared Remotion components (captions timed to words, safe area, screenshot frame, simple character with a mouth driven by the voiceover, end card) and a starter template.
- **Render script.** A Node script renders a template folder with a props file to an MP4, or a single frame to a PNG.
- **Template workspace.** Each format gets a template folder seeded from the starter. The video agent edits it in chat, can render previews, and saves numbered versions.
- **Speech.** ElevenLabs returns audio and character timings, which become word timings, caption groups and mouth shapes.
- **Production.** "Produce a video" runs: script from the video agent → voice → copy template version → optional variation → render → review.
- **Review.** Technical checks with ffprobe, then a reviewer agent that looks at extracted frames. Problems go back to the video agent, which fixes or regenerates. Two failed attempts mark the video failed.
- **Publish.** A button uploads the file to storage and sends it to upload-post for both platforms, with the caption and the AI-content flag when generated images were used.
- **Web.** Profile page, format page (hooks, template samples, video agent chat, videos with player and status), produce and publish buttons.

## Acceptance criteria

- [ ] A profile is created only when upload-post knows the username; otherwise a clear error.
- [ ] Character timings are converted to word timings, caption groups and mouth shapes, including punctuation and repeated spaces.
- [ ] The render script produces an MP4 of 1080×1920 with an audio track from the starter template and a props file (a real render, in a slow test).
- [ ] A new format gets a template folder; saving a version freezes a copy and records it; a video records the version it used.
- [ ] Producing a video with fakes for Claude, ElevenLabs and the renderer walks through every status and ends as `reviewed`.
- [ ] A review that fails sends its problems to the video agent; a second failure marks the video `failed` and raises a notification.
- [ ] Technical checks reject a video with the wrong size, no audio, or a duration far from the voiceover.
- [ ] Publishing sends the profile username, both platforms, the caption and a URL to upload-post, stores the request ID, and does not send twice when retried.
- [ ] The video agent can only write inside its format folder.

## Edge cases

- ElevenLabs returns 401, 402 or 429: the video fails with that reason (429 is retried first).
- The render fails: the error text goes back to the video agent once, then the video fails.
- upload-post rejects the upload: the video stays `reviewed` and the error is shown.

## Open questions

- None.
