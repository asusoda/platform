"""One stand-in for a requests.Response."""

import requests


class FakeResponse:
    """A response with a JSON body and a status code. raise_for_status raises for 400 and above, as requests does."""

    def __init__(self, body=None, status_code: int = 200, headers: dict | None = None) -> None:
        self.body = body
        self.status_code = status_code
        self.headers = headers or {}

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    def json(self):
        return self.body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} answered")
