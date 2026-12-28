from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm.attributes import flag_modified

from core.db import Base
from core.time import iso


class Organization(Base):
    """Model representing a Discord organization/guild."""

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # URL-friendly prefix for the organization
    prefix: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)

    guild_id: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(String(500))
    icon_url: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True)
    config: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)  # Store organization-specific settings
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )
    # Changed to String since Discord role IDs are strings
    officer_role_id: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Calendar-related fields
    # Google Calendar ID for this org
    google_calendar_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Notion database ID for this org
    notion_database_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Whether calendar sync is enabled
    calendar_sync_enabled: Mapped[bool | None] = mapped_column(Boolean, default=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # Last successful sync timestamp
    # The org's sync schedule in TIMEZONE. Null is CALENDAR_SYNC_CRON, else daily at 06:00
    calendar_sync_cron: Mapped[str | None] = mapped_column(String(100), nullable=True)
    calendar_last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # The reason the last sync failed, null after a sync that worked
    calendar_last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    # The Notion properties that the last sync found missing or of another type, such as ["Date (date)"]
    calendar_missing_properties: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    def section(self, name: str) -> dict[str, Any]:
        """A copy of one part of config, such as "branding". Empty when it is not set."""
        saved = (self.config or {}).get(name)
        return dict(saved) if isinstance(saved, dict) else {}

    # sqlalchemy only notices "org.config = something". change a value inside the dict and it thinks nothing
    # happened, and nothing gets saved. so always put in a new dict and say out loud that it changed.
    def set_section(self, name: str, values: dict[str, Any] | None) -> None:
        """Replace one part of config. None removes it. The caller commits."""
        config = dict(self.config or {})
        if values is None:
            config.pop(name, None)
        else:
            config[name] = values
        self.config = config
        flag_modified(self, "config")

    def __repr__(self):
        return f"<Organization(name='{self.name}', guild_id='{self.guild_id}')>"

    def to_dict(self):
        """Convert organization to dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "prefix": self.prefix,
            "guild_id": self.guild_id,
            "description": self.description,
            "icon_url": self.icon_url,
            "is_active": self.is_active,
            "config": self.config,
            "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
            "officer_role_id": self.officer_role_id,
            "google_calendar_id": self.google_calendar_id,
            "notion_database_id": self.notion_database_id,
            "calendar_sync_enabled": self.calendar_sync_enabled,
            "last_sync_at": iso(self.last_sync_at),
        }
