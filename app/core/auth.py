"""Authentication dependencies for CloudConvert v2 API."""

import os
from datetime import datetime
from typing import Optional
from fastapi import Request, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.database.session import get_async_session
from app.models import User, ApiToken


SKIP_AUTH = os.environ.get("APP_ENV", "development") == "development"

bearer_scheme = HTTPBearer(auto_error=False)


def _set_request_context(request: Request, user: Optional[User] = None, token: Optional[ApiToken] = None) -> None:
    """Expose the authenticated principal to the endpoint without querying it twice."""
    request.state.user = user
    request.state.api_token = token


async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_async_session),
) -> Optional[User]:
    """Get current user, skipping auth in dev mode."""
    _set_request_context(request)
    if SKIP_AUTH:
        return None

    if not credentials:
        return None

    token_hash = credentials.credentials
    result = await db.execute(
        select(ApiToken).options(selectinload(ApiToken.user)).where(ApiToken.token_hash == token_hash, ApiToken.revoked == False)
    )
    token = result.scalar_one_or_none()

    if not token or not token.user or not token.user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token.last_used_at = datetime.utcnow()
    await db.commit()
    _set_request_context(request, token.user, token)

    return token.user


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_async_session),
) -> User:
    """Get current user, requires auth."""
    _set_request_context(request)
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = credentials.credentials
    result = await db.execute(
        select(ApiToken).options(selectinload(ApiToken.user)).where(ApiToken.token_hash == token_hash, ApiToken.revoked == False)
    )
    token = result.scalar_one_or_none()

    if not token or not token.user or not token.user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token.last_used_at = datetime.utcnow()
    await db.commit()
    _set_request_context(request, token.user, token)

    return token.user


def get_current_user_dep():
    """Return the dependency function based on APP_ENV."""
    return get_current_user_optional if SKIP_AUTH else get_current_user
