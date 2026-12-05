from datetime import timedelta

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from vmp.api.deps import CurrentUser, Db
from vmp.security import COOKIE_NAME, check_credentials, create_token, ensure_owner
from vmp.settings import get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    email: str


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, response: Response, db: Db):
    settings = get_settings()
    if not settings.owner_password:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Login is disabled: OWNER_PASSWORD is not set"
        )
    if not check_credentials(body.email, body.password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    user = ensure_owner(db)
    db.commit()
    lifetime = timedelta(days=settings.session_days)
    response.set_cookie(
        COOKIE_NAME,
        create_token("session", str(user.id), lifetime),
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
        path="/",
    )
    return UserOut(email=user.email)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return UserOut(email=user.email)
