"""Serves locally stored files through signed, expiring links."""

import mimetypes

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse

from vmp.security import read_token
from vmp.storage import LocalStorage, get_storage

router = APIRouter(prefix="/api/files", tags=["files"])


@router.get("/{key:path}")
def read_file(key: str, token: str = Query("")):
    if read_token(token, "file") != key:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid or expired link")
    storage = get_storage()
    if not isinstance(storage, LocalStorage) or not storage.exists(key):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    media_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    return FileResponse(storage.path(key), media_type=media_type)
