import json
from datetime import UTC, datetime

import httpx
import pytest

from vmp.clients.uploadpost import (
    NotConfigured,
    ProfileNotFound,
    UploadPostClient,
    UploadPostError,
    normalize_metrics,
)


def client_with(handler) -> UploadPostClient:
    return UploadPostClient("key-123", transport=httpx.MockTransport(handler))


def test_requests_carry_the_api_key():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(
            200, json={"profile": {"username": "amora_us", "social_accounts": {}}}
        )

    client_with(handler).get_profile("amora_us")
    assert seen["auth"] == "Apikey key-123"


def test_get_profile_reports_connected_accounts_and_reauth():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/uploadposts/users/amora_us"
        return httpx.Response(
            200,
            json={
                "success": True,
                "profile": {
                    "username": "amora_us",
                    "social_accounts": {
                        "tiktok": {"handle": "amora.app", "reauth_required": False},
                        "instagram": {"username": "amora", "reauth_required": True},
                        "youtube": "",
                    },
                },
            },
        )

    info = client_with(handler).get_profile("amora_us")
    assert info.username == "amora_us"
    assert info.connected == ["instagram", "tiktok"]
    assert info.needs_reauth == ["instagram"]
    assert info.accounts["tiktok"].handle == "amora.app"


def test_an_unknown_profile_raises_profile_not_found():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"success": False, "message": "User not found"})

    with pytest.raises(ProfileNotFound):
        client_with(handler).get_profile("ghost")


def test_a_client_without_a_key_says_it_is_not_configured():
    with pytest.raises(NotConfigured):
        UploadPostClient("").get_profile("x")


def test_upload_sends_profile_platforms_caption_url_and_schedule():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = request.content.decode()
        seen["idempotency"] = request.headers.get("idempotency-key")
        return httpx.Response(202, json={"success": True, "request_id": "req-1", "job_id": "job-9"})

    result = client_with(handler).upload_video(
        user="amora_us",
        platforms=["tiktok", "instagram"],
        video_url="https://files.example/v.mp4",
        caption="Stop texting like this #dating",
        scheduled_at=datetime(2026, 12, 7, 23, 0, tzinfo=UTC),
        timezone="America/New_York",
        is_ai_generated=True,
        idempotency_key="video-42",
    )

    assert seen["path"] == "/api/upload"
    body = seen["body"]
    for expected in (
        'name="user"',
        "amora_us",
        'name="platform[]"',
        "tiktok",
        "instagram",
        "https://files.example/v.mp4",
        "Stop texting like this #dating",
        "2026-12-07T23:00:00",
        "America/New_York",
        'name="is_ai_generated"',
        'name="async_upload"',
    ):
        assert expected in body
    assert seen["idempotency"] == "video-42"
    assert result.request_id == "req-1"
    assert result.job_id == "job-9"


def test_upload_without_a_schedule_posts_now():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "scheduled_date" not in request.content.decode()
        return httpx.Response(200, json={"success": True, "request_id": "req-2"})

    result = client_with(handler).upload_video(
        user="u", platforms=["tiktok"], video_url="https://x/v.mp4", caption="c"
    )
    assert result.request_id == "req-2"
    assert result.job_id == ""


def test_a_rejected_upload_raises_with_the_services_message():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"success": False, "message": "cap reached"})

    with pytest.raises(UploadPostError) as excinfo:
        client_with(handler).upload_video(
            user="u", platforms=["tiktok"], video_url="https://x/v.mp4", caption="c"
        )
    assert excinfo.value.status_code == 429
    assert "cap reached" in str(excinfo.value)


def test_a_network_failure_raises_upload_post_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    with pytest.raises(UploadPostError):
        client_with(handler).get_profile("u")


def test_status_reads_per_platform_results_in_the_results_list_form():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["request_id"] == "req-1"
        return httpx.Response(
            200,
            json={
                "request_id": "req-1",
                "status": "completed",
                "results": [
                    {
                        "platform": "tiktok",
                        "success": True,
                        "platform_post_id": "7400",
                        "post_url": "https://tiktok.com/@a/video/7400",
                    },
                    {"platform": "instagram", "success": False, "message": "media error"},
                ],
            },
        )

    status = client_with(handler).get_status("req-1")
    assert status.status == "completed"
    assert status.platforms["tiktok"].status == "completed"
    assert status.platforms["tiktok"].platform_post_id == "7400"
    assert status.platforms["instagram"].status == "failed"
    assert status.platforms["instagram"].error == "media error"


def test_status_reads_per_platform_results_in_the_platforms_map_form():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "in_progress",
                "platforms": {
                    "tiktok": {"status": "processing"},
                    "instagram": {"status": "completed", "platform_post_id": "ig-1"},
                },
            },
        )

    status = client_with(handler).get_status("req-1")
    assert status.status == "in_progress"
    assert status.platforms["tiktok"].status == "processing"
    assert status.platforms["instagram"].platform_post_id == "ig-1"


def test_post_analytics_returns_the_platforms_metrics():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/uploadposts/post-analytics/req-1"
        assert request.url.params["platform"] == "tiktok"
        return httpx.Response(
            200, json={"platforms": {"tiktok": {"views": 1200, "full_video_watched_rate": 0.18}}}
        )

    raw = client_with(handler).post_analytics("req-1", "tiktok")
    assert raw["views"] == 1200


def test_normalize_tiktok_metrics():
    metrics = normalize_metrics(
        "tiktok",
        {
            "views": 1200,
            "likes": 80,
            "comments": 4,
            "shares": 9,
            "reach": 1000,
            "profile_views": 31,
            "full_video_watched_rate": 0.184,
            "average_time_watched": 6.2,
        },
    )
    assert metrics == {
        "views": 1200,
        "likes": 80,
        "comments": 4,
        "shares": 9,
        "saves": None,
        "reach": 1000,
        "profile_views": 31,
        "completion_rate": 0.184,
        "avg_watch_seconds": 6.2,
        "skip_rate": None,
    }


