from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text

from vmp.models import Base

API_DIR = Path(__file__).resolve().parents[1]
DATABASE = "vmp_test_migrations"


def test_the_migrations_build_the_schema_the_models_describe(settings):
    admin = create_engine(
        settings.database_url.rsplit("/", 1)[0] + "/postgres", isolation_level="AUTOCOMMIT"
    )
    with admin.connect() as conn:
        conn.execute(text(f'drop database if exists "{DATABASE}"'))
        conn.execute(text(f'create database "{DATABASE}"'))
    engine = create_engine(settings.database_url.rsplit("/", 1)[0] + f"/{DATABASE}")
    try:
        config = Config(str(API_DIR / "alembic.ini"))
        config.set_main_option("script_location", str(API_DIR / "migrations"))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        with engine.connect() as connection:
            differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
        assert differences == []
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'drop database if exists "{DATABASE}"'))
        admin.dispose()
