from datetime import UTC, date, datetime, timedelta

import pytest

from tests.fakes import Call, Say
from vmp import models as m
from vmp.analytics import metrics, ranking, weekly

pytestmark = pytest.mark.anyio

WEEK = date(2026, 11, 30)  # a Monday
IN_WEEK = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)


def live_format(db, profile, name, *, is_test=False, cta_style="caption") -> m.Format:
    fmt = m.Format(
        project_id=profile.project_id,
        profile_id=profile.id,
        name=name,
        status="live",
        is_test=is_test,
        cta_style=cta_style,
    )
    db.add(fmt)
    db.flush()
    return fmt


def published(
    db,
    fmt,
    *,
    views=None,
    completion=None,
    skip=None,
    ig_views=None,
    hook=None,
    at=IN_WEEK,
    profile_views=None,
) -> m.Video:
    """A published video with one TikTok and one Instagram post and their latest metrics."""
    video = m.Video(
        project_id=fmt.project_id,
        profile_id=fmt.profile_id,
        format_id=fmt.id,
        status="published",
        hook_id=hook.id if hook else None,
        idea="An idea",
    )
    db.add(video)
    db.flush()
    for platform, values in (
        ("tiktok", {"views": views, "completion_rate": completion, "profile_views": profile_views}),
        ("instagram", {"views": ig_views, "skip_rate": skip}),
    ):
        post = m.Post(
            project_id=fmt.project_id,
            profile_id=fmt.profile_id,
            video_id=video.id,
            platform=platform,
            request_id=f"req-{video.id}",
            status="published",
            published_at=at,
        )
        db.add(post)
        db.flush()
        if any(v is not None for v in values.values()):
            db.add(
                m.MetricSnapshot(
                    project_id=fmt.project_id,
                    profile_id=fmt.profile_id,
                    post_id=post.id,
                    captured_at=at + timedelta(days=1),
                    **values,
                )
            )
    db.flush()
    return video


def many(db, fmt, count, **kwargs):
    for _ in range(count):
        published(db, fmt, **kwargs)


# --- metrics --------------------------------------------------------------------------


def test_polling_stores_a_snapshot_per_post_and_platform(db, profile, fmt, services):
    video = published(db, fmt)
    db.commit()
    request_id = f"req-{video.id}"
    services.uploadpost.analytics[(request_id, "tiktok")] = {
        "views": 1200,
        "likes": 80,
        "full_video_watched_rate": 0.31,
    }
    services.uploadpost.analytics[(request_id, "instagram")] = {
        "metrics": {"plays": 640, "saved": 12, "reels_skip_rate": 0.42}
    }

    assert metrics.poll_profile(db, profile, services) == 2
    db.commit()

    snapshots = {db.get(m.Post, s.post_id).platform: s for s in db.query(m.MetricSnapshot).all()}
    assert snapshots["tiktok"].views == 1200
    assert snapshots["tiktok"].completion_rate == 0.31
    assert snapshots["instagram"].views == 640
    assert snapshots["instagram"].saves == 12
    assert snapshots["instagram"].skip_rate == 0.42


def test_a_post_without_data_keeps_its_previous_snapshot(db, profile, fmt, services):
    published(db, fmt, views=500)
    db.commit()
    assert metrics.poll_profile(db, profile, services) == 0
    assert db.query(m.MetricSnapshot).count() == 1


def test_posts_that_are_not_published_are_not_polled(db, profile, fmt, services):
    video = published(db, fmt)
    for post in db.query(m.Post).all():
        post.status = "scheduled"
    db.commit()
    services.uploadpost.analytics[(f"req-{video.id}", "tiktok")] = {"views": 5}
    assert metrics.poll_profile(db, profile, services) == 0


def test_the_latest_snapshot_is_the_one_used(db, profile, fmt, services):
    video = published(db, fmt, views=100, ig_views=50)
    tiktok = db.query(m.Post).filter_by(video_id=video.id, platform="tiktok").one()
    db.add(
        m.MetricSnapshot(
            project_id=fmt.project_id,
            profile_id=profile.id,
            post_id=tiktok.id,
            views=900,
            captured_at=IN_WEEK + timedelta(days=3),
        )
    )
    db.commit()
    ranked = ranking.rank_formats(db, profile, WEEK)
    assert ranked[0]["views_per_video"] == 950


