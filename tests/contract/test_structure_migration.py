"""The migration that renames the switches of hosting and the new sub-modules.

For every mix of the old switches, each old feature is on after the upgrade exactly when it was on before, and the
downgrade brings back the old switches.
"""

import itertools

import sqlalchemy as sa

from tests.contract.migrations import alembic as _alembic

BEFORE = "f2a4c6e8b0d1"
AFTER = "a3c5e7f9b1d2"
# The switches before this migration. A missing key is on.
OLD_FEATURES = (
    "points",
    "storefront",
    "calendar",
    "games",
    "leetcode",
    "godfather",
    "feeds",
    "uptime",
    "knowledge",
    "integrations",
    "runpod",
)
# The key that gates each old feature after the migration
NEW_KEYS = {"runpod": "hosting", "storefront": "points.store", "leetcode": "bot.leetcode", "games": "bot.games"}
# Every mix of these is tested: missing, on or off
MIXED = ("points", "storefront", "runpod", "leetcode", "games")

organizations = sa.table(
    "organizations",
    sa.column("id", sa.Integer),
    sa.column("name", sa.String),
    sa.column("prefix", sa.String),
    sa.column("guild_id", sa.String),
    sa.column("is_active", sa.Boolean),
    sa.column("config", sa.JSON),
)


def _configs() -> list[dict | None]:
    found: list[dict | None] = [None, {}, {"theme": "dark"}, {"modules": {"calendar": False, "feeds": True}}]
    for values in itertools.product((None, True, False), repeat=len(MIXED)):
        modules = {key: value for key, value in zip(MIXED, values, strict=True) if value is not None}
        found.append({"modules": modules | {"uptime": False}, "leetcode": {"channel_id": "1"}})
    return found


def _old_on(config: dict | None, feature: str) -> bool:
    return ((config or {}).get("modules") or {}).get(feature, True) is not False


def _read(url: str) -> dict[int, dict | None]:
    engine = sa.create_engine(url)
    try:
        with engine.connect() as connection:
            return dict(connection.execute(sa.select(organizations.c.id, organizations.c.config)).all())
    finally:
        engine.dispose()


def test_every_old_feature_keeps_its_switch_and_comes_back(fresh_database):
    from modules.organizations.models import Organization
    from modules.organizations.service import module_enabled

    _alembic(fresh_database, "upgrade", BEFORE)
    before = dict(enumerate(_configs(), start=1))
    engine = sa.create_engine(fresh_database)
    with engine.begin() as connection:
        connection.execute(
            organizations.insert(),
            [
                {"id": i, "name": f"Org {i}", "prefix": f"org{i}", "guild_id": str(1000 + i), "is_active": True}
                | {"config": config}
                for i, config in before.items()
            ],
        )
    engine.dispose()

    _alembic(fresh_database, "upgrade", AFTER)
    after = _read(fresh_database)
    for org_id, config in before.items():
        org = Organization(config=after[org_id])
        for feature in OLD_FEATURES:
            new = module_enabled(org, NEW_KEYS.get(feature, feature))
            if feature == "points":
                # The leaderboard and check-ins keep the points value. Points stays as it was, except when the
                # store was on with points off: points comes on for the store, with its other parts off.
                assert module_enabled(org, "points.leaderboard") == _old_on(config, "points")
                assert module_enabled(org, "points.checkins") == _old_on(config, "points")
                store_only = _old_on(config, "storefront") and not _old_on(config, "points")
                assert new == (_old_on(config, "points") or store_only), (org_id, config, after[org_id])
            else:
                assert new == _old_on(config, feature), (org_id, feature, config, after[org_id])
        modules = (after[org_id] or {})["modules"]
        assert not set(modules) & {"runpod", "storefront", "leetcode", "games"}
        assert {"bot.leetcode", "bot.games", "points.leaderboard", "points.checkins", "points.store"} <= set(modules)
        # Other config stays
        assert {key: value for key, value in (after[org_id] or {}).items() if key != "modules"} == {
            key: value for key, value in (config or {}).items() if key != "modules"
        }

    _alembic(fresh_database, "downgrade", BEFORE)
    restored = _read(fresh_database)
    for org_id, config in before.items():
        for feature in OLD_FEATURES:
            assert _old_on(restored[org_id], feature) == _old_on(config, feature), (org_id, feature, config)
        assert not set((restored[org_id] or {}).get("modules") or {}) & {"hosting", "bot.games", "points.store"}

    _alembic(fresh_database, "upgrade", AFTER)
    assert _read(fresh_database) == after
