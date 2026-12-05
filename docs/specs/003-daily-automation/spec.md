# Spec 003: Daily automation

- **Status:** approved
- **Plan:** `plan.md` sections 8 (step 3), 4.4, 5.5
- **Decisions:** ADR 0007, 0008, 0009

Written during the overnight build on the owner's instruction to build every feature without further questions. It was not interviewed; it follows `plan.md` and the accepted decisions.

## Goal

Live formats post on their own every day at the profile's local times, with retry then skip, and everything that needs attention shows on the dashboard.

## Non-goals

- The weekly analysis (spec 005).
- Notification channels other than the dashboard.

## Behavior

- **Slots.** Each profile has posting times in its own time zone, derived from posts per day and editable.
- **Rotation.** Each slot is given to one of the profile's live formats in turn; the test format gets a share of slots (default one in four, configurable per profile).
- **Scheduler.** A recurring tick enqueues production for each slot a few hours ahead, exactly once per slot.
- **Production job.** Runs the pipeline from spec 002 and hands the video to upload-post with the slot's scheduled time.
- **Retry then skip.** A failed slot is retried; after the limit the slot is skipped, a notification is raised, and later slots are unaffected.
- **Status.** After handing over, the job polls upload-post until the post is published, and stores the platform post IDs.
- **Health.** A recurring check verifies the Claude token and the upload-post accounts, and raises a notification on failure or when an account needs reconnecting.
- **Pause.** A profile or a format can be paused and resumed.
- **Web.** Schedule view per profile, notifications list with read state, pause and resume.

## Acceptance criteria

- [ ] Slot times are computed in the profile's time zone, including across daylight-saving changes.
- [ ] Running the tick twice enqueues each slot once.
- [ ] Slots rotate across live formats, and the test format receives its configured share.
- [ ] A production failure is retried, then the slot is skipped with a notification, and the next slot still runs.
- [ ] A produced video is sent to upload-post with the slot time and time zone, and its status moves to `scheduled` then `published` with post IDs stored.
- [ ] A paused profile or format gets no new jobs.
- [ ] The health check raises one notification per problem, not one per run.

## Edge cases

- The worker was down across a slot: slots already in the past are skipped, not posted late in a burst.
- No live format on a profile: no jobs, no error.
- The pipeline finishes after the slot time: publish immediately.

## Open questions

- None.
