"""Job kinds and the functions that run them.

A handler receives the job's payload, plus `_attempt` and `_max_attempts`. Raising makes the
worker retry the job; returning normally ends it.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select

from vmp import models as m
from vmp.db import session_scope

HANDLERS: dict[str, Callable[[dict[str, Any]], Any]] = {}

# A slot whose production has not started this long after its time is dropped, not posted late.
SLOT_GRACE = timedelta(minutes=15)
# Scheduling closer to the slot than this is pointless: publish at once instead.
SCHEDULE_MARGIN = timedelta(minutes=3)
STATUS_EVERY = timedelta(minutes=10)
STATUS_CHECKS = 150  # about a day


def handler(kind: str):
    """Register a function as the handler for a job kind."""

    def register(func):
        HANDLERS[kind] = func
        return func

    return register


@handler("schedule_tick")
def schedule_tick(payload: dict[str, Any]) -> None:
    """Enqueue what is due. The next tick is queued even when this one fails, so one bad
    tick never stops the schedule."""
    from vmp.db import get_sessionmaker
    from vmp.jobs import scheduler

    now = m.now()
    try:
        with get_sessionmaker()() as db:
            scheduler.tick(db, now)
    finally:
        with get_sessionmaker()() as db:
            scheduler.ensure_tick(db, after=now)
            db.commit()


def _skip_slot(video_id: UUID, reason: str, *, notice: bool = True) -> None:
    from vmp.notifications import notify_project

    with session_scope() as db:
        video = db.get(m.Video, video_id)
        if video is None:
            return
        video.status = "skipped"
        video.error = reason[:4000]
        if not notice:
            return
        when = video.slot_at.isoformat(timespec="minutes") if video.slot_at else "a slot"
        notify_project(
            db,
            video.project_id,
            profile_id=video.profile_id,
            kind="slot_skipped",
            severity="error",
            title=f"The post planned for {when} was skipped",
            body=reason[:2000],
            link=f"/videos/{video.id}",
        )


@handler("produce_slot")
async def produce_slot(payload: dict[str, Any]) -> None:
    """Produce the video of one posting slot and hand it to upload-post.

    Retry then skip. A video that fails its reviews is skipped at once: the pipeline has
    already tried twice. A service that is down, or any other error, is retried until the
    last attempt, which marks the slot skipped. A slot is never posted long after its time.
    """
    from vmp.jobs import queue, scheduler
    from vmp.services import get_services
    from vmp.settings import get_settings
    from vmp.video import pipeline, publish

    services = get_services()
    profile_id = UUID(payload["profile_id"])
    slot = datetime.fromisoformat(payload["slot_at"])
    last_attempt = int(payload.get("_attempt", 1)) >= int(payload.get("_max_attempts", 1))
    too_late = slot + timedelta(minutes=get_settings().slot_late_minutes)

    with session_scope() as db:
        profile = db.get(m.Profile, profile_id)
        if profile is None or profile.paused:
            return
        video = db.scalar(
            select(m.Video).where(m.Video.profile_id == profile_id, m.Video.slot_at == slot)
        )
        if video is None:
            if m.now() > slot + SLOT_GRACE:
                return
            fmt = scheduler.format_for_slot(db, profile, slot)
            if fmt is None:
                return
            video = m.Video(
                project_id=profile.project_id,
                profile_id=profile.id,
                format_id=fmt.id,
                slot_at=slot,
            )
            db.add(video)
            db.flush()
        elif video.status in ("scheduled", "published", "skipped"):
            return
        else:
            fmt = db.get(m.Format, video.format_id)
        video_id, status = video.id, video.status
        stopped = fmt is None or fmt.status != "live" or fmt.paused

    if stopped:
        _skip_slot(video_id, "The format was paused or retired before this slot.", notice=False)
        return
    if m.now() > too_late:
        _skip_slot(video_id, "The video was not ready in time, so the slot was dropped.")
        return

    try:
        if status != "reviewed":
            status = await pipeline.produce(video_id, services)
        if status != "reviewed":
            with session_scope() as db:
                failed = db.get(m.Video, video_id)
                reason = failed.error if failed else "The video could not be produced."
            _skip_slot(video_id, reason)
            return
        if m.now() > too_late:
            _skip_slot(video_id, "The video was not ready in time, so the slot was dropped.")
            return
        with session_scope() as db:
            video = db.get(m.Video, video_id)
            assert video is not None
            now = m.now()
            scheduled_at = slot if slot > now + SCHEDULE_MARGIN else None
            publish.publish(db, video, services, scheduled_at=scheduled_at)
            queue.enqueue(
                db,
                "check_post_status",
                {"video_id": str(video_id), "n": 0},
                run_at=max(slot, now) + timedelta(minutes=5),
                dedupe_key=f"status:{video_id}:0",
            )
    except Exception as exc:
        if not last_attempt:
            raise
        _skip_slot(video_id, f"{type(exc).__name__}: {exc}")


@handler("produce_video")
async def produce_video(payload: dict[str, Any]) -> None:
    """Produce one video that is not tied to a slot (a sample, or a manual retry)."""
    from vmp.services import get_services
    from vmp.video import pipeline

    try:
        await pipeline.produce(UUID(payload["video_id"]), get_services())
        if "chain" in payload:  # a sample the video agent ordered: it hears how it ended
            from vmp.video import followup

            await followup.tell_agent(
                UUID(payload["video_id"]), int(payload["chain"]), get_services()
            )
    except pipeline.ProductionUnavailable as exc:
        if int(payload.get("_attempt", 1)) < int(payload.get("_max_attempts", 1)):
            raise
        with session_scope() as db:
            video = db.get(m.Video, UUID(payload["video_id"]))
            if video is not None:
                video.status = "failed"
                video.error = str(exc)[:4000]


@handler("check_post_status")
def check_post_status(payload: dict[str, Any]) -> None:
    """Ask upload-post whether the video's posts are out; ask again later while pending."""
    from vmp.clients.uploadpost import UploadPostError
    from vmp.jobs import queue
    from vmp.notifications import notify_project
    from vmp.services import get_services
    from vmp.video import publish

    video_id = UUID(payload["video_id"])
    count = int(payload.get("n", 0))
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        if video is None:
            return
        try:
            done = publish.refresh_status(db, video, get_services())
        except UploadPostError:
            done = False
        if done:
            return
        if count + 1 >= STATUS_CHECKS:
            notify_project(
                db,
                video.project_id,
                profile_id=video.profile_id,
                kind="post_status_unknown",
                severity="warning",
                title="A post was handed over but never confirmed as published",
                body="upload-post still reports it as pending after a day.",
                link=f"/videos/{video.id}",
            )
            return
        queue.enqueue(
            db,
            "check_post_status",
            {"video_id": str(video_id), "n": count + 1},
            run_at=m.now() + STATUS_EVERY,
            dedupe_key=f"status:{video_id}:{count + 1}",
        )


