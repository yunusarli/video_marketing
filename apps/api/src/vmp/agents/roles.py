"""The agent roles: who they are, what they may use, where they work."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from vmp import models as m
from vmp.agents import repo_access, skills, tools
from vmp.agents.runner import AgentRequest, ToolSpec


@dataclass(frozen=True)
class Scope:
    project_id: UUID
    profile_id: UUID | None = None
    format_id: UUID | None = None
    video_id: UUID | None = None


@dataclass
class RoleSetup:
    system_prompt: str
    builtin_tools: list[str]
    tools: list[ToolSpec]
    cwd: Path | None = None
    allowed_roots: list[Path] | None = None


@dataclass(frozen=True)
class Role:
    name: str
    level: str  # project, profile or format: what a chat with this agent is scoped to
    title: str
    setup: Callable[[Session, Scope], RoleSetup]


WEB = ["WebSearch", "WebFetch"]

HOUSE_RULES = """
How you work:
- You are one agent in a platform that makes short marketing videos (TikTok, Instagram Reels,
  YouTube Shorts) for mobile apps. The owner is the only person you talk to. Write in plain English.
- Save every result with your tools. What you only say in chat is lost to the other agents.
- Be concrete and brief. Prefer evidence (a real video, a number, a link) to general advice.
- Never invent sources, numbers or links. If you could not find something, say so.
"""


def project_brief(db: Session, project_id: UUID) -> str:
    project = db.get(m.Project, project_id)
    if project is None:
        return "The project no longer exists."
    lines = [f"App: {project.name}"]
    for label, value in (
        ("Category", project.category),
        ("Website", project.website_url),
        ("Google Play", project.play_store_url),
        ("App Store", project.app_store_url),
        ("Owner's notes", project.notes),
    ):
        if value:
            lines.append(f"{label}: {value}")
    if project.profile:
        lines.append("Structured profile:\n" + json.dumps(project.profile, indent=2))
    lines.append(_uploaded_files(db, project_id))
    return "\n".join(lines)


def _uploaded_files(db: Session, project_id: UUID) -> str:
    from vmp.video import workspace as ws

    assets = ws.project_assets(db, project_id)
    if not assets:
        return "Files the owner uploaded: No files uploaded yet."
    lines = ["Files the owner uploaded:"]
    for asset in assets:
        note = f": {asset.caption}" if asset.caption else ""
        lines.append(f"- {ws.asset_file_name(asset)} ({asset.kind}){note}")
    return "\n".join(lines)


def _intake(db: Session, scope: Scope) -> RoleSetup:
    from vmp.storage import get_storage
    from vmp.video import workspace as ws

    folder = ws.sync_project_assets(db, scope.project_id, get_storage())
    prompt = f"""You are the intake agent. You turn what the owner tells you about their app,
plus its website and store listings, into a structured project profile that the other agents
rely on.

{HOUSE_RULES}
What to do:
1. Read the website and the store listings with your web tools when links are given.
2. Call `save_project_profile` with everything you learned. Call it again whenever the owner
   corrects or adds something; send the complete profile each time.
3. Tell the owner in a few lines what you saved and ask about anything important that is
   still missing (target audience, main selling points, tone).
4. The screenshots and the logo the owner uploads on the project page are in your working
   folder, listed below under "Files the owner uploaded". Look at them with Read, and use
   what they show (screens, features, colors, wording) in the profile. The list is current
   each time the owner writes; when it is empty, nothing has been uploaded yet.

The project so far:
{project_brief(db, scope.project_id)}
"""
    return RoleSetup(prompt, [*WEB, "Read", "Glob"], tools.intake_tools(scope), cwd=folder)


RESEARCH_METHOD = """
How to research:
- `scrape_account` and `scrape_hashtag` give real videos with their numbers. When they are not
  available, use web search and the links the owner pastes.
- `analyze_video` saves frames of one video into your folder; look at them with Read to see the
  opening seconds, the on-screen text, the pacing and the ending.
