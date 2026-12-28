"""Configuration tests for containers started without a local .env file."""

from app.core.config import Settings


def test_default_database_url_uses_async_driver(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    settings = Settings(_env_file=None)

    assert settings.database_url.startswith("postgresql+asyncpg://")
