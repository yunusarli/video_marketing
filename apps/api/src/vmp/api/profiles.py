from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select

from vmp import models as m
from vmp.api.deps import CurrentUser, Db, ProfileDep, ProjectDep
from vmp.clients.elevenlabs import ElevenLabsError
from vmp.clients.uploadpost import ProfileInfo, ProfileNotFound, UploadPostError
from vmp.jobs import scheduler
from vmp.services import get_services
from vmp.video import publish

router = APIRouter(prefix="/api", tags=["profiles"])

PLATFORMS = ("instagram", "tiktok", "youtube")


def _check_times(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    cleaned = []
    for item in value:
        try:
            hour, minute = item.split(":")
            cleaned.append(time(int(hour), int(minute)).strftime("%H:%M"))
        except ValueError as exc:
            raise ValueError(f"{item!r} is not a time like 18:00") from exc
    return sorted(set(cleaned))


def _check_zone(value: str | None) -> str | None:
    if value:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"{value!r} is not a known time zone") from exc
    return value


class ProfileIn(BaseModel):
    upload_post_username: str
    name: str = ""
    country: str = "US"
    timezone: str | None = None
    posts_per_day: int = 1
    post_times: list[str] | None = None
    test_slot_share: int = 4
    voice_id: str = ""

    _times = field_validator("post_times")(_check_times)
    _zone = field_validator("timezone")(_check_zone)

    @field_validator("upload_post_username")
    @classmethod
    def username_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The upload-post username is required")
        return value.strip()

    @field_validator("posts_per_day")
    @classmethod
    def sensible_count(cls, value: int) -> int:
        if not 1 <= value <= 6:
            raise ValueError("posts_per_day must be between 1 and 6")
        return value


class ProfilePatch(BaseModel):
    name: str | None = None
    country: str | None = None
    timezone: str | None = None
    posts_per_day: int | None = None
    post_times: list[str] | None = None
    platforms: list[str] | None = None
    test_slot_share: int | None = None
    voice_id: str | None = None

    _times = field_validator("post_times")(_check_times)
    _zone = field_validator("timezone")(_check_zone)


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    upload_post_username: str
    name: str
    country: str
    timezone: str
    posts_per_day: int
    post_times: list[str]
    platforms: list[str]
    test_slot_share: int
    voice_id: str
    paused: bool
    created_at: datetime


def _lookup(username: str) -> ProfileInfo:
    try:
        return get_services().uploadpost.get_profile(username)
    except ProfileNotFound as exc:
        raise HTTPException(
            422,
            f'upload-post has no profile named "{username}". Create it there and connect '
            "its accounts first.",
        ) from exc
    except UploadPostError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"upload-post: {exc}") from exc


@router.get("/projects/{project_id}/profiles", response_model=list[ProfileOut])
def list_profiles(project: ProjectDep, db: Db):
    return db.scalars(
        select(m.Profile).where(m.Profile.project_id == project.id).order_by(m.Profile.created_at)
    ).all()


@router.post(
    "/projects/{project_id}/profiles",
    response_model=ProfileOut,
    status_code=status.HTTP_201_CREATED,
)
def create_profile(body: ProfileIn, project: ProjectDep, db: Db):
    """Add a profile. The username must already exist in upload-post; we never create it."""
    taken = db.scalar(
        select(m.Profile).where(m.Profile.upload_post_username == body.upload_post_username)
    )
    if taken is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is already a profile here")
    info = _lookup(body.upload_post_username)
    connected = [p for p in PLATFORMS if p in info.connected]
    country = body.country.strip().upper()[:2] or "US"
    profile = m.Profile(
        project_id=project.id,
        upload_post_username=body.upload_post_username,
        name=body.name.strip(),
        country=country,
        timezone=body.timezone or scheduler.timezone_for_country(country),
        posts_per_day=body.posts_per_day,
        post_times=body.post_times or scheduler.default_post_times(body.posts_per_day),
        platforms=connected or ["instagram", "tiktok"],
        test_slot_share=max(2, body.test_slot_share),
        voice_id=body.voice_id,
    )
    db.add(profile)
    db.commit()
    return profile


@router.get("/profiles/{profile_id}", response_model=ProfileOut)
def read_profile(profile: ProfileDep):
    return profile


