"""The external boundaries, gathered in one place so tests can replace them."""

from dataclasses import dataclass
from typing import Any

from vmp.agents.runner import AgentRunner, get_default_runner
from vmp.settings import get_settings
from vmp.storage import Storage, get_storage
from vmp.video.render import Renderer, get_renderer


@dataclass
class Services:
    runner: AgentRunner
    tts: Any  # ElevenLabsClient
    uploadpost: Any  # UploadPostClient
    renderer: Renderer
    storage: Storage
    scraper: Any = None  # ScraperClient
    email: Any = None  # EmailClient
    repository: Any = None  # GitClient


_services: Services | None = None


def get_services() -> Services:
    global _services
    if _services is None:
        from vmp.clients.elevenlabs import ElevenLabsClient
        from vmp.clients.email import EmailClient
        from vmp.clients.repository import GitClient
        from vmp.clients.scraper import ScraperClient
        from vmp.clients.uploadpost import UploadPostClient

        settings = get_settings()
        _services = Services(
            runner=get_default_runner(),
            tts=ElevenLabsClient(settings.elevenlabs_api_key),
            uploadpost=UploadPostClient(settings.upload_post_api_key),
            renderer=get_renderer(),
            storage=get_storage(),
            scraper=ScraperClient(settings.apify_api_token),
            email=EmailClient(
                settings.sendgrid_api_key, settings.email_from, settings.email_from_name
            ),
            repository=GitClient(settings.github_token),
        )
    return _services


def set_services(services: Services | None) -> None:
    """Replace the services (tests), or reset them with None."""
    global _services
    _services = services
