"""Upcoming hackathons from public listings: Hack Club, Euro-Hackathons and Hackalist.

MLH and Devpost refuse automated requests, so they are not sources.
"""

import datetime
import json
import re
from dataclasses import dataclass

from dateutil import parser as date_parser

from modules.feeds.types import Fetch, Item, SourceError

SOURCES = ("hackclub", "euro_hackathons", "hackalist")
SOURCE_NAMES = {"hackclub": "Hack Club", "euro_hackathons": "Euro-Hackathons", "hackalist": "Hackalist"}
HACKCLUB_URL = "https://hackathons.hackclub.com/api/events/upcoming"
EURO_HACKATHONS_URL = "https://euro-hackathons.com/api/hackathons?status=upcoming"
HACKALIST_URL = "https://www.hackalist.org/api/1.0/{year}/{month:02d}.json"
HACKALIST_MONTHS = 5  # hackalist has one file per month; the current month and the next ones are read
DAY_FORMAT = "%b %d, %Y"


@dataclass(frozen=True)
class Hackathon:
    """One hackathon, in the same shape for every source."""

    name: str
    start: datetime.datetime
    end: datetime.datetime
    place: str
    kind: str  # Online, Hybrid or In person
    url: str  # empty when the source has no usable link
    source: str


def validate(config: dict) -> dict:
    """The feed config with defaults filled in. Raises ValueError on a bad value."""
    sources = config.get("sources", list(SOURCES))
    if not isinstance(sources, list) or not sources or any(source not in SOURCES for source in sources):
        raise ValueError(f"sources must be a list drawn from {', '.join(SOURCES)}")
    min_days, max_days = config.get("min_days_ahead", 0), config.get("max_days_ahead", 90)
    if not all(isinstance(days, int) for days in (min_days, max_days)) or not 0 <= min_days <= max_days <= 365:
        raise ValueError("min_days_ahead and max_days_ahead must be integers with 0 <= min <= max <= 365")
    return {"sources": sources, "min_days_ahead": min_days, "max_days_ahead": max_days}


def fetch(config: dict, get: Fetch, now: datetime.datetime) -> list[Item]:
    """Hackathons that start inside the configured window, one per name, earliest first.

    Raises SourceError only when every source fails.
    """
    found: list[Hackathon] = []
    failures = []
    for source in config["sources"]:
        try:
            found.extend(READERS[source](get, now))
        except (SourceError, ValueError, TypeError, KeyError) as error:
            failures.append(f"{source}: {error}")
    # one site down is normal, use the other two. only when all of them are down its really an error.
    if failures and len(failures) == len(config["sources"]):
        raise SourceError("; ".join(failures))
    start = now + datetime.timedelta(days=config["min_days_ahead"])
    end = now + datetime.timedelta(days=config["max_days_ahead"])
    unique: dict[str, Hackathon] = {}
    # the same hackathon can be on two sites. so the name is the key and the first one wins.
    for hackathon in sorted(found, key=lambda hackathon: hackathon.start):
        key = name_key(hackathon.name)
        if key and key not in unique and start <= hackathon.start <= end:
            unique[key] = hackathon
    return [_hackathon_to_item(key, hackathon) for key, hackathon in unique.items()]


def name_key(name: str) -> str:
    """Lowercase name with spaces collapsed, used to match the same event across sources."""
    return " ".join(name.lower().split())[:255]


def read_hackclub(get: Fetch, now: datetime.datetime) -> list[Hackathon]:
    hackathons = []
    for event in _read_json(get, HACKCLUB_URL):
        try:
            start, end = _parse_time(event["start"]), _parse_time(event["end"])
        except (KeyError, ValueError, OverflowError):
            continue
        if event.get("virtual"):
            kind = "Online"
        elif event.get("hybrid"):
            kind = "Hybrid"
        else:
            kind = "In person" if event.get("city") else "Online"
        place = ", ".join(str(event[name]) for name in ("city", "state", "country") if event.get(name)) or "Online"
        hackathons.append(
            _build_hackathon(event.get("name"), start, end, place, kind, event.get("website"), "hackclub")
        )
    return hackathons


