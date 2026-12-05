from datetime import UTC, datetime, timedelta

import pytest

from vmp import models as m
from vmp.jobs import scheduler as s


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=UTC)


@pytest.mark.parametrize(
    "count,expected",
    [(1, ["18:00"]), (2, ["12:00", "19:00"]), (3, ["09:00", "13:00", "19:00"])],
)
def test_default_post_times(count, expected):
    assert s.default_post_times(count) == expected


def test_default_post_times_for_many_posts_are_spread_over_the_day():
    times = s.default_post_times(5)
    assert len(times) == 5
    assert times == sorted(times)
    assert times[0] >= "08:00" and times[-1] <= "22:00"


def test_timezone_for_country():
    assert s.timezone_for_country("US") == "America/New_York"
    assert s.timezone_for_country("gb") == "Europe/London"
    assert s.timezone_for_country("TR") == "Europe/Istanbul"
    assert s.timezone_for_country("ZZ") == "UTC"


def test_slots_are_computed_in_the_profiles_time_zone(db, profile):
    profile.post_times = ["12:00", "19:00"]
    # 7 December 2026 is in winter time: New York is UTC-5.
    slots = s.slots_between(profile, utc(2026, 12, 7, 0, 0), utc(2026, 12, 8, 5, 0))
    assert slots == [utc(2026, 12, 7, 17, 0), utc(2026, 12, 8, 0, 0)]


def test_slots_follow_daylight_saving_time(db, profile):
    profile.post_times = ["18:00"]
    # US clocks go forward on 14 March 2027: 18:00 local moves from 23:00 to 22:00 UTC.
    slots = s.slots_between(profile, utc(2027, 3, 13, 0, 0), utc(2027, 3, 16, 0, 0))
    assert slots == [
        utc(2027, 3, 13, 23, 0),
        utc(2027, 3, 14, 22, 0),
        utc(2027, 3, 15, 22, 0),
    ]


def test_slots_exclude_the_start_and_include_the_end(db, profile):
    profile.post_times = ["18:00"]
    slot = utc(2026, 12, 7, 23, 0)
    assert s.slots_between(profile, slot, slot + timedelta(hours=1)) == []
    assert s.slots_between(profile, slot - timedelta(hours=1), slot) == [slot]


def add_format(db, profile, name, *, status="live", is_test=False, paused=False) -> m.Format:
    fmt = m.Format(
        project_id=profile.project_id,
        profile_id=profile.id,
        name=name,
        status=status,
        is_test=is_test,
        paused=paused,
    )
    db.add(fmt)
    db.commit()
    return fmt


def assigned(db, profile, days: int) -> list[str]:
    start = utc(2026, 12, 7, 0, 0)
    slots = s.slots_between(profile, start, start + timedelta(days=days))
    return [(f.name if (f := s.format_for_slot(db, profile, slot)) else "-") for slot in slots]


def test_slots_rotate_across_live_formats(db, profile):
    add_format(db, profile, "A")
    add_format(db, profile, "B")
    names = assigned(db, profile, 6)
    assert names.count("A") == 3 and names.count("B") == 3
    assert names[0] != names[1]


def test_the_test_format_gets_its_share_of_slots(db, profile):
    profile.test_slot_share = 4
    add_format(db, profile, "A")
    add_format(db, profile, "B")
    add_format(db, profile, "T", is_test=True)
    names = assigned(db, profile, 16)
    assert names.count("T") == 4
    assert names.count("A") == 6 and names.count("B") == 6


def test_formats_that_are_not_live_or_are_paused_get_no_slots(db, profile):
    add_format(db, profile, "A")
    add_format(db, profile, "Paused", paused=True)
    add_format(db, profile, "Waiting", status="awaiting_approval")
    add_format(db, profile, "Retired", status="retired")
    assert set(assigned(db, profile, 8)) == {"A"}


def test_a_profile_without_live_formats_has_no_format_for_a_slot(db, profile):
    assert assigned(db, profile, 2) == ["-", "-"]


def test_a_profile_with_only_a_test_format_posts_it(db, profile):
    add_format(db, profile, "T", is_test=True)
    assert set(assigned(db, profile, 4)) == {"T"}


def test_the_tick_enqueues_each_upcoming_slot_once(db, profile, fmt, settings):
    profile.post_times = ["18:00"]
    db.commit()
    now = utc(2026, 12, 7, 21, 0)  # two hours before the 23:00 UTC slot

    s.tick(db, now)
    s.tick(db, now + timedelta(minutes=5))
    db.commit()

    jobs = db.query(m.Job).filter_by(kind="produce_slot").all()
    assert len(jobs) == 1
    assert jobs[0].payload == {
        "profile_id": str(profile.id),
        "slot_at": "2026-12-07T23:00:00+00:00",
    }


def test_the_tick_does_not_enqueue_slots_beyond_the_lead_time(db, profile, fmt):
    profile.post_times = ["18:00"]
    db.commit()
    s.tick(db, utc(2026, 12, 7, 12, 0))  # eleven hours before
    assert db.query(m.Job).filter_by(kind="produce_slot").count() == 0


def test_the_tick_does_not_enqueue_slots_that_already_passed(db, profile, fmt):
    profile.post_times = ["18:00"]
    db.commit()
    s.tick(db, utc(2026, 12, 7, 23, 30))
    assert db.query(m.Job).filter_by(kind="produce_slot").count() == 0


def test_a_paused_profile_gets_no_production_jobs(db, profile, fmt):
    profile.post_times = ["18:00"]
    profile.paused = True
    db.commit()
    s.tick(db, utc(2026, 12, 7, 21, 0))
    assert db.query(m.Job).filter_by(kind="produce_slot").count() == 0


def test_a_profile_without_live_formats_gets_no_production_jobs(db, profile):
    profile.post_times = ["18:00"]
    db.commit()
    s.tick(db, utc(2026, 12, 7, 21, 0))
    assert db.query(m.Job).filter_by(kind="produce_slot").count() == 0


def test_the_tick_queues_the_next_tick(db):
    now = utc(2026, 12, 7, 21, 2)
    s.tick(db, now)
    db.commit()
    nxt = db.query(m.Job).filter_by(kind="schedule_tick").one()
    assert nxt.run_at == utc(2026, 12, 7, 21, 5)


def test_the_tick_queues_metrics_health_and_the_sunday_loop(db, profile, fmt):
    sunday_morning = utc(2026, 12, 6, 15, 0)  # 10:00 in New York on a Sunday
    s.tick(db, sunday_morning)
    s.tick(db, sunday_morning + timedelta(minutes=5))
    db.commit()
    kinds = [j.kind for j in db.query(m.Job).all()]
    assert kinds.count("poll_metrics") == 1
    assert kinds.count("check_health") == 1
    assert kinds.count("weekly_loop") == 1
    weekly = db.query(m.Job).filter_by(kind="weekly_loop").one()
    assert weekly.payload == {"profile_id": str(profile.id), "week_start": "2026-11-30"}


def test_the_sunday_loop_is_not_queued_on_other_days(db, profile, fmt):
    s.tick(db, utc(2026, 12, 7, 15, 0))  # a Monday
    assert db.query(m.Job).filter_by(kind="weekly_loop").count() == 0
