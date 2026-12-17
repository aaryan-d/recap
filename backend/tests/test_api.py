"""Read API endpoint shapes (FastAPI TestClient, no network).

Verifies: health, years listing, persisted summary (NOT recomputed from
live DB), coverage, and paginated/filtered plays. Responses contain no
credentials or secrets.
"""

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.stats.snapshot import generate_snapshot
from tests.seed_stats import seed_play

UTC = timezone.utc

EXPECTED_PLAY_KEYS = {
    "id",
    "started_at_utc",
    "source_type",
    "provider_item_id",
    "artwork_url",
    "title",
    "artist",
    "album",
    "duration_seconds",
    "completion_percent",
    "track_id",
    "match_confidence",
}


def _seed_and_snapshot(session, profile_id: int):
    seed_play(
        session, profile_id,
        source_event_id="a1", started_at_utc=datetime(2025, 3, 1, 15, 0, tzinfo=UTC),
        title="API Track One", artist="SYNTHETIC Artist A", album="Album A",
        duration_seconds=240, completion_percent=100, source_type="tautulli",
        duration_provenance="measured",
    )
    seed_play(
        session, profile_id,
        source_event_id="a2", started_at_utc=datetime(2025, 6, 1, 15, 0, tzinfo=UTC),
        title="API Track Two", artist="SYNTHETIC Artist B", album=None,
        duration_seconds=300, completion_percent=100, source_type="ytmusicapi",
        duration_provenance="canonical",
    )
    seed_play(
        session, profile_id,
        source_event_id="a3", started_at_utc=datetime(2024, 6, 1, 15, 0, tzinfo=UTC),
        title="API Prior Year", artist="SYNTHETIC Artist A", album=None,
        duration_seconds=None, completion_percent=None, source_type="takeout",
    )
    return generate_snapshot(session, profile_id, 2025)


def test_health():
    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_years_lists_snapshot_years(session, profile_id):
    _seed_and_snapshot(session, profile_id)
    client = TestClient(app)

    response = client.get("/api/years")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["year"] == 2025
    assert body[0]["version"] == 1
    # generated_at is a valid ISO-8601 timestamp.
    datetime.fromisoformat(body[0]["generated_at"])


def test_summary_returns_persisted_snapshot_not_live_db(session, profile_id):
    _seed_and_snapshot(session, profile_id)
    client = TestClient(app)

    response = client.get("/api/year/2025/summary")
    assert response.status_code == 200
    body = response.json()
    assert body["year"] == 2025
    assert body["version"] == 1
    assert body["stats"]["total_plays"] == 2
    assert body["stats"]["coverage"]["label"]
    assert len(body["stats_hash"]) == 64

    # Mutate live play_events AFTER the snapshot: the summary endpoint must
    # still serve the SNAPSHOT (2 plays), not the live DB (3 plays).
    seed_play(
        session, profile_id,
        source_event_id="a4", started_at_utc=datetime(2025, 7, 1, 15, 0, tzinfo=UTC),
        title="Live Only", artist="SYNTHETIC Artist C", album=None,
        duration_seconds=60, completion_percent=100, source_type="tautulli",
    )
    again = client.get("/api/year/2025/summary").json()
    assert again["stats"]["total_plays"] == 2
    assert again["version"] == 1

    # The plays endpoint DOES see the live event (different concern).
    live = client.get("/api/plays", params={"year": 2025}).json()
    assert live["total"] == 3


def test_summary_unknown_year_404(session, profile_id):
    _seed_and_snapshot(session, profile_id)
    client = TestClient(app)
    response = client.get("/api/year/1999/summary")
    assert response.status_code == 404


def test_coverage_endpoint(session, profile_id):
    _seed_and_snapshot(session, profile_id)
    client = TestClient(app)

    response = client.get("/api/stats/coverage")
    assert response.status_code == 200
    body = response.json()
    assert body["year"] == 2025
    assert body["coverage"]["events_total"] == 2
    assert body["coverage"]["events_with_duration"] == 2
    assert body["coverage"]["label"]


def test_plays_year_source_and_pagination(session, profile_id):
    _seed_and_snapshot(session, profile_id)
    client = TestClient(app)

    # Year filter uses profile-local bounds (America/New_York).
    body = client.get("/api/plays", params={"year": 2025}).json()
    assert body["total"] == 2
    assert body["timezone"] == "America/New_York"
    assert [p["title"] for p in body["plays"]] == ["API Track One", "API Track Two"]
    assert all(set(p.keys()) == EXPECTED_PLAY_KEYS for p in body["plays"])

    # The 2024 event is excluded from the 2025 window.
    prior = client.get("/api/plays", params={"year": 2024}).json()
    assert prior["total"] == 1
    assert prior["plays"][0]["title"] == "API Prior Year"

    # Source filter.
    filtered = client.get(
        "/api/plays", params={"year": 2025, "source": "ytmusicapi"}
    ).json()
    assert filtered["total"] == 1
    assert all(p["source_type"] == "ytmusicapi" for p in filtered["plays"])

    # Pagination: limit/offset with correct total.
    page = client.get(
        "/api/plays", params={"year": 2025, "limit": 1, "offset": 1}
    ).json()
    assert page["total"] == 2
    assert page["limit"] == 1
    assert page["offset"] == 1
    assert [p["title"] for p in page["plays"]] == ["API Track Two"]

    # Invalid pagination rejected.
    assert client.get("/api/plays", params={"year": 2025, "limit": 0}).status_code == 422


def test_no_secrets_in_responses(session, profile_id):
    _seed_and_snapshot(session, profile_id)
    client = TestClient(app)
    for path in ("/api/years", "/api/year/2025/summary", "/api/stats/coverage",
                 "/api/plays?year=2025"):
        text = client.get(path).text
        for secret_name in (
            "TAUTULLI_API_KEY", "PMS_TOKEN", "YTMUSIC_AUTH_FILE", "changeme",
        ):
            assert secret_name not in text
