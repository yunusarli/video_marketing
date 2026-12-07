"""Produces one video: script, voice, render and review (plan.md section 4.4).

`produce(video_id, services)` runs every step for a video row and leaves it `reviewed`
(ready to publish) or `failed`. Each step commits on its own, so progress is visible.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.agents.oneshot import run_request
from vmp.clients.elevenlabs import ElevenLabsError
from vmp.db import session_scope
from vmp.notifications import notify_project
from vmp.services import Services
from vmp.settings import get_settings
from vmp.video import agents as video_agents
from vmp.video import workspace as ws
from vmp.video.render import RenderError
from vmp.video.review import ReviewResult, ReviewUnavailable, review_video
from vmp.video.speech import speech_props

log = logging.getLogger("vmp.pipeline")

MAX_SCREENSHOTS = 4
IMAGE_SUFFIX = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


class ProductionError(Exception):
    """A step failed in a way that producing again will not fix by itself."""


class ProductionUnavailable(Exception):
    """A service the pipeline needs is down. Trying again later may work."""


@dataclass
class Content:
    """What the script step produced, plus what later steps add."""

    script: dict[str, Any] = field(default_factory=dict)
    speech: dict[str, Any] = field(default_factory=dict)
    props: dict[str, Any] = field(default_factory=dict)


def choose_hook(db: Session, fmt: m.Format) -> m.Hook | None:
    """The active hook used least recently, so hooks rotate."""
    return db.scalar(
        select(m.Hook)
        .where(m.Hook.format_id == fmt.id, m.Hook.status == "active")
        .order_by(m.Hook.last_used_at.asc().nulls_first(), m.Hook.use_count, m.Hook.created_at)
        .limit(1)
    )


def _set(video_id: UUID, **values: Any) -> None:
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        if video is not None:
            for key, value in values.items():
                setattr(video, key, value)


def _screenshots(db: Session, project_id: UUID) -> list[m.ProjectAsset]:
    return list(
        db.scalars(
            select(m.ProjectAsset)
            .where(m.ProjectAsset.project_id == project_id, m.ProjectAsset.kind == "screenshot")
            .order_by(m.ProjectAsset.created_at)
        )
    )


def should_vary(db: Session, video: m.Video) -> bool:
    """Every Nth video of a format gets a small code variation. Samples never do."""
    every = get_settings().variation_every
    if every <= 0 or video.is_sample:
        return False
    count = db.scalar(
        select(func.count())
        .select_from(m.Video)
        .where(m.Video.format_id == video.format_id, m.Video.is_sample.is_(False))
    )
    return bool(count) and count % every == 0


async def _write_script(
    video_id: UUID, services: Services, feedback: list[str] | None
) -> dict[str, Any]:
    box: dict[str, Any] = {}
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        assert video is not None
        fmt = db.get(m.Format, video.format_id)
        assert fmt is not None
        hook = db.get(m.Hook, video.hook_id) if video.hook_id else choose_hook(db, fmt)
        if hook is not None:
            video.hook_id = hook.id
        request = video_agents.script_request(
            db, video, fmt, hook, _screenshots(db, video.project_id), box, feedback
        )
    result = await run_request(services.runner, request)
    script = box.get("script")
    if script is None:
        if result.is_error:
            raise ProductionUnavailable(f"The script could not be written: {result.error}")
        raise ProductionError("The video agent did not submit a script.")
    _set(
        video_id,
        status="scripted",
        idea=script["idea"],
        script=script["script"],
        caption=script["caption"],
        hashtags=script["hashtags"],
        on_screen_text=script["on_screen_text"],
    )
    return script


async def _voice(video_id: UUID, folder: Path, script: dict[str, Any], services: Services):
    settings = get_settings()
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        assert video is not None
        profile = db.get(m.Profile, video.profile_id)
        voice_id = (profile.voice_id if profile else "") or settings.elevenlabs_voice_id
    try:
        speech = await asyncio.to_thread(
            services.tts.synthesize,
            script["script"],
            voice_id=voice_id,
            model_id=settings.elevenlabs_model_id,
        )
    except ElevenLabsError as exc:
        if exc.status_code in (429, 500, 502, 503, None):
            raise ProductionUnavailable(f"The voiceover could not be made: {exc}") from exc
        raise ProductionError(f"The voiceover could not be made: {exc}") from exc
    (folder / "public").mkdir(parents=True, exist_ok=True)
    (folder / "public" / "audio.mp3").write_bytes(speech.audio)
    _set(video_id, status="voiced", duration_seconds=speech.duration)
    return speech_props(speech.characters, speech.starts, speech.ends)


def _build_props(
    db: Session,
    video: m.Video,
    fmt: m.Format,
    script: dict[str, Any],
    speech: dict[str, Any],
    folder: Path,
    services: Services,
) -> dict[str, Any]:
    """Copy the images the video needs into its public folder and assemble the props."""
    project = db.get(m.Project, video.project_id)
    assert project is not None
    public = folder / "public"
    assets = _screenshots(db, video.project_id)
    wanted = script.get("screenshots") or []
    chosen = [a for a in assets if a.filename in wanted] if wanted else assets[:MAX_SCREENSHOTS]
    names: list[str] = []
    for index, asset in enumerate(chosen[:MAX_SCREENSHOTS], start=1):
        name = f"shot-{index}{IMAGE_SUFFIX.get(asset.content_type, '.png')}"
        (public / name).write_bytes(services.storage.read(asset.storage_key))
        names.append(name)
    logo = db.scalar(
        select(m.ProjectAsset)
        .where(m.ProjectAsset.project_id == video.project_id, m.ProjectAsset.kind == "logo")
        .order_by(m.ProjectAsset.created_at.desc())
        .limit(1)
    )
    logo_name = None
    if logo is not None:
        logo_name = f"logo{IMAGE_SUFFIX.get(logo.content_type, '.png')}"
        (public / logo_name).write_bytes(services.storage.read(logo.storage_key))

    duration = float(speech.get("durationSeconds") or 0)
    brand = project.profile.get("brand") if isinstance(project.profile.get("brand"), dict) else {}
    colors = [c for c in (brand or {}).get("colors") or [] if isinstance(c, str)]
    hook = db.get(m.Hook, video.hook_id) if video.hook_id else None
    first_sentence = script["script"].split(".")[0].strip()
    return {
        **speech,
        "audio": "audio.mp3",
        "hook": hook.text if hook else first_sentence,
        "script": script["script"],
        "onScreenText": [
            {
                "text": line["text"],
                "start": round(line["start"] * duration, 3),
                "end": round(line["end"] * duration, 3),
            }
            for line in script.get("on_screen_text") or []
        ],
        "screenshots": names,
        "brand": {
            "name": project.name,
            "colors": colors or ["#5b5bf0", "#12122a", "#ffe14d"],
            **({"logo": logo_name} if logo_name else {}),
        },
        "cta": {
            "style": fmt.cta_style,
            "text": str(fmt.definition.get("cta_text") or "Link in bio"),
        },
        "variant": script.get("variant") or {},
    }


async def _render(folder: Path, props: dict[str, Any], services: Services) -> Path:
    out = folder / "out.mp4"
    await asyncio.to_thread(
        services.renderer.render, folder / "template", props, folder / "public", out
    )
    return out


async def _ask_fix(
    video_id: UUID, folder: Path, problems: list[str], services: Services, *, render_error: bool
) -> dict[str, Any]:
    """Tell the format's video agent, in its own chat, what went wrong. Returns its decision."""
    from vmp.agents import chat  # the chat imports the agents' tools, which import this module

    box: dict[str, Any] = {}
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        assert video is not None
        session = chat.get_or_create_session(
            db,
            "video",
            project_id=video.project_id,
            profile_id=video.profile_id,
            format_id=video.format_id,
        )
        session_id = session.id
        text = video_agents.fix_message(video, folder, problems, render_error=render_error)
    result = await chat.run_turn(
        session_id, text, services.runner, adapt=video_agents.fix_adapter(folder, box)
    )
    decision = box.get("decision")
    if decision is None:
        if result.is_error:
            raise ProductionUnavailable(f"The video agent could not respond: {result.error}")
        # No decision is treated as "start over": the safest reading.
        return {"action": "regenerate", "note": ""}
    return decision


