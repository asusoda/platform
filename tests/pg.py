"""Throwaway Postgres databases on the test server, for migration tests and the alembic check of make ci.

    uv run python -m tests.pg create <url>    # drops the database of <url> if it exists, then creates it
    uv run python -m tests.pg scratch <url>   # creates a database with a new name on the server of <url>, prints its URL
    uv run python -m tests.pg drop <url>

The database of <url> is made through the server's postgres database, with the same user.
"""

import sys
import uuid

import sqlalchemy as sa

DEFAULT_URL = "postgresql://platform@127.0.0.1:5432/platform_test"


def _admin(url: str) -> sa.Engine:
    return sa.create_engine(sa.make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT")


def _name(url: str) -> str:
    name = sa.make_url(url).database or ""
    if not name.replace("_", "").isalnum():
        raise ValueError(f"Not a plain database name: {name!r}")
    return name


def create(url: str) -> str:
    """Create the database of url, with the vector extension, after dropping an old one. Returns url."""
    name = _name(url)
    admin = _admin(url)
    try:
        with admin.connect() as connection:
            connection.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            connection.execute(sa.text(f'CREATE DATABASE "{name}"'))
    finally:
        admin.dispose()
    engine = sa.create_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))
    finally:
        engine.dispose()
    return url


def drop(url: str) -> None:
    admin = _admin(url)
    try:
        with admin.connect() as connection:
            connection.execute(sa.text(f'DROP DATABASE IF EXISTS "{_name(url)}" WITH (FORCE)'))
    finally:
        admin.dispose()


def fresh_url(server: str, prefix: str = "throwaway") -> str:
    """A URL on the same server as server for a new database name. Nothing is created."""
    name = f"{prefix}_{uuid.uuid4().hex[:12]}"
    return sa.make_url(server).set(database=name).render_as_string(hide_password=False)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("create", "scratch", "drop"):
        sys.stderr.write("usage: python -m tests.pg create|scratch|drop <url>\n")
        return 2
    command, url = argv
    if command == "create":
        create(url)
    elif command == "scratch":
        sys.stdout.write(create(fresh_url(url, "scratch")) + "\n")
    else:
        drop(url)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
