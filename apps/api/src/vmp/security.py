"""Owner login and session tokens."""

import hmac
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from vmp import models as m
from vmp.settings import get_settings

COOKIE_NAME = "vmp_session"
ALGORITHM = "HS256"


@lru_cache
def _secret() -> str:
    # Without a configured secret, sessions last until the process restarts.
    return get_settings().session_secret or secrets.token_urlsafe(48)


def check_credentials(email: str, password: str) -> bool:
    settings = get_settings()
    if not settings.owner_password:
        return False
    email_ok = hmac.compare_digest(email.strip().lower(), settings.owner_email.strip().lower())
    password_ok = hmac.compare_digest(password.encode(), settings.owner_password.encode())
    return email_ok and password_ok


def ensure_owner(db: Session) -> m.User:
    """Return the owner's user row, creating it and its workspace on first use."""
    email = get_settings().owner_email.strip().lower()
    user = db.scalar(select(m.User).where(m.User.email == email))
    if user is None:
        workspace = m.Workspace(name="Owner")
        db.add(workspace)
        db.flush()
        user = m.User(workspace_id=workspace.id, email=email)
        db.add(user)
        db.flush()
    return user


def create_token(purpose: str, subject: str, lifetime: timedelta) -> str:
    payload = {"sub": subject, "purpose": purpose, "exp": datetime.now(UTC) + lifetime}
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def read_token(token: str, purpose: str) -> str | None:
    """Return the token's subject, or None when it is invalid, expired or for another purpose."""
    try:
        payload = jwt.decode(token, _secret(), algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("purpose") != purpose:
        return None
    return payload.get("sub")
