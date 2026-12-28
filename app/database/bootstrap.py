"""Idempotent creation of the initial administrator."""

import asyncio

from passlib.hash import argon2
from sqlalchemy import select

from app.core.config import settings
from app.database.session import AsyncSessionLocal
from app.models import User


_DISALLOWED_PASSWORDS = {
    "password",
    "change-me",
    "REMPLACER_PAR_UN_MOT_DE_PASSE_FORT",
    "REMPLACER_PAR_UN_MOT_DE_PASSE_ADMIN",
}


def _admin_credentials() -> tuple[str, str]:
    email = settings.admin_email.strip().lower()
    password = settings.admin_password

    if not email or "@" not in email:
        raise RuntimeError("ADMIN_EMAIL must be a valid email address")
    if (
        not password
        or len(password) < 12
        or password in _DISALLOWED_PASSWORDS
    ):
        raise RuntimeError(
            "ADMIN_PASSWORD must contain at least 12 characters and must not "
            "be a default or placeholder value"
        )

    return email, password


async def ensure_initial_admin() -> bool:
    """Create the initial admin once; never reset an existing account."""
    if not settings.bootstrap_admin_enabled:
        return False

    email, password = _admin_credentials()
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none() is not None:
            print(f"Administrator {email} already exists; leaving it unchanged")
            return False

        session.add(
            User(
                email=email,
                password_hash=argon2.hash(password),
                role="admin",
                is_active=True,
            )
        )
        await session.commit()
        print(f"Administrator {email} created")
        return True


def main() -> None:
    asyncio.run(ensure_initial_admin())


if __name__ == "__main__":
    main()
