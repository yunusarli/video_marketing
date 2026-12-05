"""Behavior added after the spec review of specs 004 and 005."""

from datetime import timedelta
from pathlib import Path

import pytest

from tests.fakes import Call, Say
from tests.test_analytics import (
    IN_WEEK,
    PROPOSE,
    WEEK,
    live_format,
    many,
    report_script,
    two_formats,
)
from tests.test_handlers import HOOKS, TEMPLATE, enqueue, run_jobs, slot_payload
from tests.test_pipeline import PASS, SUBMIT
from vmp import formats as f
from vmp import models as m
from vmp.agents.roles import Scope, build_request
from vmp.agents.runner import check_tool_path, run_tool
from vmp.analytics import ranking, weekly
from vmp.video import media


def watched_last_week(db, profile, fmt) -> None:
    db.add(
        m.WeeklyReport(
            project_id=profile.project_id,
            profile_id=profile.id,
            week_start=WEEK - timedelta(days=7),
            rankings={"formats": [{"name": "x"}]},
            decisions=[{"type": "watch", "format_id": str(fmt.id), "name": fmt.name}],
            summary="Earlier.",
        )
    )
    fmt.weeks_behind = 1
    db.commit()


# --- building again -------------------------------------------------------------------


def test_a_format_whose_build_failed_can_be_built_again(db, profile, services):
    from tests.fakes import Fail

    fmt = f.create_format(db, profile, name="POV skits", status="candidate")
    f.start_build(db, fmt)
    db.commit()
    services.runner.on("hook_research", [Fail("overloaded")])
    run_jobs(1)
    db.expire_all()
    fmt = db.get(m.Format, fmt.id)
    assert fmt.status == "candidate"

    services.runner.scripts["hook_research"] = [HOOKS]
    services.runner.on("video", TEMPLATE).on("scriptwriter", SUBMIT).on("reviewer", PASS)
    f.start_build(db, fmt)
    db.commit()
    assert run_jobs(1) == 1

    db.expire_all()
    assert db.get(m.Format, fmt.id).status == "awaiting_approval"


def test_a_build_is_not_queued_twice_while_one_is_waiting(db, profile):
    fmt = f.create_format(db, profile, name="POV skits", status="candidate")
    f.start_build(db, fmt)
    f.start_build(db, fmt)
    db.commit()
    assert db.query(m.Job).filter_by(kind="build_format").count() == 1


# --- approval -------------------------------------------------------------------------


def test_a_bare_proposal_cannot_go_live(db, profile):
    fmt = f.create_format(db, profile, name="Idea", status="candidate")
    with pytest.raises(f.FormatError) as excinfo:
        f.approve(db, fmt)
    assert "built" in str(excinfo.value)
    assert fmt.status == "candidate"


def test_a_format_cannot_go_live_while_its_build_is_running(db, profile):
    fmt = f.create_format(db, profile, name="Idea", status="candidate")
    f.start_build(db, fmt)
    db.commit()
    with pytest.raises(f.FormatError):
        f.approve(db, fmt)


def test_a_built_format_waiting_for_approval_goes_live(db, profile, services):
    fmt = f.create_format(db, profile, name="POV skits", status="candidate")
    f.start_build(db, fmt)
    db.commit()
    services.runner.on("hook_research", HOOKS).on("video", TEMPLATE)
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    run_jobs(1)
    db.expire_all()
    fmt = db.get(m.Format, fmt.id)
    assert fmt.status == "awaiting_approval"
    f.approve(db, fmt)
    assert fmt.status == "live"


# --- the rule -------------------------------------------------------------------------


def test_a_test_format_does_not_change_who_is_behind(db, profile, services):
    winner = live_format(db, profile, "Winner")
    loser = live_format(db, profile, "Loser")
    trial = live_format(db, profile, "Trial", is_test=True)
    many(db, winner, 3, views=1000, completion=0.5)
    many(db, loser, 12, views=500, completion=0.5)
    many(db, trial, 3, views=10000, completion=0.5)
    db.commit()

    decisions = weekly.apply_rule(db, profile, ranking.rank_formats(db, profile, WEEK))

    assert [(d["type"], d["name"]) for d in decisions] == [("watch", "Loser")]


