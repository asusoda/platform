"""A calendar event read from a Notion page, in the formats Google Calendar and the website take."""

from dataclasses import dataclass
from typing import Any, Optional

from sentry_sdk import capture_exception, set_context

from core.log import get_logger

from . import dates

logger = get_logger(__name__)


@dataclass(frozen=True)
class Property:
    """A Notion property that the sync reads. A sync fails without a required one."""

    name: str
    type: str
    required: bool

    def label(self) -> str:
        return f"{self.name} ({self.type.replace('_', ' ')})"


# Published is the filter of the query, so a database without it cannot be read
PROPERTIES = (
    Property("Name", "title", True),
    Property("Date", "date", True),
    Property("Published", "checkbox", True),
    Property("Location", "select", False),
    Property("Description", "rich_text", False),
    Property("gcal_id", "rich_text", False),
)


def read_property(properties: dict, name: str, kind: str) -> Any | None:
    """The value of the Notion page property name read as kind, or None if it is missing or unreadable.

    title and rich_text give the joined plain text, select gives the option name, date gives the raw
    {"start", "end", "time_zone"} object.
    """
    data = properties.get(name)
    if not data:
        return None
    try:
        match kind:
            case "title" | "rich_text":
                return _plain_text(data.get(kind))
            case "select":
                option = data.get("select")
                return option.get("name") if isinstance(option, dict) else None
            case "checkbox" | "date" | "number" | "url" | "email" | "phone_number":
                return data.get(kind)
    except Exception as error:
        capture_exception(error)
        logger.error("Error reading property '%s' of type '%s': %s", name, kind, error)
        set_context(
            "property_error",
            {"property_name": name, "property_type": kind, "raw_data": data, "error": str(error)},
        )
        return None
    logger.warning("Unhandled property type '%s' requested for property '%s'.", kind, name)
    return None


# notion splits a text into pieces, one for each change of style (bold, link...). we only want the words.
def _plain_text(pieces: object) -> str | None:
    if not isinstance(pieces, list):
        return None
    return "".join(piece.get("plain_text", "") for piece in pieces).strip() or None


# notion has its format, google has another one, the website a third. so there is one shape in the middle: notion ->
# this -> google, notion -> this -> website. without it every side would have to know every other side.
@dataclass
class CalendarEventDTO:
    """An event from a Notion page, on its way to Google Calendar or the website."""

    summary: str
    start: dict[str, str]
    end: dict[str, str]
    notion_page_id: str
    gcal_id: str | None = None
    location: str | None = None
    description: str | None = None

    @classmethod
    def from_notion(cls, page: dict) -> Optional["CalendarEventDTO"]:
        """The event of a Notion page, or None without an id, a Name or a valid start date.

        Reads the properties Name (title), Location (select), Description (rich text), Date and gcal_id (rich text).
        """
        page_id = page.get("id")
        if not page_id:
            logger.error("Cannot create CalendarEventDTO: Notion event data missing 'id'.")
            return None
        properties = page.get("properties", {})
        summary = read_property(properties, "Name", "title")
        if not summary:
            logger.warning("Notion page %s is not an event: missing or empty 'Name' (title) property.", page_id)
            return None
        date = read_property(properties, "Date", "date") or {}
        start = dates.parse_notion_date(date.get("start"), date.get("time_zone"))
        if not start:
            logger.warning("Notion page %s is not an event: invalid or missing start date.", page_id)
            return None
        end = dates.exclusive_end(dates.parse_notion_date(date.get("end"), date.get("time_zone")))
        return cls(
            summary=summary,
            start=start,
            end=dates.ensure_end(start, end),
            notion_page_id=page_id,
            gcal_id=read_property(properties, "gcal_id", "rich_text"),
            location=read_property(properties, "Location", "select"),
            description=read_property(properties, "Description", "rich_text"),
        )

    def to_gcal_format(self) -> dict[str, Any]:
        """The event body for the Google Calendar API, without None values.

        The Google client adds the notionPageId extended property.
        """
        event: dict[str, Any] = {
            "summary": self.summary,
            "start": self.start,
            "end": self.end,
            "reminders": {"useDefault": True},
        }
        if self.location:
            event["location"] = self.location
        if self.description:
            event["description"] = self.description
        return event

    def to_frontend_format(self) -> dict[str, Any]:
        """The event as the website shows it, keyed by the Notion page id, without None values."""
        event = {
            "id": self.notion_page_id,
            "title": self.summary,
            "start": self.start.get("dateTime", self.start.get("date")),
            "end": self.end.get("dateTime", self.end.get("date")),
            "location": self.location,
            "description": self.description,
            "gcal_id": self.gcal_id,
        }
        return {key: value for key, value in event.items() if value is not None}
