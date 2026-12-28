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


# fake data, but it has to be the kind postgres would accept. so we look at the type of the column and make
# something up that fits.
def value(column, rnd: random.Random, pools: dict[tuple[str, str], list]):
    """A random value for column that Postgres accepts, or a foreign key to an existing row."""
    for foreign_key in column.foreign_keys:
        ids = pools.get((foreign_key.column.table.name, foreign_key.column.name))
        if ids:
            return rnd.choice(ids)
        return None if column.nullable else 1
    t = column.type
    if isinstance(t, Boolean):
        return rnd.random() < 0.5
    if isinstance(t, Enum):
        return rnd.choice(t.enums)
    if isinstance(t, JSON | JSONB):
        return {"k": rnd.randint(0, 999), "on": rnd.random() < 0.5, "tags": ["a", "b"]}
    if isinstance(t, DateTime):
        return dt.datetime(2025, 1, 1) + dt.timedelta(
            seconds=rnd.randint(0, 60_000_000), microseconds=rnd.randint(0, 999_999)
        )
    if isinstance(t, Date):
        return dt.date(2025, 1, 1) + dt.timedelta(days=rnd.randint(0, 700))
    if isinstance(t, SmallInteger):
        return rnd.randint(0, 100)
    if isinstance(t, Integer | BigInteger):
        return rnd.randint(0, 100_000)
    if isinstance(t, Float | Numeric):
        return round(rnd.uniform(0, 1000), 2)
    if isinstance(t, UUID):
        return str(uuid.UUID(int=rnd.getrandbits(128)))
    if isinstance(t, LargeBinary):
        return rnd.randbytes(16)
    if isinstance(t, ARRAY):
        return None
    if type(t).__name__ == "NullType":  # pgvector columns reflect as NullType
        dim = 1024  # knowledge_chunks.embedding is vector(1024)
        return "[" + ",".join(f"{rnd.uniform(-1, 1):.4f}" for _ in range(dim)) + "]"
    if isinstance(t, String) and t.length:
        return uuid.UUID(int=rnd.getrandbits(128)).hex[: max(1, min(t.length, 32))]
    if isinstance(t, Text | String):
        return " ".join(uuid.UUID(int=rnd.getrandbits(128)).hex for _ in range(rnd.randint(1, 8)))
    return None


def as_stored(lite_column, v):
    """v in the form the SQLite column's reflected type takes: native for DateTime, Date and JSON, else text."""
    t = lite_column.type
    if isinstance(t, DateTime | Date | JSON):
        return v
    if isinstance(v, dt.datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, dt.date):
        return v.isoformat()
    if isinstance(v, dict):
        return json.dumps(v)
    return v


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("sqlite")
    p.add_argument("postgres")
    p.add_argument("--orgs", type=int, default=5)
    p.add_argument("--members", type=int, default=700)
    p.add_argument("--points-per-member", type=int, default=10)
    p.add_argument("--rows", type=int, default=200)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    rnd = random.Random(a.seed)  # nosec B311 - seeded synthetic data

    types = MetaData()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=SAWarning)
        types.reflect(bind=create_engine(a.postgres))
    lite = create_engine(a.sqlite)
    lite_meta = MetaData()
    lite_meta.reflect(bind=lite)

    size = {
        "organizations": a.orgs,
        "users": a.orgs * a.members,
        "user_organization_memberships": a.orgs * a.members,
        "points": a.orgs * a.members * a.points_per_member,
    }
    pools: dict[tuple[str, str], list] = {}
    referenced = {
        (foreign_key.column.table.name, foreign_key.column.name)
        for candidate in types.sorted_tables
        for foreign_key in candidate.foreign_keys
    }
    written, refused = {}, {}
    with lite.begin() as conn:
        for table in types.sorted_tables:
            if table.name in SKIP or table.name not in lite_meta.tables:
                continue
            target = lite_meta.tables[table.name]
            columns = [
                column
                for column in table.columns
                if column.name in target.c and not (column.primary_key and column.autoincrement)
            ]
            pk_auto = [
                column
                for column in table.primary_key.columns
                if column.autoincrement is not False and column.name == "id"
            ]
            if not pk_auto:
                columns = [column for column in table.columns if column.name in target.c]
            n = size.get(table.name, a.rows)
            rows = [
                {column.name: as_stored(target.c[column.name], value(column, rnd, pools)) for column in columns}
                for _ in range(n)
            ]
            ok = 0
            for i in range(0, len(rows), BATCH):
                chunk = rows[i : i + BATCH]
                try:
                    with conn.begin_nested():
                        conn.execute(insert(target), chunk)
                    ok += len(chunk)
                except IntegrityError:
                    # one bad row makes the whole batch fail. so go over that batch again one by one and leave out
                    # only the bad ones.
                    for row in chunk:
                        try:
                            with conn.begin_nested():
                                conn.execute(insert(target), row)
                            ok += 1
                        except IntegrityError:
                            refused[table.name] = refused.get(table.name, 0) + 1
            written[table.name] = ok
            for c in target.c:
                if (table.name, c.name) in referenced:
                    pools[(table.name, c.name)] = list(conn.execute(select(c)).scalars())
    print(json.dumps({"written": written, "refused": refused, "total_rows": sum(written.values())}))


if __name__ == "__main__":
    main()
