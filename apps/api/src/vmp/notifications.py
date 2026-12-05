"""Dashboard notices. The dashboard is the only notification channel for now."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from vmp import models as m


def notify(
    db: Session,
    workspace_id: UUID,
    *,
    kind: str,
    title: str,
    body: str = "",
    severity: str = "info",
    project_id: UUID | None = None,
    profile_id: UUID | None = None,
    link: str = "",
    dedupe_key: str | None = None,
) -> m.Notification | None:
    """Add a notice. With a dedupe key, a problem that is still open is reported only once."""
    if dedupe_key is not None:
        open_one = db.scalar(
            select(m.Notification).where(
                m.Notification.workspace_id == workspace_id,
                m.Notification.dedupe_key == dedupe_key,
                m.Notification.resolved_at.is_(None),
            )
        )
        if open_one is not None:
            return None
    notification = m.Notification(
        workspace_id=workspace_id,
        project_id=project_id,
        profile_id=profile_id,
        kind=kind,
        severity=severity,
        title=title,
        body=body,
        link=link,
        dedupe_key=dedupe_key,
    )
    db.add(notification)
    db.flush()
    return notification


def resolve(db: Session, workspace_id: UUID, dedupe_key: str) -> None:
    """Mark an open problem as over, so that it is reported again if it returns."""
    db.execute(
        update(m.Notification)
        .where(
            m.Notification.workspace_id == workspace_id,
            m.Notification.dedupe_key == dedupe_key,
            m.Notification.resolved_at.is_(None),
        )
        .values(resolved_at=m.now())
    )


def notify_project(db: Session, project_id: UUID, **kwargs) -> m.Notification | None:
    """Add a notice for a project, looking up its workspace."""
    project = db.get(m.Project, project_id)
    if project is None:
        return None
    return notify(db, project.workspace_id, project_id=project_id, **kwargs)
