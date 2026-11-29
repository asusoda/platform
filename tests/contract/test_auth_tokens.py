"""The token routes of /api/auth (refresh, revoke, validate, app tokens, logout), the OAuth callback refusals, and the
session and header paths of the route decorators."""

import datetime

import pytest

from core.db import db_connect
from modules.auth.models import RefreshToken
from modules.auth.tokens import token_manager
from tests.contract.conftest import MEMBER_EMAIL, OFFICER_DISCORD_ID
from tests.fakes.http import FakeResponse

SUPERADMIN_ID = "900000000000000009"


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def pair(app):
    """A fresh access and refresh token of the officer."""
    return token_manager.generate_token_pair(username="officer", discord_id=OFFICER_DISCORD_ID)


def expired_token() -> str:
    return token_manager.generate_token(username="officer", discord_id=OFFICER_DISCORD_ID, exp_minutes=-5)


def test_refresh_gives_a_new_access_token(client, pair):
    _, refresh = pair
    response = client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert response.status_code == 200
    body = response.get_json()
    assert body["token_type"] == "Bearer" and body["expires_in"] == 1800
    assert token_manager.retrieve_discord_id(body["access_token"]) == OFFICER_DISCORD_ID


@pytest.mark.parametrize("body", [None, {}, {"token": "x"}])
def test_refresh_without_a_refresh_token_is_a_bad_request(client, body):
    response = client.post("/api/auth/refresh", json=body) if body is not None else client.post("/api/auth/refresh")
    assert response.status_code == 400
    assert response.get_json() == {"error": "Refresh token required"}


def test_an_unknown_or_expired_refresh_token_is_refused(client, pair):
    _, refresh = pair
    assert client.post("/api/auth/refresh", json={"refresh_token": "nope"}).status_code == 401

    db = db_connect.SessionLocal()
    try:
        row = db.query(RefreshToken).filter_by(token=token_manager._hash_token(refresh)).one()
        row.expires_at = datetime.datetime(2020, 1, 1)
        db.commit()
    finally:
        db.close()
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 401
    db = db_connect.SessionLocal()
    try:
        assert db.query(RefreshToken).filter_by(token=token_manager._hash_token(refresh)).first() is None
    finally:
        db.close()


def test_revoke_ends_the_refresh_and_the_access_token(client, pair):
    access, refresh = pair
    headers = _bearer(access)
    assert client.post("/api/auth/revoke", headers=headers).status_code == 400
    assert client.post("/api/auth/revoke", json={"refresh_token": "nope"}, headers=headers).status_code == 400

    response = client.post("/api/auth/revoke", json={"refresh_token": refresh}, headers=headers)
    assert response.status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 401
    assert client.get("/api/auth/validateToken", headers=headers).status_code == 401
    # A fresh process reads the revocation from the database, not from the in-memory list
    token_manager.blacklist.discard(access)
    assert client.get("/api/auth/validateToken", headers=headers).status_code == 401


def test_validate_token_says_valid_expired_or_invalid(client, pair):
    access, _ = pair
    assert client.get("/api/auth/validateToken").status_code == 401
    assert client.get("/api/auth/validateToken", headers=_bearer(access)).get_json() == {
        "status": "success",
        "valid": True,
        "expired": False,
    }
    assert client.get("/api/auth/validateToken", headers=_bearer("not-a-jwt")).status_code == 401
    # An expired token fails the signature check, so it is not valid either
    assert client.get("/api/auth/validateToken", headers=_bearer(expired_token())).status_code == 401


def test_valid_token_and_name_need_a_good_token(client, pair):
    access, _ = pair
    assert client.get("/api/auth/validToken", headers=_bearer(access)).get_json()["valid"] is True
    assert client.get("/api/auth/name", headers=_bearer(access)).get_json() == {"name": "officer"}
    assert client.get("/api/auth/name").status_code == 401
    assert client.get("/api/auth/name", headers=_bearer("not-a-jwt")).get_json() == {"message": "Token is invalid!"}