def _adopt_fix(video_id: UUID, note: str) -> None:
    """The agent fixed the format's template: save it and render this video from it."""
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        assert video is not None
        fmt = db.get(m.Format, video.format_id)
        assert fmt is not None
        ws.adopt_working_template(db, video, fmt, note or "Fix found during production")


async def _render_with_recovery(
    video_id: UUID, folder: Path, props: dict[str, Any], services: Services, varied: bool
) -> Path:
    """Render. A failed variation is thrown away; another failure goes to the video agent once."""
    try:
        return await _render(folder, props, services)
    except RenderError as first:
        error = str(first)
    if varied:
        with session_scope() as db:
            video = db.get(m.Video, video_id)
            assert video is not None
            fmt = db.get(m.Format, video.format_id)
            assert fmt is not None
            ws.reset_video_template(video, fmt)
        try:
            return await _render(folder, props, services)
        except RenderError as second:
            error = str(second)
    decision = await _ask_fix(video_id, folder, [error], services, render_error=True)
    if decision["action"] != "fix":
        raise ProductionError(f"The render failed and was not fixed: {error[:1500]}")
    _adopt_fix(video_id, decision["note"])
    try:
        return await _render(folder, props, services)
    except RenderError as again:
        raise ProductionError(f"The render failed twice: {str(again)[:1500]}") from again


