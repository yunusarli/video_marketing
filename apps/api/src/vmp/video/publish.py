"""Hands a reviewed video to upload-post and follows it until it is published (ADR-0008)."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.clients.uploadpost import UploadPostError
from vmp.notifications import notify_project
from vmp.services import Services
from vmp.settings import get_settings

DONE = {"completed", "published", "success"}
FAILED = {"failed", "error"}


class PublishError(Exception):
    pass


def caption_with_hashtags(video: m.Video) -> str:
    tags = " ".join(f"#{tag}" for tag in video.hashtags)
    return f"{video.caption} {tags}".strip()


def posts_of(db: Session, video: m.Video) -> list[m.Post]:
    return list(db.scalars(select(m.Post).where(m.Post.video_id == video.id)))


def publish(
    db: Session, video: m.Video, services: Services, scheduled_at: datetime | None = None
) -> list[m.Post]:
    """Send the video to upload-post for the profile's platforms.

    Idempotent: a video that already has posts is not sent again.
    """
    # Lock the video, so two runs (a double click, a job racing the button) cannot both send.
    db.flush()
    db.execute(select(m.Video.id).where(m.Video.id == video.id).with_for_update())
    existing = posts_of(db, video)
    if existing:
        return existing
    if video.status != "reviewed" or not video.storage_key:
        raise PublishError("Only a video that passed review can be published.")
    profile = db.get(m.Profile, video.profile_id)
    if profile is None:
        raise PublishError("The video's profile no longer exists.")
    platforms = list(profile.platforms) or ["tiktok", "instagram"]
    # A file on this machine is sent as it is; a file in a bucket is handed over as a link.
    file = services.storage.local_path(video.storage_key)
    url = "" if file else services.storage.url(video.storage_key, timedelta(days=2))
    try:
        result = services.uploadpost.upload_video(
            user=profile.upload_post_username,
            platforms=platforms,
            video_url=url,
            video_file=file,
            caption=caption_with_hashtags(video),
            scheduled_at=scheduled_at,
            timezone=profile.timezone,
            is_ai_generated=video.uses_generated_images,
            idempotency_key=str(video.id),
            youtube_privacy=get_settings().youtube_privacy,
        )
    except UploadPostError as exc:
        raise PublishError(str(exc)) from exc
    posts = [
        m.Post(
            project_id=video.project_id,
            profile_id=video.profile_id,
            video_id=video.id,
            platform=platform,
            request_id=result.request_id,
            upload_job_id=result.job_id,
            status="scheduled" if scheduled_at else "submitted",
            scheduled_at=scheduled_at,
        )
        for platform in platforms
    ]
    db.add_all(posts)
    video.status = "scheduled"
    video.error = ""
    db.flush()
    return posts


def refresh_status(db: Session, video: m.Video, services: Services) -> bool:
    """Update the video's posts from upload-post. Returns True when nothing is pending."""
    posts = posts_of(db, video)
    if not posts:
        return True
    pending = [p for p in posts if p.status in ("submitted", "scheduled")]
    if pending:
        first = pending[0]
        status = services.uploadpost.get_status(
            request_id=first.request_id, job_id="" if first.request_id else first.upload_job_id
        )
        for post in pending:
            platform = status.platforms.get(post.platform)
            if platform is None:
                continue
            if platform.status in DONE:
                post.status = "published"
                post.published_at = m.now()
                post.platform_post_id = platform.platform_post_id or post.platform_post_id
                post.post_url = platform.post_url or post.post_url
            elif platform.status in FAILED:
                post.status = "failed"
                post.error = platform.error or "upload-post reported a failure"
                notify_project(
                    db,
                    video.project_id,
                    profile_id=video.profile_id,
                    kind="post_failed",
                    severity="error",
                    title=f"A post to {post.platform} failed",
                    body=post.error,
                    link=f"/videos/{video.id}",
                )
    if any(p.status in ("submitted", "scheduled") for p in posts):
        db.flush()
        return False
    if any(p.status == "published" for p in posts):
        video.status = "published"
    else:
        video.status = "failed"
        video.error = "; ".join(f"{p.platform}: {p.error}" for p in posts)
    db.flush()
    return True


def cancel_scheduled(
    db: Session,
    services: Services,
    *,
    format_id: Any = None,
    profile_id: Any = None,
    project_id: Any = None,
) -> int:
    """Cancel posts that upload-post holds for a later time. Returns how many videos.

    Used when a format is retired or a profile or project is deleted, so nothing of theirs
    goes out afterwards. A post that upload-post refuses to cancel is left as it is.
    """
    query = select(m.Video).where(m.Video.status == "scheduled")
    if format_id is not None:
        query = query.where(m.Video.format_id == format_id)
    if profile_id is not None:
        query = query.where(m.Video.profile_id == profile_id)
    if project_id is not None:
        query = query.where(m.Video.project_id == project_id)
    cancelled = 0
    for video in db.scalars(query):
        posts = [p for p in posts_of(db, video) if p.status == "scheduled" and p.upload_job_id]
        done: set[str] = set()
        failed: set[str] = set()
        for post in posts:
            job_id = post.upload_job_id
            if job_id not in done and job_id not in failed:
                try:
                    services.uploadpost.cancel_scheduled(job_id)
                    done.add(job_id)
                except UploadPostError:
                    failed.add(job_id)
            if job_id in done:
                post.status = "cancelled"
        if posts and all(p.status == "cancelled" for p in posts):
            video.status = "skipped"
            video.error = "Cancelled before posting."
            cancelled += 1
    db.flush()
    return cancelled