def test_weeks_behind_must_be_consecutive(db, profile, services):
    winner, loser = two_formats(db, profile)
    loser.weeks_behind = 1  # behind some weeks ago, but last week has no report
    db.commit()

    decisions = weekly.apply_rule(
        db, profile, ranking.rank_formats(db, profile, WEEK), week_start=WEEK
    )

    assert [d["type"] for d in decisions] == ["watch"]
    assert loser.weeks_behind == 1


def test_behind_last_week_and_this_week_is_marked(db, profile, services):
    winner, loser = two_formats(db, profile)
    watched_last_week(db, profile, loser)

    decisions = weekly.apply_rule(
        db, profile, ranking.rank_formats(db, profile, WEEK), week_start=WEEK
    )

    assert [d["type"] for d in decisions] == ["replace"]


# --- the Sunday job -------------------------------------------------------------------

pytest_anyio = pytest.mark.anyio


@pytest_anyio
async def test_running_twice_after_a_replacement_retires_and_builds_once(db, profile, services):
    winner, loser = two_formats(db, profile)
    watched_last_week(db, profile, loser)
    services.runner.on("format_research", PROPOSE).on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)
    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.query(m.Job).filter_by(kind="build_format").count() == 1
    assert db.query(m.Notification).filter_by(kind="format_retired").count() == 1
    assert db.query(m.Format).count() == 3
    assert len(services.runner.requests_for("format_research")) == 1


@pytest_anyio
async def test_a_proposal_left_by_a_crashed_run_is_built_instead_of_asking_again(
    db, profile, services
):
    winner, loser = two_formats(db, profile)
    watched_last_week(db, profile, loser)
    services.runner.on("analytics", report_script())

    class Crash(Exception):
        pass

    original = f.start_build

    def crash(*args, **kwargs):
        raise Crash()

    services.runner.on("format_research", PROPOSE)
    f.start_build = crash
    try:
        with pytest.raises(Crash):
            await weekly.run_weekly(profile.id, WEEK, services)
    finally:
        f.start_build = original

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert len(services.runner.requests_for("format_research")) == 1
    fresh = db.query(m.Format).filter_by(name="Fresh idea").one()
    assert fresh.status == "building"


@pytest_anyio
async def test_only_one_format_is_built_when_the_agent_proposes_two(db, profile, services):
    winner, loser = two_formats(db, profile)
    watched_last_week(db, profile, loser)
    services.runner.on(
        "format_research",
        [
            Call("propose_format", {"name": "First", "description": "One."}),
            Call("propose_format", {"name": "Second", "description": "Two."}),
        ],
    ).on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    statuses = {x.name: x.status for x in db.query(m.Format).all()}
    assert statuses["First"] == "building" and statuses["Second"] == "candidate"


@pytest_anyio
async def test_an_old_unbuilt_proposal_does_not_block_the_replacement(db, profile, services):
    winner, loser = two_formats(db, profile)
    stale = f.create_format(db, profile, name="Stale idea", status="candidate")
    stale.created_at = m.now() - timedelta(days=40)
    watched_last_week(db, profile, loser)
    services.runner.on("format_research", PROPOSE).on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.query(m.Format).filter_by(name="Fresh idea").one().status == "building"
    assert db.get(m.Format, stale.id).status == "candidate"


@pytest_anyio
async def test_the_test_clock_is_not_reset_when_nothing_was_proposed(db, profile, services):
    two_formats(db, profile)
    before = m.now() - timedelta(days=20)
    profile.last_test_format_at = before
    db.commit()
    services.runner.on("format_research", [Say("I have no idea.")]).on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.get(m.Profile, profile.id).last_test_format_at == before
    assert db.query(m.Notification).filter_by(kind="no_format_proposed").count() == 1


