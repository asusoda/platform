"""ASU page extractors and live query sources. No network."""

import datetime
import xml.etree.ElementTree as ET  # nosec B405 - parses literal test feeds
from pathlib import Path

import pytest

from modules.knowledge.content.queries import url_for, validate_params
from modules.knowledge.content.text import extract_text, form_page_text
from modules.knowledge.content.types import Fetched, QueryError, QuerySource
from modules.knowledge.extract import chunk_text
from modules.knowledge.submodules.asu.content import CONTENT as SUBMODULE
from modules.knowledge.submodules.asu.params import term_code
from modules.knowledge.submodules.asu.sources import SOURCES
from modules.knowledge.submodules.asu.sources.courses import extract_courses
from modules.knowledge.submodules.asu.sources.dining_hours import extract_dining_hours
from modules.knowledge.submodules.asu.sources.events import extract_events
from modules.knowledge.submodules.asu.sources.jobs import extract_jobs
from modules.knowledge.submodules.asu.sources.library_hours import extract_hours
from modules.knowledge.submodules.asu.sources.news import extract_news
from modules.knowledge.submodules.asu.sources.pages import PAGES
from modules.knowledge.submodules.asu.sources.scholarships import extract_scholarships
from modules.knowledge.submodules.asu.sources.shuttles import extract_shuttles
from modules.knowledge.submodules.asu.sources.sports import extract_sports

FIXTURES = Path(__file__).parent / "asu_fixtures"
QUERY_SOURCES = {query.key: query for query in SUBMODULE.queries}


def page(name: str) -> Fetched:
    markdown = (FIXTURES / name).read_text(encoding="utf-8")
    return Fetched(
        url=f"https://example.invalid/{name}", body=markdown.encode(), content_type="text/markdown", text=markdown
    )


def line_with(text: str, needle: str) -> str:
    matches = [line for line in text.splitlines() if needle in line]
    assert matches, f"no line carries {needle!r}"
    return matches[0]


def test_library_hours_read_the_libcal_feed():
    body = (FIXTURES / "library_hours.json").read_bytes()
    text = extract_hours(Fetched(url=SOURCES["library_hours"].url, body=body, content_type="application/json"))
    assert text.splitlines()[0] == "ASU Library hours for 2026-11-01 to 2026-11-07, Arizona time."
    hayden = line_with(text, "Hayden Library - ASU Faculty, Staff and Students:")
    assert "Thursday 2026-11-05 7am - 12am" in hayden
    assert "Sunday 2026-11-01 10am - 12am" in hayden
    assert line_with(text, "Visitors").startswith("Hayden Library - ASU Faculty, Staff and Students > Visitors:")
    assert "Saturday 2026-11-07 Closed" in line_with(text, "Noble Library")


def test_library_hours_fall_back_to_page_text():
    fetched = page("events.md")
    assert extract_hours(fetched) == fetched.text


def test_events_keep_name_date_and_location_together():
    text = extract_events(page("events.md"))
    welcome = line_with(text, "Sun Devil Welcome")
    assert "Thursday, August 21, 2025 5:00 p.m. - 7:00 p.m." in welcome
    assert "Old Main Lawn, Tempe campus" in welcome
    assert "Online via Zoom" in line_with(text, "Graduate Research Showcase")


def test_courses_keep_number_title_and_units_together():
    text = extract_courses(page("courses.md"))
    assert "CSE 110 | Principles of Programming | 3 units" in text
    assert "ACC 494 | Special Topics in Accounting | 1 unit" in text
    assert "https://" not in text


def test_dining_hours_pair_each_day_with_its_hours():
    text = extract_dining_hours(page("dining_hours.md"))
    assert "Monday - Thursday 7:00 a.m. - 9:00 p.m." in line_with(text, "Verde Dining Pavilion")
    assert "Saturday Closed" in line_with(text, "Starbucks")
    assert "&amp;" not in text


