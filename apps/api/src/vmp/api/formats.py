from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select

from vmp import formats
from vmp import models as m
from vmp.analytics import ranking
from vmp.api.deps import CurrentUser, Db, FormatDep, ProfileDep, get_project, not_found
from vmp.services import get_services
from vmp.video import publish
from vmp.video import workspace as ws

router = APIRouter(prefix="/api", tags=["formats"])


class FormatIn(BaseModel):
    name: str
    description: str = ""
    cta_style: str = "caption"
    is_test: bool = False


class FormatPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    cta_style: str | None = None
    is_test: bool | None = None
    definition: dict[str, Any] | None = None


class FormatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    profile_id: UUID
    name: str
    description: str
    cta_style: str
    definition: dict[str, Any]
    status: str
    is_test: bool
    paused: bool
    current_template_version: int | None
    weeks_behind: int
    approved_at: datetime | None
    retired_at: datetime | None
    created_at: datetime


class VersionOut(BaseModel):
    number: int
    note: str
    created_at: datetime
    current: bool


class HookIn(BaseModel):
    text: str
    notes: str = ""

    @field_validator("text")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The hook is empty")
        return value.strip()


class HookPatch(BaseModel):
    text: str | None = None
    notes: str | None = None
    status: str | None = None


class HookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    format_id: UUID
    text: str
    source: str
    status: str
    notes: str
    use_count: int
    last_used_at: datetime | None
    created_at: datetime


def _conflict(exc: formats.FormatError) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


@router.get("/profiles/{profile_id}/formats", response_model=list[FormatOut])
def list_formats(profile: ProfileDep, db: Db):
    return db.scalars(
        select(m.Format).where(m.Format.profile_id == profile.id).order_by(m.Format.created_at)
    ).all()


@router.post(
    "/profiles/{profile_id}/formats", response_model=FormatOut, status_code=status.HTTP_201_CREATED
)
def create_format(body: FormatIn, profile: ProfileDep, db: Db):
    """Create a format by hand. It starts with the starter template, to shape in chat."""
    try:
        fmt = formats.create_format(
            db,
            profile,
            name=body.name,
            description=body.description,
            cta_style=body.cta_style,
            is_test=body.is_test,
        )
    except formats.FormatError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.commit()
    return fmt


@router.get("/formats/{format_id}", response_model=FormatOut)
def read_format(fmt: FormatDep):
    return fmt


@router.patch("/formats/{format_id}", response_model=FormatOut)
def update_format(body: FormatPatch, fmt: FormatDep, db: Db):
    values = body.model_dump(exclude_unset=True, exclude_none=True)
    if "cta_style" in values and values["cta_style"] not in formats.CTA_STYLES:
        raise HTTPException(422, f"cta_style must be one of: {', '.join(formats.CTA_STYLES)}")
    if "name" in values and not values["name"].strip():
        raise HTTPException(422, "The format needs a name")
    if "is_test" in values and fmt.status == "live" and values["is_test"] != fmt.is_test:
        raise HTTPException(409, "A live format cannot change between normal and test")
    for key, value in values.items():
        setattr(fmt, key, value)
    db.commit()
    return fmt


@router.post("/formats/{format_id}/build", response_model=FormatOut)
def build_format(fmt: FormatDep, db: Db):
    """Accept a proposal: hooks, template and sample videos are made in the background."""
    try:
        formats.start_build(db, fmt)
    except formats.FormatError as exc:
        raise _conflict(exc) from exc
    db.commit()
    return fmt


@router.post("/formats/{format_id}/approve", response_model=FormatOut)
def approve_format(fmt: FormatDep, db: Db):
    """Make the format live. From the next slot on it posts on its own."""
    try:
        formats.approve(db, fmt)
    except formats.FormatError as exc:
        raise _conflict(exc) from exc
    db.commit()
    return fmt


@router.post("/formats/{format_id}/reject", response_model=FormatOut)
def reject_format(fmt: FormatDep, db: Db):
    try:
        formats.reject(db, fmt)
    except formats.FormatError as exc:
        raise _conflict(exc) from exc
    db.commit()
    return fmt