def test_app_tokens_are_issued_listed_and_revoked(client, pair):
    access, _ = pair
    headers = _bearer(access)
    assert client.get("/api/auth/appToken", headers=headers).status_code == 400

    app_token = client.get("/api/auth/appToken?appname=sheets", headers=headers).get_json()["app_token"]
    assert token_manager.is_token_valid(app_token)
    listed = client.get("/api/auth/appTokens", headers=headers).get_json()
    mine = next(t for t in listed if t["app_name"] == "sheets")
    assert mine["expires_at"] and mine["created_at"]

    other = token_manager.generate_token(username="other", discord_id="900000000000000077")
    foreign = client.delete(f"/api/auth/appTokens/{mine['id']}", headers=_bearer(other))
    assert foreign.status_code == 404
    missing = client.delete("/api/auth/appTokens/999999", headers=headers)
    assert missing.status_code == 404
    revoked = client.delete(f"/api/auth/appTokens/{mine['id']}", headers=headers)
    assert revoked.status_code == 200
    assert not token_manager.is_token_valid(app_token)
    assert all(t["id"] != mine["id"] for t in client.get("/api/auth/appTokens", headers=headers).get_json())


def test_logout_revokes_and_clears_the_session(client, pair):
    access, refresh = pair
    assert client.post("/api/auth/logout").status_code == 200
    with client.session_transaction() as session:
        session["token"] = "left-over"
    response = client.post("/api/auth/logout", json={"refresh_token": refresh}, headers=_bearer(access))
    assert response.get_json() == {"message": "Logged out successfully"}
    with client.session_transaction() as session:
        assert "token" not in session
    assert not token_manager.is_token_valid(access)
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 401


def test_an_expired_login_code_is_refused(client, monkeypatch):
    from modules.auth import api as auth_api

    code = auth_api._issue_login_code("access", "refresh")
    monkeypatch.setattr(auth_api.time, "monotonic", lambda: 10**12)
    assert client.post("/api/auth/exchange", json={"code": code}).status_code == 400
    assert client.post("/api/auth/exchange", data="not json").status_code == 400


class NotReady:
    def is_ready(self):
        return False


class Directory:
    """Answers for the officer; officer_guilds and get_display_name follow the test's settings."""

    def __init__(self, guilds=(1001,), unavailable=False, name="officer"):
        self.guilds, self.unavailable, self.name = list(guilds), unavailable, name

    def is_ready(self):
        return True

    def officer_guilds(self, user_id, org_roles):
        from core.integrations.discord import DiscordUnavailable

        if self.unavailable:
            raise DiscordUnavailable("Discord answered 503")
        return self.guilds

    def get_display_name(self, guild_id, user_id):
        from core.integrations.discord import DiscordUnavailable

        if self.name is None:
            raise DiscordUnavailable("Discord answered 503")
        return self.name


@pytest.fixture
def discord_answers(app, monkeypatch):
    """Sets what Discord's token and user endpoints answer. Returns a setter for the directory and the token body."""
    import modules.auth.api as auth_api

    state = {"token": {"access_token": "discord-token"}, "user": {"id": OFFICER_DISCORD_ID, "global_name": "Off"}}
    monkeypatch.setattr(auth_api.requests, "post", lambda *a, **k: FakeResponse(state["token"]))
    monkeypatch.setattr(auth_api.requests, "get", lambda *a, **k: FakeResponse(state["user"]))

    def use(directory, **changes):
        monkeypatch.setattr(app, "discord_directory", directory)
        state.update(changes)

    return use


def _callback(client):
    """Start a login, then return from Discord with its state."""
    from urllib.parse import parse_qs, urlparse

    state = parse_qs(urlparse(client.get("/api/auth/login").headers["Location"]).query)["state"][0]
    return client.get(f"/api/auth/callback?code=abc&state={state}")


def test_callback_refusals(client, discord_answers):
    discord_answers(NotReady())
    assert client.get("/api/auth/callback?code=abc").status_code == 503

    discord_answers(Directory())
    assert client.get("/api/auth/callback").status_code == 400

    discord_answers(Directory(), token={"error": "invalid_grant"})
    assert _callback(client).status_code == 400