# --- ranking --------------------------------------------------------------------------


def test_formats_are_ranked_by_views_per_video(db, profile, services):
    a = live_format(db, profile, "A")
    b = live_format(db, profile, "B")
    many(db, a, 2, views=1000, ig_views=0)
    many(db, b, 4, views=3000, ig_views=1000)
    db.commit()

    ranked = ranking.rank_formats(db, profile, WEEK)

    assert [r["name"] for r in ranked] == ["B", "A"]
    assert [r["rank"] for r in ranked] == [1, 2]
    assert ranked[0]["views_per_video"] == 4000
    assert ranked[0]["videos"] == 4
    assert ranked[0]["score"] == 1.0
    assert ranked[1]["score"] == pytest.approx(0.25)


def test_completion_and_skip_rates_move_the_score(db, profile, services):
    a = live_format(db, profile, "A")
    b = live_format(db, profile, "B")
    many(db, a, 2, views=1000, ig_views=1000, completion=0.5, skip=0.2)
    many(db, b, 2, views=1000, ig_views=1000, completion=0.25, skip=0.6)
    db.commit()
    ranked = ranking.rank_formats(db, profile, WEEK)
    assert [r["name"] for r in ranked] == ["A", "B"]
    assert ranked[0]["completion_rate"] == 0.5
    assert ranked[1]["skip_rate"] == 0.6
    assert ranked[1]["score"] < 1.0


def test_a_metric_missing_for_one_format_is_left_out_of_the_comparison(db, profile, services):
    a = live_format(db, profile, "A")
    b = live_format(db, profile, "B")
    many(db, a, 2, views=5000, ig_views=0)  # no completion rate reported
    many(db, b, 2, views=1000, ig_views=0, completion=0.9)
    db.commit()
    ranked = ranking.rank_formats(db, profile, WEEK)
    assert [r["name"] for r in ranked] == ["A", "B"]
    assert ranked[0]["completion_rate"] is None
    assert ranked[1]["score"] == pytest.approx(0.2)


def test_videos_outside_the_week_and_without_metrics_do_not_count(db, profile, services):
    a = live_format(db, profile, "A")
    published(db, a, views=1000)
    published(db, a, views=9000, at=IN_WEEK - timedelta(days=8))
    published(db, a)
    db.commit()
    ranked = ranking.rank_formats(db, profile, WEEK)
    assert ranked[0]["videos"] == 1
    assert ranked[0]["views_per_video"] == 1000
    assert ranked[0]["total_posts"] == 3


def test_hooks_are_ranked_inside_a_format(db, profile, fmt, services):
    good = m.Hook(project_id=fmt.project_id, profile_id=profile.id, format_id=fmt.id, text="Good")
    weak = m.Hook(project_id=fmt.project_id, profile_id=profile.id, format_id=fmt.id, text="Weak")
    db.add_all([good, weak])
    db.flush()
    many(db, fmt, 2, views=4000, hook=good)
    published(db, fmt, views=500, hook=weak)
    db.commit()
    hooks = ranking.rank_hooks(db, fmt)
    assert [(h["text"], h["videos"], h["views_per_video"]) for h in hooks] == [
        ("Good", 2, 4000),
        ("Weak", 1, 500),
    ]


def test_profile_metrics_compares_call_to_action_styles(db, profile, services):
    a = live_format(db, profile, "A", cta_style="end_card")
    b = live_format(db, profile, "B", cta_style="caption")
    many(db, a, 2, views=1000, profile_views=40)
    many(db, b, 2, views=1000, profile_views=10)
    db.commit()
    result = ranking.profile_metrics(db, profile, WEEK)
    assert result["week_start"] == "2026-11-30"
    assert {c["cta_style"]: c["profile_views_per_video"] for c in result["cta_styles"]} == {
        "end_card": 40,
        "caption": 10,
    }
    assert len(result["formats"]) == 2
    assert len(result["formats"][0]["videos_this_week"]) == 2


