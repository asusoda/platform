"""deploy/copy_sqlite_to_postgres.py copies a SQLite file into Postgres and verifies it, and refuses unsafe copies.

The SQLite file is made with raw DDL, as the release before Postgres made it: booleans as 0 and 1, JSON and
embeddings as text, dates as text, and no enforced foreign keys.
"""

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
import sqlalchemy as sa

ROOT = Path(__file__).resolve().parent.parent
REVISION = "a99eddf1ca19"


def _script():
    spec = importlib.util.spec_from_file_location("copy_sqlite_to_postgres", ROOT / "deploy/copy_sqlite_to_postgres.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SQLITE_DDL = [
    "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)",
    (
        "CREATE TABLE organizations (id INTEGER PRIMARY KEY, prefix VARCHAR(20), is_active BOOLEAN, config JSON,"
        " created_at DATETIME)"
    ),
    "CREATE TABLE points (id INTEGER PRIMARY KEY, organization_id INTEGER REFERENCES organizations (id), points FLOAT)",
    (
        "CREATE TABLE chunks (id VARCHAR(36) PRIMARY KEY, organization_id INTEGER REFERENCES organizations (id),"
        " embedding TEXT)"
    ),
    "CREATE VIRTUAL TABLE knowledge_chunks_fts USING fts5(chunk_id UNINDEXED, content)",
]
POSTGRES_DDL = [
    "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)",
    (
        "CREATE TABLE organizations (id SERIAL PRIMARY KEY, prefix VARCHAR(20), is_active BOOLEAN, config JSON,"
        " created_at TIMESTAMP)"
    ),
    (
        "CREATE TABLE points (id SERIAL PRIMARY KEY, organization_id INTEGER REFERENCES organizations (id),"
        " points DOUBLE PRECISION)"
    ),
    (
        "CREATE TABLE chunks (id VARCHAR(36) PRIMARY KEY, organization_id INTEGER REFERENCES organizations (id),"
        " embedding vector(3))"
    ),
]


def _sqlite(path: Path, revision: str = REVISION, orphan: bool = False, legacy: bool = False) -> str:
    db = sqlite3.connect(path)
    for statement in SQLITE_DDL:
        db.execute(statement)
    db.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
    db.executemany(
        "INSERT INTO organizations VALUES (?, ?, ?, ?, ?)",
        [
            (1, "soda", 1, json.dumps({"modules": {"points": True}}), "2026-10-10 18:00:00.123456"),
            (2, "ais", 0, None, "2026-10-11"),
        ],
    )
    db.executemany("INSERT INTO points VALUES (?, ?, ?)", [(1, 1, 2.5), (2, 1, 4.0), (5, 2, 1.0)])
    db.execute("INSERT INTO chunks VALUES ('c1', 1, '[0.1,0.2,0.3]')")
    db.execute("INSERT INTO knowledge_chunks_fts (chunk_id, content) VALUES ('c1', 'hello')")
    if orphan:
        db.execute("INSERT INTO points VALUES (9, 77, 1.0)")
    if legacy:
        # A table and a column that removed code left behind; Postgres has neither
        db.execute("CREATE TABLE marketing_logs (id INTEGER PRIMARY KEY, organization_id INTEGER, line TEXT)")
        db.execute("INSERT INTO marketing_logs VALUES (1, 1, 'old')")
        db.execute("ALTER TABLE organizations ADD COLUMN ocp_sync_enabled BOOLEAN")
    db.commit()
    db.close()
    return f"sqlite:///{path}"


def _postgres(url: str, revision: str = REVISION) -> None:
    engine = sa.create_engine(url)
    with engine.begin() as connection:
        for statement in POSTGRES_DDL:
            connection.execute(sa.text(statement))
        connection.execute(sa.text("INSERT INTO alembic_version VALUES (:rev)"), {"rev": revision})
    engine.dispose()


