"""The checks every live query passes, and how one is run. No Flask here."""

from collections.abc import Callable

from modules.knowledge.content import http
from modules.knowledge.content.text import page_text
from modules.knowledge.content.types import Fetched, QueryError, QuerySource


# the one who reads these errors is usually an agent, and it will try again. so dont just say "wrong", say what is
# allowed.
def check(source: QuerySource, params: dict[str, str]) -> None:
    """Raises QueryError when a required parameter is missing, unknown, or not among its choices."""
    missing = [p.name for p in source.params if p.required and not params.get(p.name, "").strip()]
    if missing:
        raise QueryError(f"{source.key} needs: {', '.join(missing)}")
    unknown = set(params) - {p.name for p in source.params}
    if unknown:
        taken = ", ".join(p.name for p in source.params) or "nothing"
        raise QueryError(f"{source.key} has no parameter {', '.join(sorted(unknown))}; it takes: {taken}")
    for p in source.params:
        value = params.get(p.name, "").strip()
        if not p.choices or not value:
            continue
        values = [v.strip() for v in value.split(",") if v.strip()] if p.many else [value]
        if not p.many and "," in value:
            raise QueryError(f"{p.name} takes one value, got {value!r}")
        allowed = {c.lower() for c in p.choices}
        for v in values:
            if v.lower() not in allowed:
                raise QueryError(f"{p.name} {v!r} is not one of: {', '.join(p.choices)}")


def url_for(source: QuerySource, params: dict[str, str]) -> str:
    """Checks the parameters, then builds the URL of a page source."""
    check(source, params)
    if source.to_url is None:
        raise QueryError(f"{source.key} is not fetched from one page")
    return source.to_url(params)


def run(source: QuerySource, params: dict[str, str], read: Callable[[str], Fetched] | None = None) -> tuple[str, str]:
    """Checks the parameters and fetches the source, with read for a source behind a sign-in. Returns the URL to cite
    and the text."""
    if source.answer is not None:
        check(source, params)
        return source.answer(params)
    url = url_for(source, params)
    if source.signin is not None:
        if read is None:
            raise QueryError(f"{source.key} needs the org's {source.signin} sign-in")
        fetched = read(url)
    else:
        fetched = http.fetch(url, needs_js=source.needs_js)
    text = source.extractor(fetched) if source.extractor else page_text(fetched)
    return url, text
