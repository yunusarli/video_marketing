# Marketing Video Platform

> Status: draft v3, confirmed by the owner on 2026-12-05. Built from the original Turkish notes (`plan.tr.md`).

## 1. Goal

Bring outside customers to the apps we publish on Google Play and the App Store, by automatically producing and publishing TikTok, Instagram Reels and YouTube Shorts videos for each app.

The platform researches what works in each app's niche, produces code-rendered videos in formats chosen from that research, publishes them daily on connected accounts, and every week measures the results, drops the formats that lose and tests new ones.

### Scope

- Internal tool with a single owner. No sign-up, billing or usage limits.
- The data model is still shaped like a SaaS (a workspace owns projects), so it can open up later without a rebuild.
- Expected scale: about 3 apps × 3 profiles × 1–2 posts a day, so roughly 270–540 videos a month across 9 profiles.
- English only.
- Cost is kept to a minimum: the owner's Claude subscription, the owner's ElevenLabs subscription, and free or near-free services for everything else.

## 2. Core concepts

| Term | Meaning |
| --- | --- |
| **Project** | One app (for example "Amora AI dating"). The root of everything. |
| **Profile** | One upload-post user profile: its connected TikTok, Instagram and YouTube accounts, or any of them. A project has many profiles. |
| **Format** | The shape a video takes: educational, ad-style, story and so on. A profile runs several formats in parallel. |
| **Hook** | The opening line or moment of a video. A format has many hooks. |
| **Template** | The rendering code for one format on one profile, written by the video agent. |
| **Video** | One rendered file, produced from a template plus fresh content. |

**Hierarchy:** Project → Profile → Format → Hooks, Template, Videos.

### What lives where

| Level | Contents |
| --- | --- |
| Project | App info and brand (logo, colors, store listings), competitor research, app assets such as screenshots, a read-only copy of the app's repository |
| Profile | Format research, posting schedule and country, analytics, weekly learnings, generated assets |
| Format | Its chat, hook list, rendering template, call-to-action style, videos and their results |

### Rules

- Each profile has its own private space. Assets, texts, templates and chats are profile-specific.
- App assets such as screenshots are uploaded once per project and shared by all its profiles.
- A project can name its app's GitHub repository. The platform keeps a read-only copy that every agent of the project can read, and copy files from.
- A profile starts with few formats: at most two live formats plus one test format.
- There is no shared format catalog. To stop profiles converging on the same formats, each profile's format agent can read a list of the formats other profiles in the project are running or have tried.
- Every chat about a format is profile-specific, not app-specific.

## 3. Agents

Each agent has its own chat with the owner and saves its findings in a structured form, separate from the other agents' findings.

| Level | Agent | Job |
| --- | --- | --- |
| Project | **Intake** | Turns the free-text app description, website and store listings into a structured project profile (brand, colors, features, audience) |
| Project | **Competitor research** | Finds competing apps and their TikTok and Instagram accounts, then scrapes and analyzes their top videos |
| Profile | **Format research** | Researches formats for this profile, proposes them, and hands an agreed format to the video agent |
| Format | **Hook research** | Researches and maintains the hook list for one format |
| Format | **Video** | Writes the rendering template, fine-tunes it with the owner, then generates and publishes the daily videos |
| Profile | **Analytics** | Runs every Sunday, ranks the formats, proposes replacements and new ideas |

Audience research is not a separate agent. It is part of what the intake and competitor agents produce.

**Research evidence.** The research agents use three layers:

1. Web search, for articles and trend reports.
2. A scraping service (for example Apify) that pulls real videos from competitor accounts and hashtags, with view counts, captions and transcripts.
3. Video understanding: the agents download the top videos and analyze the footage itself (pacing, on-screen text, cuts, structure). This is done by extracting frames with FFmpeg and reading them together with the transcript.

The owner can also paste links to videos or accounts into any research chat.

## 4. How it works, end to end

### 4.1 Create a project