def test_callback_without_officer_guilds_is_unauthorized(client, discord_answers):
    discord_answers(Directory(guilds=()))
    response = _callback(client)
    assert response.status_code == 302 and "error=Unauthorized" in response.headers["Location"]


def test_callback_while_discord_is_down(client, discord_answers):
    discord_answers(Directory(unavailable=True))
    assert _callback(client).status_code == 503


def test_callback_falls_back_to_the_discord_name(client, discord_answers):
    discord_answers(Directory(name=None))
    response = _callback(client)
    assert "code=" in response.headers["Location"]
    with client.session_transaction() as session:
        assert session["user"]["username"] == "Off"


def test_a_session_token_signs_an_officer_in(client, pair):
    access, _ = pair
    with client.session_transaction() as session:
        session["token"] = access
    assert client.get("/api/points/soda/users").status_code == 200


@pytest.mark.parametrize(
    ("token", "message"),
    [("not-a-jwt", "Session token is invalid!"), (None, "Session token is invalid!")],
)
def test_a_bad_session_token_is_dropped(client, token, message):
    with client.session_transaction() as session:
        session["token"] = token or expired_token()
    response = client.get("/api/points/soda/users")
    assert response.status_code == 401 and response.get_json() == {"message": message}
    with client.session_transaction() as session:
        assert "token" not in session


def test_a_revoked_header_token_is_refused(client, pair):
    access, _ = pair
    token_manager.delete_token(access)
    response = client.get("/api/points/soda/users", headers=_bearer(access))
    assert response.status_code == 401 and response.get_json() == {"message": "Token is invalid!"}


@pytest.fixture
def superadmin(app, monkeypatch):
    from core.config import config
    from modules.auth import access

    access.clear_cache()
    monkeypatch.setattr(config, "SUPERADMIN_USER_ID", SUPERADMIN_ID)
    yield
    access.clear_cache()


def test_superadmin_routes_with_a_session_token(client, superadmin):
    with client.session_transaction() as session:
        session["token"] = token_manager.generate_token(username="admin", discord_id=SUPERADMIN_ID)
        session["user"] = {"discord_id": SUPERADMIN_ID}
    assert client.get("/api/superadmin/orgs").status_code == 200

    with client.session_transaction() as session:
        session["token"] = token_manager.generate_token(username="officer", discord_id=OFFICER_DISCORD_ID)
        session["user"] = {"discord_id": OFFICER_DISCORD_ID}
    assert client.get("/api/superadmin/orgs").get_json() == {"message": "Superadmin access required!"}

    with client.session_transaction() as session:
        session["token"] = "not-a-jwt"
    assert client.get("/api/superadmin/orgs").status_code == 401


def test_superadmin_routes_refuse_bad_headers(client, superadmin):
    assert client.get("/api/superadmin/orgs", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/api/superadmin/orgs").status_code == 401
    no_id = token_manager.generate_token(username="officer")
    response = client.get("/api/superadmin/orgs", headers=_bearer(no_id))
    assert response.get_json() == {"message": "Token missing user identification!"}
    admin = token_manager.generate_token(username="admin", discord_id=SUPERADMIN_ID)
    assert client.get("/api/superadmin/orgs", headers=_bearer(admin)).status_code == 200


def test_store_reads_with_a_platform_token(client, pair, monkeypatch):
    """The member store routes take a platform token in the header or the session when Clerk refuses it."""
    from modules.auth import clerk

    monkeypatch.setattr(clerk, "verify_clerk_token", lambda token: None)
    access, _ = pair
    path = f"/api/storefront/soda/wallet/{MEMBER_EMAIL}"
    # The platform token's username is not the member's email, so the route refuses it as another user's wallet
    assert client.get(path, headers=_bearer(access)).status_code == 403
    assert client.get(path, headers=_bearer("not-a-jwt")).status_code == 401
    assert client.get(path).status_code == 401
    with client.session_transaction() as session:
        session["token"] = access
    assert client.get(path).status_code == 403