@router.patch("/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(body: ProfilePatch, profile: ProfileDep, db: Db):
    values = body.model_dump(exclude_unset=True, exclude_none=True)
    if "posts_per_day" in values:
        if not 1 <= values["posts_per_day"] <= 6:
            raise HTTPException(422, "posts_per_day must be between 1 and 6")
        if "post_times" not in values and values["posts_per_day"] != profile.posts_per_day:
            values["post_times"] = scheduler.default_post_times(values["posts_per_day"])
    if values.get("post_times"):
        # The times are what the schedule follows, so their number is the posts per day.
        values["posts_per_day"] = len(values["post_times"])
    if "platforms" in values:
        values["platforms"] = [p for p in PLATFORMS if p in values["platforms"]]
        if not values["platforms"]:
            raise HTTPException(422, f"Choose at least one of: {', '.join(PLATFORMS)}")
    if "country" in values:
        values["country"] = values["country"].strip().upper()[:2]
    if "test_slot_share" in values:
        values["test_slot_share"] = max(2, values["test_slot_share"])
    for key, value in values.items():
        setattr(profile, key, value)
    db.commit()
    return profile


@router.post("/profiles/{profile_id}/pause", response_model=ProfileOut)
def pause_profile(profile: ProfileDep, db: Db):
    profile.paused = True
    publish.cancel_scheduled(db, get_services(), profile_id=profile.id)
    db.commit()
    return profile


@router.post("/profiles/{profile_id}/resume", response_model=ProfileOut)
def resume_profile(profile: ProfileDep, db: Db):
    profile.paused = False
    db.commit()
    return profile


@router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile: ProfileDep, db: Db):
    """Delete the profile. Its posts that are scheduled but not out yet are cancelled."""
    publish.cancel_scheduled(db, get_services(), profile_id=profile.id)
    db.delete(profile)
    db.commit()


@router.get("/profiles/{profile_id}/accounts")
def account_status(profile: ProfileDep) -> dict[str, Any]:
    """The state of the profile's social accounts in upload-post, read live."""
    info = _lookup(profile.upload_post_username)
    wanted = sorted(set(profile.platforms) | set(info.accounts))
    accounts = []
    for platform in wanted:
        account = info.accounts.get(platform)
        accounts.append(
            {
                "platform": platform,
                "handle": account.handle if account else "",
                "connected": account is not None,
                "reauth_required": bool(account and account.reauth_required),
            }
        )
    ok = all(
        a["connected"] and not a["reauth_required"]
        for a in accounts
        if a["platform"] in profile.platforms
    )
    return {"username": info.username, "accounts": accounts, "ok": ok}


@router.get("/profiles/{profile_id}/schedule")
def schedule(profile: ProfileDep, db: Db, days: int = 7) -> dict[str, Any]:
    """Upcoming slots with the format each will use, and the recent slots with their videos."""
    days = max(1, min(days, 31))
    now = m.now()
    try:
        zone = ZoneInfo(profile.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("UTC")
    videos = {
        v.slot_at: v
        for v in db.scalars(
            select(m.Video).where(
                m.Video.profile_id == profile.id,
                m.Video.slot_at.is_not(None),
                m.Video.slot_at >= now - timedelta(days=days),
            )
        )
    }
    names = {
        f.id: f.name for f in db.scalars(select(m.Format).where(m.Format.profile_id == profile.id))
    }

    def entry(slot: datetime, upcoming: bool) -> dict[str, Any]:
        video = videos.get(slot)
        fmt = None
        if video is None and upcoming and not profile.paused:
            fmt = scheduler.format_for_slot(db, profile, slot)
        format_id = video.format_id if video else (fmt.id if fmt else None)
        return {
            "slot_at": slot.isoformat(),
            "local_time": slot.astimezone(zone).isoformat(),
            "format_id": str(format_id) if format_id else None,
            "format_name": names.get(format_id, "") if format_id else "",
            "video_id": str(video.id) if video else None,
            "status": video.status if video else ("planned" if upcoming else "none"),
        }

    upcoming = scheduler.slots_between(profile, now, now + timedelta(days=days))
    past = scheduler.slots_between(profile, now - timedelta(days=days), now)
    return {
        "timezone": profile.timezone,
        "paused": profile.paused,
        "upcoming": [entry(slot, True) for slot in upcoming],
        "past": [entry(slot, False) for slot in reversed(past)],
    }


@router.get("/voices")
def voices(user: CurrentUser) -> list[dict[str, Any]]:
    """The ElevenLabs voices that can be chosen for a profile."""
    try:
        return get_services().tts.list_voices()
    except ElevenLabsError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"ElevenLabs: {exc}") from exc
