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
from vmp.video import publish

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
    db: Session,
    profile: m.Profile,
    rankings: list[dict[str, Any]],
    week_start: date | None = None,
) -> list[dict[str, Any]]:
    """Count how long the bottom format has been clearly behind, and mark it when it is time.

    Only normal live formats compete, and they are scored against each other alone. The
    bottom one is behind when its score is under `ranking_behind_ratio` of the leader's and it
    has at least `ranking_min_posts` posts. With `week_start`, the weeks must be consecutive:
    a format that was not being watched in the report of the week before starts again at one.
    """
    settings = get_settings()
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
    rows = [dict(r) for r in rankings if r["format_id"] in live]
    ranking.score(rows)
    rows.sort(key=lambda r: -r["score"])
    behind_id: str | None = None
    if len(rows) >= 2:
        top, bottom = rows[0], rows[-1]
        if (
            bottom["score"] < settings.ranking_behind_ratio * top["score"]
            and bottom["total_posts"] >= settings.ranking_min_posts
        ):
            behind_id = bottom["format_id"]

    watched_before: set[str] | None = None
    if week_start is not None:
        previous = db.scalar(
            select(m.WeeklyReport).where(
                m.WeeklyReport.profile_id == profile.id,
                m.WeeklyReport.week_start == week_start - timedelta(days=7),
            )
        )
        watched_before = {
            str(d.get("format_id"))
            for d in (previous.decisions if previous else [])
            if isinstance(d, dict) and d.get("type") == "watch"
        }

    decisions: list[dict[str, Any]] = []
    for format_id, fmt in live.items():
        if format_id != behind_id:
            fmt.weeks_behind = 0
            continue
        if watched_before is not None and format_id not in watched_before:
            fmt.weeks_behind = 0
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


def _in_the_works(db: Session, profile_id: UUID, *, is_test: bool) -> bool:
    """Is a format of that kind being built or waiting for approval?

    A bare proposal nobody acted on does not count: it must not hold up a replacement.
    """
    return (
        db.scalar(
            select(m.Format.id)
            .where(
                m.Format.profile_id == profile_id,
                m.Format.is_test.is_(is_test),
                m.Format.status.in_(formats.APPROVABLE),
            )
            .limit(1)
        )
        is not None
    )


def _decide(
    db: Session,
    profile: m.Profile,
    rankings: list[dict[str, Any]],
    now: datetime,
    week_start: date,
    services: Services,
) -> list[dict[str, Any]]:
    """Apply the rule and its consequences. Runs in one transaction with the report."""
    settings = get_settings()
    decisions = apply_rule(db, profile, rankings, week_start)
    retired: list[m.Format] = []
    for decision in decisions:
        if decision["type"] == "replace":
            fmt = db.get(m.Format, UUID(decision["format_id"]))
            assert fmt is not None
            formats.retire(db, fmt)
            publish.cancel_scheduled(db, services, format_id=fmt.id)
            retired.append(fmt)

    top = rankings[0] if len(rankings) > 1 else None
    if (
        top is not None
        and top["is_test"]
        and top["status"] == "live"
        and top["total_posts"] >= settings.test_min_posts
    ):
        winner = db.get(m.Format, UUID(top["format_id"]))
        if winner is not None and formats.graduate(db, winner):
            decisions.append({"type": "graduate", "format_id": str(winner.id), "name": winner.name})

    # A test format that has had its time without winning makes room for the next one.
    trial_limit = timedelta(days=settings.test_format_max_days)
    for trial in db.scalars(
        select(m.Format).where(
            m.Format.profile_id == profile.id,
            m.Format.status == "live",
            m.Format.is_test.is_(True),
        )
    ):
        if trial.approved_at is not None and now - trial.approved_at > trial_limit:
            formats.retire(db, trial)
            publish.cancel_scheduled(db, services, format_id=trial.id)
            decisions.append({"type": "end_test", "format_id": str(trial.id), "name": trial.name})

    replaced = [fmt.name for fmt in retired]
    normal_live, tests_live = formats.live_counts(db, profile.id)
    proposing = False
    if replaced:
        if normal_live < settings.max_live_formats and not _in_the_works(
            db, profile.id, is_test=False
        ):
            proposing = True
            decisions.append(
                {
                    "type": "propose",
                    "is_test": False,
                    "replaces": replaced,
                    "status": "pending",
                    "since": now.isoformat(),
                }
            )
    elif tests_live < settings.max_test_formats:
        last = profile.last_test_format_at
        due = last is None or now - last >= timedelta(days=settings.test_format_every_days)
        if due and not _in_the_works(db, profile.id, is_test=True):
            decisions.append(
                {
                    "type": "propose",
                    "is_test": True,
                    "replaces": [],
                    "status": "pending",
                    "since": now.isoformat(),
                }
            )

    for fmt in retired:
        body = f"It was clearly behind for {fmt.weeks_behind} weeks in a row."
        if proposing:
            body += " A replacement is being prepared for your approval."
        notify_project(
            db,
            profile.project_id,
            profile_id=profile.id,
            kind="format_retired",
            severity="warning",
            title=f'The format "{fmt.name}" was retired',
            body=body,
            link=f"/profiles/{profile.id}",
        )
    return decisions


