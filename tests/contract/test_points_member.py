"""The member and public routes of points: the leaderboard's token check, member login and the member profile."""

import pytest

from modules.auth.tokens import token_manager
from tests.contract.conftest import MEMBER_EMAIL, OFFICER_DISCORD_ID


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_the_leaderboard_shows_emails_only_to_a_platform_token(client, officer_headers):
    public = client.get("/api/points/soda/leaderboard").get_json()
    officer = client.get("/api/points/soda/leaderboard", headers=officer_headers).get_json()
    assert MEMBER_EMAIL not in str(public)
    assert MEMBER_EMAIL in str(officer)


def test_the_leaderboard_refuses_a_bad_token(client):
    expired = token_manager.generate_token(username="officer", discord_id=OFFICER_DISCORD_ID, exp_minutes=-5)
    response = client.get("/api/points/soda/leaderboard", headers=_bearer(expired))
    assert response.status_code == 403 and response.get_json() == {"message": "Token is expired!"}
    response = client.get("/api/points/soda/leaderboard", headers=_bearer("not-a-jwt"))
    assert response.status_code == 401 and response.get_json() == {"message": "Token is invalid!"}


def test_a_leaderboard_error_is_a_400(client, monkeypatch):
    from modules.points.submodules.leaderboard import service

    def broken(db, organization, show_email):
        raise RuntimeError("the query failed")

    monkeypatch.setattr(service, "officer_leaderboard", broken)
    response = client.get("/api/points/soda/leaderboard")
    assert response.status_code == 400 and "leaderboard" in response.get_json()["error"]


def test_the_points_index_answers(client):
    assert client.get("/api/points/").get_json() == {"message": "Points"}


@pytest.fixture
def member_body():
    return {"name": "Alice", "email": MEMBER_EMAIL, "asu_id": "1200000001"}


def test_member_login_refusals(client, clerk_headers, member_body, monkeypatch):
    from modules.auth import clerk

    assert client.post("/api/points/soda/member_login", json={}, headers=clerk_headers).status_code == 400
    response = client.post("/api/points/nope/member_login", json=member_body, headers=clerk_headers)
    assert response.status_code == 404

    def broken(token):
        raise RuntimeError("Clerk is down")

    # When Clerk cannot check the token, the email is not verified: refused in both modes
    monkeypatch.setattr(clerk, "verify_clerk_token", broken)
    assert client.post("/api/points/soda/member_login", json=member_body, headers=clerk_headers).status_code == 403


def test_member_login_reports_a_service_error(client, clerk_headers, member_body, monkeypatch):
    from modules.points import service

    def refuse(db, organization, data, discord_id):
        raise service.PointsError("ASU ID does not match", 409)

    monkeypatch.setattr(service, "member_login", refuse)
    response = client.post("/api/points/soda/member_login", json=member_body, headers=clerk_headers)
    assert response.status_code == 409 and response.get_json() == {"error": "ASU ID does not match"}

    def crash(db, organization, data, discord_id):
        raise RuntimeError("database gone")

    monkeypatch.setattr(service, "member_login", crash)
    response = client.post("/api/points/soda/member_login", json=member_body, headers=clerk_headers)
    assert response.status_code == 500


def test_member_profile_from_the_store_login(client, clerk_headers, member_body):
    assert client.post("/api/points/soda/member_login", json=member_body, headers=clerk_headers).status_code == 200
    profile = client.get("/api/points/soda/member_profile")
    assert profile.status_code == 200
    assert client.get("/api/points/nope/member_profile").status_code == 404


def test_member_profile_reports_errors(member_client, monkeypatch):
    from modules.points import service

    def refuse(*args):
        raise service.PointsError("Not a member", 403)

    monkeypatch.setattr(service, "member_profile", refuse)
    assert member_client.get("/api/points/soda/member_profile").status_code == 403

    def crash(*args):
        raise RuntimeError("database gone")

    monkeypatch.setattr(service, "member_profile", crash)
    assert member_client.get("/api/points/soda/member_profile").status_code == 500
