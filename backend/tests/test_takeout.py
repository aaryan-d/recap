"""Takeout import: preview of entries + rejected rows, ingestion, and
idempotent re-import. No duration anywhere — never imputed.
"""

from sqlalchemy import func, select

from app.adapters.base import BaseAdapter
from app.adapters.takeout import parse_watch_history, to_raw_events
from app.models import PlayEvent, RawEvent
from tests.conftest import FIXTURES, make_sync_engine


def test_parse_preview_and_rejections():
    result = parse_watch_history(FIXTURES / "watch-history.json")

    # 3 accepted YTM entries.
    assert len(result.entries) == 3
    first = result.entries[0]
    assert first.title == "SYNTHETIC Takeout One"  # verb prefix stripped
    assert first.artist == "SYNTHETIC Artist G - Topic"
    assert first.video_id == "SYNTHVID00010"
    assert first.started_at_utc.year == 2024
    # Third entry has empty subtitles → artist None (missing-artist case).
    assert result.entries[2].artist is None

    # 3 rejected rows with reasons.
    reasons = sorted(r.reason for r in result.rejected)
    assert reasons == ["ad:marked-by-google", "malformed:missing-or-bad-time", "non-ytm:header='YouTube'"]

    # Deterministic dedupe keys: same file → same ids.
    again = parse_watch_history(FIXTURES / "watch-history.json")
    assert [e.source_event_id for e in result.entries] == [
        e.source_event_id for e in again.entries
    ]


def test_takeout_import_and_idempotent_reimport(session, session_factory, profile_id):
    adapter = TakeoutFixtureAdapter(FIXTURES / "watch-history.json")
    engine = make_sync_engine(session_factory, {"takeout": adapter})

    first = engine.run(profile_id, "takeout")
    assert first.status == "ok"
    assert first.events_fetched == 3
    assert first.events_ingested == 3

    second = engine.run(profile_id, "takeout")
    assert second.events_ingested == 0  # zero duplicates on re-import

    assert session.execute(select(func.count(RawEvent.id))).scalar_one() == 3
    plays = session.execute(select(PlayEvent)).scalars().all()
    assert len(plays) == 3
    for play in plays:
        assert play.duration_seconds is None
        assert play.duration_provenance is None
        assert play.source_type == "takeout"


class TakeoutFixtureAdapter(BaseAdapter):
    source_type = "takeout"

    def __init__(self, path):
        self._path = path

    def fetch_incremental(self, cursor):
        result = parse_watch_history(self._path)
        return to_raw_events(result)
