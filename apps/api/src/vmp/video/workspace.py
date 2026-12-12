"""Profile workspaces on disk and versioned templates (ADR-0014).

<WORKSPACES_DIR>/<project>/profiles/<profile>/formats/<format>/
    template/        the working template
    versions/v<N>/   frozen copies
    videos/<video>/  template copy, public/ (audio, images), props.json, out.mp4, frames/
"""

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.settings import get_settings

IGNORED = {"node_modules", ".git", "__pycache__"}


def short(identifier: UUID) -> str:
    """Folder name for a row: the first 12 hex digits of its ID.

    Full UUIDs four levels deep exceed the 260-character path limit on Windows.
    """
    return identifier.hex[:12]


def project_dir(project_id: UUID) -> Path:
    return get_settings().workspaces_dir / short(project_id)


def project_research_dir(project_id: UUID) -> Path:
    return project_dir(project_id) / "research"


def project_repo_dir(project_id: UUID) -> Path:
    """The read-only copy of the app's repository (ADR-0017)."""
    return project_dir(project_id) / "repo"


def project_assets_dir(project_id: UUID) -> Path:
    return project_dir(project_id) / "assets"


UPLOADED_NAME = re.compile(r"^[0-9a-f]{8}-")


def asset_file_name(asset: m.ProjectAsset) -> str:
    """The name an uploaded file has in the agents' folder: unique, and safe on any disk."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", asset.filename).strip("-.") or "file"
    return f"{asset.id.hex[:8]}-{name[-80:]}"


def project_assets(db: Session, project_id: UUID) -> list[m.ProjectAsset]:
    return list(
        db.scalars(
            select(m.ProjectAsset)
            .where(m.ProjectAsset.project_id == project_id)
            .order_by(m.ProjectAsset.created_at)
        )
    )


def sync_project_assets(db: Session, project_id: UUID, storage: Any) -> Path:
    """Put the project's uploaded files into its assets folder, and nothing else there."""
    folder = project_assets_dir(project_id)
    folder.mkdir(parents=True, exist_ok=True)
    wanted: set[str] = set()
    for asset in project_assets(db, project_id):
        name = asset_file_name(asset)
        target = folder / name
        if not target.is_file() or target.stat().st_size != asset.size:
            try:
                target.write_bytes(storage.read(asset.storage_key))
            except Exception:  # a file missing from storage must not stop the chat
                continue
        wanted.add(name)
    # Only the uploads are managed here: what an agent put in the folder itself stays.
    for path in folder.iterdir():
        if path.is_file() and path.name not in wanted and UPLOADED_NAME.match(path.name):
            path.unlink()
    return folder


def profile_dir(project_id: UUID, profile_id: UUID) -> Path:
    return project_dir(project_id) / "profiles" / short(profile_id)


def profile_research_dir(project_id: UUID, profile_id: UUID) -> Path:
    return profile_dir(project_id, profile_id) / "research"


def format_dir(fmt: m.Format) -> Path:
    return profile_dir(fmt.project_id, fmt.profile_id) / "formats" / short(fmt.id)


def template_dir(fmt: m.Format) -> Path:
    return format_dir(fmt) / "template"


def version_dir(fmt: m.Format, number: int) -> Path:
    return format_dir(fmt) / "versions" / f"v{number}"


def video_dir(video: m.Video) -> Path:
    base = profile_dir(video.project_id, video.profile_id) / "formats" / short(video.format_id)
    return base / "videos" / short(video.id)


def starter_dir() -> Path:
    return get_settings().video_templates_dir / "starter"


def _copy(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(*IGNORED))


