"""upgrade the procrastinate schema from 3.10 to 3.12 (Postgres only)

pyproject.toml moved procrastinate from 3.10.0 to 3.12.0 with no migration. A database made while 3.10
was installed keeps the 3.10 schema, and the 3.12 worker stops on its first fetch: procrastinate_jobs has
no lock_mode column. This runs procrastinate's own migration files for 3.11 and 3.12, in order, on such a
database. A database made with 3.12 installed already has the 3.12 schema from e4b8c1f0a7d3, and this
revision does nothing there.

Two of the files build and drop an index CONCURRENTLY, which Postgres refuses inside a transaction, so
they run in an autocommit block.

PROCRASTINATE_VERSION is the procrastinate version that the migrations up to this one give the schema of.
tests/test_procrastinate_schema.py fails when the installed version is another one: a procrastinate
upgrade then needs a new migration like this one, with the files for the versions in between.

Revision ID: f3c9a1e7b5d2
Revises: a99eddf1ca19
Create Date: 2026-12-16 22:00:00.000000

"""

from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3c9a1e7b5d2"
down_revision: str | Sequence[str] | None = "a99eddf1ca19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
# Export Alembic metadata names so static analyzers treat them as intentionally used.
__all__ = ("revision", "down_revision", "branch_labels", "depends_on", "upgrade", "downgrade", "PROCRASTINATE_VERSION")

PROCRASTINATE_VERSION = "3.12.0"
# procrastinate's migration files from 3.10 to 3.12, in the order procrastinate applies them,
# and whether each one must run outside a transaction
MIGRATIONS = (
    ("03.11.00_01_pre_fetch_job_skip_null_lock.sql", False),
    ("03.12.00_01_pre_add_lock_mode.sql", False),
    ("03.12.00_02_pre_retry_job_fail_on_queueing_lock_conflict.sql", False),
    ("03.12.00_03_pre_add_todo_doing_lock_index.sql", True),
    ("03.12.00_50_post_add_lock_mode.sql", False),
    ("03.12.00_51_post_drop_id_lock_index.sql", True),
)


def _has_lock_mode() -> bool:
    found = op.get_bind().execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema()"
            " AND table_name = 'procrastinate_jobs' AND column_name = 'lock_mode'"
        )
    )
    return found.first() is not None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    if _has_lock_mode():
        return
    from procrastinate.schema import SchemaManager

    folder = Path(SchemaManager.get_migrations_path())
    for name, outside_transaction in MIGRATIONS:
        sql = (folder / name).read_text()
        if outside_transaction:
            with op.get_context().autocommit_block():
                op.execute(sql)
        else:
            op.execute(sql)


def downgrade() -> None:
    # procrastinate ships no down migrations, and the 3.12 package cannot run on the 3.10 schema,
    # so the downgrade leaves the procrastinate schema at 3.12.
    pass
