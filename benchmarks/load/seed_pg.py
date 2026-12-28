"""Seed a Postgres database at alembic head with orgs, members, points and store products for the load test.

    DATABASE_URL=postgresql://... uv run python benchmarks/load/seed_pg.py --orgs 5 --members 1000 --points-per-member 10

Org i has prefix org<i>, guild 7000<i> and officer role 8000<i>. Member emails are m<j>@org<i>.test. Prints one JSON
line with the row counts. The names are made up; nothing comes from a real org.
"""

import argparse
import json
import random
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, insert, select

from core.db import db_connect
from modules.manifest import load_models

load_models()

from modules.members.models import User, UserOrganizationMembership  # noqa: E402
from modules.organizations.models import Organization  # noqa: E402
from modules.points.models import Points  # noqa: E402
from modules.points.submodules.store.models import Product  # noqa: E402

MODULES_ON = {"points.leaderboard": True, "points.checkins": True, "points.store": True}


POINTS_BATCH = 500  # members whose points go in one insert


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--orgs", type=int, default=5)
    parser.add_argument("--members", type=int, default=1000)
    parser.add_argument("--points-per-member", type=int, default=10)
    parser.add_argument("--products", type=int, default=20)
    args = parser.parse_args()
    rng = random.Random(1)  # nosec B311 - seeded synthetic data
    now = datetime.now(UTC).replace(tzinfo=None)
    with db_connect.SessionLocal() as db:
        for org_number in range(args.orgs):
            org = add_org(db, org_number)
            user_ids = add_members(db, org, org_number, args.members, rng, now)
            add_points(db, org, user_ids, args.points_per_member, rng, now)
            add_products(db, org, args.products)
            db.commit()
        print(json.dumps(count_rows(db)))


def add_org(db, org_number: int) -> Organization:
    org = Organization(
        name=f"Bench Org {org_number}",
        prefix=f"org{org_number}",
        guild_id=f"7000{org_number}",
        officer_role_id=f"8000{org_number}",
        is_active=True,
        config={"modules": {"points": True, **MODULES_ON}},
    )
    db.add(org)
    db.flush()
    return org


def add_members(db, org: Organization, org_number: int, count: int, rng: random.Random, now: datetime) -> list[int]:
    """Add users and their memberships of the org. Returns the user ids."""
    users = []
    for number in range(count):
        users.append(
            {
                "username": f"o{org_number}m{number}",
                "email": f"m{number}@org{org_number}.test",
                "name": f"Member {number}",
                "student_id": f"9{org_number:02d}{number:07d}",
                "uuid": str(uuid.UUID(int=rng.getrandbits(128))),
                "created_at": now,
            }
        )
    user_ids = list(db.execute(insert(User).returning(User.id), users).scalars())
    memberships = []
    for user_id in user_ids:
        memberships.append({"user_id": user_id, "organization_id": org.id, "is_active": True, "joined_at": now})
    db.execute(insert(UserOrganizationMembership), memberships)
    return user_ids


def add_points(db, org: Organization, user_ids: list[int], per_member: int, rng: random.Random, now: datetime) -> None:
    for start in range(0, len(user_ids), POINTS_BATCH):
        rows = []
        for user_id in user_ids[start : start + POINTS_BATCH]:
            for _ in range(per_member):
                rows.append(
                    {
                        "user_id": user_id,
                        "organization_id": org.id,
                        "points": rng.choice([1, 2, 5, 10]),
                        "event": f"Event {rng.randint(1, 40)}",
                        "awarded_by_officer": "bench",
                        "timestamp": now - timedelta(days=rng.randint(0, 365)),
                        "last_updated": now,
                    }
                )
        db.execute(insert(Points), rows)


def add_products(db, org: Organization, count: int) -> None:
    rows = []
    for number in range(count):
        rows.append(
            {
                "organization_id": org.id,
                "name": f"Item {number}",
                "description": "x",
                "price": 10 + number,
                "stock": 1000,
            }
        )
    db.execute(insert(Product), rows)


def count_rows(db) -> dict[str, int]:
    counts = {}
    for model in (Organization, User, Points, Product):
        counts[model.__tablename__] = db.scalar(select(func.count()).select_from(model))
    return counts


if __name__ == "__main__":
    main()
