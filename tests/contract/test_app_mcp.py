"""An app's own MCP server through Platform: an existing pod adopted, its address, and the proxied calls."""

import pytest

from hosting import app_mcp, base

from .test_hosting_apps import MANIFEST, FakeRunPod, _issue, _name


@pytest.fixture
def fake(monkeypatch):
    client = FakeRunPod()
    monkeypatch.setattr(base, "client_for", lambda db, org_id, provider="runpod": client)
    return client


@pytest.fixture
def manager(app):
    return _issue("ais", "apps:read", "apps:manage")


WITH_MCP = MANIFEST | {"mcp": {"port": 6006, "path": "/mcp", "token_secret": "app_tracing_key"}}


def test_an_app_adopts_a_pod_and_its_mcp_address_is_the_pod_proxy(client, manager, fake):
    name = _name()
    body = {"manifest": WITH_MCP, "pod_id": "8pgxxcyb1slrc6"}
    response = client.put(f"/api/apps/{name}", json=body, headers=manager)
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["pod_id"] == "8pgxxcyb1slrc6"

    from core.db import db_connect
    from hosting.base import find

    db = db_connect.SessionLocal()
    try:
        org_id = _find_org(db)
        assert app_mcp.endpoint(find(db, org_id, name)) == "https://8pgxxcyb1slrc6-6006.proxy.runpod.net/mcp"
    finally:
        db.close()


def _find_org(db):
    from modules.organizations.models import Organization

    return db.query(Organization.id).filter_by(prefix="ais").scalar()


def test_a_bad_pod_id_is_refused(client, manager, fake):
    response = client.put(f"/api/apps/{_name()}", json={"manifest": MANIFEST, "pod_id": "../x"}, headers=manager)
    assert response.status_code == 400


def test_an_app_without_mcp_says_so(client, manager, fake):
    name = _name()
    client.put(f"/api/apps/{name}", json={"manifest": MANIFEST}, headers=manager)
    response = client.post("/api/tools/hosting.mcp_tools", json={"name": name}, headers=manager)
    assert response.status_code == 404 and "mcp" in response.get_json()["error"]


def test_tools_are_listed_and_called_with_the_app_token(client, manager, fake, monkeypatch):
    name = _name()
    client.put(f"/api/apps/{name}", json={"manifest": WITH_MCP, "pod_id": "8pgxxcyb1slrc6"}, headers=manager)
    from core import secrets

    monkeypatch.setattr(secrets, "get_secret", lambda db, org_id, key: "px-key" if key == "app_tracing_key" else None)
    monkeypatch.setattr(app_mcp.net, "check_public", lambda url: None)
    seen = {}

    async def session(url, token, work):
        seen.update(url=url, token=token)

        class Listed:
            tools = [type("T", (), {"name": "list_projects", "description": "Projects", "input_schema": {}})()]

        class Called:
            content = [type("C", (), {"text": "default"})()]
            structured_content = None
            is_error = False

        class Session:
            async def list_tools(self):
                return Listed()

            async def call_tool(self, tool, arguments):
                seen.update(tool=tool, arguments=arguments)
                return Called()

        return await work(Session())

    monkeypatch.setattr(app_mcp, "_session", session)
    listed = client.post("/api/tools/hosting.mcp_tools", json={"name": name}, headers=manager).get_json()
    assert listed["result"]["tools"][0]["name"] == "list_projects"
    called = client.post(
        "/api/tools/hosting.mcp_call", json={"name": name, "tool": "list_projects", "arguments": {}}, headers=manager
    ).get_json()
    assert called["result"] == {"text": "default", "structured": None, "is_error": False}
    assert seen == {
        "url": "https://8pgxxcyb1slrc6-6006.proxy.runpod.net/mcp",
        "token": "px-key",
        "tool": "list_projects",
        "arguments": {},
    }


