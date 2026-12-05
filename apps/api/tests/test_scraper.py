import json

import httpx
import pytest

from vmp.clients.scraper import NotConfigured, ScraperClient, ScraperError

TIKTOK_ITEMS = [
    {
        "id": "7400",
        "text": "3 texts that kill the vibe #dating #texting",
        "playCount": 250000,
        "diggCount": 12000,
        "commentCount": 300,
        "shareCount": 900,
        "webVideoUrl": "https://www.tiktok.com/@coach/video/7400",
        "videoMeta": {"duration": 21, "downloadAddr": "https://cdn.example/7400.mp4"},
        "authorMeta": {"name": "coach"},
        "createTimeISO": "2026-11-20T10:00:00.000Z",
        "hashtags": [{"name": "dating"}, {"name": "texting"}],
    },
    {
        "id": "7401",
        "text": "low",
        "playCount": 900,
        "webVideoUrl": "https://www.tiktok.com/@coach/video/7401",
    },
]

INSTAGRAM_ITEMS = [
    {
        "id": "ig1",
        "shortCode": "Cabc",
        "caption": "Stop doing this on dates #dating",
        "videoPlayCount": 88000,
        "likesCount": 4100,
        "commentsCount": 77,
        "url": "https://www.instagram.com/p/Cabc/",
        "videoUrl": "https://cdn.example/ig1.mp4",
        "ownerUsername": "datecoach",
        "timestamp": "2026-11-21T09:00:00.000Z",
        "videoDuration": 18.4,
        "hashtags": ["dating"],
    },
    {"id": "ig2", "type": "Image", "caption": "a photo", "url": "https://www.instagram.com/p/x/"},
]


def client_with(handler) -> ScraperClient:
    return ScraperClient("apify-token", transport=httpx.MockTransport(handler))


def test_tiktok_account_videos_are_normalized_and_sorted_by_views():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["token"] = request.headers["authorization"]
        seen["input"] = json.loads(request.content)
        return httpx.Response(201, json=list(reversed(TIKTOK_ITEMS)))

    videos = client_with(handler).account_videos("tiktok", "@coach", limit=20)

    assert "clockworks~tiktok-scraper" in seen["path"]
    assert seen["path"].endswith("/run-sync-get-dataset-items")
    assert seen["token"] == "Bearer apify-token"
    assert seen["input"]["profiles"] == ["coach"]
    assert seen["input"]["resultsPerPage"] == 20
    assert [v["views"] for v in videos] == [250000, 900]
    top = videos[0]
    assert top == {
        "platform": "tiktok",
        "id": "7400",
        "url": "https://www.tiktok.com/@coach/video/7400",
        "author": "coach",
        "caption": "3 texts that kill the vibe #dating #texting",
        "views": 250000,
        "likes": 12000,
        "comments": 300,
        "shares": 900,
        "duration_seconds": 21.0,
        "video_url": "https://cdn.example/7400.mp4",
        "posted_at": "2026-11-20T10:00:00.000Z",
        "hashtags": ["dating", "texting"],
    }


def test_tiktok_hashtag_search_sends_the_hashtag_without_the_sign():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["input"] = json.loads(request.content)
        return httpx.Response(200, json=TIKTOK_ITEMS)

    client_with(handler).hashtag_videos("tiktok", "#datingtips", limit=10)
    assert seen["input"]["hashtags"] == ["datingtips"]


def test_instagram_account_videos_keep_only_videos():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["input"] = json.loads(request.content)
        return httpx.Response(200, json=INSTAGRAM_ITEMS)

    videos = client_with(handler).account_videos("instagram", "datecoach", limit=5)

    assert "apify~instagram-scraper" in seen["path"]
    assert seen["input"]["directUrls"] == ["https://www.instagram.com/datecoach/"]
    assert len(videos) == 1
    assert videos[0]["views"] == 88000
    assert videos[0]["video_url"] == "https://cdn.example/ig1.mp4"
    assert videos[0]["author"] == "datecoach"
    assert videos[0]["duration_seconds"] == 18.4


def test_instagram_hashtag_search():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["input"] = json.loads(request.content)
        return httpx.Response(200, json=INSTAGRAM_ITEMS)

    client_with(handler).hashtag_videos("instagram", "dating", limit=5)
    assert "apify~instagram-hashtag-scraper" in seen["path"]
    assert seen["input"]["hashtags"] == ["dating"]


def test_an_unknown_platform_is_refused():
    with pytest.raises(ScraperError):
        client_with(lambda r: httpx.Response(200, json=[])).account_videos("youtube", "x")


def test_a_missing_token_means_not_configured_not_a_crash():
    client = ScraperClient("")
    assert client.configured is False
    with pytest.raises(NotConfigured):
        client.account_videos("tiktok", "coach")


def test_a_service_error_is_reported_with_its_message():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(402, json={"error": {"message": "Monthly usage limit exceeded"}})

    with pytest.raises(ScraperError) as excinfo:
        client_with(handler).account_videos("tiktok", "coach")
    assert "usage limit" in str(excinfo.value)


def test_an_empty_result_is_an_empty_list():
    assert client_with(lambda r: httpx.Response(200, json=[])).account_videos("tiktok", "x") == []


def test_items_reporting_an_error_are_dropped():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"error": "Profile not found"}, TIKTOK_ITEMS[0]])

    videos = client_with(handler).account_videos("tiktok", "coach")
    assert [v["id"] for v in videos] == ["7400"]
