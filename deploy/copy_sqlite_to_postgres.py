"""Copy the Platform database from SQLite to Postgres, then verify the copy.

Usage:
    DATABASE_URL=postgresql://... uv run alembic upgrade head          # create the schema first
    uv run python deploy/copy_sqlite_to_postgres.py sqlite:///./data/user.db postgresql://...
    uv run python deploy/copy_sqlite_to_postgres.py --verify-only sqlite:///./data/user.db postgresql://...

Stop the API, bot and MCP services before copying so nothing writes to SQLite during the copy.

The script stops before it writes anything when:
- the two alembic_version values differ (exit 2). Migrate the SQLite file with the last release that runs on
  SQLite, which is at the same head as the first release on Postgres.
- a SQLite row points at a row that does not exist (exit 3). SQLite did not enforce foreign keys; Postgres does.
  The script lists each such row and a DELETE for it.
- a target table already holds rows, or a SQLite table or column has no target (exit 2). A table or column that
  no Platform code uses any more can stay in the SQLite file: name it with --leave, as table or table.column.

The copy runs in one transaction, so a failure leaves the target empty. Verification compares the row count of
every table and the points total of every organization; it exits 1 on any difference. The SQLite file is not
modified. This is the only Platform file that opens SQLite, and it imports nothing from core/ or modules/.
"""

# moving the whole database sounds scary, so the idea is to refuse early. check everything that could go wrong
# first, copy in one transaction, and then count both sides. if a single org has different points at the end, it
# didnt work.

import argparse
import json
import sys
import warnings

from sqlalchemy import JSON, Boolean, MetaData, create_engine, func, inspect, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SAWarning

SKIPPED_TABLES = {"alembic_version"}
# The SQLite FTS5 index of knowledge text and its shadow tables. Postgres has a GIN index instead.
SKIPPED_PREFIXES = ("knowledge_chunks_fts", "sqlite_")
BATCH_SIZE = 1000


def skipped(name: str) -> bool:
    return name in SKIPPED_TABLES or name.startswith(SKIPPED_PREFIXES)


def revision(engine) -> str | None:
    with engine.connect() as connection:
        if not inspect(connection).has_table("alembic_version"):
            return None
        return connection.execute(text("SELECT version_num FROM alembic_version")).scalar()


# sqlite lets you delete an org and keep its points around, pointing at nothing. postgres doesnt. so list those rows
# before copying and let a person decide.
def orphans(source, left: set[str]) -> list[tuple[str, int, str]]:
    """The SQLite rows whose foreign key names a missing row, as (table, rowid, parent table)."""
    with source.connect() as connection:
        rows = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    return [
        (str(table), int(rowid), str(parent))
        for table, rowid, parent, _ in rows
        if not skipped(str(table)) and str(table) not in left
    ]


def counts(engine, tables) -> dict[str, int]:
    with engine.connect() as connection:
        return {
            table.name: connection.execute(select(func.count()).select_from(table)).scalar_one() for table in tables
        }


def points_by_org(engine, metadata) -> dict:
    if "points" not in metadata.tables:
        return {}
    points = metadata.tables["points"]
    with engine.connect() as connection:
        rows = connection.execute(
            select(points.c.organization_id, func.coalesce(func.sum(points.c.points), 0)).group_by(
                points.c.organization_id
            )
        )
        return {org_id: round(float(total), 6) for org_id, total in rows}


# sqlite has no real booleans and no json, its just 0/1 and text. postgres does care, so turn them into the real
# thing on the way.
def converter(column):
    """How a raw SQLite value becomes the value of a Postgres column.

    SQLite keeps booleans as 0 and 1 and JSON as text. Dates, numbers, text and vector literals go as they are,
    and Postgres parses them.
    """
    if isinstance(column.type, Boolean):
        return lambda value: None if value is None else bool(value)
    if isinstance(column.type, JSON | JSONB):
        return lambda value: json.loads(value) if isinstance(value, str) else value
    return lambda value: value


def check_columns(source_meta, target_meta) -> dict[str, str]:
    """Each SQLite table or column that has no place in the target, which a copy would lose, by its --leave name."""
    problems = {}
    for table in source_meta.sorted_tables:
        if table.name not in target_meta.tables:
            problems[table.name] = f"table {table.name} is not in the target"
            continue
        target_columns = set(target_meta.tables[table.name].c.keys())
        for column in table.c:
            if column.name not in target_columns:
                problems[f"{table.name}.{column.name}"] = f"column {table.name}.{column.name} is not in the target"
    return problems


