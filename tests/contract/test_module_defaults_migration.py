"""The migration that turns off compute, alerts and uptime for existing orgs that have no data for them."""

import json

from tests.contract.migrations import alembic as _alembic
from tests.contract.migrations import connect

BEFORE = "2eb2a9096622"
AFTER = "c4d6e8f0a2b4"


def _modules(db, org_id):
    (config,) = db.execute("SELECT config FROM organizations WHERE id = %s", (org_id,)).fetchone()
    return (config or {}).get("modules")


def test_unused_new_modules_turn_off_and_used_or_set_ones_stay(fresh_database):
    _alembic(fresh_database, "upgrade", BEFORE)
    db = connect(fresh_database)
    orgs = [
        (1, "SoDA", "soda", "1", None),
        (2, "AIS", "ais", "2", json.dumps({"modules": {"points": False}})),
        (3, "Club", "club", "3", json.dumps({"modules": {"alerts": True}})),
    ]
    db.cursor().executemany(
        "INSERT INTO organizations (id, name, prefix, guild_id, is_active, config) VALUES (%s, %s, %s, %s, true, %s)",
        orgs,
    )
    db.execute(
        "INSERT INTO compute_pods (id, organization_id, pod_id, provider, name, is_public, allowed_users, config, "
        "created_at) VALUES ('p1', 2, 'pod1', 'runpod', 'pod', false, '[]', '{}', '2026-10-09')"
    )
    db.commit()
    db.close()

    _alembic(fresh_database, "upgrade", AFTER)
    db = connect(fresh_database)
    assert _modules(db, 1) == {"compute": False, "alerts": False, "uptime": False}
    assert _modules(db, 2) == {"points": False, "alerts": False, "uptime": False}
    assert _modules(db, 3) == {"alerts": True, "compute": False, "uptime": False}
    db.close()