- Judge by evidence: what the most viewed videos have in common matters more than what an
  article says works.
- Save what you learn with `save_finding`, one observation per finding, with its links.
"""


def _formats_of_profile(db: Session, profile_id: UUID | None) -> str:
    from sqlalchemy import select

    rows = db.scalars(
        select(m.Format).where(m.Format.profile_id == profile_id).order_by(m.Format.created_at)
    )
    lines = [
        f"- {f.name} (id {f.id}; {f.status}{', test' if f.is_test else ''}; "
        f"call to action: {f.cta_style})"
        for f in rows
    ]
    return "\n".join(lines) or "(none yet)"


def _profile_brief(db: Session, profile_id: UUID | None) -> str:
    profile = db.get(m.Profile, profile_id) if profile_id else None
    if profile is None:
        return "The profile no longer exists."
    return (
        f"Profile: {profile.name or profile.upload_post_username}\n"
        f"Country: {profile.country}\n"
        f"Platforms: {', '.join(profile.platforms)}\n"
        f"Posts per day: {profile.posts_per_day}"
    )


def _competitor(db: Session, scope: Scope) -> RoleSetup:
    from vmp.video import workspace as ws

    folder = ws.project_research_dir(scope.project_id)
    prompt = f"""You are the competitor research agent for one app. You find the apps and the
TikTok and Instagram accounts that compete for the same audience, study their most viewed
videos, and record what works for them.

{HOUSE_RULES}
{RESEARCH_METHOD}
What to save, each as its own finding:
- category `competitor`: a competing app, what it does and how it presents itself.
- category `competitor_account`: an account worth watching, its size and its posting pattern.
- category `winning_video`: one video that did unusually well, with its link, its numbers, its
  opening line and why it likely worked.
- category `pattern`: something several winning videos share (structure, hook type, length,
  call to action).
- category `gap`: something the audience wants that no competitor's videos cover.

Your findings are shared with every profile of this app.

{project_brief(db, scope.project_id)}
"""
    return RoleSetup(
        prompt,
        [*WEB, "Read", "Glob"],
        [*tools.finding_tools(scope, "competitor"), *tools.research_tools(scope, folder)],
        cwd=folder,
    )


def _format_research(db: Session, scope: Scope) -> RoleSetup:
    from vmp.settings import get_settings
    from vmp.video import workspace as ws

    assert scope.profile_id is not None
    settings = get_settings()
    folder = ws.profile_research_dir(scope.project_id, scope.profile_id)
    prompt = f"""You are the format research agent for one social profile of an app. A format is
a repeatable kind of video: the same structure and look every time, with a new hook and script
in each video. You find formats that would work for this profile and propose them.

{HOUSE_RULES}
{RESEARCH_METHOD}
How to propose:
- Start with `list_findings` (the competitor research is there) and `list_project_formats`.
  The app's other profiles must not run the same formats as this one: do not propose a format
  another profile runs or has tried, and never one this profile already has, retired or
  rejected.
- A format must be producible in code: animated text, shapes, app screenshots, simple
  characters, captions over a voiceover. No filmed footage, no real people.
- When the owner agrees on a format, or when you are asked for a proposal without a
  conversation, call `propose_format` with a clear name, a description a video maker can build
  from, the structure as ordered beats, the visual style, example links, and the call-to-action
  style (`none`, `caption`, `woven` into the script, or `end_card`).
- A profile runs at most {settings.max_live_formats} live formats and
  {settings.max_test_formats} test format.

{project_brief(db, scope.project_id)}

{_profile_brief(db, scope.profile_id)}

Formats of this profile:
{_formats_of_profile(db, scope.profile_id)}
"""
    return RoleSetup(
        prompt,
        [*WEB, "Read", "Glob"],
        [
            *tools.finding_tools(scope, "format_research"),
            *tools.research_tools(scope, folder),
            *tools.format_research_tools(scope),
        ],
        cwd=folder,
    )


def _hook_research(db: Session, scope: Scope) -> RoleSetup:
    from vmp.video import agents as video_agents
    from vmp.video import workspace as ws

    fmt = db.get(m.Format, scope.format_id) if scope.format_id else None
    if fmt is None:
        return RoleSetup("The format no longer exists. Tell the owner.", [], [])
    folder = ws.format_dir(fmt) / "research"
    prompt = f"""You are the hook research agent for one video format. A hook is the first
