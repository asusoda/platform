"""The live ASU class search: sections, meeting days, and open seats for one term."""

# the class search website is a javascript app, so there is nothing in the html. but the app itself has to get its
# data from somewhere, and thats a json api. so ask the same api directly.

from __future__ import annotations

from typing import Any

from modules.knowledge.content import http
from modules.knowledge.content.params import choices, code, codes, text, url
from modules.knowledge.content.types import QueryError, QueryParam, QuerySource
from modules.knowledge.submodules.asu.params import class_keywords, class_terms, code_in, term_code

_PAGE = "https://catalog.apps.asu.edu/catalog/classes/classlist"
_API = "https://eadvs-cscc-catalog-api.apps.asu.edu/catalog-microservices/api/v1/search/classes"
# The public class search page sends this header; the API answers Unauthorized without it.
# yes, really the word null. thats what their own page sends when nobody is signed in, and without it the api says
# no.
_HEADERS = {"Authorization": "Bearer null"}
#: Sections listed for one search.
MAX_SECTIONS = 25

_DAYS = {
    "monday": "MON",
    "tuesday": "TUES",
    "wednesday": "WED",
    "thursday": "THURS",
    "friday": "FRI",
    "saturday": "SAT",
    "sunday": "SUN",
}

_LEVELS = {
    "lower division": "lowerdivision",
    "upper division": "upperdivision",
    "undergraduate": "undergrad",
    "graduate": "grad",
    "100-199": "100-199",
    "200-299": "200-299",
    "300-399": "300-399",
    "400-499": "400-499",
}

_SESSIONS = {"a": "A", "b": "B", "c": "C", "other": "DYN"}


# if there is a course code, use the fields made for it (subject, number) and leave the keywords empty.
def filters(params: dict[str, str]) -> list[tuple[str, str]]:
    """The class search filters. Only term is required; everything else narrows."""
    keywords = text(params, "keywords")
    course = code_in(keywords)
    subject, number = course.split() if course else ("", "")
    return [
        ("campusOrOnlineSelection", "A"),
        ("honors", "F"),
        ("promod", "F"),
        ("term", term_code(text(params, "term"))),
        ("subject", subject),
        ("catalogNbr", number),
        ("keywords", "" if course else keywords),
        ("level", ",".join(codes(params, "level", _LEVELS))),
        ("daysOfWeek", ",".join(codes(params, "days", _DAYS))),
        ("session", code(params, "session", _SESSIONS)),
    ]


def section_line(row: dict[str, Any]) -> str:
    """One section: code, title, class number, days and times, place, instructors, and seats."""
    section = row.get("CLAS") or {}
    seats = row.get("seatInfo") or {}
    capacity, taken = seats.get("ENRL_CAP", section.get("ENRLCAP")), seats.get("ENRL_TOT", section.get("ENRLTOT"))
    days = " ".join(day for day in row.get("DAYLIST") or [] if day)
    when = "no set times"
    if days:
        when = f"{days} {section.get('STARTTIME') or ''}-{section.get('ENDTIME') or ''}".strip(" -")
    places = ", ".join(place.get("ADDRESS") or place.get("NAME") or "" for place in row.get("LOCATIONBUILDING") or [])
    people = ", ".join(section.get("INSTRUCTORSLIST") or []) or "staff"
    try:
        left = f"{int(capacity) - int(taken)} of {int(capacity)} seats open"
    except (TypeError, ValueError):
        left = "seats unknown"
    parts = [
        f"{section.get('SUBJECT', '')} {section.get('CATALOGNBR', '')}: {section.get('TITLE', '')}".strip(),
        f"class {section.get('CLASSNBR', '?')}",
        when,
        places,
        people,
        left,
    ]
    return " | ".join(part for part in parts if part)


def _has_open_seats(row: dict[str, Any]) -> bool:
    seats = row.get("seatInfo") or {}
    try:
        return int(seats["ENRL_TOT"]) < int(seats["ENRL_CAP"])
    except (KeyError, TypeError, ValueError):
        return (row.get("CLAS") or {}).get("ENRLSTAT") == "O"


def answer(params: dict[str, str]) -> tuple[str, str]:
    """The sections that match, read from the JSON the class search page loads."""
    query = filters(params)
    page = http.get_json(url(_API, [("refine", "Y"), ("searchType", "all"), ("pageNumber", "1"), *query]), _HEADERS)
    rows = page.get("classes") if isinstance(page, dict) else None
    if not isinstance(rows, list):
        raise QueryError("the ASU class search sent no class list")
    if text(params, "open_only").lower() == "true":
        rows = [row for row in rows if isinstance(row, dict) and _has_open_seats(row)]
    if not rows:
        # an agent reads this, so tell it what to try next.
        raise QueryError(
            "no section matches in that term; try the course code like CSE 310, another term, or fewer words"
        )
    lines = [section_line(row) for row in rows[:MAX_SECTIONS] if isinstance(row, dict)]
    if len(rows) > MAX_SECTIONS:
        lines.append(f"[{len(rows) - MAX_SECTIONS} more sections not shown]")
    return url(_PAGE, [("advanced", "true"), *query]), "\n".join(lines)


QUERY = QuerySource(
    key="courses",
    description=(
        "Search ASU classes for one term: sections, class numbers, instructors, days, rooms, and open seats. "
        "Example: keywords CSE 310, term Spring 2027, open_only true."
    ),
    params=(
        QueryParam("term", "Term to search.", required=True, example="Fall 2026"),
        QueryParam("keywords", "Course code like CSE 310, a subject, or title words.", example="CSE 310"),
        QueryParam("level", "Course levels.", choices=choices(_LEVELS), many=True),
        QueryParam("days", "Meeting days.", choices=choices(_DAYS), many=True),
        QueryParam("session", "Session within the term.", choices=choices(_SESSIONS)),
        QueryParam("open_only", "Only sections with open seats.", choices=("true", "false")),
    ),
    answer=answer,
    category="courses",
    query_param="keywords",
    narrow=class_keywords,
    derive=class_terms,
)