async def _propose(profile_id: UUID, decision: dict[str, Any], services: Services) -> list[str]:
    """Get one new format from the format research agent and start building it.

    A proposal left behind by an earlier, interrupted run is used instead of asking again.
    """
    since = datetime.fromisoformat(decision["since"]) if decision.get("since") else m.now()

    def proposals(db: Session) -> list[m.Format]:
        return list(
            db.scalars(
                select(m.Format)
                .where(
                    m.Format.profile_id == profile_id,
                    m.Format.status == "candidate",
                    m.Format.created_at >= since,
                )
                .order_by(m.Format.created_at, m.Format.id)
            )
        )

    with session_scope() as db:
        profile = db.get(m.Profile, profile_id)
        assert profile is not None
        session = chat.get_or_create_session(
            db, "format_research", project_id=profile.project_id, profile_id=profile.id
        )
        session_id, project_id = session.id, profile.project_id
        waiting = bool(proposals(db))

    error = ""
    if not waiting:
        if decision["is_test"]:
            ask = (
                "It is time to try something new on this profile. Propose one new format to "
                "run as a test next to the live ones: different from everything this profile "
                "has run."
            )
        else:
            names = ", ".join(f'"{name}"' for name in decision["replaces"])
            ask = (
                f"The format {names} was retired this week because it stayed clearly behind "
                "the other format. Propose one format to replace it. Use the findings and the "
                "weekly results to pick something with a better chance."
            )
        result = await chat.run_turn(
            session_id,
            ask + " Research as needed, then call `propose_format` exactly once. "
            "Nobody is in this chat right now, so do not ask questions.",
            services.runner,
        )
        error = result.error

    started: list[str] = []
    with session_scope() as db:
        fresh = proposals(db)
        if fresh:
            # One decision, one format: anything else the agent proposed stays a proposal.
            fmt = fresh[0]
            fmt.is_test = bool(decision["is_test"])
            formats.start_build(db, fmt)
            started.append(str(fmt.id))
            if decision["is_test"]:
                profile = db.get(m.Profile, profile_id)
                assert profile is not None
                profile.last_test_format_at = m.now()
        else:
            notify_project(
                db,
                project_id,
                profile_id=profile_id,
                kind="no_format_proposed",
                severity="warning",
                title="No new format was proposed this week",
                body=error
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
        elif decision["type"] == "end_test":
            lines.append(f'The test format "{decision["name"]}" ended without winning.')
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
                report.decisions = _decide(db, profile, rankings, now, week_start, services)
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

    if not summary:
        with session_scope() as db:
            session = chat.get_or_create_session(
                db, "analytics", project_id=project_id, profile_id=profile_id
            )
            session_id = session.id
        await chat.run_turn(
            session_id,
            f"Write the weekly report for the week starting {week_start.isoformat()}. Read the "
            f"numbers with `get_metrics` (week_start {week_start.isoformat()}). Decisions "
            f"already taken by the weekly rule: {decisions or 'none'}. Add hooks where the "
            "results suggest some, then call `save_weekly_report` with week_start "
            f"{week_start.isoformat()}. Nobody is in this chat right now, so do not ask "
            "questions.",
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
