"""Tests for the automatic initial-administrator bootstrap."""

import pytest

from app.core.config import settings
from app.database.bootstrap import ensure_initial_admin


@pytest.mark.asyncio
async def test_bootstrap_does_nothing_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "bootstrap_admin_enabled", False)

    assert await ensure_initial_admin() is False


@pytest.mark.asyncio
async def test_bootstrap_rejects_a_default_admin_password(monkeypatch):
    monkeypatch.setattr(settings, "bootstrap_admin_enabled", True)
    monkeypatch.setattr(settings, "admin_email", "admin@example.com")
    monkeypatch.setattr(settings, "admin_password", "password")

    with pytest.raises(RuntimeError, match="ADMIN_PASSWORD"):
        await ensure_initial_admin()