@pytest.mark.parametrize("mcp", [{}, {"url": "http://x.test/mcp"}, {"port": 0}, {"port": 1, "extra": 1}])
def test_bad_mcp_manifests_are_refused(client, manager, mcp):
    response = client.put(f"/api/apps/{_name()}", json={"manifest": MANIFEST | {"mcp": mcp}}, headers=manager)
    assert response.status_code == 400


def _mcp_tools(client, manager, name):
    return client.post("/api/tools/hosting.mcp_tools", json={"name": name}, headers=manager)


def test_an_app_not_on_a_pod_needs_an_mcp_url(client, manager, fake):
    name = _name()
    manifest = MANIFEST | {"mcp": {"port": 6006}}
    assert client.put(f"/api/apps/{name}", json={"manifest": manifest}, headers=manager).status_code == 200
    response = _mcp_tools(client, manager, name)
    assert response.status_code == 409 and "mcp.url" in response.get_json()["error"]


def test_the_mcp_url_must_be_public_and_the_token_set(client, manager, fake, monkeypatch):
    from core import net, secrets

    name = _name()
    client.put(f"/api/apps/{name}", json={"manifest": WITH_MCP, "pod_id": "8pgxxcyb1slrc6"}, headers=manager)

    def private(url):
        raise net.NotPublic(f"{url} is not a public address")

    monkeypatch.setattr(app_mcp.net, "check_public", private)
    response = _mcp_tools(client, manager, name)
    assert response.status_code == 400 and "not a public address" in response.get_json()["error"]

    monkeypatch.setattr(app_mcp.net, "check_public", lambda url: None)
    monkeypatch.setattr(secrets, "get_secret", lambda db, org_id, key: None)
    response = _mcp_tools(client, manager, name)
    assert response.status_code == 503 and "app_tracing_key" in response.get_json()["error"]


@pytest.mark.parametrize(
    ("error", "status", "message"),
    [
        (TimeoutError(), 504, "did not answer within"),
        (ExceptionGroup("task group", [ConnectionError("refused")]), 502, "failed: refused"),
        (RuntimeError(), 502, "failed: RuntimeError"),
    ],
)
def test_a_failing_mcp_server_is_reported(client, manager, fake, monkeypatch, error, status, message):
    from core import secrets

    name = _name()
    client.put(f"/api/apps/{name}", json={"manifest": WITH_MCP, "pod_id": "8pgxxcyb1slrc6"}, headers=manager)
    monkeypatch.setattr(app_mcp.net, "check_public", lambda url: None)
    monkeypatch.setattr(secrets, "get_secret", lambda db, org_id, key: "px-key")

    async def session(url, token, work):
        raise error

    monkeypatch.setattr(app_mcp, "_session", session)
    response = _mcp_tools(client, manager, name)
    assert response.status_code == status and message in response.get_json()["error"]


def test_a_long_tool_result_is_cut(client, manager, fake, monkeypatch):
    from core import secrets

    name = _name()
    client.put(f"/api/apps/{name}", json={"manifest": WITH_MCP, "pod_id": "8pgxxcyb1slrc6"}, headers=manager)
    monkeypatch.setattr(app_mcp.net, "check_public", lambda url: None)
    monkeypatch.setattr(secrets, "get_secret", lambda db, org_id, key: "px-key")

    class Block:
        text = None

        def model_dump(self, mode):
            return {"type": "image", "size": 3}

    class Called:
        content = [type("C", (), {"text": "x" * app_mcp.MAX_RESULT_CHARS})(), Block()]
        structured_content = {"rows": 1}
        is_error = True

    class Session:
        async def call_tool(self, tool, arguments):
            return Called()

    async def session(url, token, work):
        return await work(Session())

    monkeypatch.setattr(app_mcp, "_session", session)
    body = {"name": name, "tool": "dump"}
    result = client.post("/api/tools/hosting.mcp_call", json=body, headers=manager).get_json()["result"]
    assert result["text"].endswith("\n[result cut]") and len(result["text"]) == app_mcp.MAX_RESULT_CHARS + 13
    assert result["structured"] == {"rows": 1} and result["is_error"] is True
