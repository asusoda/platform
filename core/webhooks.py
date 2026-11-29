"""The old name of core.events. core/jobs.py still imports it to send job.failed; remove it with that import."""

from core.events import RED, Message, emit

__all__ = ("RED", "Message", "emit")
