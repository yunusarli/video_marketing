import base64
import json

import httpx
import pytest

from vmp.clients.elevenlabs import ElevenLabsClient, ElevenLabsError, NotConfigured

ALIGNMENT = {
    "characters": ["H", "i", " ", "y", "o", "u"],
    "character_start_times_seconds": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5],
    "character_end_times_seconds": [0.1, 0.2, 0.3, 0.4, 0.5, 0.7],
}


def ok_response() -> httpx.Response:
    return httpx.Response(
        200,
        json={"audio_base64": base64.b64encode(b"MP3DATA").decode(), "alignment": ALIGNMENT},
    )


def client_with(handler, **kwargs) -> ElevenLabsClient:
    return ElevenLabsClient(
        "el-key", transport=httpx.MockTransport(handler), sleep=lambda s: None, **kwargs
    )


def test_synthesize_returns_audio_and_character_timings():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["key"] = request.headers["xi-api-key"]
        seen["body"] = json.loads(request.content)
        seen["format"] = request.url.params["output_format"]
        return ok_response()

    speech = client_with(handler).synthesize("Hi you", voice_id="voice-1", model_id="model-x")

    assert seen["path"] == "/v1/text-to-speech/voice-1/with-timestamps"
    assert seen["key"] == "el-key"
    assert seen["body"]["text"] == "Hi you"
    assert seen["body"]["model_id"] == "model-x"
    assert seen["format"] == "mp3_44100_128"
    assert speech.audio == b"MP3DATA"
    assert speech.characters == ["H", "i", " ", "y", "o", "u"]
    assert speech.ends[-1] == 0.7
    assert speech.duration == 0.7


def test_a_rate_limit_is_retried_then_succeeds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(
                429, json={"detail": {"code": "rate_limit_exceeded", "message": "slow down"}}
            )
        return ok_response()

    speech = client_with(handler).synthesize("Hi you", voice_id="v")
    assert len(calls) == 3
    assert speech.audio == b"MP3DATA"


def test_a_rate_limit_that_persists_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": {"code": "rate_limit_exceeded", "message": "x"}})

    with pytest.raises(ElevenLabsError) as excinfo:
        client_with(handler).synthesize("Hi", voice_id="v")
    assert excinfo.value.status_code == 429


@pytest.mark.parametrize("status,code", [(401, "invalid_api_key"), (402, "insufficient_credits")])
def test_key_and_credit_errors_are_not_retried(status, code):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(status, json={"detail": {"code": code, "message": "nope"}})

    with pytest.raises(ElevenLabsError) as excinfo:
        client_with(handler).synthesize("Hi", voice_id="v")
    assert len(calls) == 1
    assert excinfo.value.code == code
    assert "nope" in str(excinfo.value)


def test_a_validation_error_in_list_form_is_readable():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"detail": [{"loc": ["body", "text"], "msg": "too long"}]})

    with pytest.raises(ElevenLabsError) as excinfo:
        client_with(handler).synthesize("Hi", voice_id="v")
    assert "too long" in str(excinfo.value)


def test_a_response_without_timings_is_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"audio_base64": base64.b64encode(b"x").decode()})

    with pytest.raises(ElevenLabsError):
        client_with(handler).synthesize("Hi", voice_id="v")


def test_empty_text_is_refused_before_calling_the_service():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not be called")

    with pytest.raises(ElevenLabsError):
        client_with(handler).synthesize("   ", voice_id="v")


def test_a_client_without_a_key_says_it_is_not_configured():
    with pytest.raises(NotConfigured):
        ElevenLabsClient("").synthesize("Hi", voice_id="v")


def test_list_voices():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/voices"
        return httpx.Response(
            200,
            json={
                "voices": [
                    {"voice_id": "a1", "name": "Rachel", "labels": {"gender": "female"}},
                    {"voice_id": "b2", "name": "Adam", "preview_url": "https://x/p.mp3"},
                ]
            },
        )

    voices = client_with(handler).list_voices()
    assert [v["voice_id"] for v in voices] == ["a1", "b2"]
    assert voices[1]["preview_url"] == "https://x/p.mp3"


def test_transcribe_sends_the_audio_and_returns_the_text(tmp_path):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = request.content
        seen["type"] = request.headers["content-type"]
        return httpx.Response(200, json={"text": "Stop texting like this.", "words": []})

    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"MP3DATA")
    text = client_with(handler).transcribe(audio)

    assert text == "Stop texting like this."
    assert seen["path"] == "/v1/speech-to-text"
    assert seen["type"].startswith("multipart/form-data")
    assert b"MP3DATA" in seen["body"] and b"scribe_v1" in seen["body"]


def test_compose_music_asks_for_an_instrumental_track_of_the_given_length():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["key"] = request.headers["xi-api-key"]
        seen["body"] = json.loads(request.content)
        seen["format"] = request.url.params["output_format"]
        return httpx.Response(200, content=b"ID3music")

    audio = client_with(handler).compose_music("calm lo-fi bed, 90 bpm", seconds=40)

    assert audio == b"ID3music"
    assert seen["path"] == "/v1/music"
    assert seen["key"] == "el-key"
    assert seen["format"] == "mp3_44100_128"
    assert seen["body"]["prompt"] == "calm lo-fi bed, 90 bpm"
    assert seen["body"]["music_length_ms"] == 40000
    assert seen["body"]["force_instrumental"] is True
    assert seen["body"]["model_id"] == "music_v2_5"


def test_sound_effect_asks_for_one_sound_of_the_given_length():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=b"ID3sound")

    audio = client_with(handler).sound_effect("soft paper thud", seconds=1.5)

    assert audio == b"ID3sound"
    assert seen["path"] == "/v1/sound-generation"
    assert seen["body"]["text"] == "soft paper thud"
    assert seen["body"]["duration_seconds"] == 1.5


def test_sound_effect_lets_the_service_pick_the_length_when_none_is_given():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=b"ID3sound")

    client_with(handler).sound_effect("notification ding")

    assert "duration_seconds" not in seen["body"]


def test_audio_that_comes_back_empty_is_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"")

    with pytest.raises(ElevenLabsError, match="no audio"):
        client_with(handler).compose_music("anything", seconds=10)


def test_music_refused_by_the_plan_says_why():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            402, json={"detail": {"status": "payment_required", "message": "Upgrade your plan"}}
        )

    with pytest.raises(ElevenLabsError, match="Upgrade your plan") as caught:
        client_with(handler).compose_music("anything", seconds=10)
    assert caught.value.status_code == 402


def test_music_and_sounds_need_a_description():
    client = client_with(lambda request: httpx.Response(200, content=b"x"))
    with pytest.raises(ElevenLabsError, match="description"):
        client.compose_music("  ", seconds=10)
    with pytest.raises(ElevenLabsError, match="description"):
        client.sound_effect("")