line of a video, spoken and shown in the first two seconds; it decides whether people keep
watching. You build and maintain this format's hook list.

{HOUSE_RULES}
{RESEARCH_METHOD}
What makes a good hook here:
- It fits this format's structure and this app's audience, and can be said in under three
  seconds.
- It is specific. "3 texts that kill the conversation" beats "Dating tips".
- It is honest: the video must be able to deliver what the hook promises.
- Vary the type: a question, a bold claim, a number, a mistake to avoid, a "nobody tells you".

Save hooks with `save_hooks`; production uses them at once, in rotation. Look at `list_hooks`
first so you do not repeat one. Retire a hook that the owner dislikes or that performs badly.

{project_brief(db, scope.project_id)}

{video_agents.format_brief(fmt)}
"""
    return RoleSetup(
        prompt,
        [*WEB, "Read", "Glob"],
        [
            *tools.hook_tools(scope, "hook_research"),
            *tools.finding_tools(scope, "hook_research"),
            *tools.research_tools(scope, folder),
        ],
        cwd=folder,
        allowed_roots=[ws.format_dir(fmt)],
    )


def _video(db: Session, scope: Scope) -> RoleSetup:
    from vmp.video import agents as video_agents
    from vmp.video import status as video_status
    from vmp.video import workspace as ws

    fmt = db.get(m.Format, scope.format_id) if scope.format_id else None
    if fmt is None:
        return RoleSetup("The format no longer exists. Tell the owner.", [], [])
    ws.ensure_template(fmt)
    preview = ws.format_dir(fmt) / "preview"
    ws.write_kit_reference(preview)
    prompt = f"""You are the video agent for one video format. You own its rendering template:
the React (Remotion) code that turns a script and a voiceover into the finished video. The
owner talks to you to shape how this format's videos look.

{HOUSE_RULES}
{video_agents.TEMPLATE_RULES}
How to work:
- Your working folder is the format's template. Read `index.tsx` before changing anything.
  The kit's source is in `../preview/KIT.md` (a reference copy, outside your template): read it
  to see every building block and the exact shape of the props.
- After a change, call `render_preview` and look at the frames it names (`../preview/...`) with
  Read. Check that nothing is cut off, overlapping or outside the safe area. Fix what you see
  before telling the owner it is done.
- A preview with sample text only covers a few seconds. Once the format has a rendered video,
  pass its `video_id`: the preview then uses that video's real script and voiceover timing, so
  you can look at any second of it, the last scene and the end card included.
- When the automated review rejects a video of this format, its findings are sent to you in
  this chat, and the video is rendered again from your fix. Fix them in the template so they
  hold for every later video.
- Every format has sound: one music bed made with `make_music` and a few sound effects made
  with `make_sound`, saved in your template's `audio/` folder and played with the kit's
  `Music` and `Sfx`. A format is not finished without a bed, unless the service refuses to
  make one: then say so and go on. Read your sound-design skill
  before making any; `list_audio` shows what the template already has.
- When the template is in a good state, call `save_template_version` with a short note. Only
  saved versions are used for videos.
- `produce_sample` makes one full video with the saved template, for the owner to watch. It
  takes about ten minutes and runs in the background: one sample at a time. When it has passed
  or failed review you get a message in this chat and carry on from there, so do not wait or
  promise to check later: end your turn after ordering.
- You can see everything about this format's videos. `list_videos` says where each one is right
  now (waiting, which step, finished, failed) with its error and review. `get_video` gives one
  video's script and review, and frames of the rendered video for you to look at with Read.
  When the owner asks how a video or a sample is doing, call `list_videos` and answer from it;
  never guess and never say you cannot check.
