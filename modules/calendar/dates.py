"""Notion dates in the format Google Calendar takes.

A date is a dict as Google has it: {"date": "2026-01-31"} for a whole day, or {"dateTime": ..., "timeZone": ...}.
"""

from datetime import datetime, timedelta

import pytz
from sentry_sdk import capture_exception

from core.config import config
from core.log import get_logger

logger = get_logger(__name__)

DAY_FORMAT = "%Y-%m-%d"
DEFAULT_LENGTH = timedelta(hours=1)


def parse_notion_date(text: str | None, time_zone: str | None = None) -> dict | None:
    """The date of a YYYY-MM-DD or ISO 8601 text, or None when it is neither.

    A time with no offset is in time_zone, the time zone of the Notion date, else in config.TIMEZONE.
    A time with an offset other than zero gets config.TIMEZONE, as an offset has no time zone name.
    """
    if not text:
        return None
    text = text.strip().rstrip(",")
    if _is_day(text):
        return {"date": text}
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        logger.warning("Notion date not understood length=%s", len(text))
        return None
    return {"dateTime": moment.isoformat(), "timeZone": _zone_name(moment, time_zone)}


def _is_day(text: str) -> bool:
    try:
        datetime.strptime(text, DAY_FORMAT)
    except ValueError:
        return False
    return True


def _zone_name(moment: datetime, time_zone: str | None) -> str:
    offset = moment.utcoffset()
    if offset is None:
        return time_zone or config.TIMEZONE
    return "UTC" if offset == timedelta(0) else config.TIMEZONE


# classic off by one. an event from monday to wednesday: notion says "ends wednesday", google wants "ends thursday",
# because for google the end is the first day thats free again.
def exclusive_end(end: dict | None) -> dict | None:
    """The day after an all-day end, else end as it is.

    A Notion all-day end is the last day; a Google Calendar all-day end is the day after the last day.
    """
    if not end or "date" not in end:
        return end
    return _day_after(end["date"])


# notion lets you write only a start. google doesnt. so make one up: whole day -> one day long, with a time -> one
# hour long.
def ensure_end(start: dict, end: dict | None = None) -> dict:
    """end if it has a date, else the day after an all-day start or one hour after a timed start.

    If the end cannot be calculated, the result is a copy of the start.
    """
    if end and ("date" in end or "dateTime" in end):
        return end
    try:
        if "date" in start:
            return _day_after(start["date"])
        return _hour_after(start["dateTime"], start.get("timeZone", config.TIMEZONE))
    except Exception as error:
        logger.error("end date not calculated, the start is used as the end: %s: %s", type(error).__name__, error)
        capture_exception(error)
        return start.copy()


def _day_after(day: str) -> dict:
    return {"date": (datetime.strptime(day, DAY_FORMAT) + timedelta(days=1)).strftime(DAY_FORMAT)}


def _hour_after(start: str, time_zone: str) -> dict:
    moment = datetime.fromisoformat(start.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = pytz.timezone(time_zone).localize(moment)
    return {"dateTime": (moment + DEFAULT_LENGTH).isoformat(), "timeZone": time_zone}
