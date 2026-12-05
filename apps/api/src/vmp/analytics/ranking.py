"""Relative ranking of a profile's formats and of the hooks inside a format.

There is no install tracking. Formats are compared with each other on views per video, plus
the completion rate (TikTok) and the skip rate (Instagram) where both sides report them.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.analytics.metrics import latest_snapshots

WEIGHTS = {"views": 0.6, "completion": 0.2, "retention": 0.2}


@dataclass
class VideoStats:
    video: m.Video
    published_at: datetime | None
    views: int | None
    completion_rate: float | None
    skip_rate: float | None
    profile_views: int | None
    urls: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "video_id": str(self.video.id),
            "idea": self.video.idea,
            "hook_id": str(self.video.hook_id) if self.video.hook_id else None,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "views": self.views,
            "completion_rate": self.completion_rate,
            "skip_rate": self.skip_rate,
            "profile_views": self.profile_views,
            "urls": self.urls,
        }


def week_window(profile: m.Profile, week_start: date) -> tuple[datetime, datetime]:
    """The week as UTC times: Monday 00:00 to the next Monday 00:00 in the profile's zone."""
    try:
        zone = ZoneInfo(profile.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("UTC")
    start = datetime.combine(week_start, time(0), tzinfo=zone)
    end = datetime.combine(week_start + timedelta(days=7), time(0), tzinfo=zone)
    return start.astimezone(UTC), end.astimezone(UTC)


def _sum(values: list[int | None]) -> int | None:
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _mean(values: list[Any]) -> float | None:
    present = [float(v) for v in values if v is not None]
    return sum(present) / len(present) if present else None


def _round(value: float | None, digits: int = 4) -> float | None:
    return round(value, digits) if value is not None else None


def video_stats(
    db: Session,
    *,
    profile_id: UUID | None = None,
    format_id: UUID | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[VideoStats]:
    """Published videos with their latest numbers, summed over platforms."""
    query = select(m.Post).where(m.Post.status == "published")
    if format_id is not None:
        query = query.join(m.Video, m.Video.id == m.Post.video_id).where(
            m.Video.format_id == format_id
        )
    if profile_id is not None:
        query = query.where(m.Post.profile_id == profile_id)
    if start is not None:
        query = query.where(m.Post.published_at >= start)
    if end is not None:
        query = query.where(m.Post.published_at < end)
    posts = list(db.scalars(query))
    if not posts:
        return []
    videos = {
        v.id: v
        for v in db.scalars(select(m.Video).where(m.Video.id.in_({p.video_id for p in posts})))
        if format_id is None or v.format_id == format_id
    }
    snapshots = latest_snapshots(db, [p.id for p in posts if p.video_id in videos])
    by_video: dict[UUID, list[m.Post]] = {}
    for post in posts:
        if post.video_id in videos:
            by_video.setdefault(post.video_id, []).append(post)

    stats = []
    for video_id, video_posts in by_video.items():
        snaps = {p.platform: snapshots.get(p.id) for p in video_posts}
        present = [s for s in snaps.values() if s is not None]
        tiktok, instagram = snaps.get("tiktok"), snaps.get("instagram")
        times = [p.published_at for p in video_posts if p.published_at]
        stats.append(
            VideoStats(
                video=videos[video_id],
                published_at=min(times) if times else None,
                views=_sum([s.views for s in present]),
                completion_rate=tiktok.completion_rate if tiktok else None,
                skip_rate=instagram.skip_rate if instagram else None,
                profile_views=_sum([s.profile_views for s in present]),
                urls=[p.post_url for p in video_posts if p.post_url],
            )
        )
    stats.sort(key=lambda s: (s.published_at or datetime.min.replace(tzinfo=UTC), str(s.video.id)))
    return stats


def total_posts(db: Session, format_id: UUID) -> int:
    """How many videos of the format have been published, ever."""
    return int(
        db.scalar(
            select(func.count(func.distinct(m.Post.video_id)))
            .join(m.Video, m.Video.id == m.Post.video_id)
            .where(m.Video.format_id == format_id, m.Post.status == "published")
        )
        or 0
    )


def score(rows: list[dict[str, Any]]) -> None:
    """Give each row a score between 0 and 1, relative to the best row on each metric.

    A metric takes part only when every row has it, so a platform that reports nothing for one
    format does not decide the ranking.
    """
    parts: dict[str, list[float]] = {}
    views = [r["views_per_video"] for r in rows]
    completion = [r["completion_rate"] for r in rows]
    retention = [None if r["skip_rate"] is None else 1 - r["skip_rate"] for r in rows]
    for name, values in (("views", views), ("completion", completion), ("retention", retention)):
        present = [float(v) for v in values if v is not None]
        if rows and len(present) == len(rows) and max(present) > 0:
            best = max(present)
            parts[name] = [v / best for v in present]
    weight = sum(WEIGHTS[name] for name in parts)
    for index, row in enumerate(rows):
        if not parts:
            row["score"] = 0.0
            continue
        row["score"] = round(
            sum(WEIGHTS[name] * values[index] for name, values in parts.items()) / weight, 4
        )


def rank_formats(db: Session, profile: m.Profile, week_start: date) -> list[dict[str, Any]]:
    """The profile's formats that have measured videos in the week, best first."""
    start, end = week_window(profile, week_start)
    stats = [
        s
        for s in video_stats(db, profile_id=profile.id, start=start, end=end)
        if s.views is not None
    ]
    by_format: dict[UUID, list[VideoStats]] = {}
    for item in stats:
        by_format.setdefault(item.video.format_id, []).append(item)

    rows: list[dict[str, Any]] = []
    for format_id, items in by_format.items():
        fmt = db.get(m.Format, format_id)
        if fmt is None:
            continue
        views = _mean([s.views for s in items])
        profile_views = _mean([s.profile_views for s in items])
        rows.append(
            {
                "format_id": str(fmt.id),
                "name": fmt.name,
                "status": fmt.status,
                "is_test": fmt.is_test,
                "cta_style": fmt.cta_style,
                "videos": len(items),
                "total_posts": total_posts(db, fmt.id),
                "views_per_video": round(views) if views is not None else None,
                "completion_rate": _round(_mean([s.completion_rate for s in items])),
                "skip_rate": _round(_mean([s.skip_rate for s in items])),
                "profile_views_per_video": (
                    round(profile_views) if profile_views is not None else None
                ),
            }
        )
    score(rows)
    rows.sort(key=lambda r: (-r["score"], -(r["views_per_video"] or 0), r["name"]))
    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
    return rows


def rank_hooks(db: Session, fmt: m.Format) -> list[dict[str, Any]]:
    """The format's hooks that have measured videos, best first, over all time."""
    stats = [s for s in video_stats(db, format_id=fmt.id) if s.views is not None]
    by_hook: dict[UUID, list[VideoStats]] = {}
    for item in stats:
        if item.video.hook_id is not None:
            by_hook.setdefault(item.video.hook_id, []).append(item)
    rows: list[dict[str, Any]] = []
    for hook_id, items in by_hook.items():
        hook = db.get(m.Hook, hook_id)
        if hook is None:
            continue
        views = _mean([s.views for s in items])
        rows.append(
            {
                "hook_id": str(hook.id),
                "text": hook.text,
                "status": hook.status,
                "videos": len(items),
                "views_per_video": round(views) if views is not None else None,
                "completion_rate": _round(_mean([s.completion_rate for s in items])),
                "skip_rate": _round(_mean([s.skip_rate for s in items])),
            }
        )
    score(rows)
    rows.sort(key=lambda r: (-r["score"], -(r["views_per_video"] or 0), r["text"]))
    return rows


def cta_comparison(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Profile visits per video for each call-to-action style among the ranked formats."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row["cta_style"], []).append(row)
    result = []
    for style, items in groups.items():
        visits = _mean([r["profile_views_per_video"] for r in items])
        views = _mean([r["views_per_video"] for r in items])
        result.append(
            {
                "cta_style": style,
                "formats": [r["name"] for r in items],
                "profile_views_per_video": round(visits) if visits is not None else None,
                "views_per_video": round(views) if views is not None else None,
            }
        )
    return sorted(result, key=lambda r: -(r["profile_views_per_video"] or 0))


def profile_metrics(db: Session, profile: m.Profile, week_start: date) -> dict[str, Any]:
    """Everything the analytics agent and the reports page need for one week."""
    start, end = week_window(profile, week_start)
    ranked = rank_formats(db, profile, week_start)
    week_stats = video_stats(db, profile_id=profile.id, start=start, end=end)
    formats = []
    for row in ranked:
        fmt = db.get(m.Format, UUID(row["format_id"]))
        assert fmt is not None
        formats.append(
            {
                **row,
                "hooks": rank_hooks(db, fmt),
                "videos_this_week": [
                    s.as_dict() for s in week_stats if s.video.format_id == fmt.id
                ],
            }
        )
    return {
        "week_start": week_start.isoformat(),
        "formats": formats,
        "cta_styles": cta_comparison(ranked),
        "note": "" if ranked else "No metrics are available for this week.",
    }
