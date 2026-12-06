"""File storage: a local folder in development, a GCS bucket in production."""

from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

from vmp.security import create_token
from vmp.settings import get_settings


class Storage(Protocol):
    def save(self, key: str, data: bytes, content_type: str) -> None: ...
    def save_file(self, key: str, path: Path, content_type: str) -> None: ...
    def read(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...
    def url(self, key: str, expires: timedelta = timedelta(hours=12)) -> str: ...
    def local_path(self, key: str) -> Path | None: ...


def _safe_key(key: str) -> str:
    parts = [p for p in key.replace("\\", "/").split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise ValueError(f"invalid storage key: {key!r}")
    return "/".join(parts)


class LocalStorage:
    def __init__(self, root: Path, public_base_url: str) -> None:
        self.root = root
        self.public_base_url = public_base_url.rstrip("/")

    def path(self, key: str) -> Path:
        return self.root / _safe_key(key)

    def save(self, key: str, data: bytes, content_type: str) -> None:
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def save_file(self, key: str, path: Path, content_type: str) -> None:
        self.save(key, path.read_bytes(), content_type)

    def read(self, key: str) -> bytes:
        return self.path(key).read_bytes()

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def local_path(self, key: str) -> Path | None:
        """Where the file is on this machine, when it is."""
        path = self.path(key)
        return path if path.is_file() else None

    def url(self, key: str, expires: timedelta = timedelta(hours=12)) -> str:
        key = _safe_key(key)
        token = create_token("file", key, expires)
        return f"{self.public_base_url}/api/files/{quote(key)}?token={token}"


class GcsStorage:
    def __init__(self, bucket_name: str, client=None, auth_request=None) -> None:
        if client is None:
            from google.cloud import storage as gcs

            client = gcs.Client()
        self.client = client
        self.bucket = client.bucket(bucket_name)
        self._auth_request = auth_request

    def save(self, key: str, data: bytes, content_type: str) -> None:
        self.bucket.blob(_safe_key(key)).upload_from_string(data, content_type=content_type)

    def save_file(self, key: str, path: Path, content_type: str) -> None:
        self.bucket.blob(_safe_key(key)).upload_from_filename(str(path), content_type=content_type)

    def read(self, key: str) -> bytes:
        return self.bucket.blob(_safe_key(key)).download_as_bytes()

    def delete(self, key: str) -> None:
        blob = self.bucket.blob(_safe_key(key))
        if blob.exists():
            blob.delete()

    def exists(self, key: str) -> bool:
        return self.bucket.blob(_safe_key(key)).exists()

    def url(self, key: str, expires: timedelta = timedelta(hours=12)) -> str:
        return self.bucket.blob(_safe_key(key)).generate_signed_url(
            version="v4", expiration=expires, method="GET", **self._signing()
        )

    def local_path(self, key: str) -> Path | None:
        return None

    def _signing(self) -> dict[str, Any]:
        """Extra arguments for signing a link.

        A key file signs by itself. The credentials of a VM have no private key, so the link
        is signed through the service account (which needs the Service Account Token Creator
        role on itself).
        """
        credentials = getattr(self.client, "_credentials", None)
        if credentials is None or hasattr(credentials, "sign_bytes"):
            return {}
        request = self._auth_request
        if request is None:
            from google.auth.transport.requests import Request

            request = Request()
        credentials.refresh(request)
        return {
            "service_account_email": credentials.service_account_email,
            "access_token": credentials.token,
        }


@lru_cache
def get_storage() -> Storage:
    settings = get_settings()
    if settings.storage_backend == "gcs":
        return GcsStorage(settings.gcs_bucket)
    return LocalStorage(settings.storage_dir, settings.public_base_url)
