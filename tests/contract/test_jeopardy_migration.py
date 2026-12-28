"""The migration that gives each stored Jeopardy game an org."""

import json

import pytest
import sqlalchemy as sa

from tests.contract.migrations import alembic as _alembic

BEFORE = "a3c5e7f9b1d2"
AFTER = "c4e6a8b0d2f4"


def _game(name: str, version: int) -> dict:
    return {"game": {"name": name, "version": version}, "questions": {}}


def _seed(url: str, games_on: dict[int, bool]) -> None:
    engine = sa.create_engine(url)
    with engine.begin() as connection:
        for org_id, on in games_on.items():
            connection.execute(
                sa.text(
                    "INSERT INTO organizations (id, name, prefix, guild_id, is_active, config) "
                    "VALUES (:id, :name, :prefix, :guild, :active, :config)"
                ),
                {
                    "id": org_id,
                    "name": f"Org {org_id}",
                    "prefix": f"org{org_id}",
                    "guild": str(1000 + org_id),
                    "active": True,
                    "config": '{"modules": {"bot.games": %s}}' % ("true" if on else "false"),
                },
            )
        games = sa.table("jeopardy_game", sa.column("id"), sa.column("name"), sa.column("data", sa.JSON))
        connection.execute(
            games.insert(),
            [
                {"id": 1, "name": "Trivia", "data": _game("Trivia", 1)},
                {"id": 2, "name": "Code", "data": _game("Code", 1)},
                {"id": 3, "name": "Trivia", "data": _game("Trivia", 2)},
            ],
        )
        connection.execute(sa.text("INSERT INTO active_game (id, name) VALUES (1, 'Trivia')"))
    engine.dispose()


def _games(url: str) -> list[tuple]:
    engine = sa.create_engine(url)
    try:
        with engine.connect() as connection:
            columns = {column["name"] for column in sa.inspect(connection).get_columns("jeopardy_game")}
            org = "organization_id" if "organization_id" in columns else "NULL"
            rows = connection.execute(sa.text(f"SELECT {org}, name, data FROM jeopardy_game ORDER BY 1, 2")).all()
            found = []
            for org_id, name, data in rows:
                data = data if isinstance(data, dict) else json.loads(data)
                found.append((org_id, name, data["game"]["version"]))
            return found
    finally:
        engine.dispose()


def _active_columns(url: str) -> set[str]:
    engine = sa.create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.execute(sa.text("SELECT count(*) FROM active_game")).scalar() == 0
            return {column["name"] for column in sa.inspect(connection).get_columns("active_game")}
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("games_on", "owners"),
    [({1: False, 2: True, 3: True}, [2, 3]), ({4: False, 5: False}, [4])],
    ids=["to_each_org_with_games_on", "to_the_lowest_org_when_none_has_games_on"],
)
def test_each_game_goes_to_its_orgs_and_comes_back(fresh_database, games_on, owners):
    _alembic(fresh_database, "upgrade", BEFORE)
    _seed(fresh_database, games_on)

    _alembic(fresh_database, "upgrade", AFTER)
    # The duplicate Trivia (id 3) is dropped: the old code read the lowest id
    assert _games(fresh_database) == [(org, name, 1) for org in owners for name in ("Code", "Trivia")]
    assert {"organization_id", "guild_id", "game_data", "helper_data", "updated_at"} <= _active_columns(fresh_database)

    _alembic(fresh_database, "downgrade", BEFORE)
    assert _games(fresh_database) == [(None, "Code", 1), (None, "Trivia", 1)]
    assert _active_columns(fresh_database) == {"id", "name", "game_data", "helper_data"}
    _alembic(fresh_database, "upgrade", AFTER)
