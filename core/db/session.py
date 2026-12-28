from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from core.config import config

POSTGRES_SCHEMES = ("postgresql://", "postgresql+psycopg://")


class DBConnect:
    """The engine and session factory for one Postgres URL. Alembic migrations make the schema."""

    def __init__(self, db_url: str) -> None:
        if not db_url.startswith(POSTGRES_SCHEMES):
            raise RuntimeError("DATABASE_URL must be a postgresql:// URL. See docs/getting-started.md")
        # pool_pre_ping = ask "still alive?" before using a connection. postgres restarts, connections die quietly,
        # and without this the first request after that gets an error.
        self.engine = create_engine(db_url, pool_pre_ping=True)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    def get_db(self):
        db = self.SessionLocal()
        try:
            yield db
        finally:
            db.close()


db_connect = DBConnect(config.DATABASE_URL)


# the pattern used everywhere: with session() as db. all of it gets saved or none of it. if something throws in the
# middle, rollback, so we never keep half a change.
@contextmanager
def session() -> Generator[Session]:
    """A database session that commits on success, rolls back on an error and always closes."""
    db = db_connect.SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
