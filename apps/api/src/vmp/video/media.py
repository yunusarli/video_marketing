"""Checks on rendered files with ffprobe, and frame extraction with ffmpeg."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

EXPECTED_WIDTH = 1080
EXPECTED_HEIGHT = 1920
MIN_SECONDS = 3.0
MAX_SECONDS = 180.0


class MediaError(Exception):
    pass


@dataclass
class MediaInfo:
    width: int
    height: int
    duration: float
    has_video: bool
    has_audio: bool


def _run(args: list[str], timeout: float = 120) -> str:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise MediaError(f"{args[0]} is not installed or not on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{args[0]} timed out") from exc
    if result.returncode != 0:
        raise MediaError(f"{args[0]} failed: {result.stderr.strip()[-500:]}")
    return result.stdout


def probe(path: Path) -> MediaInfo:
    if not path.is_file():
        raise MediaError(f"file not found: {path}")
    out = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            str(path),
        ]
    )
    data = json.loads(out or "{}")
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float((data.get("format") or {}).get("duration") or 0)
    return MediaInfo(
        width=int(video.get("width", 0)) if video else 0,
        height=int(video.get("height", 0)) if video else 0,
        duration=duration,
        has_video=video is not None,
        has_audio=audio is not None,
    )


def technical_problems(info: MediaInfo, voiceover_seconds: float | None = None) -> list[str]:
    """What is wrong with a rendered video that code can tell without looking at it."""
    problems: list[str] = []
    if not info.has_video:
        problems.append("The file has no video stream.")
    elif (info.width, info.height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        problems.append(
            f"The video is {info.width}x{info.height}; it must be "
            f"{EXPECTED_WIDTH}x{EXPECTED_HEIGHT}."
        )
    if not info.has_audio:
        problems.append("The video has no audio track.")
    if info.duration < MIN_SECONDS:
        problems.append(f"The video is only {info.duration:.1f} seconds long.")
    elif info.duration > MAX_SECONDS:
        problems.append(f"The video is {info.duration:.0f} seconds long, which is too long.")
    if voiceover_seconds and (
        info.duration < voiceover_seconds - 0.5 or info.duration > voiceover_seconds + 6
    ):
        problems.append(
            f"The video lasts {info.duration:.1f}s but the voiceover lasts "
            f"{voiceover_seconds:.1f}s: one of them is cut short or padded."
        )
    return problems


def extract_frames(path: Path, out_dir: Path, count: int = 6, width: int = 540) -> list[Path]:
    """Save `count` frames spread evenly over the video. Returns the files with their times
    encoded in the name (`frame-03-at-4.2s.jpg`)."""
    info = probe(path)
    if not info.has_video or info.duration <= 0:
        raise MediaError("the file has no video to take frames from")
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("frame-*.jpg"):
        old.unlink()
    frames: list[Path] = []
    for index in range(count):
        # Avoid the very first and last instants, which are often mid-transition.
        time = info.duration * (index + 0.5) / count
        target = out_dir / f"frame-{index + 1:02d}-at-{time:.1f}s.jpg"
        _run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-ss",
                f"{time:.3f}",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-vf",
                f"scale={width}:-2",
                "-q:v",
                "4",
                str(target),
            ]
        )
        if target.is_file():
            frames.append(target)
    if not frames:
        raise MediaError("no frames could be extracted")
    return frames


def download(url: str, target: Path, max_bytes: int = 200 * 1024 * 1024) -> Path:
    """Download a file by streaming it, refusing anything larger than `max_bytes`."""
    import httpx

    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
            response.raise_for_status()
            with target.open("wb") as handle:
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise MediaError("the file is too large to download")
                    handle.write(chunk)
    except httpx.HTTPError as exc:
        target.unlink(missing_ok=True)
        raise MediaError(f"download failed: {exc}") from exc
    except MediaError:
        target.unlink(missing_ok=True)
        raise
    return target


PAGE_HOSTS = ("tiktok.com", "instagram.com", "youtube.com", "youtu.be")


def fetch_video(url: str, target: Path) -> Path:
    """Save the video behind a link: a direct file, or a TikTok, Instagram or YouTube page."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if not any(host == h or host.endswith("." + h) for h in PAGE_HOSTS):
        return download(url, target)
    import yt_dlp

    target.parent.mkdir(parents=True, exist_ok=True)
    options = {
        "outtmpl": str(target),
        "format": "mp4/best",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "max_filesize": 200 * 1024 * 1024,
        "overwrites": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as downloader:  # type: ignore[arg-type]
            downloader.download([url])
    except Exception as exc:
        raise MediaError(f"download failed: {exc}") from exc
    if not target.is_file():
        raise MediaError("download failed: the page gave no video file")
    return target
