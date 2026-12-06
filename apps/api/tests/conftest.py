"""Shared fixtures. Tests run against a real PostgreSQL database named `vmp_test`."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://vmp:vmp@localhost:54329/vmp_test"
)
# With pytest-xdist every worker process gets a database of its own.
_worker = os.environ.get("PYTEST_XDIST_WORKER", "")
if _worker:
    TEST_DB_URL = f"{TEST_DB_URL}_{_worker}"

# Settings are read from the environment once, so set them before any vmp import.
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["OWNER_EMAIL"] = "owner@example.com"
os.environ["OWNER_PASSWORD"] = "correct horse"
os.environ["SESSION_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["STORAGE_BACKEND"] = "local"
for key in (
    "UPLOAD_POST_API_KEY",
    "ELEVENLABS_API_KEY",
    "APIFY_API_TOKEN",
    "SENDGRID_API_KEY",
    "GITHUB_TOKEN",
    "NOTIFY_EMAIL",
    "ANTHROPIC_API_KEY",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_MODEL",
    "GCS_BUCKET",
):
    os.environ[key] = ""
# Whatever the owner's .env says, tests never use the machine's own Claude login.
os.environ["CLAUDE_USE_LOCAL_LOGIN"] = "false"


def _ensure_database() -> None:
    admin_url, name = TEST_DB_URL.rsplit("/", 1)
    engine = create_engine(f"{admin_url}/postgres", isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        exists = conn.execute(
            text("select 1 from pg_database where datname = :n"), {"n": name}
        ).scalar()
        if not exists:
            conn.execute(text(f'create database "{name}"'))
    engine.dispose()


@pytest.fixture(scope="session")
def engine(tmp_path_factory: pytest.TempPathFactory):
    base = tmp_path_factory.mktemp("vmp")
    os.environ["STORAGE_DIR"] = str(base / "storage")
    os.environ["WORKSPACES_DIR"] = str(base / "workspaces")
    _ensure_database()
    from vmp.db import get_engine
    from vmp.models import Base

    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(engine) -> Iterator[None]:
    """Every test starts with empty tables and empty storage and workspace folders."""
    import shutil

    from vmp.models import Base

    for name in ("STORAGE_DIR", "WORKSPACES_DIR"):
        shutil.rmtree(os.environ[name], ignore_errors=True)

    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"truncate {tables} restart identity cascade"))
    yield


@pytest.fixture
def db(engine) -> Iterator[Session]:
    from vmp.db import get_sessionmaker

    with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def settings():
    from vmp.settings import get_settings

    return get_settings()


@pytest.fixture
def tmp_dir(tmp_path: Path) -> Path:
    return tmp_path


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def app(engine):
    from vmp.main import create_app

    return create_app()


@pytest.fixture
def anon_client(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        yield client


@pytest.fixture
def client(app):
    """A client logged in as the owner."""
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        response = client.post(
            "/api/auth/login", json={"email": "owner@example.com", "password": "correct horse"}
        )
        assert response.status_code == 200, response.text
        yield client


@pytest.fixture
def workspace(db):
    from vmp.security import ensure_owner

    user = ensure_owner(db)
    db.commit()
    from vmp import models as m

    return db.get(m.Workspace, user.workspace_id)


@pytest.fixture
def project(db, workspace):
    from vmp import models as m

    project = m.Project(workspace_id=workspace.id, name="Amora", category="Dating")
    db.add(project)
    db.commit()
    return project


@pytest.fixture
def profile(db, project):
    from vmp import models as m

    profile = m.Profile(
        project_id=project.id,
        upload_post_username="amora_us",
        name="Amora US",
        timezone="America/New_York",
        post_times=["18:00"],
    )
    db.add(profile)
    db.commit()
    return profile


@pytest.fixture
def fmt(db, project, profile):
    from vmp import models as m

    fmt = m.Format(project_id=project.id, profile_id=profile.id, name="Story", status="live")
    db.add(fmt)
    db.commit()
    return fmt


@pytest.fixture
def services(settings):
    """Fakes for every external boundary, installed for the duration of the test."""
    from tests.fakes import (
        FakeAgentRunner,
        FakeEmail,
        FakeRenderer,
        FakeScraper,
        FakeTTS,
        FakeUploadPost,
    )
    from vmp.clients.repository import GitClient
    from vmp.services import Services, set_services
    from vmp.storage import LocalStorage

    fakes = Services(
        runner=FakeAgentRunner(),
        tts=FakeTTS(),
        uploadpost=FakeUploadPost(),
        renderer=FakeRenderer(),
        storage=LocalStorage(settings.storage_dir, settings.public_base_url),
        scraper=FakeScraper(),
        email=FakeEmail(),
        repository=GitClient(""),
    )
    set_services(fakes)
    yield fakes
    set_services(None)
