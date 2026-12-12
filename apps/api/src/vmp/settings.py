"""Application settings. The only module that reads the environment."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: str = "development"
    database_url: str = "postgresql+psycopg://vmp:vmp@localhost:54329/vmp"

    # Owner login
    owner_email: str = "owner@example.com"
    owner_password: str = ""
    session_secret: str = ""
    session_days: int = 30
    web_origin: str = "http://localhost:3000"

    # Files
    storage_backend: str = "local"  # "local" or "gcs"
    storage_dir: Path = REPO_ROOT / "storage"
    gcs_bucket: str = ""
    public_base_url: str = "http://localhost:8000"
    workspaces_dir: Path = REPO_ROOT / "workspaces"
    video_templates_dir: Path = REPO_ROOT / "packages" / "video-templates"
    max_upload_bytes: int = 15 * 1024 * 1024

    # External services
    upload_post_api_key: str = ""
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    apify_api_token: str = ""
    # Reads the apps' repositories: a fine-grained GitHub token, contents read-only.
    github_token: str = ""

    # Claude
    claude_code_oauth_token: str = ""
    anthropic_api_key: str = ""
    claude_model: str = ""
    # Development only: use the Claude Code login of the machine the app runs on.
    claude_use_local_login: bool = False
    agent_max_turns: int = 60

    # Production pipeline
    produce_lead_hours: float = 3.0
    max_review_attempts: int = 2
    job_max_attempts: int = 3
    max_parallel_renders: int = 2
    # How many music beds and sound effects one format may have made for it, in all.
    max_music_per_format: int = 6
    max_sounds_per_format: int = 24
    worker_concurrency: int = 3
    # A slot whose video is not ready this long after its time is dropped, not posted late.
    slot_late_minutes: int = 120
    # The commit this build was made from; set by the image build.
    git_sha: str = ""
    # Email notices through SendGrid. Without a key no mail is sent.
    sendgrid_api_key: str = ""
    email_from: str = "developer@bluefluxly.com"
    email_from_name: str = "Video Marketing"
    # Where notices are mailed. Empty means the owner's login address.
    notify_email: str = ""
    # Who can see a YouTube post: public, unlisted or private.
    youtube_privacy: str = "public"
    sample_videos_per_format: int = 2
    # Every Nth video of a format gets a small code variation. 0 turns variations off.
    variation_every: int = 3

    # Weekly loop
    ranking_min_posts: int = 10
    ranking_weeks_behind: int = 2
    ranking_behind_ratio: float = 0.7
    test_format_every_days: int = 14
    # A test format becomes a normal one only with this many posts, and is ended after this
    # many days if it never won.
    test_min_posts: int = 3
    test_format_max_days: int = 28
    max_live_formats: int = 2
    max_test_formats: int = 1
    default_test_slot_share: int = 4

    @property
    def claude_configured(self) -> bool:
        return bool(
            self.anthropic_api_key or self.claude_code_oauth_token or self.claude_use_local_login
        )

    def claude_env(self) -> dict[str, str]:
        """Credentials passed to the agent process. An API key wins over the token."""
        if self.anthropic_api_key:
            return {"ANTHROPIC_API_KEY": self.anthropic_api_key}
        if self.claude_code_oauth_token:
            return {"CLAUDE_CODE_OAUTH_TOKEN": self.claude_code_oauth_token}
        return {}


@lru_cache
def get_settings() -> Settings:
    return Settings()