def test_scholarships_keep_award_deadline_and_eligibility_together():
    text = extract_scholarships(page("scholarships.md"))
    nau = line_with(text, "New American University Scholarship")
    assert "Award $8,500 per year" in nau and "Deadline February 1, 2026" in nau
    assert "**" not in text


def test_news_keeps_headline_date_and_summary_together():
    text = extract_news(page("news.md"))
    assert "September 3, 2025" in line_with(text, "biodesign building")
    assert "](" not in text


def test_shuttles_keep_route_stops_and_running_times_together():
    text = extract_shuttles(page("shuttles.md"))
    downtown = line_with(text, "Tempe - Downtown Phoenix")
    assert "Stops Tempe Transit Center, Taylor Place, University Center" in downtown
    assert "| ---" not in text


def test_jobs_keep_title_department_pay_and_closing_date_together():
    text = extract_jobs(page("jobs.md"))
    assistant = line_with(text, "Student Office Assistant")
    assert "Pay $15.50 per hour" in assistant and "Closes September 19, 2025" in assistant
    assert "Closes Open until filled" in line_with(text, "Rec Center Lifeguard")


def test_sports_keep_fixture_opponent_date_and_venue_together():
    text = extract_sports(page("sports.md"))
    texas_tech = line_with(text, "Texas Tech")
    assert texas_tech.startswith("Football") and "Date September 13, 2025" in texas_tech


@pytest.mark.parametrize("key", sorted(set(SOURCES) - {page.key for page in PAGES}))
def test_registered_source_carries_its_extractor(key):
    assert callable(SOURCES[key].extractor)


@pytest.mark.parametrize(
    "extractor",
    [
        extract_hours,
        extract_events,
        extract_courses,
        extract_scholarships,
        extract_news,
        extract_shuttles,
        extract_jobs,
        extract_sports,
    ],
)
def test_extractors_fall_back_to_the_raw_body(extractor):
    html = b"<html><body><main><p>CSE 110: Principles of Programming (3)</p></main></body></html>"
    fetched = Fetched(url="https://example.invalid/page", body=html, content_type="text/html")
    assert "Principles of Programming" in extractor(fetched)


def test_an_empty_extraction_yields_no_chunks():
    empty = Fetched(url="https://example.invalid/empty", body=b"", content_type="text/markdown", text="   \n\n")
    assert chunk_text(extract_hours(empty)) == []


def test_term_codes():
    assert term_code("Fall 2024") == "2247"
    assert term_code("Spring 2025") == "2251"
    assert term_code("fall 2026") == "2267"
    for bad in ("Fall", "Autumn 2026", ""):
        with pytest.raises(QueryError, match="term"):
            term_code(bad)


def test_live_sources_registered():
    assert set(QUERY_SOURCES) == {
        "courses",
        "course_catalog",
        "scholarships",
        "events",
        "news",
        "library_hours",
        "study_rooms",
        "sports",
        "sports_news",
        "shuttles",
        "campus_map",
        "clubs",
        "club_events",
        "social_media",
        "dining",
        "jobs",
        "web",
    }


def test_urls_carry_the_given_filters():
    assert url_for(QUERY_SOURCES["sports"], {"sport": "Men's Basketball"}) == (
        "https://thesundevils.com/sports/mens-basketball/schedule"
    )
    assert url_for(QUERY_SOURCES["news"], {}) == "https://news.asu.edu/"
    scholarships = url_for(QUERY_SOURCES["scholarships"], {"citizenship": "US Citizen", "focus": "STEM"})
    assert "field_citizenship_status=75" in scholarships and "field_focus=55" in scholarships
    rooms = url_for(QUERY_SOURCES["study_rooms"], {"library": "Hayden", "date": "2026-09-14"})
    assert "lid=13858" in rooms and "date=2026-09-14" in rooms


