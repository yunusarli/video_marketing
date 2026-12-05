"""Fetch post metrics from upload-post and keep them as snapshots."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.clients.uploadpost import UploadPostError, normalize_metrics
from vmp.services import Services

POLL_FOR_DAYS = 35


def poll_profile(
    db: Session, profile: m.Profile, services: Services, now: datetime | None = None
) -> int:
    """Store a new snapshot for each recent published post that has data. Returns how many.

    A post for which upload-post has no data gets no new snapshot, so its previous one stays
    the latest.
    """
    now = now or m.now()
    posts = db.scalars(
        select(m.Post).where(
            m.Post.profile_id == profile.id,
            m.Post.status == "published",
            m.Post.request_id != "",
            m.Post.published_at >= now - timedelta(days=POLL_FOR_DAYS),
        )
    )
    stored = 0
    for post in posts:
        try:
            raw = services.uploadpost.post_analytics(post.request_id, post.platform)
        except UploadPostError:
            continue
        if not isinstance(raw, dict) or not raw:
            continue
        values = normalize_metrics(post.platform, raw)
        if all(value is None for value in values.values()):
            continue
        db.add(
            m.MetricSnapshot(
                project_id=post.project_id,
                profile_id=post.profile_id,
                post_id=post.id,
                captured_at=now,
                raw=raw,
                **values,
            )
        )
        stored += 1
    db.flush()
    return stored


def latest_snapshots(db: Session, post_ids: list[UUID]) -> dict[UUID, m.MetricSnapshot]:
    """The newest snapshot of each post."""
    if not post_ids:
        return {}
    rows = db.scalars(
        select(m.MetricSnapshot)
        .where(m.MetricSnapshot.post_id.in_(post_ids))
        .order_by(m.MetricSnapshot.captured_at, m.MetricSnapshot.id)
    )
    # Later rows overwrite earlier ones, so the newest of each post is what remains.
    return {snapshot.post_id: snapshot for snapshot in rows}
