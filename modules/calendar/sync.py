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
    by_page, duplicates = _first_event_of_each_page(managed, logger)
    logger.info(
        "calendar sync calendar=%s notion_events=%s google_managed=%s duplicates=%s",
        calendar_id,
        len(parsed_events),
        len(managed),
        len(duplicates),
    )

    results = [
        result
        for result in (_write_event(google_calendar, event, by_page, calendar_id) for event in parsed_events)
        if result
    ]

    synced_pages = {event.notion_page_id for event in parsed_events}
    # in google but not in notion anymore -> somebody deleted or unpublished it. so it goes away here too.
    orphans = {
        managed_event["id"]
        for managed_event in managed
        if managed_event.get("id") and _notion_page_id(managed_event) not in synced_pages
    } - duplicates
    if duplicates:
        google_calendar.batch_delete_events(calendar_id, sorted(duplicates), "delete_duplicates")
    if orphans:
        google_calendar.batch_delete_events(calendar_id, sorted(orphans), "delete_orphaned")
    return results


def _first_event_of_each_page(managed: list[dict], logger) -> tuple[dict[str, dict], set[str]]:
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


def _write_event(
    google_calendar: GoogleCalendarClient,
    event_dto: CalendarEventDTO,
    gcal_events_by_notion_id: dict[str, dict],
    calendar_id: str,
) -> dict | None:
    """Update the Google event of this Notion page, or create one. The result, or None if the write failed."""
    notion_page_id = event_dto.notion_page_id
    existing_gcal_event = gcal_events_by_notion_id.get(notion_page_id)

    event_data = event_dto.to_gcal_format()

    if existing_gcal_event:
        gcal_event_id = existing_gcal_event["id"]
        result = google_calendar.update_event(calendar_id, gcal_event_id, event_data, notion_page_id)
        if result:
            return {
                "notion_page_id": notion_page_id,
                "gcal_event_id": gcal_event_id,
                "status": "updated",
                "summary": event_dto.summary,
            }
    else:
        result = google_calendar.create_event(calendar_id, event_data, notion_page_id)
        if result:
            jump_url, gcal_event_id = result
            return {
                "notion_page_id": notion_page_id,
                "gcal_event_id": gcal_event_id,
                "status": "created",
                "summary": event_dto.summary,
                "jump_url": jump_url,
            }

    return None
