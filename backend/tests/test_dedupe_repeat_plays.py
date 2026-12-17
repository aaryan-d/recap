"""Dedupe correctness: legitimate repeat plays SURVIVE.

Two plays of the same artist/title with different row_id and timestamp are
distinct events — dedupe is on source-event identity ONLY, never on
(artist, title, timestamp).
"""

from sqlalchemy import select

from app.models import PlayEvent, RawEvent
from tests.conftest import make_sync_engine, make_tautulli_adapter


def test_repeat_plays_same_artist_title_survive(session, session_factory, profile_id):
    engine = make_sync_engine(session_factory, {"tautulli": make_tautulli_adapter()})
    result = engine.run(profile_id, "tautulli")
    assert result.events_ingested == 4

    repeats = session.execute(
        select(PlayEvent)
        .where(PlayEvent.title == "SYNTHETIC Track One")
        .order_by(PlayEvent.started_at_utc)
    ).scalars().all()

    assert len(repeats) == 2  # fixture rows 101 and 102
    assert repeats[0].started_at_utc != repeats[1].started_at_utc
    # Both share one canonical track (same fingerprint, same source) but are
    # two distinct play events.
    assert repeats[0].track_id == repeats[1].track_id
    assert repeats[0].id != repeats[1].id

    raw_ids = session.execute(select(RawEvent.source_event_id)).scalars().all()
    assert sorted(raw_ids) == ["101", "102", "103", "104"]
