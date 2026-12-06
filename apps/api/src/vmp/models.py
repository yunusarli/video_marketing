"""All database tables."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

UUID = uuid.UUID


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSONB, list[Any]: JSONB, list[str]: JSONB}


def pk() -> Mapped[UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=now)


def fk(target: str, *, nullable: bool = False) -> Mapped[Any]:
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), nullable=nullable, index=True)


class Workspace(Base):
    __tablename__ = "workspace"
    id: Mapped[UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = created()


class User(Base):
    __tablename__ = "user"
    id: Mapped[UUID] = pk()
    workspace_id: Mapped[UUID] = fk("workspace.id")
    email: Mapped[str] = mapped_column(String(320), unique=True)
    created_at: Mapped[datetime] = created()


class Project(Base):
    __tablename__ = "project"
    id: Mapped[UUID] = pk()
    workspace_id: Mapped[UUID] = fk("workspace.id")
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(200), default="")
    website_url: Mapped[str] = mapped_column(String(2000), default="")
    play_store_url: Mapped[str] = mapped_column(String(2000), default="")
    app_store_url: Mapped[str] = mapped_column(String(2000), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    # Structured profile written by the intake agent: brand, colors, features, audience.
    profile: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # The app's GitHub repository and the state of its read-only copy (ADR-0017).
    repo_url: Mapped[str] = mapped_column(String(500), default="")
    repo_branch: Mapped[str] = mapped_column(String(200), default="")
    repo_commit: Mapped[str] = mapped_column(String(64), default="")
    repo_fetched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    repo_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ProjectAsset(Base):
    __tablename__ = "project_asset"
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    kind: Mapped[str] = mapped_column(String(40), default="screenshot")
    filename: Mapped[str] = mapped_column(String(400))
    storage_key: Mapped[str] = mapped_column(String(1000))
    content_type: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    caption: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()


class Profile(Base):
    __tablename__ = "profile"
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    upload_post_username: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    country: Mapped[str] = mapped_column(String(2), default="US")
    timezone: Mapped[str] = mapped_column(String(64), default="America/New_York")
    posts_per_day: Mapped[int] = mapped_column(Integer, default=1)
    post_times: Mapped[list[str]] = mapped_column(default=list)  # "HH:MM", local time
    platforms: Mapped[list[str]] = mapped_column(default=lambda: ["tiktok", "instagram"])
    test_slot_share: Mapped[int] = mapped_column(Integer, default=4)
    voice_id: Mapped[str] = mapped_column(String(100), default="")
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    last_test_format_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = created()


class Format(Base):
    __tablename__ = "format"
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID] = fk("profile.id")
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    cta_style: Mapped[str] = mapped_column(String(40), default="caption")
    definition: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # candidate, building, awaiting_approval, live, retired, rejected
    status: Mapped[str] = mapped_column(String(30), default="candidate", index=True)
    is_test: Mapped[bool] = mapped_column(Boolean, default=False)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    current_template_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weeks_behind: Mapped[int] = mapped_column(Integer, default=0)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created()


class Hook(Base):
    __tablename__ = "hook"
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID] = fk("profile.id")
    format_id: Mapped[UUID] = fk("format.id")
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(30), default="manual")
    status: Mapped[str] = mapped_column(String(30), default="active")
    notes: Mapped[str] = mapped_column(Text, default="")
    use_count: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created()


class TemplateVersion(Base):
    __tablename__ = "template_version"
    __table_args__ = (UniqueConstraint("format_id", "number"),)
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID] = fk("profile.id")
    format_id: Mapped[UUID] = fk("format.id")
    number: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()


class Video(Base):
    __tablename__ = "video"
    __table_args__ = (UniqueConstraint("profile_id", "slot_at"),)
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID] = fk("profile.id")
    format_id: Mapped[UUID] = fk("format.id")
    hook_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("hook.id", ondelete="SET NULL"), nullable=True
    )
    template_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # planned, scripted, voiced, rendered, reviewed, scheduled, published, failed, skipped
    status: Mapped[str] = mapped_column(String(30), default="planned", index=True)
    slot_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    idea: Mapped[str] = mapped_column(Text, default="")
    script: Mapped[str] = mapped_column(Text, default="")
    on_screen_text: Mapped[list[Any]] = mapped_column(default=list)
    caption: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list[str]] = mapped_column(default=list)
    uses_generated_images: Mapped[bool] = mapped_column(Boolean, default=False)
    storage_key: Mapped[str] = mapped_column(String(1000), default="")
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    review: Mapped[dict[str, Any]] = mapped_column(default=dict)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Post(Base):
    __tablename__ = "post"
    __table_args__ = (UniqueConstraint("video_id", "platform"),)
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID] = fk("profile.id")
    video_id: Mapped[UUID] = fk("video.id")
    platform: Mapped[str] = mapped_column(String(30))
    request_id: Mapped[str] = mapped_column(String(200), default="", index=True)
    upload_job_id: Mapped[str] = mapped_column(String(200), default="")
    platform_post_id: Mapped[str] = mapped_column(String(200), default="")
    post_url: Mapped[str] = mapped_column(String(2000), default="")
    # submitted, scheduled, published, failed
    status: Mapped[str] = mapped_column(String(30), default="submitted")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()


class MetricSnapshot(Base):
    __tablename__ = "metric_snapshot"
    __table_args__ = (Index("ix_metric_post_captured", "post_id", "captured_at"),)
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID] = fk("profile.id")
    post_id: Mapped[UUID] = fk("post.id")
    captured_at: Mapped[datetime] = created()
    views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shares: Mapped[int | None] = mapped_column(Integer, nullable=True)
    saves: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reach: Mapped[int | None] = mapped_column(Integer, nullable=True)
    profile_views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_watch_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    skip_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw: Mapped[dict[str, Any]] = mapped_column(default=dict)


class WeeklyReport(Base):
    __tablename__ = "weekly_report"
    __table_args__ = (UniqueConstraint("profile_id", "week_start"),)
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID] = fk("profile.id")
    week_start: Mapped[date] = mapped_column(Date)
    rankings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    decisions: Mapped[list[Any]] = mapped_column(default=list)
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()


class Finding(Base):
    __tablename__ = "finding"
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID | None] = fk("profile.id", nullable=True)
    format_id: Mapped[UUID | None] = fk("format.id", nullable=True)
    agent_role: Mapped[str] = mapped_column(String(40), index=True)
    category: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(400))
    body: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list[Any]] = mapped_column(default=list)
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = created()


class AgentSession(Base):
    __tablename__ = "agent_session"
    id: Mapped[UUID] = pk()
    project_id: Mapped[UUID] = fk("project.id")
    profile_id: Mapped[UUID | None] = fk("profile.id", nullable=True)
    format_id: Mapped[UUID | None] = fk("format.id", nullable=True)
    role: Mapped[str] = mapped_column(String(40))
    # "<role>:<id of the project, profile or format it is scoped to>"
    scope_key: Mapped[str] = mapped_column(String(120), unique=True)
    sdk_session_id: Mapped[str] = mapped_column(String(100), default="")
    status: Mapped[str] = mapped_column(String(20), default="idle")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Message(Base):
    __tablename__ = "message"
    id: Mapped[UUID] = pk()
    session_id: Mapped[UUID] = fk("agent_session.id")
    role: Mapped[str] = mapped_column(String(20))  # user, assistant, system
    content: Mapped[str] = mapped_column(Text, default="")
    events: Mapped[list[Any]] = mapped_column(default=list)  # tool activity
    created_at: Mapped[datetime] = created()


class Job(Base):
    __tablename__ = "job"
    __table_args__ = (Index("ix_job_claim", "status", "run_at"),)
    id: Mapped[UUID] = pk()
    kind: Mapped[str] = mapped_column(String(60), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued running done failed
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    dedupe_key: Mapped[str | None] = mapped_column(String(300), unique=True, nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str] = mapped_column(String(100), default="")
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base):
    __tablename__ = "notification"
    id: Mapped[UUID] = pk()
    workspace_id: Mapped[UUID] = fk("workspace.id")
    project_id: Mapped[UUID | None] = fk("project.id", nullable=True)
    profile_id: Mapped[UUID | None] = fk("profile.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(60))
    severity: Mapped[str] = mapped_column(String(20), default="info")  # info warning error
    title: Mapped[str] = mapped_column(String(400))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(1000), default="")
    # A problem that is still open is reported once: same key, not yet resolved.
    dedupe_key: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = created()
