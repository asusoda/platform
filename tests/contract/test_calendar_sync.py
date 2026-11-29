"""The sync keeps the Google events of current Notion pages and copies Notion dates as Google reads them."""

import logging
from typing import Any, cast

import pytest
from sentry_sdk import start_transaction

from modules.calendar.clients import GoogleCalendarClient
from modules.calendar.events import CalendarEventDTO
from modules.calendar.sync import update_google_calendar


def _page(page_id, date):
    return {"id": page_id, "properties": {"Name": {"title": [{"plain_text": page_id}]}, "Date": {"date": date}}}


def _managed(page_id):
    return {"id": f"evt-{page_id}", "extendedProperties": {"private": {"notionPageId": page_id}}}


class FakeGcal:
    def __init__(self, events):
        self.events = events
        self.deleted = []
        self.created = []

    def get_all_events(self, calendar_id, time_min=None, parent_transaction=None):
        return self.events

    def update_event(self, calendar_id, gcal_event_id, event_data, notion_page_id, parent_transaction=None):
        return {"id": gcal_event_id}

    def create_event(self, calendar_id, event_data, notion_page_id, parent_transaction=None):
        self.created.append(notion_page_id)
        return f"https://calendar.google.com/event?{notion_page_id}", f"evt-{notion_page_id}"

    def batch_delete_events(self, calendar_id, event_ids, op, parent_transaction=None):
        self.deleted.extend(event_ids)
        return len(event_ids), 0


def _event(page_id, date) -> CalendarEventDTO:
    event = CalendarEventDTO.from_notion(_page(page_id, date))
    assert event is not None
    return event


def _dto(page_id):
    return _event(page_id, {"start": "2026-10-20", "end": None})


def test_sync_deletes_only_events_of_pages_that_are_gone():
    gcal = FakeGcal([_managed("kept"), _managed("gone"), _managed("kept") | {"id": "evt-kept-copy"}])

    results = update_google_calendar(
        cast(GoogleCalendarClient, gcal),
        [_dto("kept"), _dto("new")],
        "cal-1",
        start_transaction(op="test"),
        logging.getLogger(),
    )

    assert sorted(gcal.deleted) == ["evt-gone", "evt-kept-copy"]
    created = next(result for result in results if result["status"] == "created")
    assert created["gcal_event_id"] == "evt-new"
    assert created["jump_url"] == "https://calendar.google.com/event?new"


def test_a_time_with_no_offset_is_in_the_notion_time_zone():
    event = _event("p", {"start": "2026-10-20T18:00:00.000", "end": None, "time_zone": "America/New_York"})

    assert event.start == {"dateTime": "2026-10-20T18:00:00", "timeZone": "America/New_York"}
    assert event.end["timeZone"] == "America/New_York"


def test_an_all_day_range_includes_its_last_day():
    event = _event("p", {"start": "2026-10-17", "end": "2026-10-19"})

    assert event.start == {"date": "2026-10-17"}
    assert event.end == {"date": "2026-10-20"}


class FakeDataSources:
    def __init__(self, properties):
        self.properties = properties

    def retrieve(self, data_source_id):
        return {"id": data_source_id, "properties": self.properties}


def test_missing_properties_names_each_missing_or_wrong_type():
    from types import SimpleNamespace

    from modules.calendar.clients import NotionCalendarClient

    client = NotionCalendarClient(logging.getLogger(), token="secret-x")
    properties = {"Name": {"type": "title"}, "Published": {"type": "checkbox"}, "Location": {"type": "rich_text"}}
    client.notion = cast(Any, SimpleNamespace(data_sources=FakeDataSources(properties)))
    missing = client.missing_properties("db-1") or []
    assert [(p.label(), p.required) for p in missing] == [
        ("Date (date)", True),
        ("Location (select)", False),
        ("Description (rich text)", False),
        ("gcal_id (rich text)", False),
    ]


def _org(**values):
    from modules.organizations.models import Organization

    return Organization(name="Club", prefix="club", guild_id="9", **values)


def test_an_org_is_due_once_its_schedule_fires_after_the_last_try(monkeypatch):
    import datetime

    from core.config import config
    from modules.calendar import service

    monkeypatch.setattr(config, "TIMEZONE", "America/Phoenix")
    monkeypatch.delenv("CALENDAR_SYNC_CRON", raising=False)
    # 06:00 in Phoenix is 13:00 UTC
    before, after = datetime.datetime(2026, 11, 29, 12, 50), datetime.datetime(2026, 11, 29, 13, 5)
    org = _org(calendar_last_attempt_at=datetime.datetime(2026, 11, 28, 13, 1))
    assert service.is_due(org, before) is False
    assert service.is_due(org, after) is True
    org.calendar_last_attempt_at = datetime.datetime(2026, 11, 29, 13, 1)
    assert service.is_due(org, after) is False
    assert service.is_due(_org(), before) is True
    hourly = _org(calendar_sync_cron="0 * * * *", calendar_last_attempt_at=datetime.datetime(2026, 11, 29, 12, 1))
    assert service.is_due(hourly, before) is False and service.is_due(hourly, after) is True
    monkeypatch.setenv("CALENDAR_SYNC_CRON", "30 13 * * *")
    assert service.is_due(org, datetime.datetime(2026, 11, 29, 20, 31)) is True


