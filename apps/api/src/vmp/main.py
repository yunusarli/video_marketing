"""FastAPI application."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from vmp.api import auth, chats, files, notifications, projects
from vmp.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Marketing Video Platform", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["health"])
    def health():
        return {
            "status": "ok",
            "claude": settings.claude_configured,
            "elevenlabs": bool(settings.elevenlabs_api_key),
            "upload_post": bool(settings.upload_post_api_key),
            "scraper": bool(settings.apify_api_token),
        }

    for module in (auth, projects, files, notifications, chats):
        app.include_router(module.router)
    return app


app = create_app()
