"""A small job queue on one PostgreSQL table, claimed with SKIP LOCKED (ADR-0012)."""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.settings import get_settings


class GiveUp(Exception):
    """Raised by a handler when retrying cannot help. The job fails at once."""


def retry_delay(attempt: int) -> timedelta:
    """Wait longer after each failed attempt: 1, 4, 9 minutes."""
    return timedelta(seconds=60 * attempt * attempt)


def enqueue(
    db: Session,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    run_at: datetime | None = None,
    dedupe_key: str | None = None,
    max_attempts: int | None = None,
) -> m.Job | None:
    """Add a job. Returns None when a job with the same dedupe key already exists."""
    values = {
        "kind": kind,
        "payload": payload or {},
        "run_at": run_at or m.now(),
        "dedupe_key": dedupe_key,
        "max_attempts": max_attempts or get_settings().job_max_attempts,
    }
    statement = (
        insert(m.Job)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(m.Job.id)
    )
    job_id = db.execute(statement).scalar()
    if job_id is None:
        return None
    return db.get(m.Job, job_id)


def claim(db: Session, worker: str) -> m.Job | None:
    """Take the next due job, or None. Commits, so the claim is visible to other workers."""
    job = db.scalar(
        select(m.Job)
        .where(m.Job.status == "queued", m.Job.run_at <= m.now())
        .order_by(m.Job.run_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        db.rollback()
        return None
    job.status = "running"
    job.attempts += 1
    job.locked_at = m.now()
    job.locked_by = worker
    db.commit()
    return job


def complete(db: Session, job: m.Job) -> None:
    job.status = "done"
    job.finished_at = m.now()
    db.commit()


def fail(
    db: Session,
    job: m.Job,
    error: str,
    *,
    retry_in: timedelta | None = None,
    give_up: bool = False,
) -> None:
    """Record a failure. The job is retried until it reaches its attempt limit."""
    job.last_error = error[:4000]
    if give_up or job.attempts >= job.max_attempts:
        job.status = "failed"
        job.finished_at = m.now()
    else:
        job.status = "queued"
        job.run_at = m.now() + (retry_delay(job.attempts) if retry_in is None else retry_in)
    job.locked_at = None
    db.commit()


def touch(db: Session, job_id: Any) -> None:
    """Say that a running job is still being worked on."""
    db.execute(
        update(m.Job).where(m.Job.id == job_id, m.Job.status == "running").values(locked_at=m.now())
    )
    db.commit()


def requeue_stale(db: Session, older_than: timedelta = timedelta(hours=2)) -> int:
    """Put back jobs whose worker died while running them."""
    result = db.execute(
        update(m.Job)
        .where(m.Job.status == "running", m.Job.locked_at < m.now() - older_than)
        .values(status="queued", locked_at=None)
    )
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)


def release(db: Session, worker_prefix: str) -> int:
    """Put back the jobs a stopping worker process was running. The cut-off run does not
    count as an attempt, and the job is due at once."""
    result = db.execute(
        update(m.Job)
        .where(
            m.Job.status == "running",
            m.Job.locked_by.startswith(worker_prefix + "-", autoescape=True),
        )
        .values(
            status="queued",
            locked_at=None,
            run_at=m.now(),
            attempts=func.greatest(m.Job.attempts - 1, 0),
        )
    )
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)
