"""The boundary around the Remotion render script."""

import json
import subprocess
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from vmp.settings import get_settings


class RenderError(Exception):
    pass


@dataclass
class RenderInfo:
    path: Path
    width: int = 0
    height: int = 0
    fps: int = 0
    frames: int = 0


class Renderer(Protocol):
    def render(
        self, template: Path, props: dict[str, Any], public_dir: Path, out: Path
    ) -> RenderInfo: ...

    def still(
        self, template: Path, props: dict[str, Any], public_dir: Path, out: Path, frame: int
    ) -> RenderInfo: ...


def _short(text: str, limit: int = 3000) -> str:
    """Keep the start and the end of a long error: both usually matter."""
    text = text.strip()
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n...\n{text[-half:]}"


class NodeRenderer:
    """Runs `packages/video-templates/render.mjs` with Node."""

    def __init__(self, package_dir: Path, max_parallel: int = 2, timeout: float = 900) -> None:
        self.package_dir = package_dir
        self.timeout = timeout
        self._slots = threading.BoundedSemaphore(max_parallel)

    def _run(
        self, template: Path, props: dict[str, Any], public_dir: Path, extra: list[str], out: Path
    ) -> RenderInfo:
        script = self.package_dir / "render.mjs"
        if not script.is_file():
            raise RenderError(f"render script not found at {script}")
        out.parent.mkdir(parents=True, exist_ok=True)
        props_file = out.parent / f"{out.stem}.props.json"
        props_file.write_text(json.dumps(props), encoding="utf-8")
        command = [
            "node",
            str(script),
            "--entry",
            str(template),
            "--props",
            str(props_file),
            "--public",
            str(public_dir),
            *extra,
        ]
        with self._slots:
            try:
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout,
                    cwd=self.package_dir,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise RenderError("Node.js is not installed or not on PATH") from exc
            except subprocess.TimeoutExpired as exc:
                raise RenderError(f"The render took longer than {self.timeout:.0f}s") from exc
        payload: dict[str, Any] = {}
        for line in reversed(result.stdout.strip().splitlines()):
            try:
                parsed = json.loads(line)
            except ValueError:
                continue
            if isinstance(parsed, dict) and "ok" in parsed:
                payload = parsed
                break
        if result.returncode != 0 or not payload.get("ok"):
            detail = (
                payload.get("error")
                or result.stderr
                or result.stdout
                or (
                    f"The render process was stopped before it could report anything (exit code "
                    f"{result.returncode}). That is usually the machine running out of memory, not "
                    "the template: try again, with fewer frames at a time."
                )
            )
            raise RenderError(_short(str(detail)))
        if not out.is_file():
            raise RenderError("The render reported success but wrote no file")
        return RenderInfo(
            path=out,
            width=int(payload.get("width", 0)),
            height=int(payload.get("height", 0)),
            fps=int(payload.get("fps", 0)),
            frames=int(payload.get("durationInFrames", 0)),
        )

    def render(
        self, template: Path, props: dict[str, Any], public_dir: Path, out: Path
    ) -> RenderInfo:
        return self._run(template, props, public_dir, ["--out", str(out)], out)

    def still(
        self, template: Path, props: dict[str, Any], public_dir: Path, out: Path, frame: int
    ) -> RenderInfo:
        return self._run(
            template, props, public_dir, ["--still", str(out), "--frame", str(frame)], out
        )


@lru_cache
def get_renderer() -> Renderer:
    settings = get_settings()
    return NodeRenderer(settings.video_templates_dir, settings.max_parallel_renders)
