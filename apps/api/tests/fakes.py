"""Fakes for the external boundaries: the Claude agent, ElevenLabs, upload-post, the renderer."""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

from vmp.agents.runner import AgentEvent, AgentRequest, run_tool


@dataclass
class Say:
    text: str


@dataclass
class Call:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class Fail:
    message: str = "boom"
    kind: str = "error"


Step = Say | Call | Fail
Script = list[Step] | Callable[[AgentRequest], list[Step]]


class FakeAgentRunner:
    """Plays a script for each run. A script is a list of steps, or a function of the request.

    Scripts are matched by role: `runner.on("intake", [...])`. Several scripts for a role
    are played in order; the last one repeats.
    """

    def __init__(self) -> None:
        self.scripts: dict[str, list[Script]] = {}
        self.requests: list[AgentRequest] = []
        self.tool_results: list[tuple[str, bool, str]] = []
        self._session_counter = 0

    def on(self, role: str, *scripts: Script) -> "FakeAgentRunner":
        self.scripts.setdefault(role, []).extend(scripts)
        return self

    def requests_for(self, role: str) -> list[AgentRequest]:
        return [r for r in self.requests if r.role == role]

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        self.requests.append(request)
        queue = self.scripts.get(request.role, [])
        script: Script = (queue.pop(0) if len(queue) > 1 else queue[0]) if queue else []
        steps = script(request) if callable(script) else script
        if request.resume:
            session_id = request.resume
        else:
            self._session_counter += 1
            session_id = f"fake-session-{self._session_counter}"
        yield AgentEvent("session", session_id=session_id)
        texts: list[str] = []
        for step in steps:
            if isinstance(step, Say):
                texts.append(step.text)
                yield AgentEvent("text", text=step.text)
            elif isinstance(step, Call):
                yield AgentEvent("tool_use", tool=step.tool, input=step.args)
                is_error, text = await run_tool(request, step.tool, step.args)
                self.tool_results.append((step.tool, is_error, text))
                yield AgentEvent("tool_result", tool=step.tool, is_error=is_error, text=text)
            elif isinstance(step, Fail):
                yield AgentEvent("error", text=step.message, error_kind=step.kind)
                yield AgentEvent("done", session_id=session_id, is_error=True, text=step.message)
                return
        yield AgentEvent("done", session_id=session_id, is_error=False, text="\n".join(texts))


# --- media, renderer, speech, upload-post ---------------------------------------------

import subprocess  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402

from vmp.clients.elevenlabs import ElevenLabsError, Speech  # noqa: E402
from vmp.clients.uploadpost import (  # noqa: E402
    Account,
    PlatformStatus,
    ProfileInfo,
    ProfileNotFound,
    UploadPostError,
    UploadResult,
    UploadStatus,
)
from vmp.video.render import RenderError, RenderInfo  # noqa: E402


def make_test_video(
    path: Path, seconds: float = 4, size: str = "1080x1920", audio: bool = True
) -> Path:
    """A small real video file made with ffmpeg."""
    path.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x224488:s={size}:r=5"]
    if audio:
        command += ["-f", "lavfi", "-i", "sine=frequency=440"]
    command += [
        "-t",
        str(seconds),
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
    ]
    if audio:
        command += ["-c:a", "aac", "-shortest"]
    subprocess.run([*command, str(path)], check=True)
    return path


class FakeRenderer:
    """Writes a real small video instead of running Remotion.

    `fail_times` makes the first renders raise; `size` and `audio` produce broken output.
    """

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_times = 0
        self.error = "Module not found: Can't resolve './Missing'"
        self.size = "1080x1920"
        self.audio = True

    def render(self, template: Path, props: dict[str, Any], public_dir: Path, out: Path):
        self.calls.append({"template": template, "props": props, "public": public_dir, "out": out})
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RenderError(self.error)
        seconds = float(props.get("durationSeconds") or 4) + 0.4
        make_test_video(out, seconds=seconds, size=self.size, audio=self.audio)
        return RenderInfo(path=out, width=1080, height=1920, fps=30, frames=int(seconds * 30))

    def still(self, template: Path, props: dict[str, Any], public_dir: Path, out: Path, frame: int):
        self.calls.append(
            {
                "template": template,
                "props": props,
                "public": public_dir,
                "still": out,
                "frame": frame,
            }
        )
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RenderError(self.error)
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=0x224488:s=270x480",
                "-frames:v",
                "1",
                str(out),
            ],
            check=True,
        )
        return RenderInfo(path=out, width=1080, height=1920, fps=30, frames=1)


