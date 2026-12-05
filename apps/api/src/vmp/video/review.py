"""Automated review of a rendered video before it is posted (ADR-0009)."""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vmp import models as m
from vmp.agents.oneshot import run_request
from vmp.db import session_scope
from vmp.services import Services
from vmp.video import agents as video_agents
from vmp.video.media import MediaError, extract_frames, probe, technical_problems


class ReviewUnavailable(Exception):
    """The review could not be carried out. The video must not be posted unreviewed."""


@dataclass
class ReviewResult:
    passed: bool
    problems: list[str] = field(default_factory=list)
    notes: str = ""
    kind: str = "ai"  # "technical" when code alone found the problems
    duration: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "problems": self.problems,
            "notes": self.notes,
            "kind": self.kind,
        }


async def review_video(
    video_id: Any, folder: Path, out: Path, voiceover_seconds: float, services: Services
) -> ReviewResult:
    """Check the file with ffprobe, then have the reviewer agent look at its frames."""
    try:
        info = await asyncio.to_thread(probe, out)
    except MediaError as exc:
        return ReviewResult(False, [f"The rendered file cannot be read: {exc}"], kind="technical")
    problems = technical_problems(info, voiceover_seconds)
    if problems:
        return ReviewResult(False, problems, kind="technical", duration=info.duration)

    try:
        frames = await asyncio.to_thread(extract_frames, out, folder / "frames", 6)
    except MediaError as exc:
        raise ReviewUnavailable(f"Frames could not be extracted: {exc}") from exc

    box: dict[str, Any] = {}
    with session_scope() as db:
        video = db.get(m.Video, video_id)
        assert video is not None
        fmt = db.get(m.Format, video.format_id)
        assert fmt is not None
        request = video_agents.review_request(db, video, fmt, folder, frames, box)
    result = await run_request(services.runner, request)
    review = box.get("review")
    if review is None:
        reason = result.error or "the reviewer did not submit a review"
        raise ReviewUnavailable(f"The review could not be completed: {reason}")
    return ReviewResult(
        passed=review["passed"],
        problems=review["problems"],
        notes=review["notes"],
        duration=info.duration,
    )
