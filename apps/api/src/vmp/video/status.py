"""Where a video is in its production, in words an agent or the owner can act on."""

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vmp import models as m

# Still being worked on, or meant to be.
IN_THE_WORKS = ("planned", "scripted", "voiced", "rendered")
# Jobs that keep the worker busy for minutes.
LONG_JOBS = ("produce_video", "build_format")
# A running job refreshes its lock every minute; one that stopped doing so lost its worker.
SILENT_AFTER = timedelta(seconds=150)

STEPS = {
    "planned": "Writing the script and recording the voiceover",
    "scripted": "Recording the voiceover",
    "voiced": "Rendering, which takes several minutes",
    "rendered": "Rendered and being reviewed",
}


def job_of(db: Session, video: m.Video) -> m.Job | None:
    """The job producing this video: its own, or for a build's sample the build itself."""
    job = db.scalar(
        select(m.Job)
        .where(m.Job.kind == "produce_video", m.Job.payload["video_id"].astext == str(video.id))
        .order_by(m.Job.created_at.desc())
        .limit(1)
    )
    if job is None and video.is_sample:
        job = db.scalar(
            select(m.Job)
            .where(
                m.Job.kind == "build_format",
                m.Job.payload["format_id"].astext == str(video.format_id),
                m.Job.status.in_(("queued", "running")),
            )
            .order_by(m.Job.created_at.desc())
            .limit(1)
        )
    return job


def jobs_ahead(db: Session, job: m.Job) -> int:
    """Long jobs that run before this waiting one."""
    return int(
        db.scalar(
            select(func.count())
            .select_from(m.Job)
            .where(
                m.Job.id != job.id,
                m.Job.kind.in_(LONG_JOBS),
                (m.Job.status == "running")
                | ((m.Job.status == "queued") & (m.Job.run_at <= job.run_at)),
            )
        )
        or 0
    )


def _job_view(db: Session, job: m.Job) -> dict[str, Any]:
    view: dict[str, Any] = {
        "state": job.status,
        "attempt": job.attempts,
        "max_attempts": job.max_attempts,
    }
    if job.status == "queued":
        view["jobs_ahead"] = jobs_ahead(db, job)
        if job.run_at > m.now():
            view["retry_at"] = job.run_at.strftime("%H:%M UTC")
    if job.last_error:
        view["last_error"] = job.last_error[:600]
    return view


def _now(video: m.Video, job: m.Job | None, view: dict[str, Any] | None) -> str:
    if video.status == "reviewed":
        return "Finished and passed review. The owner watches it on its page."
    if video.status in ("scheduled", "published"):
        return f"Finished and {video.status}."
    if video.status == "failed":
        return "Failed. The error and the review say why."
    if video.status == "skipped":
        return "Skipped."
    if job is None or view is None or job.status in ("done", "failed"):
        return "Stopped without finishing, and nothing is working on it. Order a new one."
    if job.status == "queued":
        if "retry_at" in view:
            return f"Waiting to be tried again at {view['retry_at']}, after an error."
        ahead = view.get("jobs_ahead", 0)
        if ahead:
            return (
                f"Waiting to start: {ahead} longer job(s) run before it, and the worker "
                "runs one at a time."
            )
        return "Waiting to start: it is next."
    if job.locked_at is None or job.locked_at < m.now() - SILENT_AFTER:
        return (
            "Interrupted: the worker stopped while producing it, which a restart of the "
            "server does. It is picked up again on its own within a few minutes and starts over."
        )
    step = STEPS.get(video.status, "Being produced")
    again = f" (attempt {video.attempts} after a failed review)" if video.attempts > 1 else ""
    return f"{step}{again}."


def describe(db: Session, video: m.Video) -> dict[str, Any]:
    job = job_of(db, video) if video.status in IN_THE_WORKS else None
    view = _job_view(db, job) if job is not None else None
    minutes = int((m.now() - (video.updated_at or video.created_at)).total_seconds() // 60)
    row: dict[str, Any] = {
        "id": str(video.id),
        "kind": "sample" if video.is_sample else "scheduled",
        "status": video.status,
        "now": _now(video, job, view),
        "created": video.created_at.strftime("%Y-%m-%d %H:%M UTC"),
        "minutes_since_last_change": minutes,
        "review_attempts": video.attempts,
        "template_version": video.template_version,
        "page": f"/videos/{video.id}",
    }
    if view is not None:
        row["job"] = view
    if video.error:
        row["error"] = video.error[:2000]
    if video.review:
        row["review"] = {
            "passed": bool(video.review.get("passed")),
            "problems": list(video.review.get("problems") or []),
            "notes": str(video.review.get("notes") or ""),
        }
    return row


def recent(db: Session, fmt: m.Format, limit: int = 10) -> list[m.Video]:
    return list(
        db.scalars(
            select(m.Video)
            .where(m.Video.format_id == fmt.id)
            .order_by(m.Video.created_at.desc())
            .limit(limit)
        )
    )


def sample_in_the_works(db: Session, fmt: m.Format) -> m.Video | None:
    """A sample of this format that a job is producing or about to."""
    for video in recent(db, fmt, 20):
        if video.is_sample and video.status in IN_THE_WORKS:
            job = job_of(db, video)
            if job is not None and job.status in ("queued", "running"):
                return video
    return None


def brief(db: Session, fmt: m.Format, limit: int = 4) -> str:
    """The latest videos of the format, for an agent's instructions."""
    videos = recent(db, fmt, limit)
    if not videos:
        return "This format's videos: none yet."
    lines = ["This format's latest videos (call `list_videos` for the current state):"]
    for video in videos:
        row = describe(db, video)
        line = f"- {row['kind']} {row['id'][:8]}, {row['created']}: {row['now']}"
        if video.error:
            line += f" Error: {video.error[:500]}"
        lines.append(line)
    return "\n".join(lines)