# --- the replacement rule -------------------------------------------------------------


def two_formats(db, profile, loser_posts=12):
    winner = live_format(db, profile, "Winner")
    loser = live_format(db, profile, "Loser")
    many(db, winner, 3, views=5000)
    many(db, loser, loser_posts, views=1000)
    db.commit()
    return winner, loser


def test_a_format_behind_for_one_week_is_only_watched(db, profile, services):
    winner, loser = two_formats(db, profile)
    decisions = weekly.apply_rule(db, profile, ranking.rank_formats(db, profile, WEEK))
    assert loser.weeks_behind == 1
    assert [d["type"] for d in decisions] == ["watch"]
    assert loser.status == "live"


def test_a_format_behind_for_two_weeks_with_enough_posts_is_marked(db, profile, services):
    winner, loser = two_formats(db, profile)
    loser.weeks_behind = 1
    decisions = weekly.apply_rule(db, profile, ranking.rank_formats(db, profile, WEEK))
    assert loser.weeks_behind == 2
    assert decisions == [
        {"type": "replace", "format_id": str(loser.id), "name": "Loser", "weeks_behind": 2}
    ]


def test_a_format_with_too_few_posts_is_not_marked(db, profile, services):
    winner, loser = two_formats(db, profile, loser_posts=4)
    loser.weeks_behind = 1
    decisions = weekly.apply_rule(db, profile, ranking.rank_formats(db, profile, WEEK))
    assert decisions == []
    assert loser.weeks_behind == 0


def test_a_format_that_is_close_to_the_leader_is_not_behind(db, profile, services):
    winner = live_format(db, profile, "Winner")
    close = live_format(db, profile, "Close")
    close.weeks_behind = 1
    many(db, winner, 3, views=5000)
    many(db, close, 12, views=4000)
    db.commit()
    assert weekly.apply_rule(db, profile, ranking.rank_formats(db, profile, WEEK)) == []
    assert close.weeks_behind == 0


def test_a_profile_with_one_format_has_nothing_to_replace(db, profile, services):
    only = live_format(db, profile, "Only")
    many(db, only, 12, views=10)
    db.commit()
    assert weekly.apply_rule(db, profile, ranking.rank_formats(db, profile, WEEK)) == []


# --- the Sunday job -------------------------------------------------------------------

PROPOSE = [
    Call("propose_format", {"name": "Fresh idea", "description": "Something new to try."}),
    Say("Proposed."),
]


def report_script(summary="Winner won on views."):
    return [Call("save_weekly_report", {"week_start": WEEK.isoformat(), "summary": summary})]


async def test_the_sunday_job_stores_a_report_with_rankings_and_decisions(db, profile, services):
    two_formats(db, profile)
    profile.last_test_format_at = m.now()
    db.commit()
    services.runner.on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    report = db.query(m.WeeklyReport).one()
    assert report.week_start == WEEK
    assert [r["name"] for r in report.rankings["formats"]] == ["Winner", "Loser"]
    assert [d["type"] for d in report.decisions] == ["watch"]
    assert report.summary == "Winner won on views."


async def test_running_the_sunday_job_twice_changes_nothing(db, profile, services):
    winner, loser = two_formats(db, profile)
    profile.last_test_format_at = m.now()
    db.commit()
    services.runner.on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)
    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.query(m.WeeklyReport).count() == 1
    assert db.get(m.Format, loser.id).weeks_behind == 1
    assert len(services.runner.requests_for("analytics")) == 1


