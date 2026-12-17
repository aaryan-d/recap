"""Acceptance: a repeated sync imports ZERO duplicates (idempotent re-runs)."""

from sqlalchemy import func, select

from app.models import PlayEvent, RawEvent, SyncCursor, SyncRun
from tests.conftest import make_sync_engine, make_tautulli_adapter


def test_repeated_sync_imports_zero_duplicates(session, session_factory, profile_id):
    engine = make_sync_engine(session_factory, {"tautulli": make_tautulli_adapter()})

    first = engine.run(profile_id, "tautulli")
    assert first.status == "ok"
    assert first.events_ingested == 4

    raw_after_first = session.execute(select(func.count(RawEvent.id))).scalar_one()
    play_after_first = session.execute(select(func.count(PlayEvent.id))).scalar_one()
    assert raw_after_first == 4
    assert play_after_first == 4

    # Second run: the fake source returns ALL rows again (the trailing-window
    # re-read is real), yet every event dedupes on (source_type, source_event_id).
    second = engine.run(profile_id, "tautulli")
    assert second.status == "ok"
    assert second.events_fetched == 4
    assert second.events_ingested == 0  # <-- zero duplicates

    # Third run for good measure.
    third = engine.run(profile_id, "tautulli")
    assert third.events_ingested == 0

    raw_after = session.execute(select(func.count(RawEvent.id))).scalar_one()
    play_after = session.execute(select(func.count(PlayEvent.id))).scalar_one()
    assert raw_after == 4
    assert play_after == 4

    # Watermark did not regress; three sync_runs recorded.
    cursor = session.execute(select(SyncCursor)).scalar_one()
    assert cursor.watermark == "2025-01-04T16:10:00+00:00"
    runs = session.execute(select(SyncRun)).scalars().all()
    assert len(runs) == 3
    assert [r.events_ingested for r in runs] == [4, 0, 0]