@router.post("/formats/{format_id}/retire", response_model=FormatOut)
def retire_format(fmt: FormatDep, db: Db):
    """Retire the format. Posts of it that are scheduled but not out yet are cancelled."""
    formats.retire(db, fmt)
    publish.cancel_scheduled(db, get_services(), format_id=fmt.id)
    db.commit()
    return fmt


@router.post("/formats/{format_id}/pause", response_model=FormatOut)
def pause_format(fmt: FormatDep, db: Db):
    fmt.paused = True
    publish.cancel_scheduled(db, get_services(), format_id=fmt.id)
    db.commit()
    return fmt


@router.post("/formats/{format_id}/resume", response_model=FormatOut)
def resume_format(fmt: FormatDep, db: Db):
    fmt.paused = False
    db.commit()
    return fmt


@router.get("/formats/{format_id}/versions", response_model=list[VersionOut])
def list_versions(fmt: FormatDep, db: Db):
    rows = db.scalars(
        select(m.TemplateVersion)
        .where(m.TemplateVersion.format_id == fmt.id)
        .order_by(m.TemplateVersion.number.desc())
    )
    return [
        VersionOut(
            number=v.number,
            note=v.note,
            created_at=v.created_at,
            current=v.number == fmt.current_template_version,
        )
        for v in rows
    ]


@router.post("/formats/{format_id}/versions/{number}/restore", response_model=FormatOut)
def restore_version(number: int, fmt: FormatDep, db: Db):
    """Go back to an earlier template version. Videos made from now on use it."""
    try:
        ws.restore_version(db, fmt, number)
    except FileNotFoundError as exc:
        raise not_found("Template version") from exc
    db.commit()
    return fmt


@router.get("/formats/{format_id}/metrics")
def format_metrics(fmt: FormatDep, db: Db) -> dict[str, Any]:
    """The format's hooks ranked, and its published videos with their numbers."""
    stats = ranking.video_stats(db, format_id=fmt.id)
    return {
        "total_posts": ranking.total_posts(db, fmt.id),
        "hooks": ranking.rank_hooks(db, fmt),
        "videos": [s.as_dict() for s in reversed(stats)],
    }


# --- hooks ----------------------------------------------------------------------------


def get_hook(hook_id: UUID, db: Db, user: CurrentUser) -> m.Hook:
    hook = db.get(m.Hook, hook_id)
    if hook is None:
        raise not_found("Hook")
    get_project(hook.project_id, db, user)
    return hook


HookDep = Annotated[m.Hook, Depends(get_hook)]


@router.get("/formats/{format_id}/hooks", response_model=list[HookOut])
def list_hooks(fmt: FormatDep, db: Db):
    return db.scalars(
        select(m.Hook).where(m.Hook.format_id == fmt.id).order_by(m.Hook.created_at)
    ).all()


@router.post(
    "/formats/{format_id}/hooks", response_model=HookOut, status_code=status.HTTP_201_CREATED
)
def add_hook(body: HookIn, fmt: FormatDep, db: Db):
    hook = m.Hook(
        project_id=fmt.project_id,
        profile_id=fmt.profile_id,
        format_id=fmt.id,
        text=body.text,
        notes=body.notes,
        source="manual",
    )
    db.add(hook)
    db.commit()
    return hook


@router.patch("/hooks/{hook_id}", response_model=HookOut)
def update_hook(body: HookPatch, hook: HookDep, db: Db):
    values = body.model_dump(exclude_unset=True, exclude_none=True)
    if "status" in values and values["status"] not in ("active", "retired"):
        raise HTTPException(422, "status must be active or retired")
    if "text" in values and not values["text"].strip():
        raise HTTPException(422, "The hook is empty")
    for key, value in values.items():
        setattr(hook, key, value)
    db.commit()
    return hook


@router.delete("/hooks/{hook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hook(hook: HookDep, db: Db):
    db.delete(hook)
    db.commit()
