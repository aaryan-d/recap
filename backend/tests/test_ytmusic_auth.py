"""ytmusicapi adapter behavior: auth-failure handling and shelf-label caveat.

- Lapsed auth does NOT return 401: ytmusicapi silently unwraps logged-out
  payloads to [] or raises YTMusicServerError with a None message. Both are
  treated as auth-suspect (AdapterAuthError).
- A failed sync NEVER wipes collected events and NEVER advances the cursor.
- 'played' as a shelf label ("Today") is not a timestamp: the raw event is
  stored append-only but no play_event is created.
"""

from sqlalchemy import func, select

from app.adapters.ytmusic import YtmusicAdapter
from app.models import PlayEvent, RawEvent, SyncCursor, SyncRun
from tests.conftest import load_fixture, make_sync_engine, make_tautulli_adapter


class BrokenYtmusicClient:
    """Simulates YTMusicServerError(None) on a lapsed session."""

    def get_history(self):
        raise RuntimeError(None)


class EmptyYtmusicClient:
    """Simulates the silent-empty logged-out payload."""

    def get_history(self):
        return []


def _items():
    return [i for i in load_fixture("ytmusic_history.json") if "videoId" in i]


def test_auth_failure_never_wipes_events_or_cursor(session, session_factory, profile_id):
    # Collect Plex events first.
    tautulli_engine = make_sync_engine(
        session_factory, {"tautulli": make_tautulli_adapter()}
    )
    tautulli_engine.run(profile_id, "tautulli")
    assert session.execute(select(func.count(RawEvent.id))).scalar_one() == 4

    # Broken auth (exception shape).
    engine = make_sync_engine(
        session_factory, {"ytmusicapi": YtmusicAdapter(client=BrokenYtmusicClient())}
    )
    result = engine.run(profile_id, "ytmusicapi")
    assert result.status == "failed"
    assert result.events_ingested == 0

    # Silent-empty shape.
    engine2 = make_sync_engine(
        session_factory, {"ytmusicapi": YtmusicAdapter(client=EmptyYtmusicClient())}
    )
    result2 = engine2.run(profile_id, "ytmusicapi")
    assert result2.status == "failed"

    # Nothing was wiped; no ytmusic cursor was created.
    assert session.execute(select(func.count(RawEvent.id))).scalar_one() == 4
    cursors = session.execute(select(SyncCursor)).scalars().all()
    assert [c.source_type for c in cursors] == ["tautulli"]

    # Failed runs are recorded honestly.
    runs = session.execute(
        select(SyncRun).where(SyncRun.source_type == "ytmusicapi")
    ).scalars().all()
    assert len(runs) == 2
    assert all(r.status == "failed" and r.notes for r in runs)


def test_shelf_label_played_is_stored_raw_without_play_event(session, session_factory, profile_id):
    adapter = YtmusicAdapter(client=FakeYtmusicClientForItems(_items()))
    engine = make_sync_engine(session_factory, {"ytmusicapi": adapter})
    result = engine.run(profile_id, "ytmusicapi")

    # 3 raw events (all items), but only 2 have reliable timestamps.
    assert result.events_ingested == 3
    assert session.execute(select(func.count(RawEvent.id))).scalar_one() == 3
    assert session.execute(select(func.count(PlayEvent.id))).scalar_one() == 2

    shelf = session.execute(
        select(RawEvent).where(RawEvent.source_event_id == "yt:SYNTHVID00002:Today")
    ).scalar_one()
    assert shelf.payload["played"] == "Today"


class FakeYtmusicClientForItems:
    def __init__(self, items):
        self._items = items

    def get_history(self):
        return self._items
