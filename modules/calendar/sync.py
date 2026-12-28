"""Make a Google Calendar match the events read from Notion."""

# how do we know which google event belongs to which notion page? we write the notion page id into the google event,
# in a hidden field. so the next time we can find it again, even if the title and the date changed. and an event
# without that field was made by a person, we dont touch it.

from .clients import GoogleCalendarClient
from .events import CalendarEventDTO


def _notion_page_id(event: dict):
    return event.get("extendedProperties", {}).get("private", {}).get("notionPageId")


def event_links(google_calendar: GoogleCalendarClient, calendar_id: str, time_min: str) -> dict[str, str]:
    """The Google Calendar link of each event that the sync made and that ends after time_min, by Notion page id.

    Empty if Google fails.
    """
    links: dict[str, str] = {}
    events = google_calendar.get_all_events(calendar_id, time_min=time_min)
    for event in events or []:
        notion_page_id = _notion_page_id(event)
        link = event.get("htmlLink")
        if notion_page_id and link:
            links.setdefault(notion_page_id, link)
    return links


def update_google_calendar(
    google_calendar: GoogleCalendarClient, parsed_events: list[CalendarEventDTO], calendar_id: str, logger
) -> list[dict]:
    """Create or update a Google event for each Notion event, then delete duplicates and orphans.

    Only Google events with a notionPageId extended property are managed. Of several events for one
    Notion page, the first is kept. Returns one result per created or updated event, or [] when the
    Google events cannot be read.
    """
    existing = google_calendar.get_all_events(calendar_id, time_min=None)
    # None is "google didnt answer" and [] is "the calendar is empty". if we mixed them up, we would create every
    # event a second time.
    if existing is None:
        logger.error("calendar sync stopped calendar=%s: Google events not read", calendar_id)
        return []
    managed = [event for event in existing if _notion_page_id(event)]
    by_page, duplicates = _split_first_events(managed, logger)
    logger.info(
        "calendar sync calendar=%s notion_events=%s google_managed=%s duplicates=%s",
        calendar_id,
        len(parsed_events),
        len(managed),
        len(duplicates),
    )

    results = []
    for event in parsed_events:
        result = _write_event(google_calendar, calendar_id, event, by_page.get(event.notion_page_id))
        if result:
            results.append(result)

    orphans = _find_orphans(managed, parsed_events) - duplicates
    if duplicates:
        google_calendar.batch_delete_events(calendar_id, sorted(duplicates), "delete_duplicates")
    if orphans:
        google_calendar.batch_delete_events(calendar_id, sorted(orphans), "delete_orphaned")
    return results


def _split_first_events(managed: list[dict], logger) -> tuple[dict[str, dict], set[str]]:
    """The first Google event of each Notion page, and the ids of the other events of the same page."""
    by_page: dict[str, dict] = {}
    duplicates: set[str] = set()
    for event in managed:
        page_id = _notion_page_id(event)
        if page_id in by_page:
            duplicates.add(event["id"])
            logger.warning("calendar duplicate google event page=%s event=%s", page_id, event["id"])
        else:
            by_page[page_id] = event
    return by_page, duplicates


# in google but not in notion anymore -> somebody deleted or unpublished it. so it goes away here too.
def _find_orphans(managed: list[dict], parsed_events: list[CalendarEventDTO]) -> set[str]:
    """The ids of the managed Google events whose Notion page is not in parsed_events."""
    synced_pages = {event.notion_page_id for event in parsed_events}
    return {event["id"] for event in managed if event.get("id") and _notion_page_id(event) not in synced_pages}


def _write_event(
    google_calendar: GoogleCalendarClient, calendar_id: str, event: CalendarEventDTO, existing: dict | None
) -> dict | None:
    """Update the Google event of this Notion page, or create one. The result, or None if the write failed."""
    page_id = event.notion_page_id
    result = {"notion_page_id": page_id, "summary": event.summary}
    if existing:
        updated = google_calendar.update_event(calendar_id, existing["id"], event.to_gcal_format(), page_id)
        return {**result, "status": "updated", "gcal_event_id": existing["id"]} if updated else None
    created = google_calendar.create_event(calendar_id, event.to_gcal_format(), page_id)
    if not created:
        return None
    jump_url, event_id = created
    return {**result, "status": "created", "gcal_event_id": event_id, "jump_url": jump_url}
