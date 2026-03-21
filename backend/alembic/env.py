import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

from app.config import settings

# Import all models so that Base.metadata is fully populated
from app.models.database import Base
from app.models.raw_post import RawPost  # noqa: F401
from app.models.opportunity import Opportunity  # noqa: F401
from app.models.daily_report import DailyReport  # noqa: F401
from app.models.feedback import OpportunityFeedback  # noqa: F401
from app.models.preference import UserPreferenceProfile  # noqa: F401
from app.models.source import Source  # noqa: F401
from app.models.opportunity_link import OpportunityLink  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.opportunity_note import OpportunityNote  # noqa: F401
from app.models.translation import Translation  # noqa: F401
from app.models.notification import Notification  # noqa: F401
from app.models.user_fact import UserFact  # noqa: F401
from app.models.user_interaction import UserInteraction  # noqa: F401
from app.models.invite_code import InviteCode  # noqa: F401
from app.models.pipeline_run import PipelineRun, PipelineUserRun  # noqa: F401
from app.models.opportunity_snapshot import OpportunitySnapshot  # noqa: F401
from app.models.opportunity_embedding import OpportunityEmbedding  # noqa: F401
from app.models.invite_code import InviteCode  # noqa: F401

from app.models.feedback_submission import FeedbackSubmission  # noqa: F401

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Override sqlalchemy.url from app settings
config.set_main_option("sqlalchemy.url", settings.database_url)

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set target metadata for autogenerate support
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode using async engine."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