async def test_a_marked_format_is_retired_and_a_replacement_build_starts(db, profile, services):
    winner, loser = two_formats(db, profile)
    db.add(
        m.WeeklyReport(
            project_id=profile.project_id,
            profile_id=profile.id,
            week_start=WEEK - timedelta(days=7),
            rankings={"formats": [{"name": "earlier"}]},
            decisions=[{"type": "watch", "format_id": str(loser.id), "name": "Loser"}],
            summary="Earlier.",
        )
    )
    loser.weeks_behind = 1
    db.commit()
    services.runner.on("format_research", PROPOSE).on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.get(m.Format, loser.id).status == "retired"
    assert db.get(m.Format, winner.id).status == "live"
    fresh = db.query(m.Format).filter_by(name="Fresh idea").one()
    assert fresh.status == "building" and fresh.is_test is False
    job = db.query(m.Job).filter_by(kind="build_format").one()
    assert job.payload == {"format_id": str(fresh.id)}
    report = db.query(m.WeeklyReport).filter_by(week_start=WEEK).one()
    assert [d["type"] for d in report.decisions] == ["replace", "propose"]
    assert report.decisions[1]["status"] == "done"
    assert "Loser" in services.runner.requests_for("format_research")[0].prompt


async def test_a_new_test_format_is_started_two_weeks_after_the_last_one(db, profile, services):
    two_formats(db, profile)
    profile.last_test_format_at = m.now() - timedelta(days=15)
    db.commit()
    services.runner.on("format_research", PROPOSE).on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    fresh = db.query(m.Format).filter_by(name="Fresh idea").one()
    assert fresh.is_test is True and fresh.status == "building"
    assert db.get(m.Profile, profile.id).last_test_format_at > m.now() - timedelta(minutes=1)


async def test_no_test_format_is_started_when_one_was_tried_recently(db, profile, services):
    two_formats(db, profile)
    profile.last_test_format_at = m.now() - timedelta(days=5)
    db.commit()
    services.runner.on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    assert services.runner.requests_for("format_research") == []
    assert db.query(m.Format).count() == 2


async def test_no_test_format_is_started_while_one_is_running(db, profile, services):
    two_formats(db, profile)
    live_format(db, profile, "Running test", is_test=True)
    profile.last_test_format_at = m.now() - timedelta(days=30)
    db.commit()
    services.runner.on("analytics", report_script())
    await weekly.run_weekly(profile.id, WEEK, services)
    assert services.runner.requests_for("format_research") == []


async def test_a_test_format_that_ranks_first_becomes_a_normal_format(db, profile, services):
    steady = live_format(db, profile, "Steady")
    trial = live_format(db, profile, "Trial", is_test=True)
    many(db, steady, 3, views=1000)
    many(db, trial, 3, views=6000)
    profile.last_test_format_at = m.now()
    db.commit()
    services.runner.on("analytics", report_script())

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    assert db.get(m.Format, trial.id).is_test is False
    report = db.query(m.WeeklyReport).one()
    assert [d["type"] for d in report.decisions] == ["graduate"]


async def test_without_metrics_the_report_says_so_and_decides_nothing(db, profile, services):
    a = live_format(db, profile, "A")
    a.weeks_behind = 1
    profile.last_test_format_at = None
    db.commit()

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    report = db.query(m.WeeklyReport).one()
    assert report.decisions == []
    assert "No metrics" in report.summary
    assert services.runner.requests == []
    assert db.get(m.Format, a.id).weeks_behind == 1


async def test_hooks_added_by_the_analytics_agent_are_used_by_production(db, profile, services):
    from vmp.video.pipeline import choose_hook

    winner, loser = two_formats(db, profile)
    profile.last_test_format_at = m.now()
    db.commit()
    services.runner.on(
        "analytics",
        [
            Call("save_hooks", {"format_id": str(winner.id), "hooks": [{"text": "A new angle"}]}),
            *report_script(),
        ],
    )

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    hook = choose_hook(db, db.get(m.Format, winner.id))
    assert hook is not None and hook.text == "A new angle"


async def test_a_report_is_still_written_when_the_analytics_agent_fails(db, profile, services):
    from tests.fakes import Fail

    two_formats(db, profile)
    profile.last_test_format_at = m.now()
    db.commit()
    services.runner.on("analytics", [Fail("overloaded")])

    await weekly.run_weekly(profile.id, WEEK, services)

    db.expire_all()
    report = db.query(m.WeeklyReport).one()
    assert "Winner" in report.summary
