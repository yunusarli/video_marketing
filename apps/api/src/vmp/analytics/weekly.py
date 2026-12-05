"""The Sunday job: rank, apply the replacement rule, start new formats, write the report."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from vmp import formats
from vmp import models as m
from vmp.agents import chat
from vmp.analytics import ranking
from vmp.db import session_scope
from vmp.notifications import notify_project
from vmp.services import Services
from vmp.settings import get_settings

NO_METRICS = "No metrics were available for this week, so no decision was made."


def last_week_start(today: date | None = None) -> date:
    """The Monday of the week the latest Sunday job covers."""
    today = today or m.now().date()
    monday = today - timedelta(days=today.weekday())
    return monday if today.weekday() == 6 else monday - timedelta(days=7)


def get_or_create_report(db: Session, profile: m.Profile, week_start: date) -> m.WeeklyReport:
    db.execute(
        insert(m.WeeklyReport)
        .values(project_id=profile.project_id, profile_id=profile.id, week_start=week_start)
        .on_conflict_do_nothing(index_elements=["profile_id", "week_start"])
    )
    report = db.scalar(
        select(m.WeeklyReport).where(
            m.WeeklyReport.profile_id == profile.id, m.WeeklyReport.week_start == week_start
        )
    )
    assert report is not None
    return report


def apply_rule(
    db: Session, profile: m.Profile, rankings: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Count how long the bottom format has been clearly behind, and mark it when it is time.

    Only normal live formats compete. The bottom one is behind when its score is under
    `ranking_behind_ratio` of the leader's and it has at least `ranking_min_posts` posts.
    """
    settings = get_settings()
    rows = [r for r in rankings if not r["is_test"] and r["status"] == "live"]
    live = {
        str(f.id): f
        for f in db.scalars(
            select(m.Format).where(
                m.Format.profile_id == profile.id,
                m.Format.status == "live",
                m.Format.is_test.is_(False),
            )
        )
    }
    rows = [r for r in rows if r["format_id"] in live]
    behind_id: str | None = None
    if len(rows) >= 2:
        top, bottom = rows[0], rows[-1]
        if (
            bottom["score"] < settings.ranking_behind_ratio * top["score"]
            and bottom["total_posts"] >= settings.ranking_min_posts
        ):
            behind_id = bottom["format_id"]

    decisions: list[dict[str, Any]] = []
    for format_id, fmt in live.items():
        if format_id != behind_id:
            fmt.weeks_behind = 0
            continue
        fmt.weeks_behind += 1
        marked = fmt.weeks_behind >= settings.ranking_weeks_behind
        decisions.append(
            {
                "type": "replace" if marked else "watch",
                "format_id": format_id,
                "name": fmt.name,
                "weeks_behind": fmt.weeks_behind,
            }
        )
    db.flush()
    return decisions


def _pending(db: Session, profile_id: UUID, *, is_test: bool) -> bool:
    """Is a format of that kind already proposed, being built or waiting for approval?"""
    return (
        db.scalar(
            select(m.Format.id)
            .where(
                m.Format.profile_id == profile_id,
                m.Format.is_test.is_(is_test),
                m.Format.status.in_(formats.NOT_YET_LIVE),
            )
            .limit(1)
        )
        is not None
    )


def _decide(
    db: Session, profile: m.Profile, rankings: list[dict[str, Any]], now: datetime
) -> list[dict[str, Any]]:
    """Apply the rule and its consequences. Runs in one transaction with the report."""
    settings = get_settings()
    decisions = apply_rule(db, profile, rankings)
    for decision in decisions:
        if decision["type"] == "replace":
            fmt = db.get(m.Format, UUID(decision["format_id"]))
            assert fmt is not None
            formats.retire(db, fmt)
            notify_project(
                db,
                profile.project_id,
                profile_id=profile.id,
                kind="format_retired",
                severity="warning",
                title=f'The format "{fmt.name}" was retired',
                body=f"It was clearly behind for {fmt.weeks_behind} weeks. "
                "A replacement is being prepared for your approval.",
                link=f"/profiles/{profile.id}",
            )

    if (
        rankings
        and rankings[0]["is_test"]
        and rankings[0]["status"] == "live"
        and len(rankings) > 1
    ):
        winner = db.get(m.Format, UUID(rankings[0]["format_id"]))
        if winner is not None and formats.graduate(db, winner):
            decisions.append({"type": "graduate", "format_id": str(winner.id), "name": winner.name})

    replaced = [d["name"] for d in decisions if d["type"] == "replace"]
    normal_live, tests_live = formats.live_counts(db, profile.id)
    if (
        replaced
        and normal_live < settings.max_live_formats
        and not _pending(db, profile.id, is_test=False)
    ):
        decisions.append(
            {"type": "propose", "is_test": False, "replaces": replaced, "status": "pending"}
        )
    elif not replaced and tests_live < settings.max_test_formats:
        last = profile.last_test_format_at
        due = last is None or now - last >= timedelta(days=settings.test_format_every_days)
        if due and not _pending(db, profile.id, is_test=True):
            decisions.append(
                {"type": "propose", "is_test": True, "replaces": [], "status": "pending"}
            )
            profile.last_test_format_at = now
    return decisions


