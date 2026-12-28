"""Notion API client for an org's events database. An org can bring its own integration token."""

from typing import cast

from notion_client import APIResponseError
from notion_client import Client as NotionClient
from notion_client.helpers import collect_paginated_api

from core.config import config
from core.log import get_logger

from ..events import PROPERTIES, Property

logger = get_logger(__name__)


class NotionCalendarClient:
    """Reads the events database of an org."""

    def __init__(self, logger_instance=None, token: str | None = None):
        self.logger = logger_instance or logger
        # An org's own integration token if given, else the instance-wide NOTION_API_KEY
        self.notion: NotionClient = NotionClient(auth=token or config.NOTION_API_KEY)

    def fetch_events(self, database_id: str) -> list[dict] | None:
        """The pages with Published checked, all pages. None when Notion fails."""
        try:
            events = collect_paginated_api(
                self.notion.data_sources.query,
                data_source_id=database_id,
                filter={"property": "Published", "checkbox": {"equals": True}},
            )
        except APIResponseError as error:
            self.logger.error("notion events not read data_source=%s code=%s: %s", database_id, error.code, error)
            return None
        except Exception as error:
            self.logger.error("notion events not read data_source=%s %s: %s", database_id, type(error).__name__, error)
            return None
        self.logger.info("notion events read data_source=%s count=%s", database_id, len(events))
        return events

    def missing_properties(self, data_source_id: str) -> list[Property] | None:
        """Each property of PROPERTIES that the data source lacks or has with another type. None when Notion fails."""
        try:
            source = cast(dict, self.notion.data_sources.retrieve(data_source_id=data_source_id))
        except Exception as error:
            self.logger.warning(
                "notion properties not read data_source=%s error=%s: %s", data_source_id, type(error).__name__, error
            )
            return None
        found = {name: (prop or {}).get("type") for name, prop in (source.get("properties") or {}).items()}
        return [wanted for wanted in PROPERTIES if found.get(wanted.name) != wanted.type]
