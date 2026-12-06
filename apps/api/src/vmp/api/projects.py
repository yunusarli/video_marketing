import uuid
from datetime import datetime
from pathlib import PurePosixPath
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select

from vmp import models as m
from vmp import repository
from vmp.api.deps import CurrentUser, Db, ProjectDep, not_found
from vmp.settings import get_settings
from vmp.storage import get_storage

router = APIRouter(prefix="/api/projects", tags=["projects"])

IMAGE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


class ProjectIn(BaseModel):
    name: str
    category: str = ""
    website_url: str = ""
    play_store_url: str = ""
    app_store_url: str = ""
    notes: str = ""
    repo_url: str = ""
    repo_branch: str = ""

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()


class ProjectPatch(BaseModel):
    name: str | None = None
    category: str | None = None
    website_url: str | None = None
    play_store_url: str | None = None
    app_store_url: str | None = None
    notes: str | None = None
    profile: dict[str, Any] | None = None
    repo_url: str | None = None
    repo_branch: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    category: str
    website_url: str
    play_store_url: str
    app_store_url: str
    notes: str
    profile: dict[str, Any]
    repo_url: str
    repo_branch: str
    # none, never, fetching, fetched or failed
    repo_state: str
    repo_commit: str
    repo_fetched_at: datetime | None
    repo_error: str
    created_at: datetime
    updated_at: datetime


def project_out(db: Any, project: m.Project) -> ProjectOut:
    return ProjectOut.model_validate(
        {
            **{c.key: getattr(project, c.key) for c in m.Project.__table__.columns},
            "repo_state": repository.state(db, project),
        }
    )


def _set_repository(db: Any, project: m.Project, url: str, branch: str) -> None:
    try:
        repository.set_repository(db, project, url, branch)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class AssetOut(BaseModel):
    id: UUID
    kind: str
    filename: str
    content_type: str
    size: int
    caption: str
    url: str
    created_at: datetime


def asset_out(asset: m.ProjectAsset) -> AssetOut:
    return AssetOut(
        id=asset.id,
        kind=asset.kind,
        filename=asset.filename,
        content_type=asset.content_type,
        size=asset.size,
        caption=asset.caption,
        url=get_storage().url(asset.storage_key),
        created_at=asset.created_at,
    )


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Db, user: CurrentUser):
    projects = db.scalars(
        select(m.Project)
        .where(m.Project.workspace_id == user.workspace_id)
        .order_by(m.Project.created_at)
    )
    return [project_out(db, project) for project in projects]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectIn, db: Db, user: CurrentUser):
    values = body.model_dump(exclude={"repo_url", "repo_branch"})
    project = m.Project(workspace_id=user.workspace_id, **values)
    db.add(project)
    db.flush()
    _set_repository(db, project, body.repo_url, body.repo_branch)
    db.commit()
    return project_out(db, project)


@router.get("/{project_id}", response_model=ProjectOut)
def read_project(project: ProjectDep, db: Db):
    return project_out(db, project)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(body: ProjectPatch, project: ProjectDep, db: Db):
    values = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if "repo_url" in values or "repo_branch" in values:
        _set_repository(
            db,
            project,
            values.pop("repo_url", project.repo_url),
            values.pop("repo_branch", project.repo_branch),
        )
    for field, value in values.items():
        setattr(project, field, value)
    db.commit()
    return project_out(db, project)


@router.post("/{project_id}/repository/fetch", response_model=ProjectOut)
def fetch_repository(project: ProjectDep, db: Db):
    """Fetch the repository again now, in the background."""
    try:
        repository.request_fetch(db, project)
    except repository.RepositoryError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()
    return project_out(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project: ProjectDep, db: Db):
    """Delete the project. Its posts that are scheduled but not out yet are cancelled."""
    from vmp.services import get_services
    from vmp.video import publish

    publish.cancel_scheduled(db, get_services(), project_id=project.id)
    project_id = project.id
    db.delete(project)
    db.commit()
    repository.delete_copy(project_id)


@router.get("/{project_id}/assets", response_model=list[AssetOut])
def list_assets(project: ProjectDep, db: Db):
    assets = db.scalars(
        select(m.ProjectAsset)
        .where(m.ProjectAsset.project_id == project.id)
        .order_by(m.ProjectAsset.created_at)
    ).all()
    return [asset_out(a) for a in assets]


def _looks_like(content_type: str, data: bytes) -> bool:
    """Whether the bytes start the way a file of the declared image type does."""
    if content_type == "image/png":
        return data.startswith(bytes.fromhex("89504e470d0a1a0a"))
    if content_type == "image/jpeg":
        return data.startswith(bytes.fromhex("ffd8ff"))
    if content_type == "image/webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


@router.post("/{project_id}/assets", response_model=AssetOut, status_code=status.HTTP_201_CREATED)
async def upload_asset(
    project: ProjectDep,
    db: Db,
    file: UploadFile,
    kind: str = Form("screenshot"),
    caption: str = Form(""),
):
    content_type = file.content_type or ""
    if content_type not in IMAGE_TYPES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PNG, JPEG and WebP images are accepted"
        )
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {limit} bytes")
    if not _looks_like(content_type, data):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "The file's content is not the image type it claims to be",
        )
    asset_id = uuid.uuid4()
    key = f"projects/{project.id}/assets/{asset_id}{IMAGE_TYPES[content_type]}"
    get_storage().save(key, data, content_type)
    asset = m.ProjectAsset(
        id=asset_id,
        project_id=project.id,
        kind=kind,
        filename=PurePosixPath((file.filename or "file").replace("\\", "/")).name,
        storage_key=key,
        content_type=content_type,
        size=len(data),
        caption=caption,
    )
    db.add(asset)
    db.commit()
    return asset_out(asset)


@router.delete("/{project_id}/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(asset_id: UUID, project: ProjectDep, db: Db):
    asset = db.get(m.ProjectAsset, asset_id)
    if asset is None or asset.project_id != project.id:
        raise not_found("Asset")
    get_storage().delete(asset.storage_key)
    db.delete(asset)
    db.commit()