1. The owner creates a project on the website and provides the app's details: category, website link, Google Play and App Store links, and anything else as free text.
2. The intake agent reads the website and store listings, and structures everything into a project profile. The owner can correct it in chat.
3. The owner uploads app screenshots and can add the app's GitHub repository, which the agents read to learn what the app does.
4. The competitor research agent starts in the background. Its findings are shown by category, and the owner can chat with it to deepen or steer the research.

### 4.2 Set up a profile

1. The owner creates the TikTok, Instagram and YouTube accounts by hand, sets the bio link to the app, and connects them to a profile in upload-post. A profile posts to the accounts that are connected.
2. In the platform, the owner adds that profile to the project by entering its upload-post username, and sets its country and posts per day. The username is the key upload-post uses to tell profiles apart, and it is what our platform passes on every publishing and analytics call. Creating profiles and connecting accounts is done by hand in upload-post, not by our code.
3. The format research agent researches formats for this profile, using the project's competitor research and the list of formats other profiles already use. It proposes candidates with real example videos.
4. The owner discusses them in chat. Each agreed format is handed over to a hook research agent and a video agent.

### 4.3 Build and approve a format

1. The hook research agent builds the first hook list for the format.
2. The video agent writes the rendering template, has a music bed and a few sound effects made for the format, and produces sample videos. It is told in its chat how each sample it ordered did in review. After a failed one it fixes the template and orders another on its own, at most twice in a row, then reports to the owner.
3. The owner watches the samples and fine-tunes them in chat with the video agent (layout, pacing, voice, captions, call to action).
4. When the owner approves, the format goes live on the profile.

### 4.4 Daily production

For every scheduled post, the video agent runs this pipeline:

1. **Pick** a hook and an idea, avoiding recent repeats and favoring what the analytics say works.
2. **Write** the script, the on-screen text, the caption and the hashtags.
3. **Voice** the script with ElevenLabs, keeping the word timings for captions and lip sync.
4. **Gather assets:** app screenshots, visuals drawn in code, and only when needed, AI-generated images.
5. **Vary** the template with small code changes, within limits.
6. **Render** with Remotion and encode with FFmpeg.
7. **Review** the result automatically. Problems go back to the video agent, which fixes or regenerates (section 5.3).
8. **Publish** through upload-post to both accounts at the scheduled time.
9. **Record** the post so its metrics can be collected later.

Videos are generated a few hours ahead of their slot, so a retry still fits before posting time. Posting times follow the profile's country.

### 4.5 Weekly loop

Every Sunday the analytics agent runs for each profile:

1. Pulls the metrics for the profile's videos.
2. Ranks the formats against each other on views per video and watch-through.
3. Marks the bottom format for replacement only if it has enough posts to judge (around 10) and has been clearly behind for 2 weeks in a row. The exact numbers will be tuned.
4. Ranks the hooks inside each format the same way, and feeds new ideas and hooks to the video agent. These go into production without approval.
5. When a format is replaced, the format research agent proposes a new one, the video agent builds its template and renders a few samples, and the format waits for a one-click approval on the dashboard. The other formats keep posting meanwhile.
6. When no format is marked for replacement, a new test format is added every 2 weeks, through the same approval gate.
7. Compares call-to-action styles, using profile visits as the closest available signal to installs.
8. Writes a weekly report per profile: what worked, what did not, what changed.

**Autonomy rule:** daily videos in approved formats, new hooks and new ideas publish on their own. A new format always needs the owner's approval.

## 5. Video production

### 5.1 Rendering

- Videos are code-rendered. The video agent writes the code, the way Claude Code would.
- **Template plus variation:** one template per format per profile, written during the fine-tune chat. Daily runs feed new content into it, and the agent may make small code variations per video.
- Templates are versioned. Each video records the template version it was rendered with, so a bad variation can be traced and rolled back.
- Output is vertical 9:16 video suitable for TikTok, Reels and Shorts.
- **Skills:** each agent works from craft knowledge kept in the repository: script writing, hooks, format research, motion design, Remotion, sound design and a quality bar. The skills are written for this platform from public ones that were read line by line; none is installed or fetched as it is.

### 5.2 Assets

