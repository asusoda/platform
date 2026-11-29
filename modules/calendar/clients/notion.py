"""Notion API client for an org's events database. An org can bring its own integration token."""

from typing import cast

from notion_client import APIResponseError
from notion_client import Client as NotionClient
from notion_client.helpers import collect_paginated_api
from sentry_sdk import set_context, start_transaction

from core.config import config
from core.log import get_logger

from ..errors import APIErrorHandler
from ..events import PROPERTIES, Property
from ..tracing import operation_span

logger = get_logger(__name__)


class NotionCalendarClient:
    """Client for Notion calendar-related operations."""

    def __init__(self, logger_instance=None, token: str | None = None):
        self.logger = logger_instance or logger
        # An org's own integration token if given, else the instance-wide NOTION_API_KEY
        self.notion: NotionClient = NotionClient(auth=token or config.NOTION_API_KEY)
        self.error_handler = APIErrorHandler(self.logger, "NotionCalendarClient")

    def fetch_events(self, database_id: str, parent_transaction=None) -> list[dict] | None:
        """Fetch published events from Notion with pagination and error handling."""
        op_name = "fetch_notion_events"
        self.error_handler.operation_name = op_name

        current_transaction = parent_transaction or start_transaction(op="notion", name=f"{op_name}_independent")

        with operation_span(
            current_transaction, op="notion_api", description=op_name, logger=self.logger
        ) as transaction:
            self.error_handler.transaction = transaction
            context_data = {"database_id": database_id}
            set_context("notion_query", context_data)
            self.logger.info(f"Fetching all published Notion events from database {database_id} using pagination.")

            try:
                query_filter = {
                    "property": "Published",
                    "checkbox": {"equals": True},
                }

                with operation_span(
                    transaction, op="api_call", description="notion.data_sources.query", logger=self.logger
                ) as span:
                    all_events = collect_paginated_api(
                        self.notion.data_sources.query,
                        data_source_id=database_id,
                        filter=query_filter,
                    )
                    span.set_data("event_count", len(all_events))

                self.logger.info(
                    f"Fetched a total of {len(all_events)} Notion events via pagination from {database_id}."
                )
                return all_events

            except APIResponseError as error:
                return self.error_handler.handle_notion_error(error, context_data)
            except Exception as e:
                return self.error_handler.handle_generic_error(e, context_data)
            finally:
                self.error_handler.transaction = None

    def missing_properties(self, data_source_id: str) -> list[Property] | None:
        """Each property of PROPERTIES that the data source lacks or has with another type. None when Notion fails."""
        try:
            source = cast(dict, self.notion.data_sources.retrieve(data_source_id=data_source_id))
        except Exception as e:
            self.logger.warning(
                "notion properties not read data_source=%s error=%s: %s", data_source_id, type(e).__name__, e
            )
            return None
        found = {name: (prop or {}).get("type") for name, prop in (source.get("properties") or {}).items()}
        return [p for p in PROPERTIES if found.get(p.name) != p.type]
