"""initial schema — all Media Wrapped tables

Creates the full M2 schema on PostgreSQL: profiles, source_connections,
raw_events (append-only, dedupe on (source_type, source_event_id) ONLY),
tracks / track_source_ids / manual_overrides, play_events, sync_runs,
sync_cursors, yearly_recaps, audit_log. Real constraints throughout
(NOT NULL, FKs, UNIQUE, CHECK for enum-like columns). All timestamps UTC.

Revision ID: 0001
Revises:
Create Date: 2026-12-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_table(
        "source_connections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(32), nullable=False),
        # NAME of the env var / secret holding the credential. NEVER the value.
        sa.Column("credential_ref", sa.Text(), nullable=False),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "source_type IN ('tautulli', 'pms', 'ytmusicapi', 'takeout')",
            name="ck_source_connections_source_type",
        ),
    )
    op.create_index("ix_source_connections_profile_id", "source_connections", ["profile_id"])

    op.create_table(
        "raw_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("source_event_id", sa.Text(), nullable=False),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        # Dedupe on source-event identity ONLY. NEVER on
        # (artist, title, timestamp) — legitimate repeat plays must survive.
        sa.UniqueConstraint("source_type", "source_event_id", name="uq_raw_events_source_event"),
        sa.CheckConstraint(
            "source_type IN ('tautulli', 'pms', 'ytmusicapi', 'takeout')",
            name="ck_raw_events_source_type",
        ),
    )
    op.create_index("ix_raw_events_profile_id", "raw_events", ["profile_id"])

    op.create_table(
        "tracks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("fingerprint", sa.Text(), nullable=False, unique=True),
        sa.Column("isrc", sa.Text(), nullable=True),
        sa.Column("mbid", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_table(
        "track_source_ids",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "track_id",
            sa.Integer(),
            sa.ForeignKey("tracks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("provider_item_id", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "source_type", "provider_item_id", name="uq_track_source_ids_source_item"
        ),
    )
    op.create_index("ix_track_source_ids_track_id", "track_source_ids", ["track_id"])

    op.create_table(
        "manual_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "track_id",
            sa.Integer(),
            sa.ForeignKey("tracks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("field", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_manual_overrides_track_id", "manual_overrides", ["track_id"])

    op.create_table(
        "play_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("started_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider_item_id", sa.Text(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("artist", sa.Text(), nullable=True),
        sa.Column("album", sa.Text(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("listened_seconds", sa.Integer(), nullable=True),
        sa.Column("completion_percent", sa.Integer(), nullable=True),
        sa.Column("player", sa.Text(), nullable=True),
        sa.Column("product", sa.Text(), nullable=True),
        sa.Column("platform", sa.Text(), nullable=True),
        sa.Column("track_id", sa.Integer(), sa.ForeignKey("tracks.id"), nullable=True),
        sa.Column("match_confidence", sa.String(16), nullable=True),
        sa.Column("duration_provenance", sa.String(16), nullable=True),
        sa.Column(
            "raw_event_id",
            sa.Integer(),
            sa.ForeignKey("raw_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("raw_event_id", name="uq_play_events_raw_event"),
        sa.CheckConstraint(
            "source_type IN ('tautulli', 'pms', 'ytmusicapi', 'takeout')",
            name="ck_play_events_source_type",
        ),
        sa.CheckConstraint(
            "duration_provenance IS NULL OR duration_provenance IN "
            "('measured', 'canonical', 'estimated')",
            name="ck_play_events_duration_provenance",
        ),
        sa.CheckConstraint(
            "match_confidence IS NULL OR match_confidence IN ('high', 'medium', 'low')",
            name="ck_play_events_match_confidence",
        ),
        sa.CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="ck_play_events_duration_nonneg",
        ),
        sa.CheckConstraint(
            "completion_percent IS NULL OR (completion_percent >= 0 AND completion_percent <= 100)",
            name="ck_play_events_completion_range",
        ),
    )
    op.create_index("ix_play_events_profile_id", "play_events", ["profile_id"])
    op.create_index("ix_play_events_started_at_utc", "play_events", ["started_at_utc"])

    op.create_table(
        "sync_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("events_ingested", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("cursor_before", sa.Text(), nullable=True),
        sa.Column("cursor_after", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('ok', 'failed', 'partial')", name="ck_sync_runs_status"),
    )
    op.create_index("ix_sync_runs_profile_id", "sync_runs", ["profile_id"])

    op.create_table(
        "sync_cursors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # ISO-8601 UTC timestamp of the newest event seen so far.
        sa.Column("watermark", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "source_type", "profile_id", name="uq_sync_cursors_source_profile"
        ),
    )

    op.create_table(
        "yearly_recaps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "profile_id",
            sa.Integer(),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("narrative", sa.Text(), nullable=True),
        sa.Column("stats_hash", sa.Text(), nullable=False),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "profile_id", "year", "version", name="uq_yearly_recaps_profile_year_version"
        ),
        sa.CheckConstraint("year BETWEEN 2000 AND 2100", name="ck_yearly_recaps_year_range"),
    )
    op.create_index("ix_yearly_recaps_profile_id", "yearly_recaps", ["profile_id"])

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def downgrade() -> None:
    # Drop in reverse dependency order.
    op.drop_table("audit_log")
    op.drop_table("yearly_recaps")
    op.drop_table("sync_cursors")
    op.drop_table("sync_runs")
    op.drop_table("play_events")
    op.drop_table("manual_overrides")
    op.drop_table("track_source_ids")
    op.drop_table("tracks")
    op.drop_table("raw_events")
    op.drop_table("source_connections")
    op.drop_table("profiles")
