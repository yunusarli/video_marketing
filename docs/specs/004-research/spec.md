# Spec 004: Research agents

- **Status:** approved
- **Plan:** `plan.md` sections 8 (step 4), 3, 4.1, 4.2, 4.3
- **Decisions:** ADR 0005, 0006, 0011

Written during the overnight build on the owner's instruction to build every feature without further questions. It was not interviewed; it follows `plan.md` and the accepted decisions.

## Goal

The competitor, format and hook research agents work from real evidence and save categorized findings. A profile can go from empty to an approved format through chat.

## Non-goals

- The weekly analysis (spec 005).

## Behavior

- **Scraping client.** Pulls videos for an account or hashtag on TikTok and Instagram with view counts, captions and video URLs. Without a scraping token the agents fall back to web search and pasted links.
- **Video analysis.** Downloads a video, extracts frames and returns them with the caption and transcript so an agent can look at pacing, on-screen text and structure.
- **Findings.** Stored per agent, category and scope, shown by category, each with its sources.
- **Competitor agent** (project): finds competing apps and accounts, analyzes their top videos, saves findings. Starts in the background when a project's profile is saved.
- **Format research agent** (profile): proposes formats with example videos, knowing which formats the project's other profiles run or have tried. An agreed format is created as a candidate.
- **Hook research agent** (format): builds and maintains the hook list.
- **Build format.** Approving a candidate starts a background job: hook research, template build by the video agent, sample videos. The format then waits for approval and goes live when approved.
- **Limit.** A profile has at most two live formats and one test format.
- **Web.** Findings by category on the project and profile pages, a chat per agent, format proposals with approve and reject, the approvals page with sample videos.

## Acceptance criteria

- [ ] The scraping client returns normalized videos for an account and for a hashtag, and reports a missing token as 'not configured', not as a crash.
- [ ] Video analysis writes evenly spaced frames to the agent's folder and returns their paths with the caption.
- [ ] Findings saved by an agent are listed by category and scope, and one agent's findings are not returned for another scope.
- [ ] The format agent's `list_project_formats` returns other profiles' format names and statuses only.
- [ ] `propose_format` creates a candidate format on that profile.
- [ ] Approving a candidate enqueues the build job, which ends with the format `awaiting_approval` and sample videos attached.
- [ ] Approving samples sets the format `live`; rejecting sets it `rejected` and keeps its record so it is not proposed again.
- [ ] Going live is refused when the profile already has two live formats and one test format.

## Edge cases

- The scraper returns nothing: the agent says so and continues with web search.
- A video cannot be downloaded: the tool returns an error result, the agent continues.
- The build job fails midway: the format returns to `candidate` with a notification.

## Open questions

- None.
