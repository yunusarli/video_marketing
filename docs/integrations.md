# External services: reference notes

Facts taken from each service's documentation on 2026-12-05, kept here so the code and later sessions do not have to look them up again. Check the live docs before relying on a detail marked "unconfirmed".

## Claude Agent SDK (Python)

- Package `claude-agent-sdk` (import `claude_agent_sdk`), Python 3.10+. The wheel bundles the Claude Code binary.
- `query(prompt=..., options=ClaudeAgentOptions(...))` yields messages. `ClaudeSDKClient` is for several turns in one process.
- Messages: `SystemMessage` (init, `data["session_id"]`), `AssistantMessage` (`content` blocks, `error`), `UserMessage`, `ResultMessage` (`session_id`, `is_error`, `subtype`, `result`, `total_cost_usd`, `usage`), `StreamEvent` (only with `include_partial_messages=True`).
- Blocks: `TextBlock(text)`, `ThinkingBlock`, `ToolUseBlock(id, name, input)`, `ToolResultBlock(tool_use_id, content, is_error)`.
- Options used here: `system_prompt`, `model`, `tools` (list of built-ins; `[]` removes all), `allowed_tools` (auto-approve), `disallowed_tools`, `permission_mode`, `cwd`, `max_turns`, `mcp_servers`, `setting_sources` (pass `[]` so the agent does not load this repository's `CLAUDE.md` or the user's settings), `env`, `resume`, `include_partial_messages`, `max_buffer_size` (raise it when the agent reads images), `hooks`, `can_use_tool`.
- Custom tools: `@tool(name, description, schema)` on `async def handler(args: dict) -> {"content": [{"type": "text", "text": ...}], "is_error": bool}`; `create_sdk_mcp_server(name, version, tools)`; the tool is addressed as `mcp__<server>__<tool>`.
- Sessions: resume with `resume=<session_id>`. Transcripts live under `~/.claude/projects/<encoded cwd>/`.
- Auth: `ANTHROPIC_API_KEY` takes precedence over `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`). Pass through `env` and the process environment.
- Failures: `AssistantMessage.error` in `authentication_failed | billing_error | rate_limit | ...`; `ResultMessage.is_error`; exceptions `CLINotFoundError`, `CLIConnectionError`, `ProcessError`.
- Built-in tool names: `Read`, `Write`, `Edit`, `Bash`, `Glob`, `Grep`, `WebSearch`, `WebFetch`. `Read` on an image file lets the model see it.
- There is no official test fake. Keep the SDK behind `AgentRunner` and test tool handlers as plain async functions.

## ElevenLabs

- `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128`, header `xi-api-key`.
- Body: `text` (required), `model_id` (default `eleven_multilingual_v2`), `voice_settings` (`stability`, `similarity_boost`, `style`, `speed`, `use_speaker_boost`), `seed`.
- Response: `audio_base64`, `alignment` and `normalized_alignment`, each with `characters`, `character_start_times_seconds`, `character_end_times_seconds`.
- Timings are per character. There is no viseme or phoneme output, so mouth shapes are derived from characters in our code.
- Music: `POST /v1/music?output_format=mp3_44100_128`, body `prompt`, `music_length_ms` (3000 to 600000), `model_id` (`music_v2_5`; `music_v1` is removed on 2027-01-31), `force_instrumental`. The response is the audio file itself. Paid plans only.
- Sound effects: `POST /v1/sound-generation?output_format=mp3_44100_128`, body `text`, `duration_seconds` (0.5 to 30, optional), `prompt_influence` (0 to 1). The response is the audio file itself.
- Voices: `GET https://api.elevenlabs.io/v2/voices` → `voices[]` with `voice_id`, `name`, `labels`, `preview_url`.
- Errors: `{"detail": {"type", "code", "message"}}`. 401 `invalid_api_key`, 402 `insufficient_credits`, 429 `rate_limit_exceeded` (back off and retry).

## upload-post

- Base `https://api.upload-post.com`, header `Authorization: Apikey <key>`.
- Publish: `POST /api/upload` (multipart). Fields: `user` (profile username), `platform[]` (`tiktok`, `instagram`), `video` (file or public URL), `title`, `tiktok_title`, `instagram_description`, `scheduled_date` (ISO 8601) with `timezone` (IANA), `async_upload`, `is_ai_generated`, `request_id`. Header `Idempotency-Key` (24 hours). A scheduled upload returns 202 with `job_id`.
- Status: `GET /api/uploadposts/status?request_id=...` → overall and per-platform status, and `platforms.<platform>.platform_post_id`.
- Scheduled posts: `GET /api/uploadposts/schedule`, `DELETE /api/uploadposts/schedule/{job_id}`.
- Profiles: `GET /api/uploadposts/users/{username}` → `social_accounts` per platform with `reauth_required`.
- Post metrics: `GET /api/uploadposts/post-analytics/{request_id}` (optional `platform`).
  - TikTok: `views`, `likes`, `comments`, `shares`, `reach`, `new_followers`, `profile_views`, `full_video_watched_rate`, `average_time_watched`.
  - Instagram: `views`, `reach`, `likes`, `comments`, `shares`, `saves`, sometimes `profile_activity`, `reels_skip_rate`.
- Hashtags go inside the caption.

## Remotion

- Remotion 4. Packages: `remotion`, `@remotion/bundler`, `@remotion/renderer`, `@remotion/cli`.
- Render from a Node script: `bundle({entryPoint, webpackOverride, publicDir, rootDir})` → `serveUrl`; `selectComposition({serveUrl, id, inputProps})`; `renderMedia({composition, serveUrl, codec: 'h264', outputLocation, inputProps})`; `renderStill({composition, serveUrl, output, frame, inputProps})`.
- `ensureBrowser()` downloads Chrome Headless Shell into `node_modules/.remotion/` on first use.
- Assets: point `publicDir` at the folder holding the video's files and reference them with `staticFile('audio.mp3')`.
- Audio component: `<Html5Audio>` from `remotion` (the newer `<Audio>` is in `@remotion/media`). Images: `<Img>`.
- Dynamic duration: `calculateMetadata` on the `<Composition>` returns `durationInFrames` from props.
- An entry file outside the package needs a `webpackOverride` that adds the package's `node_modules` to `resolve.modules` and aliases `react`, `react-dom` and `remotion` to a single copy.
- Linux server packages (Ubuntu 24.04): `libnss3 libdbus-1-3 libatk1.0-0 libasound2t64 libxrandr2 libxkbcommon-dev libxfixes3 libxcomposite1 libxdamage1 libgbm-dev libcups2 libcairo2 libpango-1.0-0 libatk-bridge2.0-0`.
- Licence: free for individuals and companies of up to 3 people, including automated rendering.
