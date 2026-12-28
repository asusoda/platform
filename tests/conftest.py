"""Test setup shared by every test.

The app reads its signing keys and .env from the working directory at import time, so the tests run
from a fresh temporary directory. They run on the Postgres database at TEST_DATABASE_URL (default
tests.pg.DEFAULT_URL); its public schema is dropped and recreated.
"""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

from tests.pg import DEFAULT_URL

REPO_ROOT = Path(__file__).resolve().parent.parent
TEST_HOME = Path(tempfile.mkdtemp(prefix="platform-tests-"))
atexit.register(shutil.rmtree, TEST_HOME, ignore_errors=True)

sys.path.insert(0, str(REPO_ROOT))
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or DEFAULT_URL
os.environ.setdefault("IS_PROD", "false")
# A periodic job would change rows between the steps of a test
os.environ["JOBS_PERIODIC"] = "false"


def pytest_configure(config):
    """Move to the temporary directory, and stop with a clear message when the test database is not reachable.

    The move waits until here so that pytest finds testpaths from the directory it started in.
    """
    import sqlalchemy as sa

    os.chdir(TEST_HOME)

    engine = sa.create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect():
            pass
    except Exception as error:
        pytest.exit(
            f"The test database {engine.url!r} is not reachable ({type(error).__name__}). "
            "Start Postgres on 127.0.0.1:5432, or set TEST_DATABASE_URL to a Postgres database with pgvector.",
            returncode=4,
        )
    finally:
        engine.dispose()


def create_schema():
    """Create every table on a fresh test database. Production uses Alembic migrations instead."""
    from procrastinate.schema import SchemaManager
    from sqlalchemy import text

    from core.db import Base, db_connect
    from modules.manifest import load_models

    load_models()

    with db_connect.engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        # The schema SQL has % signs, so it goes to the driver with no parameters
        connection.connection.cursor().execute(SchemaManager.get_schema())
    Base.metadata.create_all(bind=db_connect.engine)


@pytest.fixture
def fresh_database():
    """The URL of a new, empty database with pgvector on the test server. Dropped after the test."""
    from tests import pg

    url = pg.create(pg.fresh_url(os.environ["DATABASE_URL"], "throwaway"))
    try:
        yield url
    finally:
        pg.drop(url)
