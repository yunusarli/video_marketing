"""ElevenLabs text to speech with character timings. See docs/integrations.md."""

import base64
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

BASE_URL = "https://api.elevenlabs.io"


class ElevenLabsError(Exception):
    def __init__(self, message: str, status_code: int | None = None, code: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class NotConfigured(ElevenLabsError):
    def __init__(self) -> None:
        super().__init__("ElevenLabs is not configured: set ELEVENLABS_API_KEY")


@dataclass
class Speech:
    audio: bytes  # MP3
    characters: list[str]
    starts: list[float]
    ends: list[float]

    @property
    def duration(self) -> float:
        return self.ends[-1] if self.ends else 0.0


def _error(response: httpx.Response) -> ElevenLabsError:
    code, message = "", ""
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, dict):
        code = str(detail.get("code") or detail.get("status") or "")
        message = str(detail.get("message") or "")
    elif isinstance(detail, list):
        message = "; ".join(str(item.get("msg", item)) for item in detail if isinstance(item, dict))
    elif isinstance(detail, str):
        message = detail
    message = message or response.text[:300] or response.reason_phrase
    return ElevenLabsError(
        f"ElevenLabs answered {response.status_code}: {message}", response.status_code, code
    )


class ElevenLabsClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = BASE_URL,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 120.0,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.api_key = api_key
        self.max_retries = max_retries
        self._sleep = sleep
        self._http = httpx.Client(base_url=base_url, transport=transport, timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        if not self.api_key:
            raise NotConfigured()
        last: ElevenLabsError | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._http.request(
                    method, path, headers={"xi-api-key": self.api_key}, **kwargs
                )
            except httpx.HTTPError as exc:
                raise ElevenLabsError(f"ElevenLabs could not be reached: {exc}") from exc
            if response.status_code < 400:
                return response.json()
            last = _error(response)
            if response.status_code != 429 or attempt == self.max_retries:
                break
            self._sleep(2.0**attempt)
        assert last is not None
        raise last

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        model_id: str = "eleven_multilingual_v2",
        voice_settings: dict[str, Any] | None = None,
    ) -> Speech:
        if not text.strip():
            raise ElevenLabsError("There is no text to speak")
        payload: dict[str, Any] = {"text": text, "model_id": model_id}
        if voice_settings:
            payload["voice_settings"] = voice_settings
        body = self._request(
            "POST",
            f"/v1/text-to-speech/{voice_id}/with-timestamps",
            params={"output_format": "mp3_44100_128"},
            json=payload,
        )
        alignment = body.get("alignment") or body.get("normalized_alignment")
        audio = body.get("audio_base64")
        if not audio or not isinstance(alignment, dict):
            raise ElevenLabsError("ElevenLabs returned no audio or no timings")
        return Speech(
            audio=base64.b64decode(audio),
            characters=list(alignment.get("characters") or []),
            starts=[float(x) for x in alignment.get("character_start_times_seconds") or []],
            ends=[float(x) for x in alignment.get("character_end_times_seconds") or []],
        )

    def transcribe(self, audio: Path, model_id: str = "scribe_v1") -> str:
        """The words spoken in an audio file."""
        with audio.open("rb") as handle:
            body = self._request(
                "POST",
                "/v1/speech-to-text",
                data={"model_id": model_id},
                files={"file": (audio.name, handle, "audio/mpeg")},
            )
        return str(body.get("text") or "").strip()

    def list_voices(self) -> list[dict[str, Any]]:
        body = self._request("GET", "/v2/voices", params={"page_size": 100})
        return [
            {
                "voice_id": v.get("voice_id", ""),
                "name": v.get("name", ""),
                "labels": v.get("labels") or {},
                "preview_url": v.get("preview_url") or "",
            }
            for v in body.get("voices") or []
        ]
