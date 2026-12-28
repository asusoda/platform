"""Numbers from the environment. A value that is missing or makes no sense gives the default."""

import os


def env_int(name: str, default: int, *, low: int = 1, high: int | None = None) -> int:
    """The whole number in the environment variable name, or default when it is not a number from low to high."""
    try:
        value = int(os.environ.get(name, default))
    except ValueError:
        return default
    if value < low or (high is not None and value > high):
        return default
    return value
