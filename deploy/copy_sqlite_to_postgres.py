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

from sqlalchemy import JSON, Boolean, MetaData, Table, create_engine, func, inspect, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SAWarning

SKIPPED_TABLES = {"alembic_version"}
# The SQLite FTS5 index of knowledge text and its shadow tables. Postgres has a GIN index instead.
SKIPPED_PREFIXES = ("knowledge_chunks_fts", "sqlite_")
BATCH_SIZE = 1000


class CannotCopy(Exception):
    """A reason to stop before anything is written. exit_code is the exit code of the script."""

    def __init__(self, message: str, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    source, target = create_engine(args.source), create_engine(args.target)
    try:
        ensure_same_revision(source, target)
        source_schema, target_schema = read_schemas(source, target)
        left = set(args.leave)
        problems = find_missing_columns(source_schema, target_schema)
        leave_in_sqlite(source_schema, left, problems)
        if not args.verify_only:
            ensure_nothing_lost(problems, left)
            ensure_no_orphans(source, left)
            copy(source, target, source_schema, target_schema)
    except CannotCopy as error:
        print(error)
        return error.exit_code
    if verify(source, target, source_schema, target_schema):
        print("Verified: every table and every org's points total match.")
        return 0
    print("Verification failed. Before the switch, keep DATABASE_URL on SQLite. After it, new writes also differ.")
    return 1


def parse_args(argv: list[str] | None) -> argparse.Namespace:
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
    return parser.parse_args(argv)


# What must hold before the copy


def ensure_same_revision(source, target) -> None:
    source_revision, target_revision = read_revision(source), read_revision(target)
    if target_revision is None:
        raise CannotCopy("Target has no schema. Run DATABASE_URL=<target> uv run alembic upgrade head first.")
    if source_revision != target_revision:
        raise CannotCopy(
            f"The SQLite file is at revision {source_revision} and Postgres at {target_revision}. Copy only between "
            "databases at the same revision: migrate the SQLite file with the release before the switch to Postgres "
            "(the last one that runs on SQLite), then copy again."
        )


def read_revision(engine) -> str | None:
    with engine.connect() as connection:
        if not inspect(connection).has_table("alembic_version"):
            return None
        return connection.execute(text("SELECT version_num FROM alembic_version")).scalar()


def is_skipped(table: str) -> bool:
    return table in SKIPPED_TABLES or table.startswith(SKIPPED_PREFIXES)


def read_schemas(source, target) -> tuple[MetaData, MetaData]:
    source_schema, target_schema = MetaData(), MetaData()
    source_schema.reflect(bind=source, only=lambda table, _: not is_skipped(table))
    with warnings.catch_warnings():
        # pgvector columns reflect as NullType: their literals pass through as text, which is what the copy needs
        warnings.filterwarnings("ignore", "Did not recognize type 'vector'", SAWarning)
        target_schema.reflect(bind=target)
    return source_schema, target_schema


def find_missing_columns(source_schema: MetaData, target_schema: MetaData) -> dict[str, str]:
    """Each SQLite table or column that has no place in the target, which a copy would lose, by its --leave name."""
    problems = {}
    for table in source_schema.sorted_tables:
        if table.name not in target_schema.tables:
            problems[table.name] = f"table {table.name} is not in the target"
            continue
        target_columns = target_schema.tables[table.name].c
        for column in table.c:
            if column.name not in target_columns:
                problems[f"{table.name}.{column.name}"] = f"column {table.name}.{column.name} is not in the target"
    return problems


def leave_in_sqlite(source_schema: MetaData, left: set[str], problems: dict[str, str]) -> None:
    """Take the --leave tables out of the copy. Refuses a name that does have a target."""
    unknown = sorted(left - set(problems))
    if unknown:
        raise CannotCopy(
            "--leave names only a table or column that has no target. These have one or do not exist:\n  "
            + "\n  ".join(unknown)
        )
    for name in sorted(left):
        print(f"left in SQLite: {problems[name]}")
        if name in source_schema.tables:
            source_schema.remove(source_schema.tables[name])


def ensure_nothing_lost(problems: dict[str, str], left: set[str]) -> None:
    lost = [message for name, message in problems.items() if name not in left]
    if lost:
        raise CannotCopy("These would be lost; nothing was copied:\n  " + "\n  ".join(lost))


def ensure_no_orphans(source, left: set[str]) -> None:
    orphans = list_orphans(source, left)
    if not orphans:
        return
    lines = ["These SQLite rows point at a row that does not exist. Nothing was copied. Delete them, then copy:"]
    for table, rowid, parent in orphans:
        hint = f"DELETE FROM {table} WHERE rowid = {rowid};"  # nosec B608 - printed for the operator, never run
        lines.append(f"  {table} rowid {rowid} (missing {parent} row): {hint}")
    raise CannotCopy("\n".join(lines), exit_code=3)


# sqlite lets you delete an org and keep its points around, pointing at nothing. postgres doesnt. so list those rows
# before copying and let a person decide.
def list_orphans(source, left: set[str]) -> list[tuple[str, int, str]]:
    """The SQLite rows whose foreign key names a missing row, as (table, rowid, parent table)."""
    with source.connect() as connection:
        rows = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    orphans = []
    for table, rowid, parent, _ in rows:
        if not is_skipped(str(table)) and str(table) not in left:
            orphans.append((str(table), int(rowid), str(parent)))
    return orphans


# The copy


def copy(source, target, source_schema: MetaData, target_schema: MetaData) -> None:
    """Copy every table in one transaction, so a failure leaves the target empty."""
    with source.connect() as reader, target.begin() as writer:
        for target_table in target_schema.sorted_tables:
            name = target_table.name
            if is_skipped(name) or name not in source_schema.tables:
                continue
            if writer.execute(select(func.count()).select_from(target_table)).scalar_one():
                raise SystemExit(f"Target table {name} already has rows; copy into an empty database")
            copied = copy_table(reader, writer, source_schema.tables[name], target_table)
            print(f"copied {name}: {copied}")
        for target_table in target_schema.sorted_tables:
            if "id" in target_table.c and not is_skipped(target_table.name):
                advance_sequence(writer, target_table.name)


def copy_table(reader, writer, source_table: Table, target_table: Table) -> int:
    """Copy the columns that both sides have, BATCH_SIZE rows at a time. Returns the number of rows."""
    columns = [column for column in target_table.columns if column.name in source_table.c]
    names = ", ".join(f'"{column.name}"' for column in columns)
    result = reader.exec_driver_sql(f'SELECT {names} FROM "{source_table.name}"')  # nosec B608 - names come from the schema
    copied = 0
    while batch := result.fetchmany(BATCH_SIZE):
        rows = []
        for row in batch:
            rows.append({column.name: to_postgres(column, value) for column, value in zip(columns, row, strict=True)})
        writer.execute(target_table.insert(), rows)
        copied += len(rows)
    return copied


# sqlite has no real booleans and no json, its just 0/1 and text. postgres does care, so turn them into the real
# thing on the way.
def to_postgres(column, value):
    """A raw SQLite value as the value of a Postgres column.

    SQLite keeps booleans as 0 and 1 and JSON as text. Dates, numbers, text and vector literals go as they are,
    and Postgres parses them.
    """
    if isinstance(column.type, Boolean):
        return None if value is None else bool(value)
    if isinstance(column.type, JSON | JSONB):
        return json.loads(value) if isinstance(value, str) else value
    return value


# we copied the ids ourselves, so postgres never counted them. its counter still says 1, and the next insert would
# crash into a row that already exists.
def advance_sequence(writer, table: str) -> None:
    """Move the serial id sequence of a table past the copied ids."""
    sequence = writer.execute(text("SELECT pg_get_serial_sequence(:table, 'id')"), {"table": table}).scalar()
    if not sequence:
        return
    next_id = f'COALESCE((SELECT MAX(id) FROM "{table}"), 0) + 1'  # nosec B608 - table names come from the schema
    writer.execute(text(f"SELECT setval(:sequence, {next_id}, false)"), {"sequence": sequence})  # nosec B608


# The check after the copy


def verify(source, target, source_schema: MetaData, target_schema: MetaData) -> bool:
    """Compare the row count of every table and the points total of every org, and print each one."""
    source_tables = [table for table in source_schema.sorted_tables if not is_skipped(table.name)]
    target_tables = [target_schema.tables[table.name] for table in source_tables if table.name in target_schema.tables]
    source_counts, target_counts = count_rows(source, source_tables), count_rows(target, target_tables)
    all_match = True
    for table, expected in source_counts.items():
        all_match &= report(table, expected, target_counts.get(table))

    source_points, target_points = points_by_org(source, source_schema), points_by_org(target, target_schema)
    for org_id in sorted(set(source_points) | set(target_points), key=str):
        label = f"points total for org {org_id}"
        all_match &= report(label, source_points.get(org_id), target_points.get(org_id))
    return all_match


def report(label: str, expected: float | None, actual: float | None) -> bool:
    """Print one comparison. True when both sides have the same value."""
    match = expected == actual
    print(f"{'ok' if match else 'MISMATCH':8} {label}: sqlite={expected} postgres={actual}")
    return match


def count_rows(engine, tables: list[Table]) -> dict[str, int]:
    counts = {}
    with engine.connect() as connection:
        for table in tables:
            counts[table.name] = connection.execute(select(func.count()).select_from(table)).scalar_one()
    return counts


def points_by_org(engine, schema: MetaData) -> dict:
    """The points total of each org, by org id."""
    if "points" not in schema.tables:
        return {}
    points = schema.tables["points"]
    total = func.coalesce(func.sum(points.c.points), 0)
    with engine.connect() as connection:
        rows = connection.execute(select(points.c.organization_id, total).group_by(points.c.organization_id))
        return {org_id: round(float(points_total), 6) for org_id, points_total in rows}


if __name__ == "__main__":
    sys.exit(main())
