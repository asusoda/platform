# knowledge.asu

Shared ASU content: pages crawled once for every org that turns `knowledge.asu` on, plus live queries against ASU pages and APIs. With the [ASU sign-in](../asu_signin/README.md) it also covers Sun Devil Central clubs and events. MyASU and Canvas are not included.

## Files

| File | Holds |
| --- | --- |
| `__init__.py` | `SUBMODULE` (`shared=True`). Its `on_enable` brings the shared pages up to date and starts the crawl of the due ones |
| `content.py` | `CONTENT`: the pages and the live queries, with the content name `asu` |
| `sources/` | Crawled ASU pages: one file for each source with its extractor, and the page list in `pages.py` |
| `queries/` | One file for each live query. `sun_devil_central.py` holds the `clubs` and `club_events` queries that need the ASU sign-in |
| `params.py` | ASU term codes, and dates and times in Arizona time |

## Pages

Each page becomes a shared source keyed `asu/...`. Pages with their own extractor (`asu.<key>`): library hours (LibCal JSON), events, courses, dining, scholarships, news, shuttles, jobs, sports. An extractor writes one record per line so a chunk never splits a name from its hours.

## Live queries

Run them with `POST /api/submodules/asu/query` or the `knowledge.query` tool with `submodule` set to `asu`. The old routes `/api/asu/queries`, `/api/asu/query` and `/api/asu/sync` give the same answers.

| Source | Parameters (required are marked) |
| --- | --- |
| courses | term (required), keywords, level, days, session, open_only |
| course_catalog | keywords (required), term |
| scholarships | keywords, citizenship, applicant, focus |
| events, news | keywords |
| library_hours, jobs | none |
| study_rooms | library (required), date (required) |
| sports | sport (required) |
| sports_news | sport, keywords |
| shuttles | route |
| campus_map | place (required) |
| social_media | account, keywords |
| dining | campus (required) |
| web | query (required), time_range. Needs a SearXNG server |

- `courses` and `course_catalog` use the class search JSON API, no renderer.
- JavaScript pages (events, study rooms) need Firecrawl or the browser.
- `search` fills parameters from plain words: course code, term, today or a weekday, campus short names (MU, SDFC).
- The library catalog is excluded (robots.txt). `web` needs SearXNG ([knowledge.web](../web/README.md)).

## Surface

- Switch: `knowledge.asu`. It is the org's subscription: turning it on writes the `submodule_subscriptions` row for the `knowledge.asu` row of `submodules`. Migration `c5e7a9b1d3f4` turned it on for each org that subscribed to `asu`.
- Live queries still answer for every org with knowledge on; [#459](https://github.com/asusoda/platform/issues/459) gates them on this switch.
- Extractor names stay `asu.<key>` and source keys `asu/<key>` and `asu-live/<query>-<hash>`, because `knowledge_sources` stores them.