@pytest_anyio
async def test_a_test_format_needs_enough_posts_to_graduate(db, profile, services, settings):
    steady = live_format(db, profile, "Steady")
    trial = live_format(db, profile, "Trial", is_test=True)
    many(db, steady, 3, views=1000)
    many(db, trial, settings.test_min_posts - 1, views=6000)
    profile.last_test_format_at = m.now()
    db.commit()
    services.runner.on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.get(m.Format, trial.id).is_test is True


@pytest_anyio
async def test_a_test_format_that_never_won_is_retired_after_its_trial(
    db, profile, services, settings
):
    steady = live_format(db, profile, "Steady")
    trial = live_format(db, profile, "Trial", is_test=True)
    trial.approved_at = m.now() - timedelta(days=settings.test_format_max_days + 1)
    many(db, steady, 3, views=6000)
    many(db, trial, 6, views=1000)
    profile.last_test_format_at = m.now()
    db.commit()
    services.runner.on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.get(m.Format, trial.id).status == "retired"
    report = db.query(m.WeeklyReport).filter_by(week_start=WEEK).one()
    assert [d["type"] for d in report.decisions] == ["end_test"]


@pytest_anyio
async def test_a_summary_written_early_does_not_hide_the_report_notice(db, profile, services):
    two_formats(db, profile)
    profile.last_test_format_at = m.now()
    db.add(
        m.WeeklyReport(
            project_id=profile.project_id,
            profile_id=profile.id,
            week_start=WEEK,
            summary="Written in chat on Friday.",
        )
    )
    db.commit()

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    report = db.query(m.WeeklyReport).one()
    assert report.summary == "Written in chat on Friday."
    assert report.rankings["formats"]
    assert db.query(m.Notification).filter_by(kind="weekly_report").count() == 1


@pytest_anyio
async def test_a_weekly_report_can_only_be_saved_for_a_monday(db, project, profile, services):
    request = build_request(db, "analytics", Scope(project.id, profile.id), "hi")
    db.commit()
    is_error, text = await run_tool(
        request, "save_weekly_report", {"week_start": "2026-12-02", "summary": "x"}
    )
    assert is_error is True and "Monday" in text
    assert db.query(m.WeeklyReport).count() == 0


# --- isolation and safety -------------------------------------------------------------


@pytest_anyio
async def test_research_findings_need_a_source(db, project, services):
    request = build_request(db, "competitor", Scope(project.id), "hi")
    db.commit()
    is_error, text = await run_tool(
        request, "save_finding", {"category": "pattern", "title": "Questions work"}
    )
    assert is_error is True and "source" in text


def test_a_search_pattern_cannot_leave_the_workspace(tmp_path):
    root = tmp_path / "profile"
    root.mkdir()
    assert check_tool_path("Glob", {"pattern": "**/*.md"}, [root], root) is None
    assert check_tool_path("Glob", {"pattern": "../../**/*"}, [root], root) is not None
    outside = str(Path(tmp_path).resolve() / "other" / "*")
    assert check_tool_path("Glob", {"pattern": outside}, [root], root) is not None
    assert check_tool_path("Grep", {"pattern": "a..b", "glob": "../*"}, [root], root) is not None
    assert check_tool_path("Grep", {"pattern": "\\.\\./x"}, [root], root) is None


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/x.mp4",
        "http://localhost/x.mp4",
        "http://169.254.169.254/computeMetadata/v1/",
        "http://10.0.0.5/x.mp4",
        "http://metadata.google.internal/x",
        "file:///etc/passwd",
    ],
)
def test_videos_are_not_fetched_from_internal_addresses(url, tmp_path):
    with pytest.raises(media.MediaError) as excinfo:
        media.fetch_video(url, tmp_path / "v.mp4")
    assert "not allowed" in str(excinfo.value)


def test_hook_ranking_reads_only_the_formats_own_posts(db, profile, fmt, services):
    other = live_format(db, profile, "Other")
    from tests.test_analytics import published

    published(db, other, views=9000)
    published(db, fmt, views=100)
    db.commit()
    stats = ranking.video_stats(db, format_id=fmt.id)
    assert [s.views for s in stats] == [100]


