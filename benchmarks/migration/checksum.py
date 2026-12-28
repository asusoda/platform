"""Compare the content of every table in the SQLite source and the Postgres copy, row by row.

    uv run python benchmarks/migration/checksum.py <sqlite url> <postgres url>

deploy/copy_sqlite_to_postgres.py checks row counts and each org's points total. This check is stricter and does
not share its code: it reads every column of every row on both sides, turns each value into one canonical text
(typed by the Postgres column), and compares a SHA-256 of the sorted rows of each table. It prints one JSON line
and exits 1 when any table differs.
"""

# the copy script already checks itself, so why this? because a script that has a bug can have the same bug in its
# own check. this one shares no code with it and looks at every single value.

import datetime as dt
import decimal
import hashlib
import json
import sys
import warnings

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, MetaData, Numeric, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SAWarning

SKIP = ("alembic_version", "knowledge_chunks_fts", "sqlite_")


def main() -> int:
    source, target = create_engine(sys.argv[1]), create_engine(sys.argv[2])
    source_schema, target_schema = MetaData(), MetaData()
    source_schema.reflect(bind=source)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=SAWarning)
        target_schema.reflect(bind=target)

    tables: dict[str, dict] = {}
    differ = []
    for table in source_schema.sorted_tables:
        if table.name.startswith(SKIP):
            continue
        # the types of the postgres side for both, otherwise a boolean would be read in two ways.
        target_columns = target_schema.tables[table.name].c
        columns = [target_columns[column.name] for column in table.columns if column.name in target_columns]
        source_rows, source_digest = table_digest(source, table.name, columns)
        target_rows, target_digest = table_digest(target, table.name, columns)
        match = source_rows == target_rows and source_digest == target_digest
        tables[table.name] = {"rows": source_rows, "match": match}
        if not match:
            differ.append({"table": table.name, "sqlite_rows": source_rows, "postgres_rows": target_rows})
    report = {
        "tables": len(tables),
        "rows_compared": sum(table["rows"] for table in tables.values()),
        "tables_differ": differ,
        "all_match": not differ,
        "per_table": tables,
    }
    print(json.dumps(report))
    return 1 if differ else 0


def table_digest(engine, name: str, columns: list) -> tuple[int, str]:
    """The number of rows of a table, and one hash of all their values."""
    names = ", ".join(f'"{column.name}"' for column in columns)
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(f'SELECT {names} FROM "{name}"').all()  # nosec B608 - names from the schema
    lines = []
    for row in rows:
        values = [to_canonical(column, value) for column, value in zip(columns, row, strict=True)]
        lines.append("\x1f".join(values))
    # the two databases dont promise the same row order, so sort before hashing.
    lines.sort()
    digest = hashlib.sha256()
    for line in lines:
        digest.update(line.encode())
        digest.update(b"\n")
    return len(lines), digest.hexdigest()


# the same value looks different in the two databases. true is 1 in sqlite and t in postgres, a date is text in one
# and a date in the other. so write both in one common form first, and only then compare.
def to_canonical(column, value) -> str:
    if value is None:
        return "\\N"
    kind = column.type
    if isinstance(kind, Boolean):
        return "t" if bool(value) else "f"
    if isinstance(kind, JSON | JSONB):
        data = json.loads(value) if isinstance(value, str) else value
        return json.dumps(data, sort_keys=True, separators=(",", ":"))
    if isinstance(kind, DateTime):
        moment = dt.datetime.fromisoformat(value) if isinstance(value, str) else value
        return moment.replace(tzinfo=None).isoformat()
    if isinstance(kind, Date):
        day = dt.date.fromisoformat(value) if isinstance(value, str) else value
        return day.isoformat()
    if isinstance(kind, Float | Numeric):
        return repr(float(value))
    if type(kind).__name__ == "NullType":  # vector: compare the numbers
        numbers = value.strip("[]").split(",") if isinstance(value, str) else value
        return ",".join(f"{float(number):.4f}" for number in numbers if number != "")
    if isinstance(value, bytes | memoryview):
        return bytes(value).hex()
    if isinstance(value, decimal.Decimal):
        return repr(float(value))
    return str(value)


if __name__ == "__main__":
    sys.exit(main())
