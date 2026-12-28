"""The error a module's service raises when a request cannot be served."""


# the services know nothing about flask. they just raise this with a message a person can read, and whoever called
# (a route, a tool, the cli) turns it into its own kind of answer.
class ServiceError(Exception):
    """A refused or failed request. status is the HTTP status routes and tools answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status