| Asset | Source |
| --- | --- |
| Visuals | Code first. AI-generated images only when Claude cannot achieve the same result in code |
| Voiceover | ElevenLabs |
| App screenshots | Uploaded per project, shared across profiles |
| App images from the repository | Copied by an agent from the project's repository copy into its own folder |
| Lip sync | Basic and code-driven: mouth shapes timed to the voiceover. No talking avatars for now |
| Music and sound effects | Generated by ElevenLabs once per format, from the video agent's description; kept in the format's template and reused in every video |

### 5.3 Automated review before posting

After rendering, a reviewer step extracts frames and checks:

- Text is readable and inside the safe area, with nothing cut off or overlapping.
- No blank or broken frames.
- The video is not lifeless: the first frame shows the promise, something changes on screen as the script moves on, and it is more than text cards over a background.
- Audio is present and the right length.
- The app name and call to action are correct.
- Nothing off-brand or risky in the script.

When the reviewer catches something, it reports the specific problems back to the format's video agent, in that agent's own chat, with the affected frames. The agent that built the template answers with everything it already knows about it, and the owner can read the exchange there. The video agent then decides between two responses:

- **Fix:** correct the issue in the format's template and render the same script and voiceover again, for example when text overflows or a caption covers a screenshot. The fix is saved as a new template version, so it holds for later videos too.
- **Regenerate:** discard the video and produce a new one, when the problem is in the idea or script itself.

The new result goes through the review again. After two failed attempts the slot is skipped and flagged on the dashboard, in line with the retry-then-skip rule. The rejected video stays watchable on the dashboard, next to the review's findings; it cannot be published.

Videos that use AI-generated images get the platform's AI-content label set automatically (section 6.4).

### 5.4 Call to action

The path to an install is: watch, visit the profile, tap the bio link. The call-to-action style is part of each format's definition: the app woven into the content, named in the caption, or a full end card with "link in bio".

### 5.5 Failures

- A failed step is retried a couple of times.
- If the video still fails, that slot is skipped and the next scheduled post goes ahead. A profile never gets stuck on one failure.
- Every failure appears on the dashboard.

## 6. Architecture

### 6.1 Stack

| Part | Choice |
| --- | --- |
| Backend | Python with FastAPI |
| Frontend | Next.js |
| Database | The owner's existing PostgreSQL instance |
| Cloud | GCP |
| File storage | Google Cloud Storage buckets (assets, rendered videos) |
| Agents | Claude Agent SDK (Python) |
| Rendering | Remotion for templates, FFmpeg for encoding and frame extraction |
| Voice | ElevenLabs |
| Publishing | upload-post |
| Scraping | A scraping service such as Apify |
| Jobs | A job queue for daily posts and the Sunday loop |

Nothing is reused from existing repositories.

Secrets live in a `.env` file at the repository root, which is never committed. Present so far: `UPLOAD_POST_API_KEY` and `ELEVENLABS_API_KEY`.

### 6.2 Runtime layout

- **One GCP virtual machine** runs the backend, the frontend, the job workers, the agents and the renders. At this scale a single machine is enough.
- **Job queue stored in PostgreSQL**, so there is no extra service such as Redis to run and pay for.
- **A workspace folder per profile** on the machine's disk, holding one Remotion project per format. The agents work inside this folder, which is what keeps profiles isolated.
- **Agents save findings through tools**, not free text: each agent gets tools such as "save finding" or "save hook" that write structured rows to the database. This is what keeps research categorized and separated per agent.
- **Chats are persistent sessions**, one per agent per scope (project, profile or format), so the owner can return to any conversation.
- **Jobs run in parallel across profiles**, with a cap on simultaneous renders so the machine is not overloaded.

### 6.3 Claude billing

- The agents run on the owner's personal Claude subscription, using a token from `claude setup-token` (`CLAUDE_CODE_OAUTH_TOKEN`).
- The auth method is a config switch, so an API key can be dropped in later.
- The system checks the token and raises a dashboard alert when it expires, since an expired login would otherwise stop the daily posts silently.

### 6.4 upload-post integration

