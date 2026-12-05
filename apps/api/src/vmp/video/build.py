"""Build a proposed format in the background: hooks, template, sample videos."""

import asyncio
import logging
from uuid import UUID

from sqlalchemy import func, select

from vmp import models as m
from vmp.agents import chat
from vmp.db import session_scope
from vmp.notifications import notify_project
from vmp.services import Services
from vmp.settings import get_settings
from vmp.video import pipeline, preview
from vmp.video import workspace as ws
from vmp.video.render import RenderError

log = logging.getLogger("vmp.build")

ALONE = " Nobody is in this chat right now, so do not ask questions; decide yourself."


class BuildError(Exception):
    pass


async def _turn(role: str, fmt_id: UUID, text: str, services: Services) -> chat.TurnResult:
    with session_scope() as db:
        fmt = db.get(m.Format, fmt_id)
        assert fmt is not None
        session = chat.get_or_create_session(
            db, role, project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id
        )
        session_id = session.id
    result = await chat.run_turn(session_id, text + ALONE, services.runner)
    if result.is_error:
        raise BuildError(f"The {role.replace('_', ' ')} agent failed: {result.error}")
    return result


def _render_error(fmt_id: UUID, services: Services) -> str:
    """Render one still of the working template. Returns the error, or an empty string."""
    with session_scope() as db:
        fmt = db.get(m.Format, fmt_id)
        assert fmt is not None
        props = preview.sample_props(db, fmt, services)
        db.expunge(fmt)
    try:
        preview.render_stills(fmt, props, [1.0], services)
    except RenderError as exc:
        return str(exc)[:2000]
    return ""


async def _build(format_id: UUID, services: Services) -> None:
    settings = get_settings()

    await _turn(
        "hook_research",
        format_id,
        "This format was just approved for building. Build its first hook list: at least "
        "twelve hooks of varied types, saved with `save_hooks`.",
        services,
    )
    with session_scope() as db:
        hooks = db.scalar(
            select(func.count()).select_from(m.Hook).where(m.Hook.format_id == format_id)
        )
        if not hooks:
            raise BuildError("The hook research agent saved no hooks.")
        fmt = db.get(m.Format, format_id)
        assert fmt is not None
        ws.ensure_template(fmt)
        ws.save_version(db, fmt, "Starter template")

    await _turn(
        "video",
        format_id,
        "This format was just approved for building. Turn the starter template into this "
        "format's template, following its description, structure and visual style. Check your "
        "work with `render_preview`, then call `save_template_version`.",
        services,
    )
    error = await asyncio.to_thread(_render_error, format_id, services)
    if error:
        await _turn(
            "video",
            format_id,
            "The template does not render. Fix it, check with `render_preview`, then call "
            f"`save_template_version`. The error:\n{error}",
            services,
        )
        error = await asyncio.to_thread(_render_error, format_id, services)
        if error:
            raise BuildError(f"The template does not render: {error[:500]}")
    with session_scope() as db:
        fmt = db.get(m.Format, format_id)
        assert fmt is not None
        ws.save_version(db, fmt, "Built by the video agent")
        video_ids = []
        for _ in range(max(1, settings.sample_videos_per_format)):
            video = m.Video(
                project_id=fmt.project_id,
                profile_id=fmt.profile_id,
                format_id=fmt.id,
                is_sample=True,
            )
            db.add(video)
            db.flush()
            video_ids.append(video.id)

    good = 0
    for video_id in video_ids:
        try:
            status = await pipeline.produce(video_id, services)
        except pipeline.ProductionUnavailable as exc:
            raise BuildError(f"A sample video could not be produced: {exc}") from exc
        good += status == "reviewed"
    if not good:
        raise BuildError("None of the sample videos passed review.")


async def build_format(format_id: UUID, services: Services) -> bool:
    """Build the format. Ends `awaiting_approval`, or back at `candidate` with a notice."""
    with session_scope() as db:
        fmt = db.get(m.Format, format_id)
        if fmt is None or fmt.status != "building":
            return False
    try:
        await _build(format_id, services)
    except Exception as exc:
        if not isinstance(exc, BuildError):
            log.exception("build of format %s crashed", format_id)
        message = str(exc) if isinstance(exc, BuildError) else f"{type(exc).__name__}: {exc}"
        with session_scope() as db:
            fmt = db.get(m.Format, format_id)
            if fmt is not None and fmt.status == "building":
                fmt.status = "candidate"
                notify_project(
                    db,
                    fmt.project_id,
                    profile_id=fmt.profile_id,
                    kind="format_build_failed",
                    severity="error",
                    title=f'The format "{fmt.name}" could not be built',
                    body=message[:2000],
                    link=f"/formats/{fmt.id}",
                )
        return False
    with session_scope() as db:
        fmt = db.get(m.Format, format_id)
        if fmt is None or fmt.status != "building":
            return False
        fmt.status = "awaiting_approval"
        notify_project(
            db,
            fmt.project_id,
            profile_id=fmt.profile_id,
            kind="format_ready",
            title=f'The format "{fmt.name}" is ready for your approval',
            body="Watch the sample videos, then approve or reject it.",
            link="/approvals",
        )
    return True
