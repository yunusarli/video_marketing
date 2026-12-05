from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.analytics.metrics import latest_snapshots
from vmp.api.deps import Db, FormatDep, ProfileDep, get_video
from vmp.jobs import queue
from vmp.services import get_services
from vmp.video import publish
from vmp.video import workspace as ws

router = APIRouter(prefix="/api", tags=["videos"])

VideoDep = Annotated[m.Video, Depends(get_video)]


class PostOut(BaseModel):
    platform: str
    status: str
    post_url: str
    scheduled_at: datetime | None
    published_at: datetime | None
    error: str
    views: int | None = None
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    completion_rate: float | None = None
    skip_rate: float | None = None


class VideoOut(BaseModel):
    id: UUID
    project_id: UUID
    profile_id: UUID
    format_id: UUID
    hook_id: UUID | None
    status: str
    is_sample: bool
    slot_at: datetime | None
    idea: str
    script: str
    caption: str
    hashtags: list[str]
    template_version: int | None
    duration_seconds: float | None
    review: dict[str, Any]
    attempts: int
    error: str
    url: str
    views: int | None
    posts: list[PostOut]
    created_at: datetime


def videos_out(db: Session, videos: list[m.Video]) -> list[VideoOut]:
    """Videos with a link to their file, their posts and the latest numbers of each post."""
    storage = get_services().storage
    posts = (
        list(db.scalars(select(m.Post).where(m.Post.video_id.in_([v.id for v in videos]))))
        if videos
        else []
    )
    snapshots = latest_snapshots(db, [p.id for p in posts])
    by_video: dict[UUID, list[PostOut]] = {}
    for post in sorted(posts, key=lambda p: p.platform, reverse=True):
        snap = snapshots.get(post.id)
        by_video.setdefault(post.video_id, []).append(
            PostOut(
                platform=post.platform,
                status=post.status,
                post_url=post.post_url,
                scheduled_at=post.scheduled_at,
                published_at=post.published_at,
                error=post.error,
                views=snap.views if snap else None,
                likes=snap.likes if snap else None,
                comments=snap.comments if snap else None,
                shares=snap.shares if snap else None,
                completion_rate=snap.completion_rate if snap else None,
                skip_rate=snap.skip_rate if snap else None,
            )
        )
    result = []
    for video in videos:
        video_posts = by_video.get(video.id, [])
        views = [p.views for p in video_posts if p.views is not None]
        result.append(
            VideoOut(
                id=video.id,
                project_id=video.project_id,
                profile_id=video.profile_id,
                format_id=video.format_id,
                hook_id=video.hook_id,
                status=video.status,
                is_sample=video.is_sample,
                slot_at=video.slot_at,
                idea=video.idea,
                script=video.script,
                caption=video.caption,
                hashtags=video.hashtags,
                template_version=video.template_version,
                duration_seconds=video.duration_seconds,
                review=video.review,
                attempts=video.attempts,
                error=video.error,
                url=storage.url(video.storage_key) if video.storage_key else "",
                views=sum(views) if views else None,
                posts=video_posts,
                created_at=video.created_at,
            )
        )
    return result


@router.get("/formats/{format_id}/videos", response_model=list[VideoOut])
def list_format_videos(fmt: FormatDep, db: Db, limit: int = 50):
    videos = db.scalars(
        select(m.Video)
        .where(m.Video.format_id == fmt.id)
        .order_by(m.Video.created_at.desc())
        .limit(min(limit, 200))
    ).all()
    return videos_out(db, list(videos))


@router.get("/profiles/{profile_id}/videos", response_model=list[VideoOut])
def list_profile_videos(
    profile: ProfileDep, db: Db, limit: int = 50, video_status: str | None = None
):
    query = select(m.Video).where(m.Video.profile_id == profile.id)
    if video_status:
        query = query.where(m.Video.status == video_status)
    videos = db.scalars(query.order_by(m.Video.created_at.desc()).limit(min(limit, 200))).all()
    return videos_out(db, list(videos))


@router.post("/formats/{format_id}/videos/sample", response_model=VideoOut)
def order_sample(fmt: FormatDep, db: Db):
    """Produce one sample video of the format in the background. It is not posted."""
    ws.ensure_template(fmt)
    ws.save_version(db, fmt, "Before a sample video")
    video = m.Video(
        project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id, is_sample=True
    )
    db.add(video)
    db.flush()
    queue.enqueue(db, "produce_video", {"video_id": str(video.id)})
    db.commit()
    return videos_out(db, [video])[0]


@router.get("/videos/{video_id}", response_model=VideoOut)
def read_video(video: VideoDep, db: Db):
    return videos_out(db, [video])[0]


@router.post("/videos/{video_id}/retry", response_model=VideoOut)
def retry_video(video: VideoDep, db: Db):
    """Produce a failed or skipped video again. It is not posted on its own afterwards."""
    if video.status not in ("failed", "skipped"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a failed video can be retried")
    video.status = "planned"
    video.error = ""
    queue.enqueue(db, "produce_video", {"video_id": str(video.id)})
    db.commit()
    return videos_out(db, [video])[0]


@router.post("/videos/{video_id}/publish", response_model=VideoOut)
def publish_video(video: VideoDep, db: Db):
    """Post the video now, on the owner's request. A video is never posted twice."""
    already = bool(publish.posts_of(db, video))
    try:
        publish.publish(db, video, get_services())
    except publish.PublishError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    if not already:
        queue.enqueue(
            db,
            "check_post_status",
            {"video_id": str(video.id), "n": 0},
            run_at=m.now(),
            dedupe_key=f"status:{video.id}:0",
        )
    db.commit()
    return videos_out(db, [video])[0]


@router.delete("/videos/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_video(video: VideoDep, db: Db):
    if video.status in ("scheduled", "published"):
        raise HTTPException(status.HTTP_409_CONFLICT, "A posted video cannot be deleted")
    key = video.storage_key
    db.delete(video)
    db.commit()
    if key:
        get_services().storage.delete(key)
