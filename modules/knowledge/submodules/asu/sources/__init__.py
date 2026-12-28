"""ASU pages crawled on a schedule: one module per source with its own extractor, plus static pages."""

from modules.knowledge.content.types import Source
from modules.knowledge.submodules.asu.sources import (
    courses,
    dining_hours,
    events,
    jobs,
    library_hours,
    news,
    pages,
    scholarships,
    shuttles,
    sports,
)

_MODULES = (library_hours, events, courses, scholarships, news, shuttles, jobs, sports)

_ALL: tuple[Source, ...] = (
    *(module.SOURCE for module in _MODULES),
    *dining_hours.SOURCES,
    *pages.PAGES,
)

SOURCES: dict[str, Source] = {source.key: source for source in _ALL}

if len(SOURCES) != len(_ALL):
    raise ValueError("two sources share a key")