def test_sync_due_picks_only_configured_orgs_that_are_due(app, monkeypatch):
    import datetime

    from core.db import db_connect
    from core.integrations import registry
    from modules.calendar import service
    from modules.organizations.models import Organization

    connected = {"notion": True, "google": True}
    monkeypatch.setattr(registry, "connected", lambda db, org_id, key: connected[key])
    db = db_connect.SessionLocal()
    try:
        soda = db.query(Organization).filter_by(prefix="soda").one()
        soda.calendar_sync_enabled = True
        db.commit()
        now = datetime.datetime(2026, 11, 29, 14)
        assert [o.prefix for o in service.due_organizations(db, now)] == ["soda"]
        soda.calendar_last_attempt_at = now
        assert service.due_organizations(db, now) == []
        soda.calendar_last_attempt_at = None
        connected["google"] = False
        assert service.due_organizations(db, now) == []
        connected["google"] = True
        soda.calendar_sync_enabled = False
        db.flush()
        assert service.due_organizations(db, now) == []
    finally:
        db.rollback()
        soda = db.query(Organization).filter_by(prefix="soda").one()
        soda.calendar_sync_enabled = False
        soda.calendar_last_attempt_at = None
        db.commit()
        db.close()


def test_settings_check_the_schedule_and_the_first_database_turns_sync_on(app):
    from core.db import db_connect
    from modules.calendar import service
    from modules.organizations.models import Organization

    db = db_connect.SessionLocal()
    try:
        org = db.query(Organization).filter_by(prefix="ais").one()
        assert org.notion_database_id is None and not org.calendar_sync_enabled
        saved = service.save_calendar_settings(db, org, {"notion_database_id": "db-ais", "sync_cron": "0 */6 * * *"})
        assert saved["calendar_sync_enabled"] is True and saved["sync_cron"] == "0 */6 * * *"
        assert saved["default_sync_cron"] == service.default_sync_cron() and saved["missing_properties"] == []
        assert service.save_calendar_settings(db, org, {"sync_cron": ""})["sync_cron"] is None
        with pytest.raises(service.CalendarError):
            service.save_calendar_settings(db, org, {"sync_cron": "every day"})
    finally:
        db.rollback()
        org = db.query(Organization).filter_by(prefix="ais").one()
        org.notion_database_id = None
        org.calendar_sync_enabled = False
        org.calendar_sync_cron = None
        db.commit()
        db.close()


def test_a_failed_sync_shows_on_activity_with_the_missing_properties(client, officer_headers, sent, monkeypatch):
    from core import events
    from core.db import db_connect
    from modules.calendar import service
    from modules.organizations.models import Organization

    class Notion:
        def missing_properties(self, data_source_id):
            from modules.calendar.events import PROPERTIES

            return [p for p in PROPERTIES if p.name == "Date"]

    monkeypatch.setattr(service.get_service(), "notion_for", lambda db, org: Notion())
    db = db_connect.SessionLocal()
    org = db.query(Organization).filter_by(prefix="soda").one()
    org.calendar_sync_enabled = True
    db.commit()
    try:
        result = service.get_service().sync_organization_notion_to_google(int(org.id))
        assert result == {"status": "error", "message": "The Notion database is missing Date (date)"}
        sent.wait()
        settings = client.get(f"/api/organizations/{org.id}/calendar", headers=officer_headers).get_json()
        assert settings["last_error"] == result["message"] and settings["missing_properties"] == ["Date (date)"]
        notices = client.get("/api/dashboard/soda/notifications", headers=officer_headers).get_json()["notifications"]
        problem = next(n for n in notices if n["module"] == "calendar" and n["kind"] == "problem")
        assert "Date (date)" in problem["message"] and problem["link"] == "calendar"
        event = next(n for n in notices if n["module"] == "calendar" and n["kind"] == "event")
        assert event["subject"] == "Calendar sync failed" and "Date (date)" in event["message"]
    finally:
        db.rollback()
        org = db.query(Organization).filter_by(prefix="soda").one()
        org.calendar_sync_enabled = False
        org.calendar_last_error = None
        org.calendar_missing_properties = None
        org.calendar_last_attempt_at = None
        db.query(events.Notification).delete()
        db.commit()
        db.close()
