"""The installed procrastinate matches the schema version the Alembic migrations give the database.

A procrastinate upgrade changes the schema it expects, but an existing database keeps the old one until a
migration runs procrastinate's migration files. Without one, the worker stops on its first fetch in production.
"""

import importlib.metadata
import importlib.util
from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "f3c9a1e7b5d2_upgrade_procrastinate_schema_to_3_12.py"
)


def test_installed_procrastinate_has_a_schema_migration():
    spec = importlib.util.spec_from_file_location("procrastinate_schema_migration", MIGRATION)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    installed = importlib.metadata.version("procrastinate")
    assert installed == migration.PROCRASTINATE_VERSION, (
        f"procrastinate {installed} is installed, but the Alembic migrations give the schema of "
        f"procrastinate {migration.PROCRASTINATE_VERSION}. Add an Alembic migration that runs the files of "
        "procrastinate.schema.SchemaManager.get_migrations_path() for the versions in between on a database "
        f"at {migration.PROCRASTINATE_VERSION} (like {MIGRATION.name}), with PROCRASTINATE_VERSION set to {installed}, "
        "and point MIGRATION in this test at it."
    )
