from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, update

from vmp import models as m
from vmp.api.deps import CurrentUser, Db, not_found

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID | None
    profile_id: UUID | None
    kind: str
    severity: str
    title: str
    body: str
    link: str
    read_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime


@router.get("", response_model=list[NotificationOut])
def list_notifications(db: Db, user: CurrentUser, limit: int = 100):
    return db.scalars(
        select(m.Notification)
        .where(m.Notification.workspace_id == user.workspace_id)
        .order_by(m.Notification.created_at.desc())
        .limit(min(limit, 500))
    ).all()


@router.get("/unread-count")
def unread_count(db: Db, user: CurrentUser):
    count = db.scalar(
        select(func.count())
        .select_from(m.Notification)
        .where(m.Notification.workspace_id == user.workspace_id, m.Notification.read_at.is_(None))
    )
    return {"count": count or 0}


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def read_all(db: Db, user: CurrentUser):
    db.execute(
        update(m.Notification)
        .where(m.Notification.workspace_id == user.workspace_id, m.Notification.read_at.is_(None))
        .values(read_at=m.now())
    )
    db.commit()


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_one(notification_id: UUID, db: Db, user: CurrentUser):
    notification = db.get(m.Notification, notification_id)
    if notification is None or notification.workspace_id != user.workspace_id:
        raise not_found("Notification")
    if notification.read_at is None:
        notification.read_at = m.now()
        db.commit()
