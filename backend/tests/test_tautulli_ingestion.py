"""Acceptance: a Plex (Tautulli) test play lands with expected fields."""

from datetime import datetime, timezone

from sqlalchemy import select

from app.models import PlayEvent, RawEvent, SyncCursor, SyncRun
from tests.conftest import make_sync_engine, make_tautulli_adapter

UTC = timezone.utc


def test_plex_test_play_lands_with_expected_fields(session, session_factory, profile_id):
    engine = make_sync_engine(session_factory, {"tautulli": make_tautulli_adapter()})
    result = engine.run(profile_id, "tautulli")

    assert result.status == "ok"
    assert result.events_fetched == 4
    assert result.events_ingested == 4

    # Raw events stored append-only.
    raw_count = session.execute(select(RawEvent.id)).scalars().all()
    assert len(raw_count) == 4

    # The Plexamp test play (fixture row 101).
    play = session.execute(
        select(PlayEvent)
        .where(PlayEvent.title == "SYNTHETIC Track One")
        .order_by(PlayEvent.started_at_utc)
    ).scalars().first()

    assert play is not None
    assert play.artist == "SYNTHETIC Artist A"
    assert play.album == "SYNTHETIC Album X"
    assert play.player == "Plexamp"
    assert play.product == "Plexamp"
    assert play.platform == "Android"
    assert play.started_at_utc == datetime(2025, 1, 1, 16, 10, tzinfo=UTC)
    assert play.duration_seconds == 213  # came in as the string "213"
    assert play.completion_percent == 100
    assert play.duration_provenance == "measured"
    assert play.track_id is not None
    assert play.match_confidence == "high"

    # HTML-escaped title was unescaped; old 'duration' field name handled.
    escaped = session.execute(
        select(PlayEvent).where(PlayEvent.title == "SYNTHETIC & Escape")
    ).scalar_one()
    assert escaped.duration_seconds == 180

    # Cursor + run bookkeeping.
    cursor = session.execute(select(SyncCursor)).scalar_one()
    assert cursor.watermark == "2025-01-04T16:10:00+00:00"

    run = session.execute(select(SyncRun)).scalar_one()
    assert run.status == "ok"
    assert run.events_ingested == 4
    assert run.cursor_before is None
