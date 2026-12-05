"""Recurring work: one `schedule_tick` job that re-enqueues itself."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from vmp import models as m
from vmp.jobs import queue

TICK_MINUTES = 5


def tick_time(moment: datetime) -> datetime:
    """The start of the tick period that contains `moment`."""
    minute = moment.minute - moment.minute % TICK_MINUTES
    return moment.replace(minute=minute, second=0, microsecond=0)


def ensure_tick(db: Session, after: datetime | None = None) -> None:
    """Make sure the next tick is queued. Safe to call any number of times."""
    upcoming = tick_time(after or m.now())
    if after is not None:
        upcoming += timedelta(minutes=TICK_MINUTES)
    queue.enqueue(
        db,
        "schedule_tick",
        {},
        run_at=upcoming,
        dedupe_key=f"tick:{upcoming.isoformat()}",
        max_attempts=1,
    )
