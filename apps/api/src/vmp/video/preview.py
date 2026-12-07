"""Still previews of a format's working template, for the video agent to look at."""

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.services import Services
from vmp.video import workspace as ws
from vmp.video.speech import speech_props

SAMPLE_SCRIPT = (
    "Stop scrolling for a second. Here is the one thing nobody tells you, "
    "and how this app makes it easy. Try it today."
)
SECONDS_PER_CHARACTER = 0.06
FPS = 30
# As in the video kit (packages/video-templates/src/kit/timing.ts).
TAIL_SECONDS = 0.4
END_CARD_SECONDS = 3
IMAGE_SUFFIX = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


def preview_dir(fmt: m.Format) -> Path:
    return ws.format_dir(fmt) / "preview"


def sample_props(db: Session, fmt: m.Format, services: Services) -> dict[str, Any]:
    """Props that look like a real video of this format, without a voiceover file."""
    project = db.get(m.Project, fmt.project_id)
    hook = db.scalar(
        select(m.Hook)
        .where(m.Hook.format_id == fmt.id, m.Hook.status == "active")
        .order_by(m.Hook.created_at)
        .limit(1)
    )
    script = f"{hook.text}. {SAMPLE_SCRIPT}" if hook else SAMPLE_SCRIPT
    characters = list(script)
    starts = [round(i * SECONDS_PER_CHARACTER, 3) for i in range(len(characters))]
    ends = [round((i + 1) * SECONDS_PER_CHARACTER, 3) for i in range(len(characters))]
    speech = speech_props(characters, starts, ends)
    duration = float(speech["durationSeconds"])

    public = preview_dir(fmt) / "public"
    public.mkdir(parents=True, exist_ok=True)
    assets = db.scalars(
        select(m.ProjectAsset)
        .where(m.ProjectAsset.project_id == fmt.project_id, m.ProjectAsset.kind == "screenshot")
        .order_by(m.ProjectAsset.created_at)
        .limit(3)
    )
    names: list[str] = []
    for index, asset in enumerate(assets, start=1):
        name = f"shot-{index}{IMAGE_SUFFIX.get(asset.content_type, '.png')}"
        try:
            (public / name).write_bytes(services.storage.read(asset.storage_key))
        except OSError:
            continue
        names.append(name)

    profile = project.profile if project else {}
    brand = profile.get("brand") if isinstance(profile.get("brand"), dict) else {}
    colors = [c for c in (brand or {}).get("colors") or [] if isinstance(c, str)]
    return {
        **speech,
        "hook": hook.text if hook else "Stop scrolling for a second",
        "script": script,
        "onScreenText": [{"text": "The one thing", "start": 0.0, "end": round(duration * 0.3, 3)}],
        "screenshots": names,
        "brand": {
            "name": project.name if project else "",
            "colors": colors or ["#5b5bf0", "#12122a", "#ffe14d"],
        },
        "cta": {
            "style": fmt.cta_style,
            "text": str(fmt.definition.get("cta_text") or "Link in bio"),
        },
        "variant": {},
    }


def end_card_start(props: dict[str, Any]) -> float | None:
    """The second the end card starts at, when the video has one."""
    cta = props.get("cta")
    if not isinstance(cta, dict) or cta.get("style") != "end_card":
        return None
    return round(max(float(props.get("durationSeconds") or 0), 1) + TAIL_SECONDS, 1)


def video_length(props: dict[str, Any]) -> float:
    """The whole video: the voiceover, a short tail and the end card when there is one."""
    spoken = max(float(props.get("durationSeconds") or 0), 1) + TAIL_SECONDS
    return round(spoken + (END_CARD_SECONDS if end_card_start(props) is not None else 0), 1)


def render_stills(
    fmt: m.Format,
    props: dict[str, Any],
    seconds: list[float],
    services: Services,
    public: Path | None = None,
) -> list[Path]:
    """Render one still per moment. Raises RenderError when the template does not compile.

    `public` is the folder the props' files are in, when they are not the preview's own.
    """
    folder = preview_dir(fmt)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("preview-*.png"):
        old.unlink()
    last = video_length(props) - 1 / FPS
    stills: list[Path] = []
    for moment in seconds:
        moment = max(0.0, min(float(moment), last))
        out = folder / f"preview-at-{moment:.1f}s.png"
        services.renderer.still(
            ws.template_dir(fmt), props, public or folder / "public", out, round(moment * FPS)
        )
        stills.append(out)
    return stills
