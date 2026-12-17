"""GET /api/plays exposes provider_item_id + artwork_url per source (M4).

- provider_item_id: YouTube videoId for ytmusicapi/takeout; Plex rating_key
  for tautulli/pms.
- artwork_url: YTM -> public thumbnail URL; Plex -> backend proxy URL
  (token never exposed); null when there is no provider_item_id.
All existing fields are preserved.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app
from tests.seed_stats import seed_play

UTC = timezone.utc
YTIMG = "https://i.ytimg.com/vi/{vid}/hqdefault.jpg"

LEGACY_KEYS = {
    "id",
    "started_at_utc",
    "source_type",
    "title",
    "artist",
    "album",
    "duration_seconds",
    "completion_percent",
    "track_id",
    "match_confidence",
}


def _seed_plays(session, profile_id: int) -> None:
    seed_play(
        session, profile_id,
        source_event_id="pf1", started_at_utc=datetime(2025, 2, 1, 12, 0, tzinfo=UTC),
        title="Plex One", artist="SYNTHETIC Artist A", source_type="tautulli",
        provider_item_id="900001", duration_seconds=200, completion_percent=100,
    )
    seed_play(
        session, profile_id,
        source_event_id="pf2", started_at_utc=datetime(2025, 3, 1, 12, 0, tzinfo=UTC),
        title="Plex Two", artist="SYNTHETIC Artist B", source_type="pms",
        provider_item_id="900002",  # PMS: no duration — never imputed
    )
    seed_play(
        session, profile_id,
        source_event_id="pf3", started_at_utc=datetime(2025, 4, 1, 12, 0, tzinfo=UTC),
        title="YT One", artist="SYNTHETIC Artist C", source_type="ytmusicapi",
        provider_item_id="SYNTHVID000003",  # no duration for this YTM play
    )
    seed_play(
        session, profile_id,
        source_event_id="pf4", started_at_utc=datetime(2025, 5, 1, 12, 0, tzinfo=UTC),
        title="Takeout One", artist=None, source_type="takeout",
        provider_item_id="SYNTHVID000004",
    )
    seed_play(
        session, profile_id,
        source_event_id="pf5", started_at_utc=datetime(2025, 6, 1, 12, 0, tzinfo=UTC),
        title="No Id Play", artist="SYNTHETIC Artist A", source_type="tautulli",
        provider_item_id=None,
    )


def test_plays_fields_per_source(session, profile_id):
    _seed_plays(session, profile_id)
    body = TestClient(app).get("/api/plays", params={"year": 2025}).json()
    by_title = {p["title"]: p for p in body["plays"]}
    assert len(by_title) == 5

    # Plex sources -> backend proxy URL (token never in the URL).
    assert by_title["Plex One"]["provider_item_id"] == "900001"
    assert by_title["Plex One"]["artwork_url"] == "/api/artwork/900001?source=tautulli"
    assert by_title["Plex Two"]["provider_item_id"] == "900002"
    assert by_title["Plex Two"]["artwork_url"] == "/api/artwork/900002?source=pms"

    # YTM sources -> public YouTube thumbnail URL.
    assert by_title["YT One"]["provider_item_id"] == "SYNTHVID000003"
    assert by_title["YT One"]["artwork_url"] == YTIMG.format(vid="SYNTHVID000003")
    assert by_title["Takeout One"]["provider_item_id"] == "SYNTHVID000004"
    assert by_title["Takeout One"]["artwork_url"] == YTIMG.format(vid="SYNTHVID000004")

    # Missing provider_item_id -> null artwork_url, null id.
    assert by_title["No Id Play"]["provider_item_id"] is None
    assert by_title["No Id Play"]["artwork_url"] is None

    # All pre-existing fields are preserved on every play.
    for play in body["plays"]:
        assert LEGACY_KEYS <= set(play.keys())


def test_plays_artwork_url_contains_no_secret(session, profile_id, monkeypatch):
    monkeypatch.setenv("PMS_TOKEN", "SYNTHETIC-TOKEN-NOT-REAL")
    _seed_plays(session, profile_id)
    text = TestClient(app).get("/api/plays", params={"year": 2025}).text
    assert "SYNTHETIC-TOKEN-NOT-REAL" not in text
    assert "PMS_TOKEN" not in text