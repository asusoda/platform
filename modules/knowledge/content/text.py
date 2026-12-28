"""ASU page text: wrappers around knowledge.extract.extract_text and markdown line helpers."""

# websites come to us as markdown full of links, images and tables. an agent pays for every one of those characters.
# so this file boils it down to the text that says something.

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

from bs4 import Tag

from modules.knowledge.content.types import Fetched
from modules.knowledge.extract import extract_text

_WS = re.compile(r"[ \t\r\f\v]+")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
_MARKER = re.compile(r"^\s*(?:[#>]+|[-*+]|\d+\.)\s*")
_DIVIDER_CELL = re.compile(r"^:?-{2,}:?$")
_HEADING_LINE = re.compile(r"^\s{0,3}#{1,6}\s")
_LINK_ONLY = re.compile(r"^\s*[-*+]?\s*\[[^\]]+\]\([^)]*\)\s*$")
_LABEL = re.compile(r"^(?:\*\*)?(?P<label>[A-Za-z][A-Za-z &/'-]{1,28}?)(?:\*\*)?\s*:\s*(?P<value>\S.*)$")
_FIELDS = " | "
_MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
    "|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
#: A month and day, or a numeric date, as event listings and news pages write them.
DATE = re.compile(rf"\b(?:{_MONTHS})\b\.?\s+\d{{1,2}}|\b\d{{1,2}}/\d{{1,2}}/\d{{2,4}}\b")


def page_text(fetched: Fetched) -> str:
    """The markdown a fetcher produced, or text pulled out of the raw body."""
    return fetched.text if fetched.text is not None else extract_text(fetched.body)


def form_page_text(fetched: Fetched) -> str:
    """page_text for a page that renders its results inside a form."""
    if fetched.text is not None:
        return fetched.text
    return extract_text(fetched.body, keep_forms=True)


def node_text(node: Tag | None) -> str:
    """The text inside an HTML element on one line, or empty when the element is missing."""
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def plain(line: str) -> str:
    """One markdown line as text: breaks become spaces, images drop, links keep their label."""
    text = _BREAK.sub(" ", line)
    text = _IMAGE.sub("", text)
    text = _LINK.sub(r"\1", text)
    text = text.replace("**", "").replace("`", "")
    text = _MARKER.sub("", text)
    return _WS.sub(" ", text).strip()


def table_cells(line: str) -> list[str] | None:
    """Cells of a markdown table row, or None if not one. Text after the closing pipe is dropped."""
    stripped = line.strip()
    if not stripped.startswith("|"):
        return None
    close = stripped.rfind("|")
    if close == 0:
        return None
    return [cell.strip() for cell in stripped[1:close].split("|")]


def is_divider(cells: list[str]) -> bool:
    """True for the dashed row markdown puts under a table header."""
    return bool(cells) and all(_DIVIDER_CELL.match(cell.replace(" ", "")) for cell in cells)


def starts_record(raw: str) -> bool:
    """True when a markdown line names a new listing: a heading, or a line that is only a link."""
    return bool(_HEADING_LINE.match(raw) or _LINK_ONLY.match(raw))


def labeled(line: str) -> tuple[str, str] | None:
    """The Label: value split of a line that opens with a short label, or None."""
    match = _LABEL.match(line.strip())
    if match is None:
        return None
    return match["label"].strip(), match["value"].strip()


# a listing page is always the same thing: a name, some lines about it, next name, some lines about it. so cut at
# the names.
def blocks(text: str) -> list[tuple[str | None, list[str]]]:
    """Lines grouped under the line that names each listing; the leading group is named None."""
    groups: list[tuple[str | None, list[str]]] = [(None, [])]
    for raw in text.splitlines():
        if not raw.strip():
            continue
        if starts_record(raw):
            groups.append((plain(raw), []))
            continue
        groups[-1][1].append(raw)
    return [(name, lines) for name, lines in groups if name or lines]


# a table row alone is useless: "| Noble | 8am | 5pm |", what is 8am? so write the header next to every value:
# "Noble | Opens 8am | Closes 5pm". now every line makes sense by itself, also after we cut it into chunks.
def flatten_tables(lines: Iterable[str]) -> list[str]:
    """The same lines with every markdown table row rewritten as first cell plus Header value."""
    out: list[str] = []
    headers: list[str] = []
    for raw in lines:
        cells = table_cells(raw)
        if cells is None:
            headers = []
            out.append(raw)
            continue
        if is_divider(cells):
            continue
        cells = [plain(cell) for cell in cells]
        if not any(cells):
            continue
        if not headers:
            headers = cells
            continue
        row = _row_to_text(headers, cells)
        if row:
            out.append(row)
    return out


def listing_lines(name: str, lines: Iterable[str], labels: Mapping[str, Sequence[str]]) -> list[str]:
    """A listing as its name plus the first value found for each label, then the lines left over."""
    found: dict[str, str] = {}
    rest: list[str] = []
    for line in lines:
        pair = None if _FIELDS in line else labeled(line)
        key = _match_label(pair[0], labels) if pair else None
        if pair is None or key is None or key in found:
            rest.append(line)
            continue
        found[key] = pair[1]
    parts = [name, *(f"{key} {found[key]}" for key in labels if key in found)]
    return [_FIELDS.join(part for part in parts if part), *rest]


def _match_label(label: str, labels: Mapping[str, Sequence[str]]) -> str | None:
    low = label.lower()
    for key, words in labels.items():
        if any(low.startswith(word) for word in words):
            return key
    return None


def _row_to_text(headers: list[str], cells: list[str]) -> str:
    parts = [cells[0]] if cells and cells[0] else []
    parts += [f"{header} {value}".strip() for header, value in zip(headers[1:], cells[1:], strict=False) if value]
    return _FIELDS.join(parts)
