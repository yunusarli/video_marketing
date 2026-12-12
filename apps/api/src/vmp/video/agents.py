"""Agent requests used by production: script, variation, review and fixes.

The script, the variation and the review are one-off runs. A fix is a turn in the format's own
video agent chat, so the agent that built the template answers with its memory. Each returns
its result through a tool that fills a `box` dictionary owned by the caller.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.agents import repo_access, skills
from vmp.agents.roles import HOUSE_RULES, project_brief
from vmp.agents.runner import AgentRequest, ToolError, ToolSpec
from vmp.agents.tools import BOOL, STR, STR_LIST, obj

FILE_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep"]

TEMPLATE_RULES = """
Template rules:
- A template is a folder with `index.tsx` that calls `registerVideo(Component)` exactly once.
- Import building blocks from `@vmp/video-kit` and animation helpers from `remotion`.
  Do not add other dependencies.
- The component receives `VideoProps` and nothing else. It must not fetch, read files or use
  the current date or random numbers (use `random(seed)` from remotion if you need variety).
- Reference files with `staticFile(name)`; the voiceover and images are provided by name
  in the props.
- Output is 1080x1920 at 30 fps. Keep all text and key visuals inside `<SafeArea>`.
- Draw visuals in code. Do not reference images that are not listed in the props.
- The one exception to both rules above: the template's own music and sound files, in its
  `audio/` folder, are imported by the code (`import bed_audio from "./audio/bed.mp3"`).
"""


def format_brief(fmt: m.Format) -> str:
    lines = [f"Format: {fmt.name}", f"Call to action style: {fmt.cta_style}"]
    if fmt.description:
        lines.append(f"Description: {fmt.description}")
    if fmt.definition:
        lines.append("Definition:\n" + json.dumps(fmt.definition, indent=2))
    return "\n".join(lines)


def recent_scripts(db: Session, fmt: m.Format, limit: int = 8) -> list[str]:
    rows = db.scalars(
        select(m.Video)
        .where(m.Video.format_id == fmt.id, m.Video.script != "")
        .order_by(m.Video.created_at.desc())
        .limit(limit)
    )
    return [f"- {v.idea or v.script[:120]}" for v in rows]


def script_request(
    db: Session,
    video: m.Video,
    fmt: m.Format,
    hook: m.Hook | None,
    screenshots: list[m.ProjectAsset],
    box: dict[str, Any],
    feedback: list[str] | None = None,
) -> AgentRequest:
    async def submit_script(args: dict[str, Any]) -> str:
        script = str(args["script"]).strip()
        if len(script) < 20:
            raise ToolError("The script is too short. Write the full voiceover text.")
        if len(script) > 2500:
            raise ToolError("The script is too long. Keep the voiceover under 2500 characters.")
        caption = str(args["caption"]).strip()
        if not caption:
            raise ToolError("The caption is empty.")
        lines = []
        for line in args.get("on_screen_text") or []:
            text = str(line.get("text", "")).strip()
            start = float(line.get("start", 0))
            end = float(line.get("end", 1))
            if not text:
                continue
            if not (0 <= start < end <= 1):
                raise ToolError(
                    "on_screen_text start and end are fractions of the voiceover: "
                    "0 <= start < end <= 1."
                )
            lines.append({"text": text, "start": start, "end": end})
        known = {a.filename for a in screenshots}
        chosen = [name for name in args.get("screenshots") or [] if name in known]
        hashtags = [str(tag).lstrip("#").strip() for tag in args.get("hashtags") or []]
        box["script"] = {
            "idea": str(args.get("idea", "")).strip(),
            "script": script,
            "caption": caption,
            "hashtags": [tag for tag in hashtags if tag][:8],
            "on_screen_text": lines,
            "screenshots": chosen,
            "variant": args.get("variant") if isinstance(args.get("variant"), dict) else {},
        }
        return "Script received."

    recent = recent_scripts(db, fmt)
    shots = "\n".join(f"- {a.filename}: {a.caption or 'no description'}" for a in screenshots)
    hook_text = hook.text if hook else "(none given: write your own opening line)"
    system = f"""You write the script for one short vertical video (TikTok, Instagram Reels,
YouTube Shorts) that markets a mobile app. You work inside a fixed format: stay within it.

