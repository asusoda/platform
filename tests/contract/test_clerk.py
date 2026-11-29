"""Clerk session tokens: the signed-in check, the user lookup and which email is used. The Clerk SDK is a stand-in."""

from types import SimpleNamespace

import pytest

from modules.auth import clerk

# The real function, taken before the autouse stubs fixture replaces it
VERIFY = clerk.verify_clerk_token


class FakeClerk:
    def __init__(self, state, user=None, user_error=None):
        self.state, self.user, self.user_error = state, user, user_error
        self.parties: list[str] = []
        self.users = self

    def authenticate_request(self, request, options):
        self.parties = options.authorized_parties
        assert request.headers["Authorization"] == "Bearer session-token"
        return self.state

    def get(self, user_id):
        if self.user_error:
            raise self.user_error
        return self.user


def _state(signed_in=True, user_id="user_1", payload=None):
    return SimpleNamespace(is_signed_in=signed_in, reason="token-expired", user_id=user_id, payload=payload)


@pytest.fixture
def use(monkeypatch):
    def install(fake, parties=""):
        monkeypatch.setattr(clerk, "_clerk_client", fake)
        monkeypatch.setattr(clerk, "authorized_parties_env", parties)
        return fake

    return install


def test_the_primary_email_of_a_signed_in_user(use):
    user = SimpleNamespace(
        primary_email_address_id="e2",
        email_addresses=[
            {"id": "e1", "email_address": "old@asu.edu"},
            SimpleNamespace(id="e2", email_address="a@asu.edu"),
        ],
    )
    fake = use(FakeClerk(_state(), user), parties="https://thesoda.io, ,https://admin.thesoda.io")
    assert VERIFY("session-token") == ("a@asu.edu", user)
    assert fake.parties == ["https://thesoda.io", "https://admin.thesoda.io"]


def test_the_first_email_when_none_is_primary(use):
    user = SimpleNamespace(
        primary_email_address_id=None, email_addresses=[SimpleNamespace(id="e1", email_address="b@asu.edu")]
    )
    fake = use(FakeClerk(_state(user_id=None, payload={"sub": "user_9"}), user))
    assert VERIFY("session-token") == ("b@asu.edu", user)
    assert fake.parties == ["http://localhost:3000", "http://localhost:5173"]


@pytest.mark.parametrize(
    "fake",
    [
        FakeClerk(_state(signed_in=False)),
        FakeClerk(_state(user_id=None, payload=None)),
        FakeClerk(_state(), user_error=RuntimeError("Clerk answered 500")),
        FakeClerk(_state(), SimpleNamespace(primary_email_address_id=None, email_addresses=[])),
    ],
    ids=["signed-out", "no-user-id", "user-lookup-fails", "no-email"],
)
def test_no_email_without_a_signed_in_user_with_an_email(use, fake):
    use(fake)
    assert VERIFY("session-token") is None


def test_an_sdk_error_is_no_sign_in(use):
    class Broken:
        def authenticate_request(self, request, options):
            raise ValueError("bad JWKS")

    use(Broken())
    assert VERIFY("session-token") is None


def test_the_client_is_made_once(monkeypatch):
    made = []
    monkeypatch.setattr(clerk, "_clerk_client", None)
    monkeypatch.setattr(clerk, "Clerk", lambda bearer_auth: made.append(bearer_auth) or object())
    first = clerk.get_clerk_client()
    assert clerk.get_clerk_client() is first and len(made) == 1
