"""The parameters of a live query, filled from one plain query. No Flask here."""

# the website wants fields: date=, building=, term=. the person says "is noble open tomorrow". this file gets from
# the second to the first, without asking a model to do it.

import datetime
import re

from modules.knowledge.content.types import QueryError, QueryParam, QuerySource

_DATE = re.compile(r"(?<![\d-])(\d{4}-\d{2}-\d{2})(?![\d-])")
_WEEKDAYS = (
    ("monday", "mon"),
    ("tuesday", "tue", "tues"),
    ("wednesday", "wed"),
    ("thursday", "thu", "thur", "thurs"),
    ("friday", "fri"),
    ("saturday",),
    ("sunday",),
)


# is it a word on its own? "art" is inside "start", and that doesnt count.
def _is_whole_word(text: str, at: int, end: int) -> bool:
    before = text[at - 1] if at > 0 else ""
    after = text[end] if end < len(text) else ""
    return not before.isalnum() and not after.isalnum()


# longest first. otherwise with "west" and "west valley" the short one would match inside the long one and we get
# both.
def named(query: str, choices: tuple[str, ...]) -> list[str]:
    """The choices query names as whole words, in declared order. A longer choice wins the words it covers.

    A one-letter choice is never matched, since a word like a is part of most questions.
    """
    lower = query.lower()
    taken: list[tuple[int, int, str]] = []
    for choice in sorted((option for option in choices if len(option) > 1), key=len, reverse=True):
        needle = choice.lower()
        at = lower.find(needle)
        while at != -1 and not _is_whole_word(lower, at, at + len(needle)):
            at = lower.find(needle, at + 1)
        if at == -1:
            continue
        span = (at, at + len(needle))
        if any(span[0] < end and start < span[1] for start, end, _ in taken):
            continue
        taken.append((*span, choice))
    picked = {choice for _, _, choice in taken}
    return [option for option in choices if option in picked]


def dated(query: str, today: datetime.date | None = None) -> str | None:
    """The first valid YYYY-MM-DD in query, else today, tomorrow or the next weekday it names."""
    for found in _DATE.findall(query):
        try:
            return datetime.date.fromisoformat(found).isoformat()
        except ValueError:
            continue
    if today is None:
        return None
    words = {"".join(character for character in word if character.isalpha()) for word in query.lower().split()}
    if "tomorrow" in words:
        return (today + datetime.timedelta(days=1)).isoformat()
    if "today" in words or "tonight" in words:
        return today.isoformat()
    for index, names in enumerate(_WEEKDAYS):
        if words.intersection(names):
            # % 7 is doing the work: today is thursday (3) and someone says monday (0) -> (0 - 3) % 7 = 4 days from
            # now. and if its the same day we get 0 = today.
            return (today + datetime.timedelta(days=(index - today.weekday()) % 7)).isoformat()
    return None


def _is_yes_no(param: QueryParam) -> bool:
    return {choice.lower() for choice in param.choices} == {"true", "false"}


def fill(source: QuerySource, query: str, today: datetime.date) -> dict[str, str]:
    """The parameters of source as query names them. Raises QueryError naming what the query has to add."""
    texts = [param for param in source.params if not param.choices and not param.date]
    fills = source.query_param or (texts[0].name if texts else None)
    out: dict[str, str] = {}
    for param in source.params:
        if param.name == fills:
            value = source.narrow(query) if source.narrow else query.strip()
        elif param.choices and not _is_yes_no(param):
            found = named(query, param.choices)
            value = ",".join(found) if param.many else (found[0] if found else "")
        elif param.date:
            value = dated(query, today) or (today.isoformat() if param.required else "")
        else:
            value = ""
        if value:
            out[param.name] = value
    for name, value in (source.derive(query, today) if source.derive else {}).items():
        if value and name not in out:
            out[name] = value
    missing = [param for param in source.params if param.required and param.name not in out]
    if missing:
        first = missing[0]
        wanted = f"one of: {', '.join(first.choices)}" if first.choices else f"something like {first.example or 'it'}"
        raise QueryError(f"{source.key} needs {', '.join(param.name for param in missing)} in the query; name {wanted}")
    return out
