"""The checks every live query passes, and how one is run. No Flask here."""

from collections.abc import Callable

from modules.knowledge.content import http
from modules.knowledge.content.text import page_text
from modules.knowledge.content.types import Fetched, QueryError, QuerySource


# the one who reads these errors is usually an agent, and it will try again. so dont just say "wrong", say what is
# allowed.
def validate_params(source: QuerySource, params: dict[str, str]) -> None:
    """Raises QueryError when a required parameter is missing, unknown, or not among its choices."""
    missing = [param.name for param in source.params if param.required and not params.get(param.name, "").strip()]
    if missing:
        raise QueryError(f"{source.key} needs: {', '.join(missing)}")
    unknown = set(params) - {param.name for param in source.params}
    if unknown:
        taken = ", ".join(param.name for param in source.params) or "nothing"
        raise QueryError(f"{source.key} has no parameter {', '.join(sorted(unknown))}; it takes: {taken}")
    for param in source.params:
        value = params.get(param.name, "").strip()
        if not param.choices or not value:
            continue
        values = [part.strip() for part in value.split(",") if part.strip()] if param.many else [value]
        if not param.many and "," in value:
            raise QueryError(f"{param.name} takes one value, got {value!r}")
        allowed = {choice.lower() for choice in param.choices}
        for choice in values:
            if choice.lower() not in allowed:
                raise QueryError(f"{param.name} {choice!r} is not one of: {', '.join(param.choices)}")


def url_for(source: QuerySource, params: dict[str, str]) -> str:
    """Checks the parameters, then builds the URL of a page source."""
    validate_params(source, params)
    if source.to_url is None:
        raise QueryError(f"{source.key} is not fetched from one page")
    return source.to_url(params)


def run(source: QuerySource, params: dict[str, str], read: Callable[[str], Fetched] | None = None) -> tuple[str, str]:
    """Checks the parameters and fetches the source, with read for a source behind a sign-in. Returns the URL to cite
    and the text."""
    if source.answer is not None:
        validate_params(source, params)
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
