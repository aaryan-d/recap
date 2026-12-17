"""Duration provenance correctness — NO imputation, ever.

- tautulli session duration → 'measured'
- ytmusicapi canonical track length (only when the source supplies it) →
  'canonical'; absent → NULL
- pms / takeout → duration NULL, provenance NULL
- 'estimated' is never assigned by any adapter or the engine.
"""

from sqlalchemy import select

from app.adapters.base import BaseAdapter, RawEvent
from app.adapters.takeout import parse_watch_history, to_raw_events
from app.adapters.ytmusic import YtmusicAdapter
from app.models import PlayEvent
from tests.conftest import (
    FIXTURES,
    load_fixture,
    make_pms_adapter,
    make_sync_engine,
    make_tautulli_adapter,
)


def test_plex_duration_is_measured(session, session_factory, profile_id):
    engine = make_sync_engine(session_factory, {"tautulli": make_tautulli_adapter()})
    engine.run(profile_id, "tautulli")

    measured = session.execute(
        select(PlayEvent).where(PlayEvent.duration_provenance == "measured")
    ).scalars().all()
    assert {p.duration_seconds for p in measured} == {213, 180}

    # Row 104 has no duration field at all → NULL duration, NULL provenance.
    no_duration = session.execute(
        select(PlayEvent).where(PlayEvent.title == "SYNTHETIC No Duration")
    ).scalar_one()
    assert no_duration.duration_seconds is None
    assert no_duration.duration_provenance is None


def test_pms_duration_is_never_imputed(session, session_factory, profile_id):
    engine = make_sync_engine(session_factory, {"pms": make_pms_adapter()})
    engine.run(profile_id, "pms")

    plays = session.execute(select(PlayEvent)).scalars().all()
    assert len(plays) == 2
    for play in plays:
        assert play.duration_seconds is None
        assert play.duration_provenance is None


def test_ytmusic_duration_canonical_or_null(session, session_factory, profile_id):
    items = load_fixture("ytmusic_history.json")
    client_items = [i for i in items if "videoId" in i]  # drop _comment-only nodes
    adapter = YtmusicAdapter(client=FakeYtmusicClient(client_items))
    engine = make_sync_engine(session_factory, {"ytmusicapi": adapter})
    result = engine.run(profile_id, "ytmusicapi")

    # 3 raw events; item 2 ('played' shelf label) has no timestamp → no play.
    plays = session.execute(select(PlayEvent)).scalars().all()
    assert len(plays) == 2

    canonical = session.execute(
        select(PlayEvent).where(PlayEvent.title == "SYNTHETIC YTM Song")
    ).scalar_one()
    assert canonical.duration_seconds == 200
    assert canonical.duration_provenance == "canonical"

    unknown = session.execute(
        select(PlayEvent).where(PlayEvent.title == "SYNTHETIC No Duration YTM")
    ).scalar_one()
    assert unknown.duration_seconds is None
    assert unknown.duration_provenance is None


def test_takeout_duration_is_unknown(session, session_factory, profile_id):
    adapter = TakeoutFixtureAdapter(FIXTURES / "watch-history.json")
    engine = make_sync_engine(session_factory, {"takeout": adapter})
    result = engine.run(profile_id, "takeout")
    assert result.events_ingested == 3

    plays = session.execute(select(PlayEvent)).scalars().all()
    assert len(plays) == 3
    for play in plays:
        assert play.duration_seconds is None
        assert play.duration_provenance is None


def test_no_provenance_is_ever_estimated(session, session_factory, profile_id):
    engine = make_sync_engine(
        session_factory,
        {
            "tautulli": make_tautulli_adapter(),
            "pms": make_pms_adapter(),
        },
    )
    engine.run(profile_id, "tautulli")
    engine.run(profile_id, "pms")
    estimated = session.execute(
        select(PlayEvent).where(PlayEvent.duration_provenance == "estimated")
    ).scalars().all()
    assert estimated == []


class FakeYtmusicClient:
    def __init__(self, items):
        self._items = items

    def get_history(self):
        return self._items


class TakeoutFixtureAdapter(BaseAdapter):
    source_type = "takeout"

    def __init__(self, path):
        self._path = path

    def fetch_incremental(self, cursor):
        result = parse_watch_history(self._path)
        return to_raw_events(result)