def test_parameters_are_checked_before_fetching():
    with pytest.raises(QueryError, match="needs: term"):
        url_for(QUERY_SOURCES["courses"], {"keywords": "CSE 310"})
    with pytest.raises(QueryError, match="no parameter"):
        url_for(QUERY_SOURCES["courses"], {"term": "Fall 2026", "subject": "CSE"})
    with pytest.raises(QueryError, match="takes: nothing"):
        url_for(QUERY_SOURCES["library_hours"], {"library": "hayden"})
    with pytest.raises(QueryError, match="undergraduate"):
        url_for(QUERY_SOURCES["courses"], {"term": "Fall 2026", "level": "phd"})
    with pytest.raises(QueryError, match="date must look like"):
        url_for(QUERY_SOURCES["study_rooms"], {"library": "hayden", "date": "Sep 14"})
    with pytest.raises(QueryError, match="campus"):
        url_for(QUERY_SOURCES["dining"], {"campus": "polytechnic"})
    validate_params(QUERY_SOURCES["courses"], {"term": "Fall 2026", "days": "Monday, WEDNESDAY"})
    with pytest.raises(QueryError, match="takes one value"):
        validate_params(QUERY_SOURCES["shuttles"], {"route": "mercado, polytechnic-tempe"})


def test_a_live_source_reuses_the_scheduled_extractor():
    assert QUERY_SOURCES["library_hours"].extractor is SOURCES["library_hours"].extractor


def test_a_source_sets_exactly_one_way_to_be_fetched():
    with pytest.raises(ValueError, match="exactly one"):
        QuerySource(key="x", description="x", params=())


def test_a_form_page_keeps_its_results():
    html = b"<main><form><ul><li>Robotics Club</li></ul></form></main>"
    fetched = Fetched(url="https://x.test", body=html, content_type="text/html")
    assert "Robotics Club" in form_page_text(fetched)
    assert "Robotics Club" not in extract_text(html)


def test_shuttle_times_in_arizona_time():
    from modules.knowledge.submodules.asu.params import ARIZONA
    from modules.knowledge.submodules.asu.queries.shuttles import render

    now = datetime.datetime(2026, 9, 12, 16, 0, tzinfo=ARIZONA)

    def at(hour, minute):
        return int(datetime.datetime(2026, 9, 12, hour, minute, tzinfo=ARIZONA).timestamp())

    routes = [{"routeID": 1, "longName": "Mercado"}, {"routeID": 2, "longName": "Polytechnic-Tempe"}]
    stops = [{"stopID": 10, "longName": "Lot 37"}, {"stopID": 11, "longName": "SIM Building"}]
    etas = [
        {"stopID": 10, "routeID": 2, "ETA1": at(16, 54), "ETA2": at(18, 54)},
        {"stopID": 11, "routeID": 2, "ETA1": at(16, 44), "ETA2": 0},
    ]
    out = render(routes, stops, etas, None, now)
    assert "as of 4:00 PM" in out
    assert out.index("SIM Building: next 4:44 PM") < out.index("Lot 37: next 4:54 PM, then 6:54 PM")


def test_campus_places_are_plain_and_linked():
    from modules.knowledge.submodules.asu.queries.campus_map import render

    hayden = {
        "attributes": {"Name": "Hayden Library", "Type": "Library", "Description": "<p>Books &amp; more</p>"},
        "geometry": {"x": -111.935242, "y": 33.418938},
    }
    out = render("hayden", [hayden, hayden])
    assert out.count("Hayden Library") == 1 and "Books & more" in out
    assert "query=33.418938,-111.935242" in out


def test_feeds_are_narrowed():
    from modules.knowledge.submodules.asu.queries.social_media import list_posts
    from modules.knowledge.submodules.asu.queries.sports_news import list_official

    rss = ET.fromstring(  # nosec B314 - literal test input
        "<rss><channel>"
        "<item><title>Football wins</title><link>https://t/1</link>"
        "<pubDate>Sat, 12 Sep 2026 03:55:21 GMT</pubDate><sports>Football</sports></item>"
        "<item><title>Volleyball wins</title><link>https://t/2</link><sports>Volleyball</sports></item>"
        "</channel></rss>"
    )
    assert list_official(rss, "football", "") == ["Fri Sep 11, 2026 | Football wins | https://t/1"]
    atom = ET.fromstring(  # nosec B314 - literal test input
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Football intro</title>'
        '<link href="https://y/1"/><published>2026-09-12T15:45:23+00:00</published></entry>'
        '<entry><title>Scholarships</title><link href="https://y/2"/></entry></feed>'
    )
    assert len(list_posts(atom, "football")) == 1 and len(list_posts(atom, "")) == 2


