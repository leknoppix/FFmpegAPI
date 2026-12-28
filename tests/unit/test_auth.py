"""Tests for Bearer authentication and request-principal propagation."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core.auth import get_current_user, get_current_user_optional


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, token):
        self.token = token
        self.committed = False

    async def execute(self, statement):
        return FakeResult(self.token)

    async def commit(self):
        self.committed = True


def make_request():
    return SimpleNamespace(state=SimpleNamespace())


@pytest.mark.asyncio
async def test_development_mode_skips_auth_and_clears_principal():
    request = make_request()

    user = await get_current_user_optional(
        request=request,
        credentials=None,
        db=FakeSession(token=None),
    )

    assert user is None
    assert request.state.user is None
    assert request.state.api_token is None


@pytest.mark.asyncio
async def test_production_mode_requires_a_bearer_token():
    with pytest.raises(HTTPException) as error:
        await get_current_user(
            request=make_request(),
            credentials=None,
            db=FakeSession(token=None),
        )

    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_valid_token_populates_request_principal():
    user = SimpleNamespace(id=4, is_active=True)
    token = SimpleNamespace(user=user, revoked=False, last_used_at=None)
    session = FakeSession(token)
    request = make_request()
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="secret")

    result = await get_current_user(
        request=request,
        credentials=credentials,
        db=session,
    )

    assert result is user
    assert request.state.user is user
    assert request.state.api_token is token
    assert session.committed is True
    assert token.last_used_at is not None