# --- slots of a format that stopped ---------------------------------------------------


def test_a_slot_of_a_format_retired_meanwhile_is_dropped(db, profile, fmt, services):
    slot, payload = slot_payload(profile)
    video = m.Video(
        project_id=fmt.project_id, profile_id=profile.id, format_id=fmt.id, slot_at=slot
    )
    db.add(video)
    f.retire(db, fmt)
    db.commit()
    enqueue(db, "produce_slot", payload)

    run_jobs(1)

    db.expire_all()
    assert db.get(m.Video, video.id).status == "skipped"
    assert services.runner.requests == []
    assert services.uploadpost.uploads == []


def test_retiring_a_format_cancels_its_scheduled_posts(client, db, profile, fmt, services):
    from vmp.video import publish

    video = m.Video(
        project_id=fmt.project_id,
        profile_id=profile.id,
        format_id=fmt.id,
        status="reviewed",
        storage_key="k.mp4",
        caption="Hi",
        slot_at=IN_WEEK + timedelta(days=400),
    )
    db.add(video)
    db.flush()
    publish.publish(db, video, services, scheduled_at=m.now() + timedelta(hours=5))
    db.commit()

    response = client.post(f"/api/formats/{fmt.id}/retire")

    assert response.status_code == 200
    assert services.uploadpost.cancelled == ["job-1"]
    db.expire_all()
    assert db.get(m.Video, video.id).status == "skipped"
    assert {p.status for p in db.query(m.Post).all()} == {"cancelled"}


# --- the schedule keeps going ---------------------------------------------------------


def test_a_tick_that_fails_still_queues_the_next_tick(db, profile, monkeypatch):
    from vmp.jobs import scheduler

    def broken(db, now=None):
        raise RuntimeError("database hiccup")

    monkeypatch.setattr(scheduler, "tick", broken)
    enqueue(db, "schedule_tick", {}, max_attempts=1)

    run_jobs(1)

    queued = db.query(m.Job).filter_by(kind="schedule_tick", status="queued").all()
    assert len(queued) == 1
    assert queued[0].run_at > m.now() - timedelta(minutes=1)


def test_a_slot_whose_video_is_hours_late_is_dropped_not_posted(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    slot, payload = slot_payload(profile, minutes=-300)
    video = m.Video(
        project_id=fmt.project_id,
        profile_id=profile.id,
        format_id=fmt.id,
        slot_at=slot,
        status="scripted",
    )
    db.add(video)
    db.commit()
    enqueue(db, "produce_slot", payload)

    run_jobs(1)

    db.expire_all()
    assert db.get(m.Video, video.id).status == "skipped"
    assert services.uploadpost.uploads == []
    assert db.query(m.Notification).filter_by(kind="slot_skipped").count() == 1


def test_an_unexpected_error_is_retried_then_the_slot_is_skipped(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)

    def broken_url(key, expires=None):
        raise OSError("signing failed")

    services.storage.url = broken_url
    _, payload = slot_payload(profile)
    job = enqueue(db, "produce_slot", payload, max_attempts=2)

    assert run_jobs() == 2

    db.expire_all()
    assert db.query(m.Video).one().status == "skipped"
    assert db.get(m.Job, job.id).status == "done"
    notice = db.query(m.Notification).filter_by(kind="slot_skipped").one()
    assert "signing failed" in notice.body


@pytest_anyio
async def test_an_agent_that_fails_again_after_working_is_reported_again(db, project, services):
    from tests.fakes import Fail
    from vmp.agents import chat

    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()
    services.runner.on("intake", [Fail("down")], [Say("Hello")], [Fail("down again")])

    for text in ("one", "two", "three"):
        await chat.run_turn(session.id, text, services.runner)

    db.expire_all()
    notices = db.query(m.Notification).filter_by(kind="agent_error").all()
    assert len(notices) == 2
    assert sum(n.resolved_at is None for n in notices) == 1
