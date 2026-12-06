"""upload-post: publishing, scheduling, profile lookup and post metrics (ADR-0008).

Response shapes are read defensively, because the service documents more than one form.
See docs/integrations.md.
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

BASE_URL = "https://api.upload-post.com"


class UploadPostError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class NotConfigured(UploadPostError):
    def __init__(self) -> None:
        super().__init__("upload-post is not configured: set UPLOAD_POST_API_KEY")


class ProfileNotFound(UploadPostError):
    pass


@dataclass
class Account:
    handle: str = ""
    reauth_required: bool = False


@dataclass
class ProfileInfo:
    username: str
    accounts: dict[str, Account] = field(default_factory=dict)

    @property
    def connected(self) -> list[str]:
        return sorted(self.accounts)

    @property
    def needs_reauth(self) -> list[str]:
        return sorted(p for p, a in self.accounts.items() if a.reauth_required)


@dataclass
class UploadResult:
    request_id: str
    job_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class PlatformStatus:
    status: str = "pending"  # pending, processing, completed, failed
    platform_post_id: str = ""
    post_url: str = ""
    error: str = ""


@dataclass
class UploadStatus:
    status: str
    platforms: dict[str, PlatformStatus] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


def _number(value: Any, kind: type = int) -> Any:
    if value is None or isinstance(value, bool):
        return None
    try:
        return kind(float(value))
    except (TypeError, ValueError):
        return None


def normalize_metrics(platform: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Map a platform's metric names onto our columns. Missing values are None."""
    data = raw
    for key in ("post_metrics", "metrics"):  # upload-post nests the numbers under one of these
        if isinstance(raw.get(key), dict):
            data = raw[key]
            break
    assert isinstance(data, dict)

    def first(*names: str, kind: type = int) -> Any:
        for name in names:
            value = _number(data.get(name), kind)
            if value is not None:
                return value
        return None

    return {
        "views": first("views", "view_count", "plays"),
        "likes": first("likes", "like_count"),
        "comments": first("comments", "comment_count"),
        "shares": first("shares", "share_count"),
        "saves": first("saves", "favorites", "saved") if platform == "instagram" else None,
        "reach": first("reach"),
        "profile_views": first("profile_views", "profile_activity", "profile_visits"),
        "completion_rate": first("full_video_watched_rate", "completion_rate", kind=float),
        "avg_watch_seconds": first(
            "avg_watch_seconds",
            "average_view_duration_seconds",
            "average_time_watched",
            "avg_watch_time",
            kind=float,
        ),
        "skip_rate": first("reels_skip_rate", "skip_rate", kind=float),
    }


# Sending the file itself takes as long as the upload does.
FILE_TIMEOUT = 600.0
YOUTUBE_TITLE_LIMIT = 100


def post_link(platform: str, url: str, post_id: str) -> str:
    """The post's address, or nothing. upload-post sometimes puts a sentence where the link
    goes (a private YouTube video has "no public URL"); a YouTube link follows from its id."""
    if url.startswith(("http://", "https://")):
        return url
    if platform == "youtube" and post_id:
        return f"https://www.youtube.com/shorts/{post_id}"
    return ""


def youtube_title(caption: str) -> str:
    """A YouTube title from a caption: its first line, without hashtags, within the limit."""
    lines = [line.strip() for line in caption.splitlines() if line.strip()]
    words = [w for w in (lines[0] if lines else "").split() if not w.startswith("#")]
    title = " ".join(words) or "Video"
    if len(title) > YOUTUBE_TITLE_LIMIT:
        title = title[: YOUTUBE_TITLE_LIMIT - 1].rstrip() + "…"
    return title


class UploadPostClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = BASE_URL,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key
        self._http = httpx.Client(base_url=base_url, transport=transport, timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        if not self.api_key:
            raise NotConfigured()
        headers = {"Authorization": f"Apikey {self.api_key}", **kwargs.pop("headers", {})}
        try:
            response = self._http.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise UploadPostError(f"upload-post could not be reached: {exc}") from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.status_code >= 400:
            message = ""
            if isinstance(body, dict):
                message = str(body.get("message") or body.get("error") or body.get("detail") or "")
            message = message or response.text[:500] or response.reason_phrase
            if response.status_code == 404:
                raise ProfileNotFound(message, 404)
            raise UploadPostError(
                f"upload-post answered {response.status_code}: {message}", response.status_code
            )
        return body if isinstance(body, dict) else {"data": body}

    def get_profile(self, username: str) -> ProfileInfo:
        body = self._request("GET", f"/api/uploadposts/users/{username}")
        profile = body.get("profile") if isinstance(body.get("profile"), dict) else body
        assert isinstance(profile, dict)
        accounts: dict[str, Account] = {}
        social = profile.get("social_accounts") or {}
        if isinstance(social, dict):
            for platform, value in social.items():
                if not isinstance(value, dict) or not value:
                    continue  # an empty string or object means "not connected"
                handle = value.get("handle") or value.get("username") or value.get("display_name")
                accounts[platform] = Account(
                    handle=str(handle or ""), reauth_required=bool(value.get("reauth_required"))
                )
        return ProfileInfo(username=str(profile.get("username") or username), accounts=accounts)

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
        if video_file is None and not video_url:
            raise UploadPostError("An upload needs the video's link or its file")
        fields: list[tuple[str, Any]] = [
            ("user", (None, user)),
            ("title", (None, caption)),
            ("description", (None, caption)),
            ("async_upload", (None, "true")),
        ]
        fields += [("platform[]", (None, platform)) for platform in platforms]
        if scheduled_at is not None:
            fields.append(("scheduled_date", (None, scheduled_at.isoformat())))
            fields.append(("timezone", (None, timezone)))
        if is_ai_generated:
            fields.append(("is_ai_generated", (None, "true")))
        if "youtube" in platforms:
            fields.append(("youtube_title", (None, youtube_title(caption))))
            if youtube_privacy in ("unlisted", "private"):
                fields.append(("privacyStatus", (None, youtube_privacy)))
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        if video_file is None:
            fields.append(("video", (None, video_url)))
            body = self._request("POST", "/api/upload", files=fields, headers=headers)
        else:
            with video_file.open("rb") as handle:
                fields.append(("video", (video_file.name, handle, "video/mp4")))
                body = self._request(
                    "POST", "/api/upload", files=fields, headers=headers, timeout=FILE_TIMEOUT
                )
        request_id = str(body.get("request_id") or "")
        job_id = str(body.get("job_id") or "")
        if not request_id and not job_id:
            raise UploadPostError(f"upload-post accepted the upload but returned no id: {body}")
        return UploadResult(request_id=request_id, job_id=job_id, raw=body)

    def get_status(self, request_id: str = "", job_id: str = "") -> UploadStatus:
        params = {"request_id": request_id} if request_id else {"job_id": job_id}
        body = self._request("GET", "/api/uploadposts/status", params=params)
        platforms: dict[str, PlatformStatus] = {}
        results = body.get("results")
        if isinstance(results, list):
            for item in results:
                if not isinstance(item, dict) or not item.get("platform"):
                    continue
                success = item.get("success")
                status = item.get("status") or (
                    "completed" if success else "failed" if success is False else "pending"
                )
                platforms[str(item["platform"])] = PlatformStatus(
                    status=str(status),
                    platform_post_id=str(item.get("platform_post_id") or item.get("post_id") or ""),
                    post_url=post_link(
                        str(item["platform"]),
                        str(item.get("post_url") or item.get("url") or ""),
                        str(item.get("platform_post_id") or item.get("post_id") or ""),
                    ),
                    error=str(item.get("message") or item.get("error") or "")
                    if not success
                    else "",
                )
        mapping = body.get("platforms")
        if isinstance(mapping, dict):
            for platform, item in mapping.items():
                if not isinstance(item, dict):
                    continue
                platforms[platform] = PlatformStatus(
                    status=str(item.get("status") or "pending"),
                    platform_post_id=str(item.get("platform_post_id") or ""),
                    post_url=post_link(
                        platform,
                        str(item.get("post_url") or ""),
                        str(item.get("platform_post_id") or ""),
                    ),
                    error=str(item.get("error") or item.get("message") or "")
                    if item.get("status") == "failed"
                    else "",
                )
        return UploadStatus(
            status=str(body.get("status") or "pending"), platforms=platforms, raw=body
        )

    def post_analytics(self, request_id: str, platform: str) -> dict[str, Any]:
        body = self._request(
            "GET", f"/api/uploadposts/post-analytics/{request_id}", params={"platform": platform}
        )
        platforms = body.get("platforms")
        if isinstance(platforms, dict) and isinstance(platforms.get(platform), dict):
            return platforms[platform]
        if isinstance(body.get(platform), dict):
            return body[platform]
        return body

    def cancel_scheduled(self, job_id: str) -> None:
        self._request("DELETE", f"/api/uploadposts/schedule/{job_id}")