class FakeTTS:
    """Speaks at ten characters per second."""

    configured = True

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.music: list[dict[str, Any]] = []
        self.sounds: list[dict[str, Any]] = []
        self.error: ElevenLabsError | None = None

    def compose_music(self, description: str, *, seconds: float) -> bytes:
        if self.error is not None:
            raise self.error
        self.music.append({"description": description, "seconds": seconds})
        return b"ID3fake-music"

    def sound_effect(self, description: str, *, seconds: float | None = None) -> bytes:
        if self.error is not None:
            raise self.error
        self.sounds.append({"description": description, "seconds": seconds})
        return b"ID3fake-sound"

    def synthesize(self, text: str, *, voice_id: str, model_id: str = "", voice_settings=None):
        self.calls.append({"text": text, "voice_id": voice_id})
        if self.error is not None:
            raise self.error
        chars = list(text)
        starts = [round(i * 0.1, 3) for i in range(len(chars))]
        ends = [round((i + 1) * 0.1, 3) for i in range(len(chars))]
        return Speech(audio=b"ID3fake-mp3", characters=chars, starts=starts, ends=ends)

    def transcribe(self, path):
        if self.error is not None:
            raise self.error
        return "Words spoken in the video."

    def list_voices(self):
        return [{"voice_id": "voice-1", "name": "Rachel", "labels": {}, "preview_url": ""}]


class FakeUploadPost:
    configured = True

    def __init__(self) -> None:
        self.profiles: dict[str, ProfileInfo] = {
            "amora_us": ProfileInfo(
                "amora_us", {"tiktok": Account("amora.app"), "instagram": Account("amora")}
            )
        }
        self.uploads: list[dict[str, Any]] = []
        self.upload_error: UploadPostError | None = None
        self.statuses: dict[str, UploadStatus] = {}
        self.analytics: dict[tuple[str, str], dict[str, Any]] = {}
        self.cancelled: list[str] = []

    def get_profile(self, username: str) -> ProfileInfo:
        if username not in self.profiles:
            raise ProfileNotFound("User not found", 404)
        return self.profiles[username]

    def upload_video(
        self,
        *,
        user: str,
        platforms: list[str],
        caption: str,
        video_url: str = "",
        video_file: Path | None = None,
        scheduled_at: datetime | None = None,
        timezone: str = "UTC",
        is_ai_generated: bool = False,
        idempotency_key: str | None = None,
        youtube_privacy: str = "public",
    ) -> UploadResult:
        if self.upload_error is not None:
            raise self.upload_error
        self.uploads.append(
            {
                "user": user,
                "platforms": platforms,
                "video_url": video_url,
                "video_file": video_file,
                "caption": caption,
                "scheduled_at": scheduled_at,
                "timezone": timezone,
                "is_ai_generated": is_ai_generated,
                "idempotency_key": idempotency_key,
                "youtube_privacy": youtube_privacy,
            }
        )
        number = len(self.uploads)
        return UploadResult(
            request_id=f"req-{number}", job_id=f"job-{number}" if scheduled_at else ""
        )

    def get_status(self, request_id: str = "", job_id: str = "") -> UploadStatus:
        return self.statuses.get(request_id or job_id, UploadStatus(status="pending"))

    def complete(self, request_id: str, platforms: list[str]) -> None:
        """Mark an upload as published on the given platforms."""
        self.statuses[request_id] = UploadStatus(
            status="completed",
            platforms={
                p: PlatformStatus("completed", f"{p}-post-{request_id}", f"https://{p}.example/v")
                for p in platforms
            },
        )

    def post_analytics(self, request_id: str, platform: str) -> dict[str, Any]:
        return self.analytics.get((request_id, platform), {})

    def cancel_scheduled(self, job_id: str) -> None:
        self.cancelled.append(job_id)


class FakeEmail:
    """Off unless a test switches it on, so tests about other things see no mail jobs."""

    def __init__(self) -> None:
        self.configured = False
        self.sent: list[dict[str, str]] = []
        self.fail_times = 0

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        if self.fail_times > 0:
            self.fail_times -= 1
            from vmp.clients.email import EmailError

            raise EmailError("SendGrid is down")
        self.sent.append({"to": to, "subject": subject, "text": text, "html": html})


class FakeScraper:
    def __init__(self) -> None:
        self.configured = True
        self.videos: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str, str, int]] = []

    def _answer(self, kind: str, platform: str, name: str, limit: int) -> list[dict[str, Any]]:
        from vmp.clients.scraper import NotConfigured

        if not self.configured:
            raise NotConfigured()
        self.calls.append((kind, platform, name, limit))
        return self.videos

    def account_videos(self, platform: str, handle: str, limit: int = 20):
        return self._answer("account", platform, handle, limit)

    def hashtag_videos(self, platform: str, hashtag: str, limit: int = 20):
        return self._answer("hashtag", platform, hashtag, limit)
