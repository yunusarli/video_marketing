# Spec 005: Weekly loop

- **Status:** approved
- **Plan:** `plan.md` sections 8 (step 5), 4.5
- **Decisions:** ADR 0009, 0010

Written during the overnight build on the owner's instruction to build every feature without further questions. It was not interviewed; it follows `plan.md` and the accepted decisions.

## Goal

Every Sunday each profile's results are measured, formats and hooks are ranked, new ideas go into production, and a losing format is replaced through the approval gate.

## Non-goals

- Install tracking.
- Tuning the rule's numbers from real data; they are settings with defaults.

## Behavior

- **Metrics.** A recurring job fetches each recent post's metrics from upload-post and stores snapshots.
- **Ranking.** Formats on a profile are scored on views per video, plus completion rate on TikTok and skip rate on Instagram where present. Hooks inside a format are ranked the same way.
- **Replacement rule.** The bottom format is marked for replacement only with at least the minimum number of posts and after being clearly behind for two consecutive weeks.
- **Sunday job.** Per profile: ranking, the rule, then the analytics agent writes the weekly report and adds hooks and ideas, which go into production without approval.
- **Replacement.** A marked format is retired; the format agent proposes a replacement, which is built and waits for approval (spec 004). Other formats keep posting.
- **Test formats.** When nothing is marked for replacement and two weeks have passed since the last test, a new test format is proposed and built. A test format that ranks first becomes a normal live format.
- **Call to action.** The report compares call-to-action styles using profile views and profile activity.
- **Web.** Weekly reports per profile, metrics per format, hook and video.

## Acceptance criteria

- [ ] Metric snapshots are stored per post and platform, and the latest values are used for ranking.
- [ ] Ranking orders formats correctly when a metric is missing on one platform.
- [ ] The rule does not mark a format with too few posts, or one that was behind for only one week, and does mark one behind for two weeks with enough posts.
- [ ] The Sunday job stores a weekly report with rankings and decisions.
- [ ] Hooks saved by the analytics agent become available to production without approval.
- [ ] A marked format is retired and a replacement build is started; nothing new posts until approved.
- [ ] With no format marked and two weeks since the last test, a test format build is started; otherwise not.
- [ ] Running the Sunday job twice for the same week does not duplicate the report or the decisions.

## Edge cases

- A profile with one format: nothing to rank against, no replacement.
- No metrics yet: the report says so and makes no decision.
- upload-post returns no data for a post: keep the previous snapshot.

## Open questions

- None.