{HOUSE_RULES}
What to produce, by calling `submit_script` exactly once:
- `script`: the voiceover, in English, spoken by one voice. 20 to 40 seconds when read aloud
  (roughly 55 to 105 words). It must open with the hook. Write it by your short-video-script
  skill, below.
- `on_screen_text`: optional short lines shown on screen, each with `start` and `end` as
  fractions (0 to 1) of the voiceover. Captions of the spoken words are added automatically,
  so use this only for extra emphasis, at most a few words per line.
- `caption`: the post caption, natural and short, without hashtags.
- `hashtags`: 3 to 5 relevant hashtags, without the # sign.
- `screenshots`: file names of app screenshots to show, chosen from the list below, or empty.
- `idea`: one line describing this video's angle, used to avoid repeating it later.
- `variant`: optional free-form values the format's template understands.

Rules:
- Follow the format's call-to-action style. Never promise results the app cannot deliver, never
  make medical, financial or legal claims, never mention competitors by name, never use
  profanity or sexual content.
- Do not repeat an idea from the recent videos list.

{project_brief(db, video.project_id)}

{format_brief(fmt)}

Hook to open with: {hook_text}

App screenshots available:
{shots or "(none)"}

Recent videos in this format (do not repeat these):
{chr(10).join(recent) or "(none yet)"}
"""
    prompt = "Write the script for the next video and submit it."
    if feedback:
        prompt = (
            "The previous version of this video was rejected in review for these reasons:\n"
            + "\n".join(f"- {p}" for p in feedback)
            + "\nWrite a new script that avoids them, and submit it."
        )
    request = AgentRequest(
        role="scriptwriter",
        prompt=prompt,
        system_prompt=system + skills.for_role("scriptwriter"),
        tools=[
            ToolSpec(
                "submit_script",
                "Submit the script, on-screen text, caption and hashtags for this video.",
                obj(
                    {
                        "idea": STR,
                        "script": STR,
                        "on_screen_text": {
                            "type": "array",
                            "items": obj(
                                {
                                    "text": STR,
                                    "start": {"type": "number"},
                                    "end": {"type": "number"},
                                },
                                ["text", "start", "end"],
                            ),
                        },
                        "caption": STR,
                        "hashtags": STR_LIST,
                        "screenshots": STR_LIST,
                        "variant": {"type": "object"},
                    },
                    ["script", "caption"],
                ),
                submit_script,
            )
        ],
        max_turns=8,
    )
    with_copy = repo_access.attach(db, video.project_id, request)
    if with_copy is not request:
        # Looking into the repository takes turns; the script must still get submitted.
        with_copy = replace(with_copy, max_turns=16)
    return with_copy


def variation_request(db: Session, video: m.Video, fmt: m.Format, folder: Path) -> AgentRequest:
    system = f"""You are the video agent. You own the rendering template of one video format.
For this one video you may make a small variation to its copy of the template, to keep the
account's videos from looking identical.

{TEMPLATE_RULES}
Limits of a variation:
- Small and safe: a different entrance animation, a layout variant, a color accent, timing
  of an element. The format must stay recognisably the same.
- Change only files in this folder. They are a copy; the format's own template is untouched.
- If nothing sensible comes to mind, change nothing. That is a fine outcome.
- Your skills, below, mention tools for previews and for making sound. You do not have them
  in this step: change code only, and leave the sound as it is.
- Make sure the code still compiles: every import must exist in `@vmp/video-kit` or `remotion`.
  The kit's source is in `../KIT.md`, for reference.

{format_brief(fmt)}

This video's idea: {video.idea or "(not set)"}
"""
    request = AgentRequest(
        role="video_variation",
        prompt="Make one small variation to this video's template copy, or leave it as it is. "
        "Then say in one sentence what you changed.",
        system_prompt=system + skills.for_role("video_variation"),
        builtin_tools=FILE_TOOLS,
        cwd=folder / "template",
        allowed_roots=[folder],
        max_turns=20,
    )
    return repo_access.attach(db, video.project_id, request)


def review_request(
    db: Session,
    video: m.Video,
    fmt: m.Format,
    folder: Path,
    frames: list[Path],
    box: dict[str, Any],
) -> AgentRequest:
    async def submit_review(args: dict[str, Any]) -> str:
        problems = [str(p).strip() for p in args.get("problems") or [] if str(p).strip()]
        passed = bool(args["passed"])
        if not passed and not problems:
            raise ToolError("A failed review must list at least one specific problem.")
        box["review"] = {
            "passed": passed and not problems,
            "problems": problems,
            "notes": str(args.get("notes", "")),
        }
        return "Review received."

    listing = "\n".join(f"- {f.relative_to(folder).as_posix()}" for f in frames)
    project = db.get(m.Project, video.project_id)
    app_name = project.name if project else ""
    system = f"""You review a rendered marketing video before it is posted to TikTok,