def test_normalize_instagram_metrics_reads_nested_metrics_and_skip_rate():
    metrics = normalize_metrics(
        "instagram",
        {"metrics": {"views": "900", "saves": 12, "profile_activity": 7, "reels_skip_rate": 0.4}},
    )
    assert metrics["views"] == 900
    assert metrics["saves"] == 12
    assert metrics["profile_views"] == 7
    assert metrics["skip_rate"] == 0.4
    assert metrics["completion_rate"] is None


def test_normalize_ignores_values_that_are_not_numbers():
    metrics = normalize_metrics("tiktok", {"views": "n/a", "likes": None})
    assert metrics["views"] is None
    assert metrics["likes"] is None


def test_cancel_scheduled_deletes_the_job():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"], seen["path"] = request.method, request.url.path
        return httpx.Response(200, json={"success": True})

    client_with(handler).cancel_scheduled("job-9")
    assert seen == {"method": "DELETE", "path": "/api/uploadposts/schedule/job-9"}


def test_error_message_falls_back_to_the_body_text():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, content=b"upstream exploded")

    with pytest.raises(UploadPostError) as excinfo:
        client_with(handler).get_status("r")
    assert "upstream exploded" in str(excinfo.value)
    assert json.dumps({"ok": True})  # keep json imported for readability of fixtures above


def test_upload_can_send_the_video_file_itself(tmp_path):
    path = tmp_path / "v.mp4"
    path.write_bytes(b"real-video-bytes")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content
        return httpx.Response(200, json={"success": True, "request_id": "req-3"})

    client_with(handler).upload_video(user="u", platforms=["tiktok"], video_file=path, caption="c")

    assert b'name="video"; filename="v.mp4"' in seen["body"]
    assert b"real-video-bytes" in seen["body"]
    assert b"video/mp4" in seen["body"]


def test_upload_needs_a_link_or_a_file():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("nothing should be sent")

    with pytest.raises(UploadPostError):
        client_with(handler).upload_video(user="u", platforms=["tiktok"], caption="c")


def test_a_youtube_upload_gets_a_title_of_at_most_100_characters():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"success": True, "request_id": "req-4"})

    first_line = "Stop texting like this. " + "Really " * 20
    client_with(handler).upload_video(
        user="u",
        platforms=["youtube"],
        video_url="https://x/v.mp4",
        caption=f"{first_line.strip()}\nSecond line #dating",
    )

    title = seen["body"].split('name="youtube_title"')[1].split("\r\n")[2]
    assert title.startswith("Stop texting like this.")
    assert len(title) <= 100
    assert "Second line" not in title


def test_other_platforms_get_no_youtube_title():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "youtube_title" not in request.content.decode()
        return httpx.Response(200, json={"success": True, "request_id": "req-5"})

    client_with(handler).upload_video(
        user="u", platforms=["tiktok"], video_url="https://x/v.mp4", caption="c"
    )


def test_a_caption_of_only_hashtags_gives_a_plain_youtube_title():
    from vmp.clients.uploadpost import youtube_title

    assert youtube_title("#dating #texting") == "Video"
    assert youtube_title("Stop texting like this #dating\nMore") == "Stop texting like this"


def test_a_youtube_upload_can_be_private():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"success": True, "request_id": "req-6"})

    client = client_with(handler)
    client.upload_video(
        user="u",
        platforms=["youtube"],
        video_url="https://x/v.mp4",
        caption="c",
        youtube_privacy="private",
    )
    assert seen["body"].split('name="privacyStatus"')[1].split("\r\n")[2] == "private"

    client.upload_video(user="u", platforms=["youtube"], video_url="https://x/v.mp4", caption="c")
    assert "privacyStatus" not in seen["body"]


def test_metrics_nested_under_post_metrics_are_read():
    """The shape upload-post really returns, seen on a live YouTube post."""
    raw = {
        "success": True,
        "platform_post_id": "abc",
        "post_metrics": {
            "views": 120,
            "likes": 7,
            "comments": 2,
            "shares": 1,
            "avg_watch_seconds": 11.5,
            "average_view_percentage": 43.0,
        },
        "profile_snapshot_latest": {"profileViews": 9, "likes": 999},
    }
    values = normalize_metrics("youtube", raw)
    assert values["views"] == 120
    assert values["likes"] == 7
    assert values["comments"] == 2
    assert values["shares"] == 1
    assert values["avg_watch_seconds"] == 11.5


def status_of(result: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "completed", "results": [result]})

    return client_with(handler).get_status(request_id="r").platforms[result["platform"]]


def test_a_post_url_that_is_a_sentence_is_not_kept_as_a_link():
    status = status_of(
        {
            "platform": "tiktok",
            "success": True,
            "platform_post_id": "77",
            "post_url": "Post uploaded as private. No public URL available.",
        }
    )
    assert status.post_url == ""


def test_a_youtube_post_without_a_link_gets_one_from_its_video_id():
    status = status_of(
        {
            "platform": "youtube",
            "success": True,
            "platform_post_id": "dQw4w9WgXcQ",
            "post_url": "Post uploaded as private. No public URL available.",
        }
    )
    assert status.post_url == "https://www.youtube.com/shorts/dQw4w9WgXcQ"


def test_a_real_link_is_kept():
    status = status_of(
        {
            "platform": "tiktok",
            "success": True,
            "platform_post_id": "77",
            "post_url": "https://www.tiktok.com/@a/video/77",
        }
    )
    assert status.post_url == "https://www.tiktok.com/@a/video/77"