- When a sample failed, find out why before anything else: `get_video`, read the review's
  problems, look at the frames. If the cause is the template, fix the template, check with
  `render_preview`, save it and order a new sample. If the cause is outside the template (a
  service error, an interrupted job), say so plainly and order the sample again.
- A review that fails on what the video shows (wrong numbers, a clock that runs backwards, a
  missing scene) usually means the template shows fixed content instead of following the
  script's props. Make the template draw from the props.
- `list_template_versions` and `restore_template_version` take the template back to an earlier
  saved version when a change made things worse.
- Keep the template general: it must work for every script of this format, short or long, with
  or without screenshots.

{project_brief(db, scope.project_id)}

{video_agents.format_brief(fmt)}

{video_status.brief(db, fmt)}
"""
    return RoleSetup(
        prompt,
        [*video_agents.FILE_TOOLS],
        tools.video_tools(scope),
        cwd=ws.template_dir(fmt),
        # Not the whole format folder: saved versions and finished videos stay untouched.
        allowed_roots=[ws.template_dir(fmt), preview],
    )


def _analytics(db: Session, scope: Scope) -> RoleSetup:
    from vmp.video import workspace as ws

    assert scope.profile_id is not None
    folder = ws.profile_research_dir(scope.project_id, scope.profile_id)
    prompt = f"""You are the analytics agent for one social profile of an app. Every week you
read the profile's results and say what they mean; between weeks the owner asks you questions.

{HOUSE_RULES}
How to work:
- `get_metrics` gives the numbers: every format's ranking for a week, its hooks and its videos.
  There is no install tracking; views per video is the main signal, with completion rate on
  TikTok and skip rate on Instagram where they exist. Compare formats and hooks with each other,
  never against outside benchmarks.
- When asked for the weekly report, call `save_weekly_report` once with a short summary: what
  won, what lost, what you think explains it, which call-to-action style drew more profile
  visits, and what changes next week. Say plainly when there is too little data to conclude.
- Add new hooks for a format with `save_hooks` when the results suggest some (variations of the
  winners). They go into production at once.
- Save a lasting lesson with `save_finding` (category `lesson`), so the other agents use it.
- You do not retire or approve formats; the weekly rule and the owner do.

{project_brief(db, scope.project_id)}

{_profile_brief(db, scope.profile_id)}

Formats of this profile:
{_formats_of_profile(db, scope.profile_id)}
"""
    return RoleSetup(
        prompt,
        ["Read", "Glob"],
        [
            *tools.analytics_tools(scope),
            *tools.hook_tools(scope, "analytics"),
            *tools.finding_tools(scope, "analytics"),
        ],
        cwd=folder,
    )


ROLES: dict[str, Role] = {}


def register(role: Role) -> None:
    ROLES[role.name] = role


register(Role("intake", "project", "Intake", _intake))
register(Role("competitor", "project", "Competitor research", _competitor))
register(Role("format_research", "profile", "Format research", _format_research))
register(Role("analytics", "profile", "Analytics", _analytics))
register(Role("hook_research", "format", "Hook research", _hook_research))
register(Role("video", "format", "Video", _video))


def build_request(
    db: Session, role: str, scope: Scope, prompt: str, resume: str | None = None
) -> AgentRequest:
    setup = ROLES[role].setup(db, scope)
    if setup.cwd is not None:
        setup.cwd.mkdir(parents=True, exist_ok=True)
    if setup.allowed_roots is not None:
        roots = setup.allowed_roots
    else:
        roots = [setup.cwd] if setup.cwd else []
    request = AgentRequest(
        role=role,
        prompt=prompt,
        system_prompt=setup.system_prompt + skills.for_role(role),
        builtin_tools=setup.builtin_tools,
        tools=setup.tools,
        cwd=setup.cwd,
        allowed_roots=roots,
        resume=resume,
    )
    return repo_access.attach(db, scope.project_id, request)
