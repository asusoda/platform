"""ASU term codes, Arizona dates and times, and how a plain course question maps to course parameters."""

from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo

from modules.knowledge.content.types import QueryError

#: Arizona keeps UTC-7 all year.
ARIZONA = ZoneInfo("America/Phoenix")

# ASU term codes are 2 plus the two-digit calendar year plus the session digit; Fall 2026 is 2267.
_TERM_DIGIT = {"spring": "1", "summer": "4", "fall": "7"}
_SEASONS = ("spring", "summer", "fall")
_OPEN = ("open seat", "open section", "seats left", "still open", "spots left", "space left")
# Short names students use for campus places, spelled as the campus map names them.
PLACE_ALIASES = {"mu": "Memorial Union", "sdfc": "Sun Devil Fitness Complex"}


# Fall 2026 -> "2" + "26" + "7" = 2267
def term_code(term: str) -> str:
    """Fall 2026 to 2267. Raises QueryError on anything else."""
    parts = term.strip().split()
    if len(parts) != 2:
        raise QueryError(f"term must look like 'Fall 2026', got {term!r}")
    season, year = parts[0].lower(), parts[1]
    if season not in _TERM_DIGIT:
        raise QueryError(f"term season must be spring, summer or fall, got {parts[0]!r}")
    if not (year.isdigit() and len(year) == 4):
        raise QueryError(f"term year must be four digits, got {year!r}")
    return f"2{year[2:]}{_TERM_DIGIT[season]}"


def day(moment: datetime.datetime) -> str:
    """A moment as the Arizona date it falls on, like Sat Sep 12, 2026."""
    return moment.astimezone(ARIZONA).strftime("%a %b %d, %Y")


def clock(moment: datetime.datetime) -> str:
    """A moment as the Arizona time it falls on, like 3:05 PM."""
    return moment.astimezone(ARIZONA).strftime("%I:%M %p").lstrip("0")


# Plain queries about a course, read into the class search and catalog parameters.


# Words a student writes around a course, which the catalog keyword box cannot match.
# "when does cse 340 meet and who teaches it" -> the search box of the catalog would look for the word "teaches" and
# find nothing. so throw those out and only "cse 340" is left.
_INTENT = frozenset(
    "about any are availability available class classes course courses credit credits description do does enrol "
    "enroll enrollment full get have hours instructor is left many me meet meeting offered open prereq prereqs "
    "prerequisite prerequisites professor requirement requirements room schedule seat seats section sections spots "
    "syllabus take teaches this time times what when where which who".split()
)
_CONNECTIVES = frozenset("a an and for in of the to with".split())


def term_for(date: datetime.date) -> str:
    """The term running on date: spring through April, summer through July, fall after it."""
    season = "Spring" if date.month <= 4 else "Summer" if date.month <= 7 else "Fall"
    return f"{season} {date.year}"


def term_in(query: str) -> str | None:
    """The term query names, as the catalog spells it, such as Fall 2026."""
    words = query.split()
    for first, second in zip(words, words[1:], strict=False):
        season = "".join(character for character in first if character.isalnum()).lower()
        year = "".join(character for character in second if character.isdigit())
        if season in _SEASONS and len(year) == 4:
            return f"{season.capitalize()} {year}"
    return None


# "in 340 seats" also looks like letters + number, thats why the filler words get checked too when the two are
# separate words.
def _is_subject(word: str) -> bool:
    return 2 <= len(word) <= 4 and word.isascii() and word.isalpha()


def _is_course_number(word: str) -> bool:
    digits = word.rstrip("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
    return len(digits) == 3 and digits.isdigit() and len(word) - len(digits) <= 1


# two ways people write it: CSE340 and CSE 340. first look for the glued one, then for two words next to each other.
def code_in(query: str) -> str | None:
    """The course code query names, like CSE 310, written as the catalog spells it."""
    words = [
        piece
        for piece in "".join(
            character if character.isascii() and character.isalnum() else " " for character in query
        ).split()
        if piece
    ]
    for word in words:
        split = next((position for position, character in enumerate(word) if character.isdigit()), None)
        if split and _is_subject(word[:split]) and _is_course_number(word[split:]):
            return f"{word[:split].upper()} {word[split:]}"
    for first, second in zip(words, words[1:], strict=False):
        if _is_subject(first) and first.lower() not in _INTENT | _CONNECTIVES and _is_course_number(second):
            return f"{first.upper()} {second}"
    return None


def _is_searchable(word: str) -> bool:
    bare = "".join(character for character in word if character.isalnum()).lower()
    if not bare or bare in _INTENT or bare in _SEASONS:
        return False
    # A four digit number is a year, which the term parameter carries.
    return not (len(bare) == 4 and bare.isdigit())


def class_keywords(query: str) -> str:
    """The course code query names, else the words of it the class search can match."""
    code = code_in(query)
    if code:
        return code
    kept = [word for word in query.split() if _is_searchable(word)]
    return " ".join(kept) or query.strip()


def class_terms(query: str, today: datetime.date) -> dict[str, str]:
    """The term the query names or the one running today, and open_only when it asks for room."""
    out = {"term": term_in(query) or term_for(today)}
    if any(phrase in query.lower() for phrase in _OPEN):
        out["open_only"] = "true"
    return out


def catalog_keywords(query: str) -> str:
    """The course code query names, else the words of it the catalog can match."""
    return class_keywords(query)


def catalog_terms(query: str, today: datetime.date) -> dict[str, str]:
    """The term the query names or the one running today."""
    return {"term": term_in(query) or term_for(today)}


# Words around a topic that a site's keyword box cannot match: question words, time words, and source nouns.
_FILLER = (
    _INTENT
    | _CONNECTIVES
    | frozenset(
        "all at can could event events find get go happening help how i is list located look looking my near need "
        "news on or scholarship scholarships search show some stories story there this upcoming week weekend "
        "today tonight tomorrow want where wheres whats".split()
    )
)


def topic(query: str) -> str:
    """The words of query that name its topic, without question words, time words and source nouns."""
    kept = [
        word
        for word in query.split()
        if "".join(character for character in word if character.isalnum()).lower() not in _FILLER
    ]
    return " ".join(word.strip("?!.,") for word in kept if _is_searchable(word))


def place(query: str) -> str:
    """The place query asks about, with a known short name spelled out."""
    words = topic(query).split() or query.split()
    return " ".join(PLACE_ALIASES.get(word.lower(), word) for word in words)