def read_euro_hackathons(get: Fetch, now: datetime.datetime) -> list[Hackathon]:
    data = _read_json(get, EURO_HACKATHONS_URL)
    events = data if isinstance(data, list) else data.get("hackathons", [])
    hackathons = []
    for event in events:
        start_text = event.get("startDate") or event.get("start_date") or event.get("date")
        end_text = event.get("endDate") or event.get("end_date")
        try:
            start = _parse_time(start_text)
            end = _parse_time(end_text) if end_text else start + datetime.timedelta(days=2)
        except (TypeError, ValueError, OverflowError):
            continue
        mode = str(event.get("mode") or event.get("type") or "").lower()
        if "online" in mode or "virtual" in mode:
            kind = "Online"
        elif "hybrid" in mode:
            kind = "Hybrid"
        else:
            kind = "In person"
        name = event.get("name") or event.get("title")
        place = event.get("location") or event.get("city") or "Europe"
        link = event.get("website") or event.get("url") or event.get("link")
        hackathons.append(_build_hackathon(name, start, end, place, kind, link, "euro_hackathons"))
    return hackathons


def read_hackalist(get: Fetch, now: datetime.datetime) -> list[Hackathon]:
    hackathons = []
    for offset in range(HACKALIST_MONTHS):
        month_index = now.month - 1 + offset
        year, month = now.year + month_index // 12, month_index % 12 + 1
        try:
            data = _read_json(get, HACKALIST_URL.format(year=year, month=month))
        except SourceError:
            continue
        for event in _hackalist_events(data):
            event_year = event.get("year", year)
            try:
                start = _parse_time(f"{event.get('startDate', '')} {event_year}")
                end = _parse_time(f"{event.get('endDate', '')} {event_year}")
            except (ValueError, OverflowError):
                continue
            city = event.get("city")
            kind = "In person" if city else "Online"
            hackathons.append(
                _build_hackathon(event.get("title"), start, end, city or "Online", kind, event.get("url"), "hackalist")
            )
    return hackathons


READERS = {"hackclub": read_hackclub, "euro_hackathons": read_euro_hackathons, "hackalist": read_hackalist}


def _hackalist_events(data) -> list[dict]:
    """The events of one month file, which is {month name: [event, ...]}."""
    if not isinstance(data, dict):
        return []
    events = []
    for month_events in data.values():
        if isinstance(month_events, list):
            events.extend(month_events)
    return events


def _read_json(get: Fetch, url: str):
    try:
        return json.loads(get(url))
    except json.JSONDecodeError as error:
        raise SourceError(f"{url} did not return JSON") from error


def _parse_time(value: str) -> datetime.datetime:
    """A time as naive UTC, the way the database stores times."""
    parsed = date_parser.parse(value)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(datetime.UTC).replace(tzinfo=None)
    return parsed


def _build_hackathon(name, start, end, place, kind, url, source: str) -> Hackathon:
    """A Hackathon from the raw values of a source, cleaned. A url that is not http(s) is dropped."""
    link = str(url or "")
    return Hackathon(
        name=str(name or "").strip(),
        start=start,
        end=end,
        place=str(place)[:100],
        kind=kind,
        url=link if re.match(r"^https?://", link) else "",
        source=SOURCE_NAMES[source],
    )


def _hackathon_to_item(key: str, hackathon: Hackathon) -> Item:
    first_day, last_day = hackathon.start.strftime(DAY_FORMAT), hackathon.end.strftime(DAY_FORMAT)
    return Item(
        key=key,
        title=f"New hackathon: {hackathon.name}",
        url=hackathon.url,
        fields=[
            ("Dates", first_day if first_day == last_day else f"{first_day} to {last_day}"),
            ("Location", hackathon.place),
            ("Type", hackathon.kind),
        ],
        footer=f"Source: {hackathon.source}",
    )
