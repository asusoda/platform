"""Fill every table of a migrated, empty SQLite file with made-up rows for the copy benchmark.

    uv run python benchmarks/migration/seed_sqlite.py <sqlite url> <postgres url at the same revision> \
        --orgs 5 --members 700 --points-per-member 10 --rows 200 --seed 1

The column types come from the Postgres schema, so each value is one Postgres accepts (enums, JSON, booleans,
vectors). Each org gets `members` users and memberships and `members * points-per-member` points rows; every other
table gets `rows` rows. A foreign key gets the id of a row that exists. A row that a constraint refuses is left out
and counted. The script prints one JSON line with the rows written per table.
"""

import argparse
import datetime as dt
import json
import random
import uuid
import warnings

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    create_engine,
    insert,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.exc import IntegrityError, SAWarning

SKIP = {"alembic_version"}
BATCH = 1000
VECTOR_SIZE = 1024  # knowledge_chunks.embedding is vector(1024)


def main() -> None:
    args = parse_args()
    rng = random.Random(args.seed)  # nosec B311 - seeded synthetic data
    postgres = read_schema(args.postgres)
    engine = create_engine(args.sqlite)
    sqlite = MetaData()
    sqlite.reflect(bind=engine)

    row_counts = {
        "organizations": args.orgs,
        "users": args.orgs * args.members,
        "user_organization_memberships": args.orgs * args.members,
        "points": args.orgs * args.members * args.points_per_member,
    }
    referenced = referenced_columns(postgres)
    # the values that exist in each column that something points at, so a foreign key can pick a real one
    existing: dict[tuple[str, str], list] = {}
    written, refused = {}, {}
    with engine.begin() as connection:
        # sorted_tables gives parents first, so when a table needs an org id the orgs are already there.
        for table in postgres.sorted_tables:
            if table.name in SKIP or table.name not in sqlite.tables:
                continue
            target = sqlite.tables[table.name]
            count = row_counts.get(table.name, args.rows)
            rows = make_rows(table, target, count, rng, existing)
            written[table.name] = insert_rows(connection, target, rows)
            if written[table.name] < count:
                refused[table.name] = count - written[table.name]
            for column in target.c:
                if (table.name, column.name) in referenced:
                    existing[(table.name, column.name)] = list(connection.execute(select(column)).scalars())
    print(json.dumps({"written": written, "refused": refused, "total_rows": sum(written.values())}))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("sqlite")
    parser.add_argument("postgres")
    parser.add_argument("--orgs", type=int, default=5)
    parser.add_argument("--members", type=int, default=700)
    parser.add_argument("--points-per-member", type=int, default=10)
    parser.add_argument("--rows", type=int, default=200)
    parser.add_argument("--seed", type=int, default=1)
    return parser.parse_args()


def read_schema(url: str) -> MetaData:
    schema = MetaData()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=SAWarning)
        schema.reflect(bind=create_engine(url))
    return schema


def referenced_columns(schema: MetaData) -> set[tuple[str, str]]:
    """The (table, column) pairs that a foreign key points at."""
    found = set()
    for table in schema.sorted_tables:
        for foreign_key in table.foreign_keys:
            found.add((foreign_key.column.table.name, foreign_key.column.name))
    return found


def make_rows(table, target, count: int, rng: random.Random, existing: dict) -> list[dict]:
    """count random rows for the SQLite table target, with the column types of the Postgres table."""
    columns = [column for column in table.columns if column.name in target.c]
    if has_serial_id(table):
        # the database counts these itself
        columns = [column for column in columns if not (column.primary_key and column.autoincrement)]
    rows = []
    for _ in range(count):
        rows.append(
            {column.name: as_stored(target.c[column.name], random_value(column, rng, existing)) for column in columns}
        )
    return rows


def has_serial_id(table) -> bool:
    for column in table.primary_key.columns:
        if column.name == "id" and column.autoincrement is not False:
            return True
    return False


def insert_rows(connection, target, rows: list[dict]) -> int:
    """Insert the rows and leave out those that a constraint refuses. Returns the number inserted."""
    inserted = 0
    for start in range(0, len(rows), BATCH):
        batch = rows[start : start + BATCH]
        if try_insert(connection, target, batch):
            inserted += len(batch)
            continue
        # one bad row makes the whole batch fail. so go over that batch again one by one and leave out only the bad
        # ones.
        for row in batch:
            if try_insert(connection, target, row):
                inserted += 1
    return inserted


def try_insert(connection, target, values: list[dict] | dict) -> bool:
    try:
        with connection.begin_nested():
            connection.execute(insert(target), values)
    except IntegrityError:
        return False
    return True


# fake data, but it has to be the kind postgres would accept. so we look at the type of the column and make
# something up that fits.
def random_value(column, rng: random.Random, existing: dict[tuple[str, str], list]):
    """A random value for column that Postgres accepts, or a foreign key to an existing row."""
    for foreign_key in column.foreign_keys:
        ids = existing.get((foreign_key.column.table.name, foreign_key.column.name))
        if ids:
            return rng.choice(ids)
        return None if column.nullable else 1
    kind = column.type
    if isinstance(kind, Boolean):
        return rng.random() < 0.5
    if isinstance(kind, Enum):
        return rng.choice(kind.enums)
    if isinstance(kind, JSON | JSONB):
        return {"k": rng.randint(0, 999), "on": rng.random() < 0.5, "tags": ["a", "b"]}
    if isinstance(kind, DateTime):
        return dt.datetime(2025, 1, 1) + dt.timedelta(
            seconds=rng.randint(0, 60_000_000), microseconds=rng.randint(0, 999_999)
        )
    if isinstance(kind, Date):
        return dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 700))
    if isinstance(kind, SmallInteger):
        return rng.randint(0, 100)
    if isinstance(kind, Integer | BigInteger):
        return rng.randint(0, 100_000)
    if isinstance(kind, Float | Numeric):
        return round(rng.uniform(0, 1000), 2)
    if isinstance(kind, UUID):
        return str(uuid.UUID(int=rng.getrandbits(128)))
    if isinstance(kind, LargeBinary):
        return rng.randbytes(16)
    if isinstance(kind, ARRAY):
        return None
    if type(kind).__name__ == "NullType":  # pgvector columns reflect as NullType
        return "[" + ",".join(f"{rng.uniform(-1, 1):.4f}" for _ in range(VECTOR_SIZE)) + "]"
    if isinstance(kind, String) and kind.length:
        return uuid.UUID(int=rng.getrandbits(128)).hex[: max(1, min(kind.length, 32))]
    if isinstance(kind, Text | String):
        return " ".join(uuid.UUID(int=rng.getrandbits(128)).hex for _ in range(rng.randint(1, 8)))
    return None


def as_stored(sqlite_column, value):
    """value in the form the SQLite column's reflected type takes: native for DateTime, Date and JSON, else text."""
    if isinstance(sqlite_column.type, DateTime | Date | JSON):
        return value
    if isinstance(value, dt.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dict):
        return json.dumps(value)
    return value


if __name__ == "__main__":
    main()