- **Profiles:** the owner creates each profile and connects its accounts by hand in upload-post, then enters the profile's username in our platform. Our code never creates profiles or connects accounts. It only reads the profile through the API, to check that the username exists when it is entered and to raise a dashboard notice when an account needs to be reconnected.
- **Publishing:** one upload call per video, naming the profile and the platforms. The video can be passed as a public URL or as the file itself: a rendered file in the bucket is handed over as a signed link, and a file on the machine's own disk is uploaded directly. Instagram posts are Reels by default. A YouTube post gets its title from the first line of the caption. Hashtags go inside the caption.
- **Scheduling:** the upload call accepts a future date and a time zone, and scheduled posts can be listed, edited and cancelled. The platform can therefore hand a finished video to upload-post with its slot time and does not need to hold it until the minute of posting.
- **AI-content label:** set on every platform through one flag (`is_ai_generated`).
- **Per-post metrics, TikTok:** views, likes, comments, shares, reach, new followers, profile views, completion rate, average watch time and a retention curve.
- **Per-post metrics, Instagram:** views, reach, likes, comments, shares, saves, and when Meta reports them, profile activity and Reels skip rate.
- **Per-post metrics, YouTube:** views, likes and comments.
- **Collecting metrics:** each upload returns a request ID, and the platform's own post ID follows shortly after. Both are stored per post, and the platform queries each post's metrics itself on a schedule.

**Ranking metrics:** formats are ranked on views per video on every platform the profile posts to, plus completion rate on TikTok and skip rate on Instagram where available. The call-to-action comparison uses TikTok's per-post profile views and Instagram's profile activity.

### 6.5 Data model

| Table | Holds |
| --- | --- |
| `workspace`, `user` | The owner. Present for the SaaS-shaped model |
| `project` | App info and the structured profile from intake |
| `project_asset` | Screenshots, logo and other shared app assets |
| `finding` | Research findings, tagged by agent, category and scope |
| `profile` | upload-post profile, country, posts per day, schedule |
| `format` | Definition, status (candidate, awaiting approval, live, retired), call-to-action style |
| `hook` | Hook text, source, status and performance |
| `template_version` | Versions of a format's rendering code |
| `video` | Script, caption, assets used, template version, review result, file location |
| `post` | Platform, post ID, scheduled and published times |
| `metric_snapshot` | Views, watch-through, likes, shares, comments, profile visits over time |
| `weekly_report` | The Sunday analysis and the decisions it made |
| `agent_session`, `message` | Chats |
| `job` | Queue entries and their status |
| `notification` | Dashboard notices |

## 7. Website

- **Projects:** list, create, edit app info, upload screenshots.
- **Project page:** the structured app profile, competitor findings by category, the intake and competitor chats, the list of profiles.
- **Profile page:** formats and their status, posting schedule, format research chat, weekly reports.
- **Format page:** hooks, template samples, the video agent chat, videos and their metrics.
- **Approvals:** new formats waiting, with their sample videos and an approve or reject button.
- **Notifications:** failures, skipped posts, token expiry, approvals waiting. The dashboard is the only notification channel for now.
- **Login:** a single owner account.

## 8. Build order

The video pipeline is the riskiest part, so it comes early.

1. **Foundation.** Repository, database schema, login, projects, the chat interface, and the intake agent.
2. **One video by hand.** One profile and one format: the video agent writes a template in chat, renders a video with ElevenLabs voiceover, the automated review runs, and the video is published through upload-post with a button.
3. **Daily automation.** The job queue, scheduling by country, retry then skip, and dashboard notifications.
4. **Research.** Scraping, video understanding, and the competitor, format and hook research agents.
5. **Weekly loop.** Metric collection, the Sunday analytics agent, format replacement and the approval gate.

## 9. To decide later

- Stock footage: whether to use it, and from which fully free source.
- Backups of the workspace folders.
- Notification channels beyond the dashboard (email, Telegram, Slack).
- Which image generation service to use for the cases code cannot cover.
- Exact numbers for the underperformance rule.
- How posting slots are split between the live formats and the test format.