async def _produce(video_id: UUID, services: Services) -> None:
    settings = get_settings()
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        if video is None:
            raise ProductionError("The video no longer exists.")
        fmt = db.get(m.Format, video.format_id)
        assert fmt is not None
        ws.ensure_template(fmt)
        folder = ws.prepare_video_dir(db, video, fmt)
        vary = should_vary(db, video)
        video.error = ""
        video.review = {}

    content = Content()
    feedback: list[str] | None = None
    need_script = True
    varied = False
    last_review: ReviewResult | None = None

    for attempt in range(1, settings.max_review_attempts + 1):
        _set(video_id, attempts=attempt)
        if need_script:
            content.script = await _write_script(video_id, services, feedback)
            content.speech = await _voice(video_id, folder, content.script, services)
            with session_scope() as db:
                video = db.get(m.Video, video_id)
                assert video is not None
                fmt = db.get(m.Format, video.format_id)
                assert fmt is not None
                content.props = _build_props(
                    db, video, fmt, content.script, content.speech, folder, services
                )
                if vary and not varied:
                    request = video_agents.variation_request(db, video, fmt, folder)
                else:
                    request = None
            if request is not None:
                varied = True
                await run_request(services.runner, request)
            need_script = False

        out = await _render_with_recovery(video_id, folder, content.props, services, varied)
        _set(video_id, status="rendered")

        try:
            review = await review_video(
                video_id, folder, out, float(content.speech["durationSeconds"]), services
            )
        except ReviewUnavailable as exc:
            raise ProductionUnavailable(str(exc)) from exc
        last_review = review
        _set(video_id, review={**review.as_dict(), "attempt": attempt})

        # Kept whatever the verdict, so the owner can watch what the review saw. Only a video
        # that passed review can be published.
        key = f"projects/{video.project_id}/videos/{video_id}.mp4"
        await asyncio.to_thread(services.storage.save_file, key, out, "video/mp4")
        with session_scope() as db:
            kept = db.get(m.Video, video_id)
            assert kept is not None
            kept.storage_key = key

        if review.passed:
            with session_scope() as db:
                video = db.get(m.Video, video_id)
                assert video is not None
                video.status = "reviewed"
                video.duration_seconds = review.duration or video.duration_seconds
                hook = db.get(m.Hook, video.hook_id) if video.hook_id else None
                if hook is not None:
                    hook.use_count += 1
                    hook.last_used_at = m.now()
            return

        if attempt == settings.max_review_attempts:
            break
        decision = await _ask_fix(video_id, folder, review.problems, services, render_error=False)
        if decision["action"] == "fix":
            _adopt_fix(video_id, decision["note"])
        else:
            need_script = True
            feedback = review.problems

    problems = "; ".join(last_review.problems) if last_review else "unknown"
    raise ProductionError(
        f"The video did not pass review after {settings.max_review_attempts} attempts: {problems}"
    )


async def produce(video_id: UUID, services: Services) -> str:
    """Produce the video. Returns its final status: `reviewed` or `failed`.

    Raises `ProductionUnavailable` when a service is down, so the job can be retried later.
    """
    try:
        await _produce(video_id, services)
    except ProductionUnavailable:
        raise
    except Exception as exc:
        if not isinstance(exc, ProductionError):
            log.exception("production of video %s crashed", video_id)
        message = str(exc) if isinstance(exc, ProductionError) else f"{type(exc).__name__}: {exc}"
        with session_scope() as db:
            video = db.get(m.Video, video_id)
            if video is not None:
                video.status = "failed"
                video.error = message[:4000]
                notify_project(
                    db,
                    video.project_id,
                    profile_id=video.profile_id,
                    kind="video_failed",
                    severity="error",
                    title="A video could not be produced",
                    body=message[:2000],
                    link=f"/videos/{video.id}",
                )
        return "failed"
    return "reviewed"
