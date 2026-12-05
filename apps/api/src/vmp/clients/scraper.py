"""Scraping service (Apify): real videos from accounts and hashtags, with their numbers.

Read-only research. The actor names and their output fields were written from the actors'
public documentation and have not been run against a live token; the normalizer reads
several spellings of each field for that reason.
"""

from typing import Any

import httpx

BASE_URL = "https://api.apify.com"
PLATFORMS = ("tiktok", "instagram")

ACTORS = {
    ("tiktok", "account"): "clockworks~tiktok-scraper",
    ("tiktok", "hashtag"): "clockworks~tiktok-scraper",
    ("instagram", "account"): "apify~instagram-scraper",
    ("instagram", "hashtag"): "apify~instagram-hashtag-scraper",
}


class ScraperError(Exception):
    pass


class NotConfigured(ScraperError):
    def __init__(self) -> None:
        super().__init__(
            "The scraping service is not configured (APIFY_API_TOKEN is not set). "
            "Use web search and links pasted by the owner instead."
        )


def _first(item: dict[str, Any], *paths: str) -> Any:
    """The first present value among dotted paths such as `videoMeta.duration`."""
    for path in paths:
        value: Any = item
        for part in path.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if value not in (None, "", []):
            return value
    return None


def _int(value: Any) -> int | None:
    try:
        return int(float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def _float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _hashtags(value: Any) -> list[str]:
    tags: list[str] = []
    for tag in value if isinstance(value, list) else []:
        name = tag.get("name") if isinstance(tag, dict) else tag
        if isinstance(name, str) and name.strip():
            tags.append(name.strip().lstrip("#"))
    return tags


def normalize(platform: str, item: dict[str, Any]) -> dict[str, Any] | None:
    """One scraped item in our shape, or None when it is not a usable video."""
    if not isinstance(item, dict) or item.get("error"):
        return None
    if platform == "tiktok":
        video = {
            "id": _first(item, "id"),
            "url": _first(item, "webVideoUrl", "url"),
            "author": _first(item, "authorMeta.name", "author.uniqueId", "authorMeta.nickName"),
            "caption": _first(item, "text", "desc") or "",
            "views": _int(_first(item, "playCount", "stats.playCount")),
            "likes": _int(_first(item, "diggCount", "stats.diggCount")),
            "comments": _int(_first(item, "commentCount", "stats.commentCount")),
            "shares": _int(_first(item, "shareCount", "stats.shareCount")),
            "duration_seconds": _float(_first(item, "videoMeta.duration", "video.duration")),
            "video_url": _first(item, "videoMeta.downloadAddr", "mediaUrls.0", "videoUrl"),
            "posted_at": _first(item, "createTimeISO", "createTime"),
            "hashtags": _hashtags(item.get("hashtags")),
        }
    else:
        is_video = bool(_first(item, "videoUrl", "videoPlayCount", "videoViewCount")) or str(
            item.get("type", "")
        ).lower() in ("video", "reel")
        if not is_video:
            return None
        video = {
            "id": _first(item, "id", "shortCode"),
            "url": _first(item, "url"),
            "author": _first(item, "ownerUsername", "owner.username"),
            "caption": _first(item, "caption") or "",
            "views": _int(_first(item, "videoPlayCount", "videoViewCount", "playCount")),
            "likes": _int(_first(item, "likesCount")),
            "comments": _int(_first(item, "commentsCount")),
            "shares": _int(_first(item, "sharesCount", "reshareCount")),
            "duration_seconds": _float(_first(item, "videoDuration")),
            "video_url": _first(item, "videoUrl"),
            "posted_at": _first(item, "timestamp"),
            "hashtags": _hashtags(item.get("hashtags")),
        }
    if not video["id"] and not video["url"]:
        return None
    return {"platform": platform, **video, "id": str(video["id"] or "")}


class ScraperClient:
    def __init__(
        self,
        api_token: str,
        *,
        base_url: str = BASE_URL,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 300.0,
    ) -> None:
        self.api_token = api_token
        self._http = httpx.Client(base_url=base_url, transport=transport, timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.api_token)

    def _run(self, platform: str, kind: str, actor_input: dict[str, Any]) -> list[dict[str, Any]]:
        if platform not in PLATFORMS:
            raise ScraperError(f"platform must be one of: {', '.join(PLATFORMS)}")
        if not self.api_token:
            raise NotConfigured()
        actor = ACTORS[(platform, kind)]
        try:
            response = self._http.post(
                f"/v2/acts/{actor}/run-sync-get-dataset-items",
                headers={"Authorization": f"Bearer {self.api_token}"},
                json=actor_input,
            )
        except httpx.HTTPError as exc:
            raise ScraperError(f"The scraping service could not be reached: {exc}") from exc
        if response.status_code >= 400:
            try:
                message = response.json().get("error", {}).get("message", "")
            except (ValueError, AttributeError):
                message = ""
            raise ScraperError(
                f"The scraping service answered {response.status_code}: "
                f"{message or response.text[:300]}"
            )
        items = response.json()
        videos = [normalize(platform, item) for item in items if isinstance(items, list)]
        found = [v for v in videos if v is not None]
        return sorted(found, key=lambda v: v["views"] or 0, reverse=True)

    def account_videos(self, platform: str, handle: str, limit: int = 20) -> list[dict[str, Any]]:
        handle = handle.strip().lstrip("@")
        if platform == "tiktok":
            payload = {"profiles": [handle], "resultsPerPage": limit, "shouldDownloadVideos": False}
        else:
            payload = {
                "directUrls": [f"https://www.instagram.com/{handle}/"],
                "resultsType": "posts",
                "resultsLimit": limit,
            }
        return self._run(platform, "account", payload)

    def hashtag_videos(self, platform: str, hashtag: str, limit: int = 20) -> list[dict[str, Any]]:
        tag = hashtag.strip().lstrip("#")
        if platform == "tiktok":
            payload = {"hashtags": [tag], "resultsPerPage": limit, "shouldDownloadVideos": False}
        else:
            payload = {"hashtags": [tag], "resultsLimit": limit}
        return self._run(platform, "hashtag", payload)