@handler("poll_metrics")
def poll_metrics(payload: dict[str, Any]) -> None:
    from vmp.analytics import metrics
    from vmp.services import get_services

    with session_scope() as db:
        profile = db.get(m.Profile, UUID(payload["profile_id"]))
        if profile is not None:
            metrics.poll_profile(db, profile, get_services())


@handler("weekly_loop")
async def weekly_loop(payload: dict[str, Any]) -> None:
    from vmp.analytics import weekly
    from vmp.services import get_services

    await weekly.run_weekly(
        UUID(payload["profile_id"]), date.fromisoformat(payload["week_start"]), get_services()
    )


@handler("run_research")
async def run_research(payload: dict[str, Any]) -> None:
    """Start the competitor research of a project in the background."""
    from vmp.agents import chat
    from vmp.services import get_services

    project_id = UUID(payload["project_id"])
    with session_scope() as db:
        if db.get(m.Project, project_id) is None:
            return
        session = chat.get_or_create_session(db, "competitor", project_id=project_id)
        session_id = session.id
    await chat.run_turn(
        session_id,
        "The app's profile was just saved. Research its competitors now: find the competing "
        "apps and the accounts that make short videos for the same audience, study their most "
        "viewed videos, and save your findings. Nobody is in this chat right now, so do not "
        "ask questions.",
        get_services().runner,
    )


@handler("build_format")
async def build_format(payload: dict[str, Any]) -> None:
    from vmp.services import get_services
    from vmp.video import build

    await build.build_format(UUID(payload["format_id"]), get_services())


@handler("send_notification_email")
def send_notification_email(payload: dict[str, Any]) -> None:
    """Mail one notice to the owner. A failure is retried by the queue."""
    from vmp.notifications import email_content
    from vmp.services import get_services
    from vmp.settings import get_settings

    settings = get_settings()
    email = get_services().email
    if email is None or not email.configured:
        return
    with session_scope() as db:
        notification = db.get(m.Notification, payload["notification_id"])
        if notification is None:
            return
        subject = notification.title
        text, html = email_content(notification, settings.web_origin)
    email.send(settings.notify_email or settings.owner_email, subject, text, html)


