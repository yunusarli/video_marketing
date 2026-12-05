"""The life of a format: candidate → building → awaiting approval → live → retired."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.jobs import queue
from vmp.settings import get_settings
from vmp.video import workspace as ws

CTA_STYLES = ("none", "caption", "woven", "end_card")
NOT_YET_LIVE = ("candidate", "building", "awaiting_approval")
APPROVABLE = ("building", "awaiting_approval")


class FormatError(Exception):
    pass


def create_format(
    db: Session,
    profile: m.Profile,
    *,
    name: str,
    description: str = "",
    cta_style: str = "caption",
    definition: dict[str, Any] | None = None,
    status: str = "building",
    is_test: bool = False,
) -> m.Format:
    """Create a format on a profile.

    `building` is a format the owner shapes by hand with the video agent, so it gets a
    template at once. `candidate` is a proposal that is not built yet.
    """
    if cta_style not in CTA_STYLES:
        raise FormatError(f"cta_style must be one of: {', '.join(CTA_STYLES)}")
    if not name.strip():
        raise FormatError("The format needs a name")
    fmt = m.Format(
        project_id=profile.project_id,
        profile_id=profile.id,
        name=name.strip(),
        description=description,
        cta_style=cta_style,
        definition=definition or {},
        status=status,
        is_test=is_test,
    )
    db.add(fmt)
    db.flush()
    if status == "building":
        ws.ensure_template(fmt)
        ws.save_version(db, fmt, "Starter template")
    return fmt


def live_counts(db: Session, profile_id: Any) -> tuple[int, int]:
    """How many live formats the profile has: (normal, test)."""
    rows = db.execute(
        select(m.Format.is_test, func.count())
        .where(m.Format.profile_id == profile_id, m.Format.status == "live")
        .group_by(m.Format.is_test)
    ).all()
    counts = {bool(is_test): count for is_test, count in rows}
    return counts.get(False, 0), counts.get(True, 0)


def has_room(db: Session, profile_id: Any, *, is_test: bool) -> bool:
    settings = get_settings()
    normal, tests = live_counts(db, profile_id)
    return tests < settings.max_test_formats if is_test else normal < settings.max_live_formats


def approve(db: Session, fmt: m.Format) -> None:
    """Make the format live. Refused when the profile has no free place for it."""
    settings = get_settings()
    if fmt.status == "candidate":
        raise FormatError(
            "This format is only a proposal. Have it built first, then approve its samples."
        )
    if fmt.status not in APPROVABLE:
        raise FormatError(f"A format that is {fmt.status} cannot be approved")
    if build_in_progress(db, fmt):
        raise FormatError("This format is still being built. Approve it when its samples exist.")
    if not has_room(db, fmt.profile_id, is_test=fmt.is_test):
        if fmt.is_test:
            raise FormatError(
                f"This profile already has {settings.max_test_formats} test format. "
                "Retire it first."
            )
        raise FormatError(
            f"This profile already has {settings.max_live_formats} live formats. "
            "Retire one first, or approve this one as a test format."
        )
    ws.ensure_template(fmt)
    ws.save_version(db, fmt, "Approved")
    fmt.status = "live"
    fmt.approved_at = m.now()
    fmt.weeks_behind = 0
    db.flush()


def reject(db: Session, fmt: m.Format) -> None:
    """Turn the format down. The row stays, so the same idea is not proposed again."""
    if fmt.status not in NOT_YET_LIVE:
        raise FormatError(f"A format that is {fmt.status} cannot be rejected")
    fmt.status = "rejected"
    db.flush()


def retire(db: Session, fmt: m.Format) -> None:
    fmt.status = "retired"
    fmt.retired_at = m.now()
    db.flush()


def start_build(db: Session, fmt: m.Format) -> None:
    """Start building a candidate in the background: hooks, template, sample videos."""
    if fmt.status not in ("candidate", "building"):
        raise FormatError(f"A format that is {fmt.status} cannot be built")
    fmt.status = "building"
    if not build_in_progress(db, fmt):
        queue.enqueue(db, "build_format", {"format_id": str(fmt.id)})
    db.flush()


def build_in_progress(db: Session, fmt: m.Format) -> bool:
    """Is a build job for the format waiting or running?"""
    job = db.scalar(
        select(m.Job.id)
        .where(
            m.Job.kind == "build_format",
            m.Job.status.in_(("queued", "running")),
            m.Job.payload["format_id"].astext == str(fmt.id),
        )
        .limit(1)
    )
    return job is not None


def graduate(db: Session, fmt: m.Format) -> bool:
    """Turn a winning test format into a normal live format, when there is room."""
    if not fmt.is_test or fmt.status != "live":
        return False
    if not has_room(db, fmt.profile_id, is_test=False):
        return False
    fmt.is_test = False
    db.flush()
    return True


def formats_of_other_profiles(db: Session, profile: m.Profile) -> list[dict[str, str]]:
    """What the project's other profiles run or have tried: names and statuses only.

    This is all a profile may know about its siblings (ADR-0006).
    """
    rows = db.execute(
        select(m.Format.name, m.Format.status)
        .join(m.Profile, m.Format.profile_id == m.Profile.id)
        .where(m.Profile.project_id == profile.project_id, m.Profile.id != profile.id)
        .order_by(m.Format.name)
    ).all()
    return [{"name": format_name, "status": status} for format_name, status in rows]
