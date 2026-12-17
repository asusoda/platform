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


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--orgs", type=int, default=5)
    p.add_argument("--members", type=int, default=1000)
    p.add_argument("--points-per-member", type=int, default=10)
    p.add_argument("--products", type=int, default=20)
    a = p.parse_args()
    rnd = random.Random(1)  # nosec B311 - seeded synthetic data
    now = datetime.now(UTC).replace(tzinfo=None)
    db = db_connect.SessionLocal()
    try:
        for i in range(a.orgs):
            org = Organization(
                name=f"Bench Org {i}",
                prefix=f"org{i}",
                guild_id=f"7000{i}",
                officer_role_id=f"8000{i}",
                is_active=True,
                config={"modules": {"points": True, **MODULES_ON}},
            )
            db.add(org)
            db.flush()
            users = [
                {
                    "username": f"o{i}m{j}",
                    "email": f"m{j}@org{i}.test",
                    "name": f"Member {j}",
                    "student_id": f"9{i:02d}{j:07d}",
                    "uuid": str(uuid.UUID(int=rnd.getrandbits(128))),
                    "created_at": now,
                }
                for j in range(a.members)
            ]
            ids = list(db.execute(insert(User).returning(User.id), users).scalars())
            db.execute(
                insert(UserOrganizationMembership),
                [{"user_id": u, "organization_id": org.id, "is_active": True, "joined_at": now} for u in ids],
            )
            for start in range(0, len(ids), 500):
                db.execute(
                    insert(Points),
                    [
                        {
                            "user_id": u,
                            "organization_id": org.id,
                            "points": rnd.choice([1, 2, 5, 10]),
                            "event": f"Event {rnd.randint(1, 40)}",
                            "awarded_by_officer": "bench",
                            "timestamp": now - timedelta(days=rnd.randint(0, 365)),
                            "last_updated": now,
                        }
                        for u in ids[start : start + 500]
                        for _ in range(a.points_per_member)
                    ],
                )
            db.execute(
                insert(Product),
                [
                    {"organization_id": org.id, "name": f"Item {k}", "description": "x", "price": 10 + k, "stock": 1000}
                    for k in range(a.products)
                ],
            )
            db.commit()
        counts = {
            m.__tablename__: db.scalar(select(func.count()).select_from(m))
            for m in (Organization, User, Points, Product)
        }
        print(json.dumps(counts))
    finally:
        db.close()


if __name__ == "__main__":
    main()
