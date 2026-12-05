"""Dependencies shared by the routers."""

from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.db import get_db
from vmp.security import COOKIE_NAME, read_token

Db = Annotated[Session, Depends(get_db)]


def current_user(db: Db, vmp_session: Annotated[str | None, Cookie(alias=COOKIE_NAME)] = None):
    user_id = read_token(vmp_session, "session") if vmp_session else None
    user = db.get(m.User, UUID(user_id)) if user_id else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in")
    return user


CurrentUser = Annotated[m.User, Depends(current_user)]


def not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")


def get_project(project_id: UUID, db: Db, user: CurrentUser) -> m.Project:
    project = db.get(m.Project, project_id)
    if project is None or project.workspace_id != user.workspace_id:
        raise not_found("Project")
    return project


ProjectDep = Annotated[m.Project, Depends(get_project)]


def get_profile(profile_id: UUID, db: Db, user: CurrentUser) -> m.Profile:
    profile = db.get(m.Profile, profile_id)
    if profile is None:
        raise not_found("Profile")
    get_project(profile.project_id, db, user)
    return profile


ProfileDep = Annotated[m.Profile, Depends(get_profile)]


def get_format(format_id: UUID, db: Db, user: CurrentUser) -> m.Format:
    fmt = db.get(m.Format, format_id)
    if fmt is None:
        raise not_found("Format")
    get_project(fmt.project_id, db, user)
    return fmt


FormatDep = Annotated[m.Format, Depends(get_format)]


def get_video(video_id: UUID, db: Db, user: CurrentUser) -> m.Video:
    video = db.get(m.Video, video_id)
    if video is None:
        raise not_found("Video")
    get_project(video.project_id, db, user)
    return video


VideoDep = Annotated[m.Video, Depends(get_video)]
