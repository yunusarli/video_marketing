"""Notices for the owner: always in the dashboard, and by email when they need attention."""

from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from vmp import models as m

# Notices that are plain news but still worth a mail.
MAILED_KINDS = {"format_ready", "weekly_report"}


def is_mailed(notification: m.Notification) -> bool:
    """Problems are mailed, and so is news the owner is expected to act on or read."""
    return notification.severity in ("warning", "error") or notification.kind in MAILED_KINDS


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
    if is_mailed(notification):
        from vmp.jobs import queue
        from vmp.services import get_services

        email = get_services().email
        if email is not None and email.configured:
            queue.enqueue(
                db,
                "send_notification_email",
                {"notification_id": str(notification.id)},
                dedupe_key=f"mail:{notification.id}",
            )
    return notification


def email_content(notification: m.Notification, web_origin: str) -> tuple[str, str]:
    """The plain and the HTML body of a notice's mail."""
    from html import escape

    link = f"{web_origin.rstrip('/')}{notification.link}" if notification.link else ""
    lines = [notification.title, ""]
    if notification.body:
        lines += [notification.body, ""]
    lines.append(link or f"{web_origin.rstrip('/')}/notifications")
    text = "\n".join(lines)
    body = escape(notification.body).replace("\n", "<br>")
    target = escape(link or f"{web_origin.rstrip('/')}/notifications", quote=True)
    html = (
        '<div style="font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:560px;'
        'margin:0 auto;padding:24px;color:#111827">'
        f'<p style="font-size:12px;letter-spacing:.06em;text-transform:uppercase;'
        f'color:#6b7280;margin:0 0 8px">{escape(notification.severity)}</p>'
        f'<h1 style="font-size:20px;margin:0 0 12px">{escape(notification.title)}</h1>'
        + (f'<p style="font-size:15px;line-height:1.5;margin:0 0 20px">{body}</p>' if body else "")
        + f'<p><a href="{target}" style="display:inline-block;background:#3451d1;color:#fff;'
        'text-decoration:none;padding:10px 16px;border-radius:6px;font-size:14px">'
        "Open in the dashboard</a></p></div>"
    )
    return text, html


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
