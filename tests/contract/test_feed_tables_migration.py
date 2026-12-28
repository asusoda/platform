"""The migration that renames the alert_* feed tables, the webhooks:manage scope and adds the calendar schedule.
Rows keep their ids and links, and the downgrade brings the old names back."""

import datetime

import sqlalchemy as sa

from tests.contract.migrations import alembic as _alembic

BEFORE = "cd5b737f15ca"
AFTER = "a99eddf1ca19"
NOW = datetime.datetime(2026, 11, 29)


def _rows(engine, sql: str) -> list[tuple]:
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(sa.text(sql))]


def _seed(engine) -> None:
    orgs = sa.table(
        "organizations",
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("prefix", sa.String),
        sa.column("guild_id", sa.String),
        sa.column("is_active", sa.Boolean),
        sa.column("config", sa.JSON),
    )
    tokens = sa.table(
        "machine_tokens",
        sa.column("id", sa.Integer),
        sa.column("organization_id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("kind", sa.String),
        sa.column("scopes", sa.JSON),
        sa.column("token_hash", sa.String),
        sa.column("display", sa.String),
        sa.column("created_at", sa.DateTime),
    )
    with engine.begin() as connection:
        connection.execute(
            orgs.insert(),
            [
                {"id": 1, "name": "SoDA", "prefix": "soda", "guild_id": "1", "is_active": True, "config": None},
                {
                    "id": 2,
                    "name": "AIS",
                    "prefix": "ais",
                    "guild_id": "2",
                    "is_active": True,
                    "config": {"mcp": {"tool_groups": ["access", "org"]}, "theme": "dark"},
                },
            ],
        )
        connection.execute(
            sa.text(
                "INSERT INTO alert_feeds (id, organization_id, key, kind, config, every_hours, enabled, created_at) "
                "VALUES (5, 1, 'internships', 'github_jobs', '{}', 3, true, :now)"
            ),
            {"now": NOW},
        )
        connection.execute(
            sa.text(
                "INSERT INTO alert_posts (id, feed_id, item_key, title, posted, created_at) "
                "VALUES (7, 5, 'acme-1', 'Acme', true, :now)"
            ),
            {"now": NOW},
        )
        connection.execute(
            sa.text(
                "INSERT INTO alert_runs (id, feed_id, started_at, duration_ms, posted, recorded) "
                "VALUES (9, 5, :now, 10, 1, false)"
            ),
            {"now": NOW},
        )
        connection.execute(
            tokens.insert(),
            [
                {
                    "id": 1,
                    "organization_id": 1,
                    "name": "agent",
                    "kind": "agent",
                    "scopes": ["org:read", "webhooks:manage"],
                    "token_hash": "h1",
                    "display": "plat_1",
                    "created_at": NOW,
                },
                {
                    "id": 2,
                    "organization_id": 1,
                    "name": "reader",
                    "kind": "agent",
                    "scopes": ["org:read"],
                    "token_hash": "h2",
                    "display": "plat_2",
                    "created_at": NOW,
                },
            ],
        )


def _scopes(engine) -> list:
    import json

    return [
        scopes if isinstance(scopes, list) else json.loads(scopes)
        for (scopes,) in _rows(engine, "SELECT scopes FROM machine_tokens ORDER BY id")
    ]


def _config(engine, org_id: int) -> dict | None:
    import json

    (config,) = _rows(engine, f"SELECT config FROM organizations WHERE id = {org_id}")[0]
    return json.loads(config) if isinstance(config, str) else config


def test_feed_tables_scopes_and_tool_groups_are_renamed_and_come_back(fresh_database):
    _alembic(fresh_database, "upgrade", BEFORE)
    engine = sa.create_engine(fresh_database)
    try:
        _seed(engine)
        _alembic(fresh_database, "upgrade", AFTER)
        tables = set(sa.inspect(engine).get_table_names())
        assert {"feeds", "feed_posts", "feed_runs"} <= tables and not {"alert_feeds", "alert_posts"} & tables
        assert _rows(engine, "SELECT id, key FROM feeds") == [(5, "internships")]
        assert _rows(engine, "SELECT id, feed_id FROM feed_posts") == [(7, 5)]
        assert _rows(engine, "SELECT id, feed_id FROM feed_runs") == [(9, 5)]
        uniques = {constraint["name"] for constraint in sa.inspect(engine).get_unique_constraints("feeds")}
        assert "uq_feed_key" in uniques
        assert "ix_feed_runs_feed_id" in {i["name"] for i in sa.inspect(engine).get_indexes("feed_runs")}
        assert _scopes(engine) == [["org:read", "alerts:manage"], ["org:read"]]
        assert _config(engine, 2) == {"mcp": {"tool_groups": ["access", "alerts", "org"]}, "theme": "dark"}
        assert _config(engine, 1) is None
        columns = {column["name"] for column in sa.inspect(engine).get_columns("organizations")}
        assert {"calendar_sync_cron", "calendar_last_error", "calendar_missing_properties"} <= columns
        # The id sequence still gives a new feed its id
        with engine.begin() as connection:
            connection.execute(
                sa.text(
                    "INSERT INTO feeds (organization_id, key, kind, config, every_hours, enabled, created_at) "
                    "VALUES (1, 'hackathons', 'hackathons', '{}', 3, true, :now)"
                ),
                {"now": NOW},
            )
        [(new_id,)] = _rows(engine, "SELECT id FROM feeds WHERE key = 'hackathons'")
        assert new_id not in (None, 5)

        _alembic(fresh_database, "downgrade", BEFORE)
        engine.dispose()
        tables = set(sa.inspect(engine).get_table_names())
        assert {"alert_feeds", "alert_posts", "alert_runs"} <= tables and "feeds" not in tables
        assert _rows(engine, "SELECT id, feed_id FROM alert_posts") == [(7, 5)]
        assert "uq_alert_feed_key" in {
            constraint["name"] for constraint in sa.inspect(engine).get_unique_constraints("alert_feeds")
        }
        assert _scopes(engine) == [["org:read", "webhooks:manage"], ["org:read"]]
        assert _config(engine, 2) == {"mcp": {"tool_groups": ["access", "org"]}, "theme": "dark"}
        assert "calendar_sync_cron" not in {
            column["name"] for column in sa.inspect(engine).get_columns("organizations")
        }

        _alembic(fresh_database, "upgrade", AFTER)
        engine.dispose()
        assert _rows(engine, "SELECT key FROM feeds ORDER BY key") == [("hackathons",), ("internships",)]
    finally:
        engine.dispose()
