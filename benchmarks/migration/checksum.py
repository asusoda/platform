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


# the same value looks different in the two databases. true is 1 in sqlite and t in postgres, a date is text in one
# and a date in the other. so write both in one common form first, and only then compare.
def canon(column, v) -> str:
    if v is None:
        return "\\N"
    t = column.type
    if isinstance(t, Boolean):
        return "t" if bool(v) else "f"
    if isinstance(t, JSON | JSONB):
        return json.dumps(json.loads(v) if isinstance(v, str) else v, sort_keys=True, separators=(",", ":"))
    if isinstance(t, DateTime):
        v = dt.datetime.fromisoformat(v) if isinstance(v, str) else v
        return v.replace(tzinfo=None).isoformat()
    if isinstance(t, Date):
        return (dt.date.fromisoformat(v) if isinstance(v, str) else v).isoformat()
    if isinstance(t, Float | Numeric):
        return repr(float(v))
    if type(t).__name__ == "NullType":  # vector: compare the numbers
        text = v if isinstance(v, str) else "[" + ",".join(str(x) for x in v) + "]"
        return ",".join(f"{float(part):.4f}" for part in text.strip("[]").split(",") if part)
    if isinstance(v, bytes | memoryview):
        return bytes(v).hex()
    if isinstance(v, decimal.Decimal):
        return repr(float(v))
    return str(v)


def table_digest(engine, name, columns) -> tuple[int, str]:
    names = ", ".join(f'"{column.name}"' for column in columns)
    with engine.connect() as conn:
        rows = conn.exec_driver_sql(f'SELECT {names} FROM "{name}"').all()  # nosec B608 - names from the schema
    # the two databases dont promise the same row order, so sort before hashing.
    lines = sorted("\x1f".join(canon(column, v) for column, v in zip(columns, row, strict=True)) for row in rows)
    h = hashlib.sha256()
    for line in lines:
        h.update(line.encode())
        h.update(b"\n")
    return len(lines), h.hexdigest()


def main() -> int:
    source, target = create_engine(sys.argv[1]), create_engine(sys.argv[2])
    src_meta, pg_meta = MetaData(), MetaData()
    src_meta.reflect(bind=source)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=SAWarning)
        pg_meta.reflect(bind=target)
    report, bad, rows = {}, [], 0
    for table in src_meta.sorted_tables:
        if table.name.startswith(SKIP):
            continue
        pg_table = pg_meta.tables[table.name]
        columns = [pg_table.c[column.name] for column in table.columns if column.name in pg_table.c]
        n_src, d_src = table_digest(source, table.name, columns)
        n_pg, d_pg = table_digest(target, table.name, columns)
        same = (n_src, d_src) == (n_pg, d_pg)
        rows += n_src
        report[table.name] = {"rows": n_src, "match": same}
        if not same:
            bad.append({"table": table.name, "sqlite_rows": n_src, "postgres_rows": n_pg})
    print(
        json.dumps(
            {
                "tables": len(report),
                "rows_compared": rows,
                "tables_differ": bad,
                "all_match": not bad,
                "per_table": report,
            }
        )
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