async def _propose(profile_id: UUID, decision: dict[str, Any], services: Services) -> list[str]:
    """Ask the format research agent for one new format and start building it."""
    with session_scope() as db:
        profile = db.get(m.Profile, profile_id)
        assert profile is not None
        session = chat.get_or_create_session(
            db, "format_research", project_id=profile.project_id, profile_id=profile.id
        )
        session_id, project_id = session.id, profile.project_id
        before = set(db.scalars(select(m.Format.id).where(m.Format.profile_id == profile_id)))
    if decision["is_test"]:
        ask = (
            "It is time to try something new on this profile. Propose one new format to run as "
            "a test next to the live ones: different from everything this profile has run."
        )
    else:
        names = ", ".join(f'"{name}"' for name in decision["replaces"])
        ask = (
            f"The format {names} was retired this week because it stayed clearly behind the "
            "other format. Propose one format to replace it. Use the findings and the weekly "
            "results to pick something with a better chance."
        )
    result = await chat.run_turn(
        session_id,
        ask + " Research as needed, then call `propose_format` exactly once. "
        "Nobody is in this chat right now, so do not ask questions.",
        services.runner,
    )
    started: list[str] = []
    with session_scope() as db:
        fresh = db.scalars(
            select(m.Format).where(
                m.Format.profile_id == profile_id,
                m.Format.status == "candidate",
                m.Format.id.not_in(before),
            )
        )
        for fmt in fresh:
            fmt.is_test = bool(decision["is_test"])
            formats.start_build(db, fmt)
            started.append(str(fmt.id))
        if not started:
            notify_project(
                db,
                project_id,
                profile_id=profile_id,
                kind="no_format_proposed",
                severity="warning",
                title="No new format was proposed this week",
                body=result.error
                or "The format research agent did not propose a format. "
                "Open its chat to ask for one.",
                link=f"/profiles/{profile_id}",
            )
    return started


def _fallback_summary(rankings: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> str:
    lines = ["Ranking this week:"]
    for row in rankings:
        lines.append(
            f"{row['rank']}. {row['name']}: {row['views_per_video']} views per video "
            f"over {row['videos']} videos."
        )
    for decision in decisions:
        if decision["type"] == "replace":
            lines.append(f'"{decision["name"]}" was retired and is being replaced.')
        elif decision["type"] == "watch":
            lines.append(f'"{decision["name"]}" is clearly behind and is being watched.')
        elif decision["type"] == "graduate":
            lines.append(f'The test format "{decision["name"]}" became a normal format.')
        elif decision["type"] == "propose" and decision["is_test"]:
            lines.append("A new test format is being prepared.")
    return "\n".join(lines)


async def run_weekly(
    profile_id: UUID, week_start: date, services: Services, now: datetime | None = None
) -> None:
    """Run the weekly loop for one profile and week. Running it again changes nothing."""
    now = now or m.now()
    with session_scope() as db:
        profile = db.get(m.Profile, profile_id)
        if profile is None:
            return
        report = get_or_create_report(db, profile, week_start)
        db.refresh(report, with_for_update=True)
        if not report.rankings:
            rankings = ranking.rank_formats(db, profile, week_start)
            if not rankings:
                report.rankings = {"formats": [], "note": NO_METRICS}
                report.decisions = []
                report.summary = report.summary or NO_METRICS
            else:
                report.decisions = _decide(db, profile, rankings, now)
                report.rankings = {
                    "formats": rankings,
                    "cta_styles": ranking.cta_comparison(rankings),
                }
        report_id = report.id
        rankings = list(report.rankings.get("formats") or [])
        decisions = [dict(d) for d in report.decisions]
        summary = report.summary
        project_id = profile.project_id

    if not rankings:
        return

    for index, decision in enumerate(decisions):
        if decision["type"] != "propose" or decision.get("status") != "pending":
            continue
        started = await _propose(profile_id, decision, services)
        decisions[index] = {**decision, "status": "done", "format_ids": started}
        with session_scope() as db:
            report = db.get(m.WeeklyReport, report_id)
            assert report is not None
            report.decisions = list(decisions)

    if summary:
        return
    with session_scope() as db:
        session = chat.get_or_create_session(
            db, "analytics", project_id=project_id, profile_id=profile_id
        )
        session_id = session.id
    await chat.run_turn(
        session_id,
        f"Write the weekly report for the week starting {week_start.isoformat()}. Read the "
        f"numbers with `get_metrics` (week_start {week_start.isoformat()}). Decisions already "
        f"taken by the weekly rule: {decisions or 'none'}. Add hooks where the results suggest "
        f"some, then call `save_weekly_report` with week_start {week_start.isoformat()}. "
        "Nobody is in this chat right now, so do not ask questions.",
        services.runner,
    )
    with session_scope() as db:
        report = db.get(m.WeeklyReport, report_id)
        assert report is not None
        if not report.summary:
            report.summary = _fallback_summary(rankings, decisions)
        notify_project(
            db,
            project_id,
            profile_id=profile_id,
            kind="weekly_report",
            title=f"The weekly report for {week_start.isoformat()} is ready",
            link=f"/profiles/{profile_id}/reports",
            dedupe_key=f"weekly_report:{profile_id}:{week_start.isoformat()}",
        )
