from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from sqlalchemy.ext.asyncio import create_async_engine
from alembic import context

import sys
import os

# add up to src
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.database.base import Base
from app import models  # noqa: F401 - register all tables in Base.metadata

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

def get_url():
    """Get database URL from environment or alembic.ini config."""
    from app.core.config import settings
    return os.getenv("DATABASE_URL", settings.database_url)

def run_migrations_offline():
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is created
    implicitly here.

    By skip_dialect_condemnation_against=False the
    dialect will be warned if it can don't support
    the server version of PostgreSQL.

    """
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migration(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online():
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with Alembic.

    """
    connectable = create_async_engine(
        get_url()
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migration)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    import asyncio

    asyncio.run(run_migrations_online())
