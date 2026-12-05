"""Findings, weekly reports, metrics, approvals and the dashboard summary."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from vmp import formats
from vmp import models as m
from vmp.analytics import ranking, weekly
from vmp.api.deps import CurrentUser, Db, ProfileDep, ProjectDep, get_project, not_found
from vmp.api.formats import FormatOut
from vmp.api.videos import VideoOut, videos_out
from vmp.jobs import scheduler

router = APIRouter(prefix="/api", tags=["research"])


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    profile_id: UUID | None
    format_id: UUID | None
    agent_role: str
    category: str
    title: str
    body: str
    sources: list[Any]
    data: dict[str, Any]
    created_at: datetime


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    profile_id: UUID
    week_start: date
    rankings: dict[str, Any]
    decisions: list[Any]
    summary: str
    created_at: datetime


class ApprovalOut(BaseModel):
    format: FormatOut
    project_name: str
    profile_name: str
    hooks: int
    samples: list[VideoOut]


def _findings(db: Db, project_id: UUID, profile_id: UUID | None, category: str | None):
    query = select(m.Finding).where(m.Finding.project_id == project_id)
    if profile_id is None:
        query = query.where(m.Finding.profile_id.is_(None))
    else:
        query = query.where(m.Finding.profile_id == profile_id)
    if category:
        query = query.where(m.Finding.category == category)
    return db.scalars(query.order_by(m.Finding.category, m.Finding.created_at.desc())).all()


@router.get("/projects/{project_id}/findings", response_model=list[FindingOut])
def project_findings(project: ProjectDep, db: Db, category: str | None = None):
    """Findings that belong to the whole project (the competitor research)."""
    return _findings(db, project.id, None, category)


@router.get("/profiles/{profile_id}/findings", response_model=list[FindingOut])
def profile_findings(profile: ProfileDep, db: Db, category: str | None = None):
    """Findings of this profile's own agents."""
    return _findings(db, profile.project_id, profile.id, category)


@router.delete("/findings/{finding_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_finding(finding_id: UUID, db: Db, user: CurrentUser):
    finding = db.get(m.Finding, finding_id)
    if finding is None:
        raise not_found("Finding")
    get_project(finding.project_id, db, user)
    db.delete(finding)
    db.commit()


@router.get("/profiles/{profile_id}/reports", response_model=list[ReportOut])
def list_reports(profile: ProfileDep, db: Db):
    return db.scalars(
        select(m.WeeklyReport)
        .where(m.WeeklyReport.profile_id == profile.id)
        .order_by(m.WeeklyReport.week_start.desc())
    ).all()


@router.get("/profiles/{profile_id}/metrics")
def profile_metrics(profile: ProfileDep, db: Db, week_start: str | None = None) -> dict[str, Any]:
    """Formats ranked for one week (default: the latest finished one), with hooks and videos."""
    try:
        week = date.fromisoformat(week_start) if week_start else weekly.last_week_start()
    except ValueError as exc:
        raise HTTPException(422, "week_start must be a date like 2026-11-30") from exc
    return ranking.profile_metrics(db, profile, week)


def _workspace_formats(db: Db, user: m.User, statuses: tuple[str, ...]):
    return db.execute(
        select(m.Format, m.Profile, m.Project)
        .join(m.Profile, m.Profile.id == m.Format.profile_id)
        .join(m.Project, m.Project.id == m.Format.project_id)
        .where(m.Project.workspace_id == user.workspace_id, m.Format.status.in_(statuses))
        .order_by(m.Format.created_at)
    ).all()


@router.get("/approvals", response_model=list[ApprovalOut])
def approvals(db: Db, user: CurrentUser):
    """Everything that waits for the owner: proposals, builds in progress, formats to approve."""
    result = []
    for fmt, profile, project in _workspace_formats(db, user, formats.NOT_YET_LIVE):
        samples = db.scalars(
            select(m.Video)
            .where(m.Video.format_id == fmt.id, m.Video.is_sample.is_(True))
            .order_by(m.Video.created_at.desc())
            .limit(6)
        ).all()
        hooks = db.scalar(
            select(func.count()).select_from(m.Hook).where(m.Hook.format_id == fmt.id)
        )
        result.append(
            ApprovalOut(
                format=FormatOut.model_validate(fmt),
                project_name=project.name,
                profile_name=profile.name or profile.upload_post_username,
                hooks=int(hooks or 0),
                samples=videos_out(db, list(samples)),
            )
        )
    return result


@router.get("/dashboard")
def dashboard(db: Db, user: CurrentUser) -> dict[str, Any]:
    """One row per profile: what is live, what is next, how recent videos went."""
    now = m.now()
    rows = db.execute(
        select(m.Profile, m.Project)
        .join(m.Project, m.Project.id == m.Profile.project_id)
        .where(m.Project.workspace_id == user.workspace_id)
        .order_by(m.Project.name, m.Profile.created_at)
    ).all()
    profiles = []
    for profile, project in rows:
        normal, tests = formats.live_counts(db, profile.id)
        upcoming = []
        if not profile.paused and (normal or tests):
            upcoming = scheduler.slots_between(profile, now, now + timedelta(days=2))
        by_status = dict(
            db.execute(
                select(m.Video.status, func.count())
                .where(m.Video.profile_id == profile.id, m.Video.is_sample.is_(False))
                .group_by(m.Video.status)
            ).all()
        )
        profiles.append(
            {
                "profile_id": str(profile.id),
                "profile_name": profile.name or profile.upload_post_username,
                "project_id": str(project.id),
                "project_name": project.name,
                "paused": profile.paused,
                "live_formats": normal,
                "test_formats": tests,
                "next_slot": upcoming[0].isoformat() if upcoming else None,
                "videos_by_status": by_status,
            }
        )
    waiting = len(_workspace_formats(db, user, ("awaiting_approval", "candidate")))
    return {"profiles": profiles, "approvals_waiting": waiting}
