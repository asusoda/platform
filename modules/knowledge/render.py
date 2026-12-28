"""Pages that need JavaScript, rendered in the deployment's shared browser. No Flask here.

BROWSER_URL names a Playwright server, the browser compose service. When a plain GET returns a page with
little text, fetch() loads it again there and keeps the rendered page. Each render opens a new browser
context, which holds its own cookies and storage, and closes it after the page. core/browser.py answers every
request of the page from Python, so the browser loads only http(s) URLs on public addresses, and skips images,
media and fonts.

An org's renders count against knowledge.renders_per_day, which is 0 by default: an org renders pages only
after the superadmin raises its limit. Pages of a shared submodule count against no org. At most
BROWSER_MAX_PAGES browsers are open at one time in a process; the others wait.
"""

# some pages are empty until javascript runs. a normal GET gets you a loading spinner. so for those we open a real
# browser, wait, and take what a human would see. its slow and heavy, so only when the cheap way didnt work.

import os
from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress

from core import browser as browsers
from core import limits
from core.log import get_logger
from modules.knowledge import extract, fetch
from modules.knowledge.fetch import Fetched, FetchError

logger = get_logger(__name__)

RENDERS_LIMIT = "knowledge.renders_per_day"
limits.declare(RENDERS_LIMIT, "knowledge", "Pages rendered with JavaScript a day", 0, window="day", unit="pages")

NAV_MS = 30_000
# After the load event, the render waits at most this long for the network to go quiet
IDLE_MS = 5_000
# Pages that tell the reader to turn on JavaScript are rendered whatever their length.
NOSCRIPT_CUES = ("enable javascript", "javascript is required", "javascript is disabled", "turn on javascript")


def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, default))
    except ValueError:
        return default
    return value if value > 0 else default


THIN_CHARS = _env_int("KNOWLEDGE_RENDER_THIN_CHARS", 400)


def browser_url() -> str:
    """The Playwright server of the deployment, or an empty string when there is none."""
    return browsers.server_url()


# how do we know we got the empty version? almost no text, or the page says it itself: "please enable javascript".
def is_thin(page: Fetched) -> bool:
    """Whether an HTML page has too little text to keep without rendering it."""
    if page.text is not None or (page.content_type and "html" not in page.content_type.lower()):
        return False
    text = extract.extract_text(page.body)
    if len(text) < THIN_CHARS:
        return True
    lowered = page.body[:200_000].decode("utf-8", "replace").lower()
    return "<noscript" in lowered and any(cue in lowered for cue in NOSCRIPT_CUES)


def render(url: str, server: str) -> Fetched:
    """url loaded in a new context of the browser at server. Raises FetchError when it does not load."""
    if problem := browsers.url_problem(server):
        raise FetchError(problem)
    api = browsers.api()
    Error = api.Error

    with api.sync_playwright() as playwright:
        try:
            with browsers.open_browser(playwright, server) as browser:
                context = browser.new_context(
                    user_agent=fetch.USER_AGENT, service_workers="block", accept_downloads=False
                )
                try:
                    browsers.guard(context, fetch.MAX_BYTES)
                    page = context.new_page()
                    response = page.goto(url, wait_until="load", timeout=NAV_MS)
                    status = response.status if response else 0
                    if status >= 400:
                        raise FetchError(f"{url} returned {status} in the browser")
                    # wait until its quiet, but not forever. some pages never stop talking (chat widgets,
                    # analytics), and thats fine, we take what is there after 5 seconds.
                    with suppress(api.TimeoutError):
                        page.wait_for_load_state("networkidle", timeout=IDLE_MS)
                    html = page.content().encode()
                    final = page.url
                finally:
                    context.close()
        except Error as error:
            raise FetchError(f"{url} did not load in the browser") from error
    if len(html) > fetch.MAX_BYTES:
        raise FetchError(f"{url} is larger than {fetch.MAX_BYTES} bytes in the browser")
    return Fetched(url=final, body=html, content_type="text/html")


# if anything goes wrong in the browser, we still have the page from the plain GET. thin is better than nothing.
def hook(server: str, meter: Callable[[], bool] | None) -> fetch.Renderer:
    """The function fetch() calls after a GET: it renders a thin page, or one asked for, while meter allows it."""

    def apply(page: Fetched, wanted: bool) -> Fetched:
        if not (wanted or is_thin(page)):
            return page
        if meter is not None and not meter():
            return page
        try:
            return render(page.url, server)
        except FetchError as error:
            logger.warning("render failed url=%s error=%s", page.url, error)
            return page

    return apply


def _meter(db, org_id: int) -> Callable[[], bool]:
    def allow() -> bool:
        try:
            limits.consume(db, org_id, RENDERS_LIMIT)
        except limits.LimitError:
            return False
        return True

    return allow


@contextmanager
def scope(db, org_id: int | None) -> Generator[None]:
    """fetch() inside the block renders thin pages in the browser, counted against org_id when it is set."""
    server = browser_url()
    if not server:
        yield
        return
    with fetch.render_scope(hook(server, _meter(db, org_id) if org_id is not None else None)):
        yield