@handler("fetch_repository")
def fetch_repository(payload: dict[str, Any]) -> None:
    """Refresh the read-only copy of a project's repository (ADR-0017)."""
    from vmp import repository

    repository.fetch(UUID(payload["project_id"]))


@handler("check_claude")
async def check_claude(payload: dict[str, Any]) -> None:
    """Ask Claude for one word, to learn whether the configured login still works."""
    from vmp.agents.runner import AgentRequest
    from vmp.notifications import notify, resolve
    from vmp.services import get_services
    from vmp.settings import get_settings

    if not get_settings().claude_configured:
        return  # check_health reports a missing login
    request = AgentRequest(
        role="health_check",
        prompt="Reply with the single word: ok",
        system_prompt="You answer a connection check with one word.",
        max_turns=1,
    )
    error = ""
    async for event in get_services().runner.run(request):
        if event.type == "error" or (event.type == "done" and event.is_error):
            error = error or event.text or "The run ended with an error."
    with session_scope() as db:
        for workspace in db.scalars(select(m.Workspace)):
            if not error:
                resolve(db, workspace.id, "health:claude_login")
                continue
            notify(
                db,
                workspace.id,
                kind="claude_login_failed",
                severity="error",
                title="The Claude login does not work",
                body="A test call to Claude failed, so agents and video production will fail "
                "too. Renew CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY. "
                f"Claude said: {error[:500]}",
                dedupe_key="health:claude_login",
            )


@handler("check_health")
def check_health(payload: dict[str, Any]) -> None:
    """Verify the Claude login and each profile's upload-post accounts.

    Each problem has a key, so it is reported once and cleared when it is over.
    """
    from vmp.clients.uploadpost import NotConfigured, ProfileNotFound, UploadPostError
    from vmp.notifications import notify, resolve
    from vmp.services import get_services
    from vmp.settings import get_settings

    settings = get_settings()
    uploadpost = get_services().uploadpost
    with session_scope() as db:
        for workspace in db.scalars(select(m.Workspace)):
            if settings.claude_configured:
                resolve(db, workspace.id, "health:claude")
            else:
                notify(
                    db,
                    workspace.id,
                    kind="claude_not_configured",
                    severity="error",
                    title="Claude is not configured",
                    body="Set CLAUDE_CODE_OAUTH_TOKEN (or ANTHROPIC_API_KEY). Until then no "
                    "agent can run and no video is produced.",
                    dedupe_key="health:claude",
                )
        rows = db.execute(
            select(m.Profile, m.Project.workspace_id)
            .join(m.Project, m.Project.id == m.Profile.project_id)
            .where(m.Profile.paused.is_(False))
        ).all()
        for profile, workspace_id in rows:
            missing_key = f"health:profile:{profile.id}:missing"
            accounts_key = f"health:profile:{profile.id}:accounts"
            common = {
                "project_id": profile.project_id,
                "profile_id": profile.id,
                "link": f"/profiles/{profile.id}",
            }
            name = profile.name or profile.upload_post_username
            try:
                info = uploadpost.get_profile(profile.upload_post_username)
            except NotConfigured:
                notify(
                    db,
                    workspace_id,
                    kind="upload_post_not_configured",
                    severity="error",
                    title="upload-post is not configured",
                    body="Set UPLOAD_POST_API_KEY. Until then nothing can be posted.",
                    dedupe_key="health:uploadpost",
                )
                continue
            except ProfileNotFound:
                notify(
                    db,
                    workspace_id,
                    kind="upload_post_profile_missing",
                    severity="error",
                    title=f"{name}: the upload-post username was not found",
                    body=f'upload-post has no profile named "{profile.upload_post_username}".',
                    dedupe_key=missing_key,
                    **common,
                )
                continue
            except UploadPostError:
                continue  # a passing outage: look again next time
            resolve(db, workspace_id, "health:uploadpost")
            resolve(db, workspace_id, missing_key)
            not_connected = sorted(set(profile.platforms) - set(info.connected))
            reconnect = sorted(set(info.needs_reauth) & set(profile.platforms))
            if not not_connected and not reconnect:
                resolve(db, workspace_id, accounts_key)
                continue
            parts = []
            if not_connected:
                parts.append(f"Not connected: {', '.join(not_connected)}.")
            if reconnect:
                parts.append(f"Needs reconnecting: {', '.join(reconnect)}.")
            notify(
                db,
                workspace_id,
                kind="account_needs_attention",
                severity="error",
                title=f"{name}: a social account needs attention",
                body=" ".join(parts) + " Fix it in upload-post; posts to it will fail until then.",
                dedupe_key=accounts_key,
                **common,
            )