def test_web_results():
    from modules.knowledge.submodules.web.query import render

    found = {
        "answers": [{"answer": "ASU beat Morgan State 70-7."}],
        "results": [
            {"url": "https://a.test/s", "title": "Schedule", "content": "<b>Sun Devil</b> &amp; more"},
            {"url": "https://a.test/s", "title": "duplicate"},
        ],
    }
    out = render("asu football", found, limit=8, snippet_chars=300)
    assert "Answer: ASU beat Morgan State 70-7." in out and "Sun Devil & more" in out
    assert "duplicate" not in out
    with pytest.raises(QueryError, match="duckduckgo"):
        render("x", {"results": [], "unresponsive_engines": [["duckduckgo", "CAPTCHA"]]}, 8, 300)


def test_class_search_reads_sections_and_seats_from_the_api(monkeypatch):
    from modules.knowledge.content import http
    from modules.knowledge.submodules.asu.queries import courses

    seen: dict = {}
    row = {
        "CLAS": {
            "SUBJECT": "CSE",
            "CATALOGNBR": "310",
            "TITLE": "Data Structures",
            "CLASSNBR": "11198",
            "STARTTIME": "9:00 AM",
            "ENDTIME": "10:15 AM",
            "INSTRUCTORSLIST": ["Ada"],
        },
        "DAYLIST": ["M W"],
        "LOCATIONBUILDING": [{"ADDRESS": "Coor Hall 170"}],
        "seatInfo": {"ENRL_CAP": 150, "ENRL_TOT": 120},
    }
    full = {**row, "seatInfo": {"ENRL_CAP": 75, "ENRL_TOT": 75}}

    def fake(url, headers=None):
        seen.update(url=url, headers=headers)
        return {"classes": [row, full]}

    monkeypatch.setattr(http, "get_json", fake)
    page, text = courses.answer({"term": "Spring 2027", "keywords": "CSE 310", "open_only": "true"})
    assert "subject=CSE" in seen["url"] and "catalogNbr=310" in seen["url"] and "term=2271" in seen["url"]
    assert seen["headers"] == {"Authorization": "Bearer null"}
    assert page.startswith("https://catalog.apps.asu.edu/catalog/classes/classlist?")
    assert (
        text
        == "CSE 310: Data Structures | class 11198 | M W 9:00 AM-10:15 AM | Coor Hall 170 | Ada | 30 of 150 seats open"
    )


def test_course_catalog_reads_hours_and_prerequisites(monkeypatch):
    from modules.knowledge.content import http
    from modules.knowledge.submodules.asu.queries import course_catalog

    course = {
        "SUBJECT": "CSE",
        "CATALOGNBR": "340",
        "COURSETITLELONG": "Programming Languages",
        "HOURS": "3",
        "COLLEGEMAP": [{"INFO": {"ENROLLREQ": "Prerequisite(s): CSE 310"}}],
        "DESCRLONG": "Syntax and semantics.",
    }
    monkeypatch.setattr(http, "get_json", lambda url, headers=None: [course])
    page, text = course_catalog.answer({"keywords": "machine learning", "term": "Fall 2026"})
    assert "keywords=machine+learning" in page
    assert text == "CSE 340: Programming Languages | 3 credit hours | Prerequisite(s): CSE 310 | Syntax and semantics."
    monkeypatch.setattr(http, "get_json", lambda url, headers=None: [])
    with pytest.raises(QueryError, match="no course"):
        course_catalog.answer({"keywords": "CSE 999", "term": "Fall 2026"})
