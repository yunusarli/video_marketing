"""Posting slots per profile, format rotation, and the recurring tick that enqueues work."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.jobs import queue
from vmp.settings import get_settings

TICK_MINUTES = 5
WEEKLY_LOOP_HOUR = 6  # local time on Sunday
METRICS_EVERY_HOURS = 6
# A job still marked running after this long lost its worker. Longer than any real job.
# A running job refreshes its lock every minute, so one that has been silent this long
# belongs to a worker that died or was restarted.
STALE_AFTER = timedelta(minutes=5)

COUNTRY_TIMEZONES = {
    "US": "America/New_York",
    "CA": "America/Toronto",
    "GB": "Europe/London",
    "IE": "Europe/Dublin",
    "AU": "Australia/Sydney",
    "NZ": "Pacific/Auckland",
    "DE": "Europe/Berlin",
    "FR": "Europe/Paris",
    "ES": "Europe/Madrid",
    "IT": "Europe/Rome",
    "NL": "Europe/Amsterdam",
    "SE": "Europe/Stockholm",
    "TR": "Europe/Istanbul",
    "IN": "Asia/Kolkata",
    "SG": "Asia/Singapore",
    "PH": "Asia/Manila",
    "ZA": "Africa/Johannesburg",
    "BR": "America/Sao_Paulo",
    "MX": "America/Mexico_City",
    "AE": "Asia/Dubai",
}


def timezone_for_country(country: str) -> str:
    return COUNTRY_TIMEZONES.get(country.strip().upper(), "UTC")


def default_post_times(posts_per_day: int) -> list[str]:
    """Local posting times for a number of posts per day."""
    presets = {1: ["18:00"], 2: ["12:00", "19:00"], 3: ["09:00", "13:00", "19:00"]}
    if posts_per_day in presets:
        return presets[posts_per_day]
    count = max(1, posts_per_day)
    first, last = 8 * 60, 22 * 60
    step = (last - first) / (count - 1) if count > 1 else 0
    minutes = [round(first + i * step) for i in range(count)]
    return [f"{mins // 60:02d}:{mins % 60:02d}" for mins in minutes]


def _zone(profile: m.Profile) -> ZoneInfo:
    try:
        return ZoneInfo(profile.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _times(profile: m.Profile) -> list[time]:
    values = profile.post_times or default_post_times(profile.posts_per_day)
    parsed = []
    for value in values:
        try:
            hour, minute = str(value).split(":")
            parsed.append(time(int(hour), int(minute)))
        except ValueError:
            continue
    return sorted(parsed)


def slots_between(profile: m.Profile, start: datetime, end: datetime) -> list[datetime]:
    """The profile's posting slots after `start` and up to `end`, as UTC times."""
    zone = _zone(profile)
    times = _times(profile)
    slots: list[datetime] = []
    day = start.astimezone(zone).date() - timedelta(days=1)
    last_day = end.astimezone(zone).date() + timedelta(days=1)
    while day <= last_day:
        for moment in times:
            slot = datetime.combine(day, moment, tzinfo=zone).astimezone(UTC)
            if start < slot <= end:
                slots.append(slot)
        day += timedelta(days=1)
    return sorted(slots)


def slot_index(profile: m.Profile, slot: datetime) -> int:
    """A running number of the slot: day number times slots per day, plus its place in the day."""
    local = slot.astimezone(_zone(profile))
    times = _times(profile)
    position = 0
    for index, moment in enumerate(times):
        if (moment.hour, moment.minute) == (local.hour, local.minute):
            position = index
            break
    return local.date().toordinal() * max(1, len(times)) + position


def postable_formats(db: Session, profile: m.Profile) -> tuple[list[m.Format], list[m.Format]]:
    """The profile's live, unpaused formats: (normal, test), each in a stable order."""
    formats = list(
        db.scalars(
            select(m.Format)
            .where(
                m.Format.profile_id == profile.id,
                m.Format.status == "live",
                m.Format.paused.is_(False),
            )
            .order_by(m.Format.created_at, m.Format.id)
        )
    )
    return [f for f in formats if not f.is_test], [f for f in formats if f.is_test]


def format_for_slot(db: Session, profile: m.Profile, slot: datetime) -> m.Format | None:
    """Which format posts in this slot.

    Every `test_slot_share`-th slot goes to a test format; the rest rotate across the
    normal live formats.
    """
    normal, tests = postable_formats(db, profile)
    if not normal and not tests:
        return None
    index = slot_index(profile, slot)
    share = max(2, profile.test_slot_share or get_settings().default_test_slot_share)
    if not normal:
        return tests[index % len(tests)]
    if tests and index % share == share - 1:
        return tests[(index // share) % len(tests)]
    normal_index = (
        index - (index // share + (1 if index % share == share - 1 else 0)) if tests else index
    )
    return normal[normal_index % len(normal)]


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


def week_start_for(day: date) -> date:
    """The Monday of the week that `day` (a Sunday, when the loop runs) closes."""
    return day - timedelta(days=day.weekday())


def tick(db: Session, now: datetime | None = None) -> None:
    """Enqueue everything that is due. Every job has a dedupe key, so running twice is safe."""
    now = now or m.now()
    settings = get_settings()
    queue.requeue_stale(db, STALE_AFTER)

    profiles = list(db.scalars(select(m.Profile).where(m.Profile.paused.is_(False))))
    lead = timedelta(hours=settings.produce_lead_hours)
    for profile in profiles:
        normal, tests = postable_formats(db, profile)
        if normal or tests:
            for slot in slots_between(profile, now, now + lead):
                queue.enqueue(
                    db,
                    "produce_slot",
                    {"profile_id": str(profile.id), "slot_at": slot.isoformat()},
                    dedupe_key=f"slot:{profile.id}:{slot.isoformat()}",
                )
        bucket = now.replace(
            hour=now.hour - now.hour % METRICS_EVERY_HOURS, minute=0, second=0, microsecond=0
        )
        queue.enqueue(
            db,
            "poll_metrics",
            {"profile_id": str(profile.id)},
            dedupe_key=f"metrics:{profile.id}:{bucket.isoformat()}",
        )
        local = now.astimezone(_zone(profile))
        if local.weekday() == 6 and local.hour >= WEEKLY_LOOP_HOUR:
            week_start = week_start_for(local.date())
            queue.enqueue(
                db,
                "weekly_loop",
                {"profile_id": str(profile.id), "week_start": week_start.isoformat()},
                dedupe_key=f"weekly:{profile.id}:{week_start.isoformat()}",
            )

    hour = now.replace(minute=0, second=0, microsecond=0)
    queue.enqueue(db, "check_health", {}, dedupe_key=f"health:{hour.isoformat()}", max_attempts=1)
    queue.enqueue(
        db, "check_claude", {}, dedupe_key=f"claude:{now.date().isoformat()}", max_attempts=1
    )
    for project_id in db.scalars(select(m.Project.id).where(m.Project.repo_url != "")):
        queue.enqueue(
            db,
            "fetch_repository",
            {"project_id": str(project_id)},
            dedupe_key=f"repository:{project_id}:{now.date().isoformat()}",
        )
    ensure_tick(db, after=now)
    db.commit()
