"""Google Calendar API client. An org can bring its own service account.

Each method returns None (or a failed count) when Google refuses or fails, and logs why with the calendar id.
"""

from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from core.config import config
from core.log import get_logger

logger = get_logger(__name__)

# googleapiclient retries connection errors and 5xx/429 with exponential backoff.
EXECUTE_RETRIES = 3
BATCH_SIZE = 900
EVENTS_PER_PAGE = 250


def _error_reason(error: Exception) -> str:
    """The HTTP status and reason of a Google error, or the exception type and text."""
    if isinstance(error, HttpError):
        return f"HTTP {error.resp.status}: {getattr(error, 'error_details', None) or error.reason}"
    return f"{type(error).__name__}: {error}"


class GoogleCalendarClient:
    """The Google Calendar calls the sync and the setup make."""

    SCOPES = ["https://www.googleapis.com/auth/calendar", "https://www.googleapis.com/auth/calendar.events"]

    def __init__(self, logger_instance=None, service_account_info: dict | None = None):
        self.logger = logger_instance or logger
        # build() adds the API methods at runtime, so the client has no static type
        self._service: Any = None
        # An org's own service account; None means the instance-wide GOOGLE_SERVICE_ACCOUNT.
        self.service_account_info = service_account_info

    def get_service(self) -> Any:
        """The authenticated Calendar API, made on first use. None when the account is missing or refused."""
        if self._service:
            return self._service
        info = config.GOOGLE_SERVICE_ACCOUNT if self.service_account_info is None else self.service_account_info
        if not info:
            self.logger.error("google calendar: no service account (org secret or google-secret.json)")
            return None
        try:
            credentials = service_account.Credentials.from_service_account_info(info, scopes=self.SCOPES)
            self._service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        except Exception as error:
            self.logger.error(
                "google calendar: service account refused org_key=%s %s",
                bool(self.service_account_info),
                _error_reason(error),
            )
            return None
        return self._service

    def create_event(self, calendar_id: str, event_data: dict, notion_page_id: str) -> tuple[str, str] | None:
        """Create the event of a Notion page. Returns (jump_url, event id), or None when Google fails."""
        service = self.get_service()
        if not service:
            return None
        event_data["extendedProperties"] = {"private": {"notionPageId": notion_page_id}}
        try:
            created = (
                service.events().insert(calendarId=calendar_id, body=event_data).execute(num_retries=EXECUTE_RETRIES)
            )
        except Exception as error:
            self.logger.error(
                "google event not created calendar=%s page=%s %s", calendar_id, notion_page_id, _error_reason(error)
            )
            return None
        self.logger.info(
            "google event created calendar=%s page=%s event=%s", calendar_id, notion_page_id, created["id"]
        )
        return created.get("htmlLink"), created["id"]

    def update_event(self, calendar_id: str, event_id: str, event_data: dict, notion_page_id: str) -> str | None:
        """Replace the event with event_data. Returns its jump_url, or None when Google fails."""
        service = self.get_service()
        if not service:
            return None
        event_data.setdefault("extendedProperties", {}).setdefault("private", {})["notionPageId"] = notion_page_id
        try:
            updated = (
                service.events()
                .update(calendarId=calendar_id, eventId=event_id, body=event_data)
                .execute(num_retries=EXECUTE_RETRIES)
            )
        except Exception as error:
            self.logger.error(
                "google event not updated calendar=%s event=%s %s", calendar_id, event_id, _error_reason(error)
            )
            return None
        self.logger.info("google event updated calendar=%s page=%s event=%s", calendar_id, notion_page_id, event_id)
        return updated.get("htmlLink")

    def get_all_events(self, calendar_id: str, time_min: str | None = None) -> list[dict] | None:
        """Every event of the calendar that ends after time_min, all pages. None when Google fails."""
        service = self.get_service()
        if not service:
            return None
        events: list[dict] = []
        page_token = None
        try:
            while True:
                request = service.events().list(
                    calendarId=calendar_id,
                    singleEvents=True,
                    showDeleted=False,
                    pageToken=page_token,
                    timeMin=time_min,
                    maxResults=EVENTS_PER_PAGE,
                )
                page = request.execute(num_retries=EXECUTE_RETRIES)
                events.extend(page.get("items", []))
                page_token = page.get("nextPageToken")
                if not page_token:
                    break
        except Exception as error:
            self.logger.error("google events not read calendar=%s %s", calendar_id, _error_reason(error))
            return None
        self.logger.info("google events read calendar=%s count=%s", calendar_id, len(events))
        return events

    # one request with up to 900 deletes in it, instead of 900 requests.
    def batch_delete_events(
        self, calendar_id: str, event_ids: list[str], description: str = "delete"
    ) -> tuple[int, int]:
        """Delete the events in Google batch requests. Returns (deleted, failed). A failed batch fails all its events."""
        if not event_ids:
            return 0, 0
        service = self.get_service()
        if not service:
            return 0, len(event_ids)
        deleted = failed = 0

        def on_deleted(request_id, response, error):
            nonlocal deleted, failed
            if error:
                failed += 1
                self.logger.warning("google event not deleted calendar=%s %s", calendar_id, _error_reason(error))
            else:
                deleted += 1

        for start in range(0, len(event_ids), BATCH_SIZE):
            chunk = event_ids[start : start + BATCH_SIZE]
            batch = service.new_batch_http_request(callback=on_deleted)
            for event_id in chunk:
                batch.add(service.events().delete(calendarId=calendar_id, eventId=event_id))
            try:
                batch.execute(num_retries=EXECUTE_RETRIES)
            except Exception as error:
                failed += len(chunk)
                self.logger.error(
                    "google batch failed calendar=%s size=%s %s", calendar_id, len(chunk), _error_reason(error)
                )
        self.logger.info("google %s calendar=%s deleted=%s failed=%s", description, calendar_id, deleted, failed)
        return deleted, failed

    def create_calendar(
        self, calendar_name: str, description: str | None = None, timezone: str = "America/Phoenix"
    ) -> dict | None:
        """Create a calendar owned by the service account. None when Google fails."""
        service = self.get_service()
        if not service:
            return None
        body = {"summary": calendar_name, "timeZone": timezone}
        if description:
            body["description"] = description
        try:
            created = service.calendars().insert(body=body).execute(num_retries=EXECUTE_RETRIES)
        except Exception as error:
            self.logger.error("google calendar not created name=%s %s", calendar_name, _error_reason(error))
            return None
        self.logger.info("google calendar created name=%s id=%s", calendar_name, created["id"])
        return created