Instagram and YouTube. Nobody will look at it after you. Look at every frame listed below with
the Read tool, then call `submit_review` exactly once.

Fail the video only for real problems a viewer would notice:
- Text that is cut off, runs off the screen, overlaps other text or an image, or is too small
  or too low-contrast to read.
- Text or key visuals under the platform interface: the top 220 px, the bottom 420 px and
  the right 140 px of the 1080x1920 frame must hold nothing important.
- A blank, broken or obviously unfinished frame, a missing image, a visible error message.
- The app name wrong or misspelled (it is "{app_name}"), or the call to action missing when
  the format requires one.
- Anything off-brand or risky in the script: false promises, medical, financial or legal
  claims, profanity, sexual content, naming competitors.

A video that works but is lifeless fails too: your quality-bar skill, below, says exactly
when (a first frame without a promise, a dead stretch, a slideshow). Apply its checks as
written, no stricter.

Do not fail it for taste. If you would merely have designed it differently, pass it.
For each problem say which frame shows it and what exactly is wrong, so it can be fixed.

{format_brief(fmt)}

Script (voiceover):
{video.script}

Caption: {video.caption}

Frames, in order (the file name gives the time):
{listing}
"""
    request = AgentRequest(
        role="reviewer",
        prompt="Review this video and submit your review.",
        system_prompt=system + skills.for_role("reviewer"),
        builtin_tools=["Read"],
        cwd=folder,
        allowed_roots=[folder],
        tools=[
            ToolSpec(
                "submit_review",
                "Submit the review of the video.",
                obj({"passed": BOOL, "problems": STR_LIST, "notes": STR}, ["passed"]),
                submit_review,
            )
        ],
        max_turns=20,
    )
    return repo_access.attach(db, video.project_id, request)


def fix_message(
    video: m.Video, folder: Path, problems: list[str], *, render_error: bool = False
) -> str:
    """What the format's video agent is told, in its own chat, about a video that went wrong."""
    kind = "sample video" if video.is_sample else "video"
    what = "failed to render" if render_error else "was rejected by the automated review"
    heading = "The render failed with this error:" if render_error else "The review found:"
    found = "\n".join(f"- {p}" for p in problems)
    seen = "" if render_error else f"The frames the reviewer looked at are in {folder / 'frames'}. "
    return f"""The {kind} {video.id}, made with template version {video.template_version}, {what}.

{heading}
{found}

{seen}The exact props it was rendered with are in {folder / "out.props.json"}. You can read
both; `render_preview` with this `video_id` renders your template with that same script and
voiceover timing, at any second of the video.

Respond now, then call `decide` exactly once:
- "fix": the problem is in the template code. Fix it in your template folder, in a way that
  holds for every later video of this format, and check it with `render_preview`. The video is
  then rendered again with the same script and voiceover and reviewed again. Do not call
  `produce_sample`.
- "regenerate": the problem is in the idea or the script itself (a risky claim, a wrong app
  name in the text). Change nothing; a new script is written and the video is produced again.
Nobody is in this chat right now, so do not ask questions; decide yourself.

Script (voiceover):
{video.script}
"""


def fix_adapter(folder: Path, box: dict[str, Any]) -> Callable[[AgentRequest], AgentRequest]:
    """Turns a turn of the format's video chat into a fixing turn: `decide`, and the video's
    folder to read."""

    async def decide(args: dict[str, Any]) -> str:
        action = args["action"]
        if action not in ("fix", "regenerate"):
            raise ToolError('action must be "fix" or "regenerate"')
        box["decision"] = {"action": action, "note": str(args.get("note", ""))}
        return "Decision recorded."

    def adapt(request: AgentRequest) -> AgentRequest:
        return replace(
            request,
            role="video_fix",
            tools=[
                *request.tools,
                ToolSpec(
                    "decide",
                    "Record how you responded to the problem with the video.",
                    obj({"action": STR, "note": STR}, ["action"]),
                    decide,
                ),
            ],
            read_only_roots=[*request.read_only_roots, folder],
        )

    return adapt
