"""ASU events: the public events calendar."""

from __future__ import annotations

from urllib.parse import urljoin

from bs4 import BeautifulSoup

from modules.knowledge.content import http
from modules.knowledge.content.params import text, url
from modules.knowledge.content.search import settings
from modules.knowledge.content.text import DATE, node_text
from modules.knowledge.content.types import Fetched, QueryError, QueryParam, QuerySource
from modules.knowledge.submodules.asu.params import topic
from modules.knowledge.submodules.asu.sources.events import extract_events

_PUBLIC = "https://asuevents.asu.edu/home"


# the html path knows the exact shape of the page, so its cleaner. but if they redesign the site and we find zero
# cards, fall back to reading it as plain text. ugly but still an answer.
def public_cards(fetched: Fetched) -> str:
    """One line per event card on the public calendar: name, date, time, place, and its page."""
    if fetched.text is not None:
        return extract_events(fetched)
    out: list[str] = []
    for card in BeautifulSoup(fetched.body, "lxml").select("li.card-event"):
        title = card.select_one("h3.card-title a")
        if title is None:
            continue
        href = title.get("href")
        parts = [
            node_text(title),
            node_text(card.select_one(".views-field-field-event-date-value-1")),
            node_text(card.select_one(".views-field-field-event-date-end-value")),
            node_text(card.select_one(".views-field-field-asu-events-location")),
            urljoin(_PUBLIC, href.split("&")[0] if isinstance(href, str) else ""),
        ]
        out.append(" | ".join(part for part in parts if part))
    return "\n".join(out) if out else extract_events(fetched)


def public(keywords: str) -> tuple[str, str]:
    """The public ASU events calendar, narrowed to a keyword when one was given."""
    target = url(_PUBLIC, [("searchText", keywords)])
    return target, public_cards(http.fetch(target, needs_js=True))


def answer(params: dict[str, str]) -> tuple[str, str]:
    """The public ASU events calendar. Sun Devil Central needs an ASU sign-in and is not read here."""
    keywords = text(params, "keywords")
    source_url, body = public(keywords)
    if not DATE.search(body):
        if not keywords:
            raise QueryError("no events found on the ASU events calendar")
        raise QueryError(
            f"no event on the public ASU calendar matches {keywords!r}; try fewer or other words, "
            "or the club_events source for club events on Sun Devil Central"
        )
    budget = settings().scraper.query_max_chars
    if len(body) > budget:
        body = body[:budget].rsplit("\n", 1)[0] + "\n[more listings not shown]"
    return source_url, body.strip()


QUERY = QuerySource(
    key="events",
    description=(
        "Search the public ASU events calendar. Example: keywords career fair. "
        "Club events on Sun Devil Central come from the club_events source, not this one."
    ),
    params=(QueryParam("keywords", "What the event is about, in a few words.", example="career fair"),),
    answer=answer,
    narrow=topic,
    category="events",
    index=False,
)