def test_copy_moves_every_row_and_verifies(tmp_path, fresh_database, capsys):
    source = _sqlite(tmp_path / "user.db")
    _postgres(fresh_database)

    assert _script().main([source, fresh_database]) == 0
    assert "Verified" in capsys.readouterr().out

    engine = sa.create_engine(fresh_database)
    with engine.begin() as connection:
        orgs = connection.execute(
            sa.text("SELECT id, prefix, is_active, config, created_at FROM organizations ORDER BY id")
        )
        rows = [tuple(row) for row in orgs]
        assert [(row[0], row[1], row[2], row[3]) for row in rows] == [
            (1, "soda", True, {"modules": {"points": True}}),
            (2, "ais", False, None),
        ]
        assert rows[0][4].microsecond == 123456
        assert connection.execute(sa.text("SELECT embedding::text FROM chunks")).scalar() == "[0.1,0.2,0.3]"
        # The sequence is past the copied ids, so the next insert gets a new id
        assert (
            connection.execute(
                sa.text("INSERT INTO points (organization_id, points) VALUES (1, 1) RETURNING id")
            ).scalar()
            == 6
        )
    engine.dispose()
    assert _script().main(["--verify-only", source, fresh_database]) == 1  # the new row is not in SQLite


def test_a_second_copy_into_the_same_database_is_refused(tmp_path, fresh_database):
    source = _sqlite(tmp_path / "user.db")
    _postgres(fresh_database)
    assert _script().main([source, fresh_database]) == 0
    with pytest.raises(SystemExit, match="already has rows"):
        _script().main([source, fresh_database])


def test_a_different_revision_is_refused(tmp_path, fresh_database, capsys):
    source = _sqlite(tmp_path / "user.db", revision="a3c5e7f9b1d2")
    _postgres(fresh_database)
    assert _script().main([source, fresh_database]) == 2
    assert "same revision" in capsys.readouterr().out
    engine = sa.create_engine(fresh_database)
    with engine.connect() as connection:
        assert connection.execute(sa.text("SELECT count(*) FROM organizations")).scalar() == 0
    engine.dispose()


def test_a_row_that_points_at_nothing_stops_the_copy(tmp_path, fresh_database, capsys):
    source = _sqlite(tmp_path / "user.db", orphan=True)
    _postgres(fresh_database)
    assert _script().main([source, fresh_database]) == 3
    assert "DELETE FROM points WHERE rowid = 9;" in capsys.readouterr().out


def test_a_table_or_column_with_no_target_stops_the_copy(tmp_path, fresh_database, capsys):
    source = _sqlite(tmp_path / "user.db", legacy=True)
    _postgres(fresh_database)
    assert _script().main([source, fresh_database]) == 2
    out = capsys.readouterr().out
    assert "table marketing_logs is not in the target" in out
    assert "column organizations.ocp_sync_enabled is not in the target" in out


def test_leave_keeps_named_legacy_data_in_sqlite_only(tmp_path, fresh_database, capsys):
    source = _sqlite(tmp_path / "user.db", legacy=True)
    _postgres(fresh_database)
    leave = ["--leave", "marketing_logs", "--leave", "organizations.ocp_sync_enabled"]
    assert _script().main([*leave, source, fresh_database]) == 0
    out = capsys.readouterr().out
    assert "left in SQLite: table marketing_logs is not in the target" in out
    assert "Verified" in out
    assert _script().main(["--verify-only", *leave, source, fresh_database]) == 0


def test_leave_refuses_a_name_that_has_a_target(tmp_path, fresh_database, capsys):
    source = _sqlite(tmp_path / "user.db")
    _postgres(fresh_database)
    assert _script().main(["--leave", "points", source, fresh_database]) == 2
    assert "points" in capsys.readouterr().out
    engine = sa.create_engine(fresh_database)
    with engine.connect() as connection:
        assert connection.execute(sa.text("SELECT count(*) FROM points")).scalar() == 0
    engine.dispose()
