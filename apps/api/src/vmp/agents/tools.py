"""Tools the agents call to save structured results. Each handler opens its own transaction."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from vmp import models as m
from vmp.agents.runner import ToolError, ToolSpec
from vmp.db import session_scope

if TYPE_CHECKING:
    from vmp.agents.roles import Scope


def obj(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required or []}


STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
STR_LIST = {"type": "array", "items": {"type": "string"}}


def intake_tools(scope: Scope) -> list[ToolSpec]:
    async def save_project_profile(args: dict[str, Any]) -> str:
        profile = args["profile"]
        if not isinstance(profile, dict) or not profile:
            raise ToolError("profile must be a non-empty object")
        with session_scope() as db:
            project = db.get(m.Project, scope.project_id)
            if project is None:
                raise ToolError("The project no longer exists")
            project.profile = {**project.profile, **profile}
            if not project.category and isinstance(profile.get("category"), str):
                project.category = profile["category"][:200]
            # The first saved profile starts the competitor research, once per project.
            from vmp.jobs import queue

            queue.enqueue(
                db,
                "run_research",
                {"project_id": str(project.id)},
                dedupe_key=f"research:{project.id}",
            )
        return "Project profile saved."

    return [
        ToolSpec(
            "save_project_profile",
            "Save the structured profile of the app. Send the complete profile each time.",
            obj(
                {
                    "profile": obj(
                        {
                            "summary": STR,
                            "category": STR,
                            "audience": STR,
                            "problem_solved": STR,
                            "features": STR_LIST,
                            "selling_points": STR_LIST,
                            "tone": STR,
                            "brand": obj({"colors": STR_LIST, "logo_url": STR, "fonts": STR_LIST}),
                            "pricing": STR,
                            "competitors": STR_LIST,
                            "things_to_avoid": STR_LIST,
                        },
                        ["summary"],
                    )
                },
                ["profile"],
            ),
            save_project_profile,
        )
    ]


# --- shared helpers -------------------------------------------------------------------

NUM = {"type": "number"}
OBJ = {"type": "object"}


def _json(value: Any) -> str:
    import json

    return json.dumps(value, indent=1, default=str)


def _uuid(value: Any, what: str):
    from uuid import UUID

    try:
        return UUID(str(value))
    except ValueError as exc:
        raise ToolError(f"{what} is not a valid id") from exc


def _texts(values: Any) -> list[str]:
    return [str(v).strip() for v in values or [] if str(v).strip()]


# --- findings -------------------------------------------------------------------------


# Agents that research the outside world must say where a finding comes from.
SOURCED_ROLES = ("competitor", "format_research", "hook_research")


def finding_tools(scope: Scope, role: str) -> list[ToolSpec]:
    """Save and read findings. A profile's agents see the project's findings and their own
    profile's, never another profile's."""
    from sqlalchemy import or_, select

    async def save_finding(args: dict[str, Any]) -> str:
        category = str(args.get("category", "")).strip().lower().replace(" ", "_")
        title = str(args.get("title", "")).strip()
        if not category or not title:
            raise ToolError("A finding needs a category and a title")
        sources = _texts(args.get("sources"))
        if role in SOURCED_ROLES and not sources:
            raise ToolError("A research finding needs at least one source: the link it rests on.")
        with session_scope() as db:
            finding = m.Finding(
                project_id=scope.project_id,
                profile_id=scope.profile_id,
                format_id=scope.format_id,
                agent_role=role,
                category=category[:80],
                title=title[:400],
                body=str(args.get("body", "")),
                sources=sources,
                data=args.get("data") if isinstance(args.get("data"), dict) else {},
            )
            db.add(finding)
            db.flush()
            return f"Finding saved ({finding.id})."

    async def list_findings(args: dict[str, Any]) -> str:
        category = str(args.get("category", "")).strip().lower()
        with session_scope() as db:
            query = select(m.Finding).where(m.Finding.project_id == scope.project_id)
            if scope.profile_id is None:
                query = query.where(m.Finding.profile_id.is_(None))
            else:
                query = query.where(
                    or_(m.Finding.profile_id.is_(None), m.Finding.profile_id == scope.profile_id)
                )
            if category:
                query = query.where(m.Finding.category == category)
            rows = db.scalars(query.order_by(m.Finding.created_at.desc()).limit(100))
            return _json(
                [
                    {
                        "id": str(f.id),
                        "agent": f.agent_role,
                        "category": f.category,
                        "title": f.title,
                        "body": f.body,
                        "sources": f.sources,
                        "data": f.data,
                    }
                    for f in rows
                ]
            )

    return [
        ToolSpec(
            "save_finding",
            "Save one research finding so the other agents and the owner can use it. One fact "
            "or observation per finding, with the links it rests on.",
            obj(
                {"category": STR, "title": STR, "body": STR, "sources": STR_LIST, "data": OBJ},
                ["category", "title"],
            ),
            save_finding,
        ),
        ToolSpec(
            "list_findings",
            "Read saved findings, newest first, optionally of one category.",
            obj({"category": STR}),
            list_findings,
        ),
    ]


# --- scraping and video analysis ------------------------------------------------------


def research_tools(scope: Scope, folder: Any) -> list[ToolSpec]:
    """Real videos with their numbers, and a way to look inside one video."""
    import asyncio
    import hashlib

    from vmp.clients.scraper import ScraperError
    from vmp.services import get_services
    from vmp.video import media

    async def _scrape(kind: str, platform: str, name: str, limit: int) -> str:
        scraper = get_services().scraper
        if scraper is None:
            raise ToolError("The scraping service is not configured. Use web search instead.")
        method = scraper.account_videos if kind == "account" else scraper.hashtag_videos
        try:
            videos = await asyncio.to_thread(method, platform, name, max(1, min(limit, 50)))
        except ScraperError as exc:
            raise ToolError(str(exc)) from exc
        if not videos:
            return "No videos were found. Try another name, or use web search."
        return _json(videos)

    async def scrape_account(args: dict[str, Any]) -> str:
        return await _scrape(
            "account", str(args["platform"]), str(args["handle"]), int(args.get("limit") or 20)
        )

    async def scrape_hashtag(args: dict[str, Any]) -> str:
        return await _scrape(
            "hashtag", str(args["platform"]), str(args["hashtag"]), int(args.get("limit") or 20)
        )

    def _transcript(video: Any, audio: Any) -> str:
        """What is said in the video, or an empty string when it cannot be transcribed."""
        from vmp.clients.elevenlabs import ElevenLabsError

        try:
            return get_services().tts.transcribe(media.extract_audio(video, audio))
        except (media.MediaError, ElevenLabsError):
            return ""

    async def analyze_video(args: dict[str, Any]) -> str:
        url = str(args.get("url", "")).strip()
        if not url.startswith(("http://", "https://")):
            raise ToolError("url must be a link to a video")
        name = hashlib.sha256(url.encode()).hexdigest()[:10]
        target = folder / "videos" / name
        try:
            path = await asyncio.to_thread(media.fetch_video, url, target / "video.mp4")
            info = await asyncio.to_thread(media.probe, path)
            frames = await asyncio.to_thread(media.extract_frames, path, target, 6)
            transcript = await asyncio.to_thread(_transcript, path, target / "audio.mp3")
        except media.MediaError as exc:
            raise ToolError(f"The video could not be analyzed: {exc}") from exc
        finally:
            (target / "video.mp4").unlink(missing_ok=True)
            (target / "audio.mp3").unlink(missing_ok=True)
        return _json(
            {
                "caption": str(args.get("caption", "")),
                "duration_seconds": round(info.duration, 1),
                "transcript": transcript,
                "frames": [f.relative_to(folder).as_posix() for f in frames],
                "note": "Look at each frame with the Read tool. The file name gives its time.",
            }
        )

    platform = {"type": "string", "enum": ["tiktok", "instagram"]}
    return [
        ToolSpec(
            "scrape_account",
            "The recent videos of a TikTok or Instagram account, with views, likes, captions "
            "and video links, most viewed first.",
            obj({"platform": platform, "handle": STR, "limit": INT}, ["platform", "handle"]),
            scrape_account,
        ),
        ToolSpec(
            "scrape_hashtag",
            "Videos under a hashtag on TikTok or Instagram, with their numbers.",
            obj({"platform": platform, "hashtag": STR, "limit": INT}, ["platform", "hashtag"]),
            scrape_hashtag,
        ),
        ToolSpec(
            "analyze_video",
            "Download one video, save six frames spread over it and transcribe what is said, "
            "so you can study its pacing, on-screen text and structure. Pass the caption if "
            "you know it.",
            obj({"url": STR, "caption": STR}, ["url"]),
            analyze_video,
        ),
    ]


# --- formats --------------------------------------------------------------------------


def format_research_tools(scope: Scope) -> list[ToolSpec]:
    from sqlalchemy import func, select

    from vmp import formats

    assert scope.profile_id is not None

    async def list_project_formats(args: dict[str, Any]) -> str:
        with session_scope() as db:
            profile = db.get(m.Profile, scope.profile_id)
            if profile is None:
                raise ToolError("The profile no longer exists")
            own = db.scalars(
                select(m.Format)
                .where(m.Format.profile_id == profile.id)
                .order_by(m.Format.created_at)
            )
            return _json(
                {
                    "this_profile": [
                        {
                            "id": str(f.id),
                            "name": f.name,
                            "status": f.status,
                            "is_test": f.is_test,
                            "description": f.description,
                        }
                        for f in own
                    ],
                    "other_profiles": formats.formats_of_other_profiles(db, profile),
                }
            )

    async def propose_format(args: dict[str, Any]) -> str:
        name = str(args.get("name", "")).strip()
        with session_scope() as db:
            profile = db.get(m.Profile, scope.profile_id)
            if profile is None:
                raise ToolError("The profile no longer exists")
            same = db.scalar(
                select(m.Format).where(
                    m.Format.profile_id == profile.id, func.lower(m.Format.name) == name.lower()
                )
            )
            if same is not None:
                raise ToolError(
                    f'This profile already has a format named "{same.name}" ({same.status}). '
                    "Propose a different one."
                )
            definition = {
                "structure": _texts(args.get("structure")),
                "examples": _texts(args.get("examples")),
                "why": str(args.get("why", "")),
                "visual_style": str(args.get("visual_style", "")),
                "cta_text": str(args.get("cta_text", "")) or "Link in bio",
            }
            try:
                fmt = formats.create_format(
                    db,
                    profile,
                    name=name,
                    description=str(args.get("description", "")),
                    cta_style=str(args.get("cta_style") or "caption"),
                    definition=definition,
                    status="candidate",
                )
            except formats.FormatError as exc:
                raise ToolError(str(exc)) from exc
            return (
                f"Format proposed as a candidate (id {fmt.id}). The owner decides whether it is "
                "built."
            )

    return [
        ToolSpec(
            "list_project_formats",
            "The formats of this profile, and the names and statuses of the formats that the "
            "app's other profiles run or have tried.",
            obj({}),
            list_project_formats,
        ),
        ToolSpec(
            "propose_format",
            "Propose a new video format for this profile. It becomes a candidate that the "
            "owner can have built.",
            obj(
                {
                    "name": STR,
                    "description": STR,
                    "cta_style": {"type": "string", "enum": list(formats.CTA_STYLES)},
                    "cta_text": STR,
                    "structure": STR_LIST,
                    "visual_style": STR,
                    "examples": STR_LIST,
                    "why": STR,
                },
                ["name", "description"],
            ),
            propose_format,
        ),
    ]


# --- hooks ----------------------------------------------------------------------------


def hook_tools(scope: Scope, source: str) -> list[ToolSpec]:
    """Hooks of one format. With a profile scope (no format), the format is an argument and
    must belong to that profile."""
    from sqlalchemy import select

    def _format(db: Any, args: dict[str, Any]) -> m.Format:
        format_id = scope.format_id or _uuid(args.get("format_id"), "format_id")
        fmt = db.get(m.Format, format_id)
        if fmt is None or fmt.profile_id != scope.profile_id:
            raise ToolError("That format does not belong to this profile")
        return fmt

    async def save_hooks(args: dict[str, Any]) -> str:
        with session_scope() as db:
            fmt = _format(db, args)
            known = {
                text.strip().lower()
                for text in db.scalars(select(m.Hook.text).where(m.Hook.format_id == fmt.id))
            }
            added = 0
            for item in args.get("hooks") or []:
                text = str(item.get("text", "") if isinstance(item, dict) else item).strip()
                if not text or text.lower() in known:
                    continue
                known.add(text.lower())
                notes = str(item.get("notes", "")) if isinstance(item, dict) else ""
                db.add(
                    m.Hook(
                        project_id=fmt.project_id,
                        profile_id=fmt.profile_id,
                        format_id=fmt.id,
                        text=text,
                        notes=notes,
                        source=source,
                    )
                )
                added += 1
            return f"{added} new hooks saved; the format now has {len(known)}."

    async def list_hooks(args: dict[str, Any]) -> str:
        with session_scope() as db:
            fmt = _format(db, args)
            hooks = db.scalars(
                select(m.Hook).where(m.Hook.format_id == fmt.id).order_by(m.Hook.created_at)
            )
            return _json(
                [
                    {
                        "id": str(h.id),
                        "text": h.text,
                        "status": h.status,
                        "source": h.source,
                        "times_used": h.use_count,
                        "notes": h.notes,
                    }
                    for h in hooks
                ]
            )

    async def retire_hook(args: dict[str, Any]) -> str:
        with session_scope() as db:
            hook = db.get(m.Hook, _uuid(args.get("hook_id"), "hook_id"))
            if hook is None or hook.profile_id != scope.profile_id:
                raise ToolError("That hook does not belong to this profile")
            if scope.format_id is not None and hook.format_id != scope.format_id:
                raise ToolError("That hook does not belong to this format")
            hook.status = "retired"
        return "Hook retired."

    extra = {} if scope.format_id else {"format_id": STR}
    required = [] if scope.format_id else ["format_id"]
    hook = obj({"text": STR, "notes": STR}, ["text"])
    return [
        ToolSpec(
            "save_hooks",
            "Add hooks (opening lines) to the format's hook list. They are used by production "
            "at once. Hooks already on the list are ignored.",
            obj({**extra, "hooks": {"type": "array", "items": hook}}, [*required, "hooks"]),
            save_hooks,
        ),
        ToolSpec("list_hooks", "The format's hooks.", obj(extra, required), list_hooks),
        ToolSpec(
            "retire_hook",
            "Stop using a hook. It stays on record.",
            obj({"hook_id": STR}, ["hook_id"]),
            retire_hook,
        ),
    ]


# --- the video agent ------------------------------------------------------------------


def video_tools(scope: Scope, sample_chain: int = 0) -> list[ToolSpec]:
    """`sample_chain` counts the samples the agent ordered in a row without the owner."""
    import asyncio
    import json
    from pathlib import Path

    from sqlalchemy import select

    from vmp.clients.elevenlabs import ElevenLabsError
    from vmp.jobs import queue
    from vmp.services import get_services
    from vmp.settings import get_settings
    from vmp.video import audio, media, preview, status
    from vmp.video import workspace as ws
    from vmp.video.render import RenderError

    assert scope.format_id is not None

    def _format(db: Any) -> m.Format:
        fmt = db.get(m.Format, scope.format_id)
        if fmt is None:
            raise ToolError("The format no longer exists")
        return fmt

    async def render_preview(args: dict[str, Any]) -> str:
        services = get_services()
        public: Path | None = None
        with session_scope() as db:
            fmt = _format(db)
            ws.ensure_template(fmt)
            if args.get("video_id"):
                folder = ws.video_dir(_own_video(db, fmt, args["video_id"]))
                props_file = folder / "out.props.json"
                if not props_file.is_file():
                    raise ToolError(
                        "That video has not been rendered yet, so it has no script and timing "
                        "to preview with. Leave `video_id` out to preview with sample text."
                    )
                props = json.loads(props_file.read_text(encoding="utf-8"))
                public = folder / "public"
                using = "that video's script, voiceover timing and images"
            else:
                props = preview.sample_props(db, fmt, services)
                using = "sample text; pass `video_id` to preview a real video's script"
            db.expunge(fmt)
        total = preview.video_length(props)
        end_card = preview.end_card_start(props)
        moments = [float(x) for x in args.get("at_seconds") or []][:10] or [
            0.5,
            round(total * 0.4, 1),
            round(total * 0.9, 1),
        ]
        try:
            stills = await asyncio.to_thread(
                preview.render_stills, fmt, props, moments, services, public
            )
        except RenderError as exc:
            raise ToolError(f"The template does not render:\n{exc}") from exc
        return _json(
            {
                "frames": [f"../preview/{s.name}" for s in stills],
                "length_seconds": total,
                **({"end_card_from_seconds": end_card} if end_card is not None else {}),
                "note": f"Read the frames by these paths, from your template folder. "
                f"They use {using}.",
            }
        )

    async def save_template_version(args: dict[str, Any]) -> str:
        with session_scope() as db:
            fmt = _format(db)
            version = ws.save_version(db, fmt, str(args.get("note", ""))[:500])
            return f"The template is saved as version {version.number} and used from now on."

    async def produce_sample(args: dict[str, Any]) -> str:
        with session_scope() as db:
            fmt = _format(db)
            busy = status.sample_in_the_works(db, fmt)
            if busy is not None:
                raise ToolError(
                    f"Sample {busy.id} of this format is still in the works: "
                    f"{status.describe(db, busy)['now']} Follow it with `list_videos`; order "
                    "another one when it has finished or failed."
                )
            ws.save_version(db, fmt, "Before a sample video")
            video = m.Video(
                project_id=fmt.project_id,
                profile_id=fmt.profile_id,
                format_id=fmt.id,
                is_sample=True,
            )
            db.add(video)
            db.flush()
            queue.enqueue(db, "produce_video", {"video_id": str(video.id), "chain": sample_chain})
            return (
                f"Sample video {video.id} is ordered with the saved template. Producing it "
                "takes about ten minutes, longer when other jobs are ahead of it. It is not "
                "posted on its own. You are told in this chat when it has passed or failed "
                "review, so end your turn now; `list_videos` shows where it is meanwhile."
            )

    async def list_videos(args: dict[str, Any]) -> str:
        limit = min(max(int(args.get("limit") or 10), 1), 30)
        with session_scope() as db:
            fmt = _format(db)
            folder = ws.ensure_template(fmt)
            latest = ws.latest_version(db, fmt)
            return _json(
                {
                    "format": {
                        "name": fmt.name,
                        "status": fmt.status,
                        "saved_template_version": fmt.current_template_version,
                        "unsaved_changes": latest is None
                        or latest.content_hash != ws.content_hash(folder),
                    },
                    "videos": [status.describe(db, v) for v in status.recent(db, fmt, limit)],
                }
            )

    def _own_video(db: Any, fmt: m.Format, value: Any) -> m.Video:
        video = db.get(m.Video, _uuid(value, "video_id"))
        if video is None or video.format_id != fmt.id:
            raise ToolError("There is no such video in this format. See `list_videos`.")
        return video

    async def get_video(args: dict[str, Any]) -> str:
        moments = [float(x) for x in args.get("at_seconds") or []][:8]
        with session_scope() as db:
            fmt = _format(db)
            video = _own_video(db, fmt, args.get("video_id"))
            body = {
                **status.describe(db, video),
                "idea": video.idea,
                "script": video.script,
                "on_screen_text": video.on_screen_text,
                "caption": video.caption,
            }
            rendered = ws.video_dir(video) / "out.mp4"
            key = video.storage_key
            target = ws.format_dir(fmt) / "preview" / f"video-{ws.short(video.id)}"
            base = ws.template_dir(fmt)
        if not rendered.is_file() and key:
            data = await asyncio.to_thread(get_services().storage.read, key)
            rendered = target / "video.mp4"
            rendered.parent.mkdir(parents=True, exist_ok=True)
            rendered.write_bytes(data)
        if not rendered.is_file():
            body["frames"] = []
            body["frames_note"] = "The video is not rendered yet, so there are no frames."
            return _json(body)
        try:
            frames = await asyncio.to_thread(
                media.extract_frames, rendered, target, 6, 540, moments or None
            )
        except media.MediaError as exc:
            body["frames"] = []
            body["frames_note"] = f"Frames could not be taken from the rendered file: {exc}"
            return _json(body)
        body["frames"] = ["../" + frame.relative_to(base.parent).as_posix() for frame in frames]
        body["frames_note"] = (
            "Frames of the rendered video, with their time in the name. Look at them with "
            "Read. Pass `at_seconds` to see other moments."
        )
        return _json(body)

    async def list_template_versions(args: dict[str, Any]) -> str:
        with session_scope() as db:
            fmt = _format(db)
            versions = db.scalars(
                select(m.TemplateVersion)
                .where(m.TemplateVersion.format_id == fmt.id)
                .order_by(m.TemplateVersion.number.desc())
            )
            return _json(
                [
                    {
                        "number": v.number,
                        "note": v.note,
                        "saved": v.created_at.strftime("%Y-%m-%d %H:%M UTC"),
                        "current": v.number == fmt.current_template_version,
                    }
                    for v in versions
                ]
            )

    async def restore_template_version(args: dict[str, Any]) -> str:
        try:
            number = int(args.get("number"))  # type: ignore[arg-type]
        except (TypeError, ValueError) as exc:
            raise ToolError("number must be a template version number") from exc
        with session_scope() as db:
            fmt = _format(db)
            try:
                ws.restore_version(db, fmt, number)
            except FileNotFoundError as exc:
                raise ToolError(
                    f"There is no template version {number}. See `list_template_versions`."
                ) from exc
            return (
                f"Version {number} is the template again: your working folder matches it and "
                "videos made from now on use it."
            )

    def _detached_format() -> m.Format:
        with session_scope() as db:
            fmt = _format(db)
            ws.ensure_template(fmt)
            db.expunge(fmt)
            return fmt

    async def _make_audio(kind: str, args: dict[str, Any]) -> str:
        settings = get_settings()
        music = kind == "music"
        limit = settings.max_music_per_format if music else settings.max_sounds_per_format
        fmt = _detached_format()
        try:
            name = audio.check_name(args.get("name"))
            seconds = audio.check_seconds(
                args.get("seconds"),
                audio.MUSIC_SECONDS if music else audio.SOUND_SECONDS,
                40.0 if music else None,
            )
        except audio.AudioError as exc:
            raise ToolError(str(exc)) from exc
        if (audio.audio_dir(fmt) / f"{name}.mp3").exists():
            raise ToolError(
                f"audio/{name}.mp3 already exists. Pick another name, or remove it first with "
                "`delete_audio`."
            )
        description = str(args.get("description", "")).strip()
        if len(description) < 8:
            raise ToolError(
                "description is too short: describe the sound itself (instruments, tempo, "
                "mood, what to leave out)."
            )
        if audio.made(fmt, kind) >= limit:
            what = "music beds" if music else "sound effects"
            raise ToolError(
                f"This format has already had {limit} {what} made, which is its allowance. "
                "Use the files it has (`list_audio`), or tell the owner that more are needed."
            )
        tts = get_services().tts
        try:
            if music:
                assert seconds is not None
                data = await asyncio.to_thread(tts.compose_music, description, seconds=seconds)
            else:
                data = await asyncio.to_thread(tts.sound_effect, description, seconds=seconds)
        except ElevenLabsError as exc:
            raise ToolError(
                f"The audio could not be made: {exc}. Do not retry with the same request. If "
                "this is about the plan, the quota or the key, tell the owner in plain words "
                "and carry on without this file."
            ) from exc
        audio.store(fmt, kind, name, description, seconds, data)
        var = name.replace("-", "_") + "_audio"  # never a reserved word
        usage = (
            f"<Music src={{{var}}} props={{props}} />"
            if music
            else f"<Sfx src={{{var}}} at={{seconds}} />"
        )
        return (
            f"Saved as audio/{name}.mp3 in your template. Use it in index.tsx:\n"
            f'import {var} from "./audio/{name}.mp3";\n'
            f"{usage}\n"
            "`Music` and `Sfx` come from the kit. Save a template version to keep it."
        )

    async def make_music(args: dict[str, Any]) -> str:
        return await _make_audio("music", args)

    async def make_sound(args: dict[str, Any]) -> str:
        return await _make_audio("sound", args)

    async def list_audio(args: dict[str, Any]) -> str:
        return _json(audio.listing(_detached_format()))

    async def delete_audio(args: dict[str, Any]) -> str:
        try:
            audio.delete(_detached_format(), str(args.get("name", "")))
        except audio.AudioError as exc:
            raise ToolError(str(exc)) from exc
        return "Deleted. Remove its import from index.tsx too, or the template will not compile."

    return [
        ToolSpec(
            "make_music",
            "Have an instrumental music bed made for this format and saved in the template as "
            "audio/<name>.mp3. Takes a minute or two. Describe the sound (instruments, tempo, "
            "mood, what to leave out), never an artist or a song. One bed serves every video "
            "of the format.",
            obj(
                {
                    "name": STR,
                    "description": STR,
                    "seconds": {"type": "number", "description": "10 to 60. Default 40."},
                },
                ["name", "description"],
            ),
            make_music,
        ),
        ToolSpec(
            "make_sound",
            "Have one sound effect made and saved in the template as audio/<name>.mp3. "
            "Describe a short, dry sound. Leave `seconds` out to let the length follow the "
            "description.",
            obj(
                {
                    "name": STR,
                    "description": STR,
                    "seconds": {"type": "number", "description": "0.5 to 10."},
                },
                ["name", "description"],
            ),
            make_sound,
        ),
        ToolSpec(
            "list_audio",
            "The music and sound files in the template, what each was made from, and how many "
            "this format has had made so far.",
            obj({}),
            list_audio,
        ),
        ToolSpec(
            "delete_audio",
            "Delete one audio file from the template.",
            obj({"name": STR}, ["name"]),
            delete_audio,
        ),
        ToolSpec(
            "render_preview",
            "Render still frames of the working template, to check your changes: with sample "
            "text, or with the script and voiceover timing of one of this format's videos "
            "(`video_id`), at up to ten moments of it. Returns the image files to look at, or "
            "the compile error.",
            obj({"at_seconds": {"type": "array", "items": NUM}, "video_id": STR}),
            render_preview,
        ),
        ToolSpec(
            "save_template_version",
            "Save the working template as a new version. Videos made from now on use it.",
            obj({"note": STR}, ["note"]),
            save_template_version,
        ),
        ToolSpec(
            "produce_sample",
            "Produce one full sample video (script, voiceover, render, review) with the "
            "current template. It is not posted; only the owner can post it.",
            obj({}),
            produce_sample,
        ),
        ToolSpec(
            "list_videos",
            "This format's latest videos, samples included: where each one is right now "
            "(waiting, which step, finished, failed), its error and its review. Also the "
            "format's status and whether the template has unsaved changes.",
            obj({"limit": {"type": "integer"}}),
            list_videos,
        ),
        ToolSpec(
            "get_video",
            "One video of this format in full: script, caption, review, error, and frames of "
            "the rendered video to look at. `at_seconds` picks the moments of the frames.",
            obj({"video_id": STR, "at_seconds": {"type": "array", "items": NUM}}, ["video_id"]),
            get_video,
        ),
        ToolSpec(
            "list_template_versions",
            "The saved versions of this format's template, with their notes.",
            obj({}),
            list_template_versions,
        ),
        ToolSpec(
            "restore_template_version",
            "Go back to an earlier saved template version: the working folder and the videos "
            "made from now on use it.",
            obj({"number": {"type": "integer"}}, ["number"]),
            restore_template_version,
        ),
    ]


# --- analytics ------------------------------------------------------------------------


def analytics_tools(scope: Scope) -> list[ToolSpec]:
    from datetime import date

    from vmp.analytics import ranking, weekly

    assert scope.profile_id is not None

    def _week(args: dict[str, Any]) -> date:
        value = str(args.get("week_start", "")).strip()
        if not value:
            return weekly.last_week_start()
        try:
            day = date.fromisoformat(value)
        except ValueError as exc:
            raise ToolError("week_start must be a date like 2026-11-30 (a Monday)") from exc
        if day.weekday() != 0:
            raise ToolError("week_start must be a Monday")
        return day

    async def get_metrics(args: dict[str, Any]) -> str:
        week_start = _week(args)
        with session_scope() as db:
            profile = db.get(m.Profile, scope.profile_id)
            if profile is None:
                raise ToolError("The profile no longer exists")
            return _json(ranking.profile_metrics(db, profile, week_start))

    async def save_weekly_report(args: dict[str, Any]) -> str:
        summary = str(args.get("summary", "")).strip()
        if not summary:
            raise ToolError("The summary is empty")
        week_start = _week(args)
        with session_scope() as db:
            profile = db.get(m.Profile, scope.profile_id)
            if profile is None:
                raise ToolError("The profile no longer exists")
            report = weekly.get_or_create_report(db, profile, week_start)
            report.summary = summary
        return f"The report for the week of {week_start.isoformat()} is saved."

    week = {"type": "string", "description": "Monday of the week, YYYY-MM-DD. Default: last week."}
    return [
        ToolSpec(
            "get_metrics",
            "The profile's results for one week: formats ranked, with their hooks and videos.",
            obj({"week_start": week}),
            get_metrics,
        ),
        ToolSpec(
            "save_weekly_report",
            "Save your written summary as the weekly report of that week.",
            obj({"week_start": week, "summary": STR}, ["summary"]),
            save_weekly_report,
        ),
    ]
