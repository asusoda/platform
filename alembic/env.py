import os
from logging.config import fileConfig

from dotenv import load_dotenv
from sqlalchemy import engine_from_config, pool

from alembic import context
from core.db import Base
from core.db.session import POSTGRES_SCHEMES
from modules.manifest import load_models

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

load_models()

target_metadata = Base.metadata

# DATABASE_URL, from the environment or .env, is the only database URL
load_dotenv()
database_url = os.environ.get("DATABASE_URL", "").strip()
if not database_url.startswith(POSTGRES_SCHEMES):
    raise RuntimeError("DATABASE_URL must be a postgresql:// URL. See docs/getting-started.md")
# configparser reads % as interpolation, so an escaped password needs %%
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))


# Postgres-only indexes created in migrations with raw SQL (pgvector HNSW, full-text GIN).
UNMODELED_INDEXES = {
    "ix_knowledge_chunks_embedding_hnsw",
    "ix_knowledge_chunks_content_fts",
}


def include_object(obj, name, type_, reflected, compare_to):
    """Procrastinate's tables and the raw SQL indexes come from SQL, not from our models."""
    if type_ == "index" and reflected and compare_to is None and name in UNMODELED_INDEXES:
        return False
    return not (type_ == "table" and reflected and compare_to is None and name.startswith("procrastinate_"))


def run_migrations_offline() -> None:
    """Write the migration SQL for the configured URL without connecting."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run the migrations on a connection to the configured database."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
