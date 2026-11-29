"""The migration that merges the job_webhook and hackathon_webhook switches into one feeds switch."""

import json

from tests.contract.migrations import connect
from tests.contract.test_module_rename_migration import _alembic, _config

BEFORE = "657f276f6993"
AFTER = "a3c5e7f9b1d3"


def test_either_webhook_module_on_turns_feeds_on_and_comes_back(fresh_database):
    _alembic(fresh_database, "upgrade", BEFORE)
    db = connect(fresh_database)
    orgs = [
        (
            1,
            "SoDA",
            "soda",
            "1",
            json.dumps({"modules": {"job_webhook": False, "hackathon_webhook": True, "points": True}}),
        ),
        (2, "AIS", "ais", "2", json.dumps({"modules": {"job_webhook": False, "hackathon_webhook": False}})),
        (3, "Club", "club", "3", json.dumps({"modules": {"job_webhook": True}})),
        (4, "New", "new", "4", None),
    ]
    db.cursor().executemany(
        "INSERT INTO organizations (id, name, prefix, guild_id, is_active, config) VALUES (%s, %s, %s, %s, true, %s)",
        orgs,
    )
    db.commit()
    db.close()

    _alembic(fresh_database, "upgrade", AFTER)
    db = connect(fresh_database)
    assert _config(db, 1)["modules"] == {"points": True, "feeds": True}
    assert _config(db, 2)["modules"] == {"feeds": False}
    # A switch that was not set counts as on
    assert _config(db, 3)["modules"] == {"feeds": True}
    assert _config(db, 4) == {}
    db.close()

    _alembic(fresh_database, "downgrade", BEFORE)
    db = connect(fresh_database)
    assert _config(db, 1)["modules"] == {"points": True, "job_webhook": True, "hackathon_webhook": True}
    assert _config(db, 2)["modules"] == {"job_webhook": False, "hackathon_webhook": False}
    db.close()