def copy(source, target, source_meta, target_meta) -> None:
    with source.connect() as src, target.begin() as dst:
        for target_table in target_meta.sorted_tables:
            name = target_table.name
            if skipped(name) or name not in source_meta.tables:
                continue
            if dst.execute(select(func.count()).select_from(target_table)).scalar_one():
                raise SystemExit(f"Target table {name} already has rows; copy into an empty database")
            columns = [column for column in target_table.columns if column.name in source_meta.tables[name].c]
            convert = [converter(column) for column in columns]
            names = ", ".join(f'"{column.name}"' for column in columns)
            result = src.exec_driver_sql(f'SELECT {names} FROM "{name}"')  # nosec B608 - names come from the schema
            copied = 0
            while batch := result.fetchmany(BATCH_SIZE):
                rows = [
                    {
                        column.name: convert_value(value)
                        for column, convert_value, value in zip(columns, convert, row, strict=True)
                    }
                    for row in batch
                ]
                dst.execute(target_table.insert(), rows)
                copied += len(batch)
            print(f"copied {name}: {copied}")

        # we copied the ids ourselves, so postgres never counted them. its counter still says 1, and the next insert
        # would crash into a row that already exists.
        # Move each serial id sequence past the copied ids
        for table in target_meta.sorted_tables:
            if "id" not in table.c or skipped(table.name):
                continue
            sequence = dst.execute(text("SELECT pg_get_serial_sequence(:table, 'id')"), {"table": table.name}).scalar()
            if sequence:
                dst.execute(
                    text(
                        f'SELECT setval(:sequence, COALESCE((SELECT MAX(id) FROM "{table.name}"), 0) + 1, false)'  # nosec B608 - table names come from the schema
                    ),
                    {"sequence": sequence},
                )


def verify(source, target, source_meta, target_meta) -> bool:
    tables = [table for table in source_meta.sorted_tables if not skipped(table.name)]
    source_counts = counts(source, tables)
    target_counts = counts(
        target, [target_meta.tables[table.name] for table in tables if table.name in target_meta.tables]
    )
    ok = True
    for name, expected in source_counts.items():
        actual = target_counts.get(name)
        status = "ok" if actual == expected else "MISMATCH"
        ok = ok and actual == expected
        print(f"{status:8} {name}: sqlite={expected} postgres={actual}")
    source_points, target_points = points_by_org(source, source_meta), points_by_org(target, target_meta)
    for org_id in sorted(set(source_points) | set(target_points), key=str):
        expected, actual = source_points.get(org_id), target_points.get(org_id)
        status = "ok" if expected == actual else "MISMATCH"
        ok = ok and expected == actual
        print(f"{status:8} points total for org {org_id}: sqlite={expected} postgres={actual}")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", help="SQLite URL, e.g. sqlite:///./data/user.db")
    parser.add_argument("target", help="Postgres URL, migrated to head")
    parser.add_argument("--verify-only", action="store_true", help="compare without copying")
    parser.add_argument(
        "--leave",
        action="append",
        default=[],
        metavar="NAME",
        help="a table or table.column that has no target and stays in SQLite only; repeat for each",
    )
    args = parser.parse_args(argv)

    source, target = create_engine(args.source), create_engine(args.target)
    source_revision, target_revision = revision(source), revision(target)
    if target_revision is None:
        print("Target has no schema. Run DATABASE_URL=<target> uv run alembic upgrade head first.")
        return 2
    if source_revision != target_revision:
        print(
            f"The SQLite file is at revision {source_revision} and Postgres at {target_revision}. Copy only between "
            "databases at the same revision: migrate the SQLite file with the release before the switch to Postgres "
            "(the last one that runs on SQLite), then copy again."
        )
        return 2
    source_meta, target_meta = MetaData(), MetaData()
    source_meta.reflect(bind=source, only=lambda name, _: not skipped(name))
    with warnings.catch_warnings():
        # pgvector columns reflect as NullType: their literals pass through as text, which is what the copy needs
        warnings.filterwarnings("ignore", "Did not recognize type 'vector'", SAWarning)
        target_meta.reflect(bind=target)

    problems = check_columns(source_meta, target_meta)
    left = set(args.leave)
    unknown = sorted(left - set(problems))
    if unknown:
        print(
            "--leave names only a table or column that has no target. These have one or do not exist:\n  "
            + "\n  ".join(unknown)
        )
        return 2
    for name in sorted(left):
        print(f"left in SQLite: {problems[name]}")
        if name in source_meta.tables:
            source_meta.remove(source_meta.tables[name])

    if not args.verify_only:
        missing = [message for name, message in problems.items() if name not in left]
        if missing:
            print("These would be lost; nothing was copied:\n  " + "\n  ".join(missing))
            return 2
        broken = orphans(source, left)
        if broken:
            print("These SQLite rows point at a row that does not exist. Nothing was copied. Delete them, then copy:")
            for table, rowid, parent in broken:
                hint = f"DELETE FROM {table} WHERE rowid = {rowid};"  # nosec B608 - printed for the operator, never run
                print(f"  {table} rowid {rowid} (missing {parent} row): {hint}")
            return 3
        copy(source, target, source_meta, target_meta)
    if verify(source, target, source_meta, target_meta):
        print("Verified: every table and every org's points total match.")
        return 0
    print("Verification failed. Before the switch, keep DATABASE_URL on SQLite. After it, new writes also differ.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
