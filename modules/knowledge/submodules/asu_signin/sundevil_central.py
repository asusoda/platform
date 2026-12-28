"""Sun Devil Central listings read from the rendered page: one entry per club, one line per event."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from modules.knowledge.content.params import url
from modules.knowledge.content.text import form_page_text
from modules.knowledge.content.types import Fetched

BASE = "https://sundevilcentral.eoss.asu.edu"
CLUBS_URL = f"{BASE}/club_signup"
EVENTS_URL = f"{BASE}/events"
_ABOUT_CHARS = 400
_SPACE = re.compile(r"\s+")

_FILLER = frozenset(
    "a an and any asu at campus central club clubs devil devils event events for group groups in "
    "near next of on org sun sundevil "
    "orgs organization organizations student students the this today tomorrow tonight "
    "upcoming week weekend".split()
)


# their search takes all the words as one phrase. so "clubs for chess" finds nothing and "chess" finds the chess
# club.
def keywords(raw: str) -> str:
    """The search words Sun Devil Central can match as one phrase. Only filler words give no search."""
    return " ".join(word for word in raw.split() if word.lower().strip(".,?!") not in _FILLER)


def clubs_url(search: str) -> str:
    """The club directory, narrowed to the search words."""
    return url(CLUBS_URL, [("view", "all"), ("search", keywords(search))])


def events_url(search: str) -> str:
    """The event listing, narrowed to the search words."""
    return url(EVENTS_URL, [("search_word", keywords(search))])


def _clean(node: Tag | None) -> str:
    return _SPACE.sub(" ", node.get_text(" ", strip=True)).strip() if node else ""


def _cut_text(text: str, limit: int = _ABOUT_CHARS) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."


def _count(soup: BeautifulSoup, pattern: str) -> str:
    """The total that a listing heading shows, such as Events (3025), or empty."""
    found = re.search(pattern, soup.get_text(" ", strip=True))
    return found.group(1) if found else ""


def extract_clubs(fetched: Fetched) -> str:
    """One entry per club: name, campus and categories, link, website, contact, mission."""
    soup = BeautifulSoup(fetched.body, "lxml")
    entries = [entry for entry in (_parse_club(item) for item in soup.select("li.list-group-item")) if entry]
    total = _count(soup, r"Groups\s*\((\d+)\)")
    if not entries and total:
        return f"No groups match this search on Sun Devil Central ({total} groups in total)."
    if not entries:
        return form_page_text(fetched)
    search = _search_term(fetched.url, "search")
    shown, note = _rank(entries, search)
    head = f"{len(shown)} matching groups" + (f" of {total}" if total else "")
    if search:
        head += f" for {search}"
    return "\n\n".join(part for part in (head + note, *(text for _name, text in shown)) if part)


def _parse_club(item: Tag) -> tuple[str, str] | None:
    """One club as its name and its text, or None for a row that is not a club."""
    box = item.select_one("input[id^=cb_club_]")
    title = item.select_one("h2 a")
    if box is None or title is None:
        return None
    club_id = str(box.get("id", "")).removeprefix("cb_club_")
    name = _clean(title)
    parts = [name, _clean(item.select_one("p.grey-element")), f"{BASE}/student_community?club_id={club_id}"]
    site = item.select_one("a[aria-label=Website]")
    if site and site.get("href"):
        parts.append(f"website {site['href']}")
    contact = item.select_one("a[title^='Send a Message to']")
    if contact:
        parts.append(f"contact {_clean(contact)}")
    line = " | ".join(part for part in parts if part)
    mission = _parse_about(item.select_one(f"#club_{club_id}"), "Mission")
    benefits = _parse_about(item.select_one(f"#club_whatwedo_{club_id}"), "Membership Benefits")
    return name, "\n".join(part for part in (line, mission, benefits) if part)


def _search_term(page_url: str, param: str) -> str:
    values = parse_qs(urlsplit(page_url).query).get(param, [])
    return values[0].strip() if values else ""


# their search also matches inside words, so "art" gives you every "startup" club. keep the ones with the whole
# word, and names before descriptions.
def _rank(entries: list[tuple[str, str]], search: str) -> tuple[list[tuple[str, str]], str]:
    """The entries with every search word whole, name matches first, and a note on what was left out."""
    words = [re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE) for word in search.split()]
    if not words:
        return entries, ""
    in_name = [entry for entry in entries if all(word.search(entry[0]) for word in words)]
    in_text = [entry for entry in entries if entry not in in_name and all(word.search(entry[1]) for word in words)]
    kept = in_name + in_text
    if not kept:
        return entries, " (none have the words whole; partial matches follow)"
    cut = len(entries) - len(kept)
    return kept, f" ({cut} partial-word matches left out)" if cut else ""


def _parse_about(node: Tag | None, label: str) -> str:
    text = _clean(node).removeprefix(label).strip()
    return f"{label}: {_cut_text(text)}" if text else ""


def extract_events(fetched: Fetched) -> str:
    """One line per event: name, when, where, attendance, price, tags, and its page."""
    soup = BeautifulSoup(fetched.body, "lxml")
    out: list[str] = []
    for item in soup.select("li.list-group-item[id^=event_]"):
        title = item.select_one("h3 a")
        if title is None:
            continue
        event_id = str(item.get("id", "")).removeprefix("event_")
        parts = [
            _clean(title),
            _clean(item.select_one(".col-md-5")),
            _clean(item.select_one(".col-md-4")),
            _clean(item.select_one(".event_display1")),
            _clean(item.select_one(".img-label")),
        ]
        tags = [_clean(tag) for tag in item.select(".rsvp__event-tags .label-tag")]
        if tags:
            parts.append("tags " + ", ".join(dict.fromkeys(tag for tag in tags if tag)))
        parts.append(urljoin(BASE, f"/rsvp_boot?id={event_id}"))
        out.append(" | ".join(part for part in parts if part))
    total = _count(soup, r"Events\s*\((\d+)\)")
    if not out and total:
        return "No upcoming Sun Devil Central events match this search."
    if not out:
        return form_page_text(fetched)
    head = f"{len(out)} upcoming events shown" + (f" of {total}" if total else "")
    return head + "\n" + "\n".join(out)