def content_hash(folder: Path) -> str:
    """A hash of every file in the folder: names and contents."""
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if any(part in IGNORED for part in path.relative_to(folder).parts):
            continue
        digest.update(path.relative_to(folder).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


KIT_FILES = (
    "timing.ts",
    "motion.ts",
    "components.tsx",
    "motion-components.tsx",
    "sound.tsx",
    "register.tsx",
)


def write_kit_reference(folder: Path) -> Path:
    """Write `KIT.md`: the source of `@vmp/video-kit`, for an agent that edits a template.

    Agents cannot open the kit itself, which lives outside their folder. The file is placed
    next to a template, never inside it, so it is not part of the template's versions.
    """
    kit = get_settings().video_templates_dir / "src" / "kit"
    parts = [
        "# The video kit (`@vmp/video-kit`)",
        "This is the source of the kit your template imports from, for reference. It is a "
        "copy: changing this file changes nothing. Import with "
        '`import { ... } from "@vmp/video-kit"`.',
    ]
    for name in KIT_FILES:
        source = kit / name
        if source.is_file():
            code = source.read_text(encoding="utf-8").rstrip()
            parts.append(f"## {name}\n\n```tsx\n{code}\n```")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "KIT.md"
    target.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    return target


def ensure_template(fmt: m.Format) -> Path:
    """Make sure the format has a working template, seeded from the starter."""
    folder = template_dir(fmt)
    if not (folder / "index.tsx").is_file():
        _copy(starter_dir(), folder)
    return folder


def latest_version(db: Session, fmt: m.Format) -> m.TemplateVersion | None:
    return db.scalar(
        select(m.TemplateVersion)
        .where(m.TemplateVersion.format_id == fmt.id)
        .order_by(m.TemplateVersion.number.desc())
        .limit(1)
    )


def save_version(db: Session, fmt: m.Format, note: str = "") -> m.TemplateVersion:
    """Freeze the working template as the next version and make it current.

    When nothing changed since the latest version, that version is returned instead.
    """
    folder = ensure_template(fmt)
    digest = content_hash(folder)
    latest = latest_version(db, fmt)
    if latest is not None and latest.content_hash == digest:
        fmt.current_template_version = latest.number
        return latest
    number = (
        db.scalar(
            select(func.max(m.TemplateVersion.number)).where(m.TemplateVersion.format_id == fmt.id)
        )
        or 0
    ) + 1
    _copy(folder, version_dir(fmt, number))
    version = m.TemplateVersion(
        project_id=fmt.project_id,
        profile_id=fmt.profile_id,
        format_id=fmt.id,
        number=number,
        content_hash=digest,
        note=note,
    )
    db.add(version)
    fmt.current_template_version = number
    db.flush()
    return version


def restore_version(db: Session, fmt: m.Format, number: int) -> None:
    """Make an earlier version current again, and the working template match it."""
    source = version_dir(fmt, number)
    if not source.is_dir():
        raise FileNotFoundError(f"template version {number} does not exist")
    _copy(source, template_dir(fmt))
    fmt.current_template_version = number
    db.flush()


def prepare_video_dir(db: Session, video: m.Video, fmt: m.Format) -> Path:
    """Create the video's folder with its own copy of the format's current template."""
    if fmt.current_template_version is None:
        save_version(db, fmt, "Initial version")
    assert fmt.current_template_version is not None
    folder = video_dir(video)
    _copy(version_dir(fmt, fmt.current_template_version), folder / "template")
    (folder / "public").mkdir(parents=True, exist_ok=True)
    write_kit_reference(folder)
    video.template_version = fmt.current_template_version
    db.flush()
    return folder


def reset_video_template(video: m.Video, fmt: m.Format) -> None:
    """Throw away changes made to the video's template copy."""
    if video.template_version is not None:
        _copy(version_dir(fmt, video.template_version), video_dir(video) / "template")


def adopt_working_template(
    db: Session, video: m.Video, fmt: m.Format, note: str
) -> m.TemplateVersion:
    """Save the format's working template as a version and give the video a copy of it."""
    version = save_version(db, fmt, note)
    video.template_version = version.number
    reset_video_template(video, fmt)
    db.flush()
    return version
