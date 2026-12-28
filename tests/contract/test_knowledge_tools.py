"""The knowledge tools that the route tests do not reach: crawl schedule, crawl now, settings, reindex, re-embed,
runs and the shared sub-modules."""

import functools
import uuid

import pytest

from core.db import db_connect
from tests.contract.test_knowledge_crawl import _issue


def _tool(client, headers, name, /, **arguments):
    response = client.post(f"/api/tools/{name}", json=arguments, headers=headers)
    assert response.status_code == 200, (name, response.get_json())
    return response.get_json()["result"]


@pytest.fixture
def call(client, restore_soda_config, clear_tool_rates):
    return functools.partial(_tool, client, _issue("soda", "knowledge:read", "knowledge:write"))


def client_post(call, name, /, **arguments):
    """The raw response of a tool call, for a refusal."""
    client, headers = call.args
    return client.post(f"/api/tools/{name}", json=arguments, headers=headers)


def _queued() -> list[tuple[str, dict]]:
    from sqlalchemy import text

    with db_connect.engine.connect() as connection:
        rows = connection.execute(text("SELECT task_name, args FROM procrastinate_jobs ORDER BY id")).all()
    return [(str(name), dict(args)) for name, args in rows]


def test_a_crawl_is_scheduled_and_started_now(call):
    key = "tool-crawl-" + uuid.uuid4().hex[:8]
    scheduled = call("knowledge.set_crawl", key=key, url="https://example.edu/hours", category="pages")
    assert scheduled["key"] == key
    assert call("knowledge.crawl_now", key=key, force=True) == {"queued": key}
    name, args = _queued()[-1]
    assert name == "knowledge.crawl_source" and args["key"] == key and args["force"] is True
    assert len(call("knowledge.runs", limit=1)["runs"]) <= 1
    assert all(run["error"] for run in call("knowledge.runs", failed=True)["runs"])


def test_settings_change_and_go_back_to_the_default(call):
    current = call("knowledge.settings")
    assert current["defaults"]["mode"] == "hybrid"
    changed = call("knowledge.update_settings", settings={"top_k": 3})["settings"]
    assert changed["top_k"] == 3
    reset = call("knowledge.update_settings", settings={"top_k": None})["settings"]
    assert reset["top_k"] == current["defaults"]["top_k"]


def test_reindex_and_reembed_queue_their_jobs(call):
    preview = call("knowledge.reindex")
    assert preview["confirm_required"] is True and _queued() == []
    assert call("knowledge.reindex", confirm=True) == {"queued": True}
    assert _queued()[-1][0] == "knowledge.reindex"

    status = call("knowledge.embeddings")
    assert status["model"] is None and status["passages"] == sum(model["passages"] for model in status["models"])
    response = client_post(call, "knowledge.reembed", confirm=True)
    assert response.status_code == 400 and response.get_json() == {"error": "Set an embedding service first"}


def test_the_shared_submodules_are_listed_and_synced(call, clean_submodules, monkeypatch):
    from modules.knowledge import crawl

    started = []
    monkeypatch.setattr(crawl, "start_crawl_due", lambda: started.append(True))
    listed = call("knowledge.submodules")["submodules"]
    assert "asu" in [entry["name"] for entry in listed]
    counts = call("knowledge.sync_submodule", name="asu")
    assert counts["subscribed"] is True and counts["added"] > 0
    assert started
