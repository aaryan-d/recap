"""SQLAlchemy 2.x models for Media Wrapped (PostgreSQL).

Design rules encoded here:
- All timestamps are UTC (timestamptz).
- JSONB for raw payloads / stats snapshots.
- raw_events is append-only and dedupes on (source_type, source_event_id)
  ONLY — never on (artist, title, timestamp); legitimate repeat plays survive.
- Enum-like columns use CHECK constraints (portable, no pg enums to evolve).
- source_connections stores credential env-var NAMES only, never values.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

SOURCE_TYPES = ("tautulli", "pms", "ytmusicapi", "takeout")
DURATION_PROVENANCE = ("measured", "canonical", "estimated")
MATCH_CONFIDENCE = ("high", "medium", "low")
SYNC_STATUSES = ("ok", "failed", "partial")


class Base(DeclarativeBase):
    pass


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(Text, nullable=False)  # IANA string
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SourceConnection(Base):
    __tablename__ = "source_connections"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('tautulli', 'pms', 'ytmusicapi', 'takeout')",
            name="ck_source_connections_source_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # NAME of the env var / secret holding the credential. NEVER the value.
    credential_ref: Mapped[str] = mapped_column(Text, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    profile: Mapped[Profile] = relationship()


class RawEvent(Base):
    """Append-only, immutable raw event. Never updated or deleted by sync."""

    __tablename__ = "raw_events"
    __table_args__ = (
        UniqueConstraint(
            "source_type", "source_event_id", name="uq_raw_events_source_event"
        ),
        CheckConstraint(
            "source_type IN ('tautulli', 'pms', 'ytmusicapi', 'takeout')",
            name="ck_raw_events_source_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_event_id: Mapped[str] = mapped_column(Text, nullable=False)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Normalized "artist|title" fingerprint; NULL-artist events never link.
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    isrc: Mapped[str | None] = mapped_column(Text)
    mbid: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    source_ids: Mapped[list["TrackSourceId"]] = relationship(back_populates="track")


class TrackSourceId(Base):
    __tablename__ = "track_source_ids"
    __table_args__ = (
        UniqueConstraint(
            "source_type", "provider_item_id", name="uq_track_source_ids_source_item"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_item_id: Mapped[str] = mapped_column(Text, nullable=False)

    track: Mapped[Track] = relationship(back_populates="source_ids")


class ManualOverride(Base):
    __tablename__ = "manual_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    field: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PlayEvent(Base):
    """Normalized canonical facts derived from raw_events."""

    __tablename__ = "play_events"
    __table_args__ = (
        UniqueConstraint("raw_event_id", name="uq_play_events_raw_event"),
        CheckConstraint(
            "source_type IN ('tautulli', 'pms', 'ytmusicapi', 'takeout')",
            name="ck_play_events_source_type",
        ),
        CheckConstraint(
            "duration_provenance IS NULL OR duration_provenance IN "
            "('measured', 'canonical', 'estimated')",
            name="ck_play_events_duration_provenance",
        ),
        CheckConstraint(
            "match_confidence IS NULL OR match_confidence IN ('high', 'medium', 'low')",
            name="ck_play_events_match_confidence",
        ),
        CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="ck_play_events_duration_nonneg"),
        CheckConstraint(
            "completion_percent IS NULL OR (completion_percent >= 0 AND completion_percent <= 100)",
            name="ck_play_events_completion_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    provider_item_id: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    artist: Mapped[str | None] = mapped_column(Text)
    album: Mapped[str | None] = mapped_column(Text)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    listened_seconds: Mapped[int | None] = mapped_column(Integer)
    completion_percent: Mapped[int | None] = mapped_column(Integer)
    player: Mapped[str | None] = mapped_column(Text)
    product: Mapped[str | None] = mapped_column(Text)
    platform: Mapped[str | None] = mapped_column(Text)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"))
    match_confidence: Mapped[str | None] = mapped_column(String(16))
    duration_provenance: Mapped[str | None] = mapped_column(String(16))
    raw_event_id: Mapped[int] = mapped_column(
        ForeignKey("raw_events.id", ondelete="CASCADE"), nullable=False
    )

    track: Mapped[Track | None] = relationship()


class SyncRun(Base):
    __tablename__ = "sync_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ok', 'failed', 'partial')", name="ck_sync_runs_status"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    events_ingested: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cursor_before: Mapped[str | None] = mapped_column(Text)
    cursor_after: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)


class SyncCursor(Base):
    """Watermark per (source_type, profile_id)."""

    __tablename__ = "sync_cursors"
    __table_args__ = (
        UniqueConstraint("source_type", "profile_id", name="uq_sync_cursors_source_profile"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    # ISO-8601 UTC timestamp of the newest event seen so far.
    watermark: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class YearlyRecap(Base):
    __tablename__ = "yearly_recaps"
    __table_args__ = (
        UniqueConstraint("profile_id", "year", "version", name="uq_yearly_recaps_profile_year_version"),
        CheckConstraint("year BETWEEN 2000 AND 2100", name="ck_yearly_recaps_year_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    stats: Mapped[dict] = mapped_column(JSONB, nullable=False)
    narrative: Mapped[str | None] = mapped_column(Text)
    stats_hash: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
