"""A format's music and sound effects: files in its template's `audio/` folder.

They are made once for the format (ADR-0019), kept with the template and so saved with its
versions. What was made, and how many times, is noted next to the template, not inside it:
restoring an older version must not give the format its allowance back.
"""

import json
import re
from pathlib import Path
from typing import Any

from vmp import models as m
from vmp.video import workspace as ws

NAME = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
MUSIC_SECONDS = (10.0, 60.0)
SOUND_SECONDS = (0.5, 10.0)


class AudioError(Exception):
    """Why a piece of audio could not be made, in words for the agent."""


def audio_dir(fmt: m.Format) -> Path:
    return ws.template_dir(fmt) / "audio"


def _ledger_path(fmt: m.Format) -> Path:
    return ws.format_dir(fmt) / "audio.json"


def _ledger(fmt: m.Format) -> dict[str, Any]:
    try:
        data = json.loads(_ledger_path(fmt).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("made", {})
    data.setdefault("files", {})
    return data


def _save(fmt: m.Format, ledger: dict[str, Any]) -> None:
    path = _ledger_path(fmt)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")


def check_name(name: Any) -> str:
    name = str(name or "")
    if not NAME.match(name):
        raise AudioError(
            "name must be one short plain word: lowercase letters, digits and dashes, "
            'starting with a letter, like "bed" or "soft-hit". No folder and no ".mp3".'
        )
    return name


def check_seconds(value: Any, bounds: tuple[float, float], default: float | None) -> float | None:
    if value is None:
        return default
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise AudioError("seconds must be a number") from exc
    low, high = bounds
    if not low <= seconds <= high:
        raise AudioError(f"seconds must be between {low:g} and {high:g}")
    return seconds


def made(fmt: m.Format, kind: str) -> int:
    return int(_ledger(fmt)["made"].get(kind, 0))


def store(
    fmt: m.Format, kind: str, name: str, description: str, seconds: float | None, data: bytes
) -> Path:
    """Put a made file into the template and note it."""
    folder = audio_dir(fmt)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.mp3"
    target.write_bytes(data)
    ledger = _ledger(fmt)
    ledger["made"][kind] = int(ledger["made"].get(kind, 0)) + 1
    ledger["files"][name] = {"kind": kind, "description": description, "seconds": seconds}
    _save(fmt, ledger)
    return target


def listing(fmt: m.Format) -> dict[str, Any]:
    ledger = _ledger(fmt)
    folder = audio_dir(fmt)
    files = []
    for path in sorted(folder.glob("*.mp3")) if folder.is_dir() else []:
        note = ledger["files"].get(path.stem, {})
        files.append(
            {
                "file": f"audio/{path.name}",
                "kind": note.get("kind", "unknown"),
                "description": note.get("description", ""),
                "seconds": note.get("seconds"),
            }
        )
    return {
        "files": files,
        "music_made": int(ledger["made"].get("music", 0)),
        "sounds_made": int(ledger["made"].get("sound", 0)),
    }


def delete(fmt: m.Format, name: str) -> None:
    target = audio_dir(fmt) / f"{check_name(name)}.mp3"
    if not target.is_file():
        raise AudioError(f"There is no audio/{name}.mp3 in the template. See `list_audio`.")
    target.unlink()
