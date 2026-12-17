"""Stats match stored events EXACTLY.

Synthetic play_events are seeded directly; expected stats are computed
INDEPENDENTLY in this test (plain arithmetic on the seeded literals — not by
calling the engine), then compared for full equality against the engine
output. Also exercises the pure compute_stats() function with no DB at all.
"""

from datetime import datetime, timezone

from app.stats.engine import EventRecord, compute_stats
from app.stats.policy import StatsPolicy
from app.stats.service import compute_year_stats
from tests.seed_stats import seed_play, seed_track

UTC = timezone.utc


def _seed_dataset(session, profile_id: int) -> None:
    """Eight synthetic events; the 2024 one is excluded from 2025 stats and
    makes Artist A's first play fall in 2024 (so A is never a 2025
    discovery)."""
    t_a0 = seed_track(session, "synthetic artist a|old play")
    t_a1 = seed_track(session, "synthetic artist a|track one")
    t_c1 = seed_track(session, "synthetic artist c|partial short")
    t_c2 = seed_track(session, "synthetic artist c|partial comp")
    t_d1 = seed_track(session, "synthetic artist d|edge exactly")

    # 2024 — outside the 2025 window.
    seed_play(
        session, profile_id,
        source_event_id="s0", started_at_utc=datetime(2024, 6, 1, 15, 0, tzinfo=UTC),
        title="Old Play", artist="SYNTHETIC Artist A", album=None,
        duration_seconds=100, completion_percent=100,
        source_type="tautulli", track_id=t_a0.id, match_confidence="high",
        duration_provenance="measured",
    )
    # 2025 events.
    seed_play(
        session, profile_id,
        source_event_id="s1", started_at_utc=datetime(2025, 3, 1, 15, 0, tzinfo=UTC),
        title="Track One", artist="SYNTHETIC Artist A", album="Album A",
        duration_seconds=240, completion_percent=100,
        source_type="tautulli", track_id=t_a1.id, match_confidence="high",
        duration_provenance="measured",
    )
    seed_play(
        session, profile_id,
        source_event_id="s2", started_at_utc=datetime(2025, 3, 2, 16, 0, tzinfo=UTC),
        title="Track One", artist="SYNTHETIC Artist A", album="Album A",
        duration_seconds=180, completion_percent=100,
        source_type="tautulli", track_id=t_a1.id, match_confidence="high",
        duration_provenance="measured",
    )
    # Unmatched YTM play (no track link, no confidence) — first-class stat.
    seed_play(
        session, profile_id,
        source_event_id="s3", started_at_utc=datetime(2025, 6, 1, 15, 0, tzinfo=UTC),
        title="Track Two", artist="SYNTHETIC Artist B", album="Album B",
        duration_seconds=300, completion_percent=100,
        source_type="ytmusicapi", track_id=None, match_confidence=None,
        duration_provenance="canonical",
    )
    # Takeout play: duration unknown, NEVER imputed.
    seed_play(
        session, profile_id,
        source_event_id="s4", started_at_utc=datetime(2025, 7, 1, 15, 0, tzinfo=UTC),
        title="Track Three", artist="SYNTHETIC Artist A", album=None,
        duration_seconds=None, completion_percent=None,
        source_type="takeout", track_id=None, match_confidence=None,
    )
    # Partial: 20s < 30s threshold.
    seed_play(
        session, profile_id,
        source_event_id="s5", started_at_utc=datetime(2025, 8, 1, 15, 0, tzinfo=UTC),
        title="Partial Short", artist="SYNTHETIC Artist C", album=None,
        duration_seconds=20, completion_percent=100,
        source_type="tautulli", track_id=t_c1.id, match_confidence="high",
        duration_provenance="measured",
    )
    # Partial: 40% < 50% completion threshold.
    seed_play(
        session, profile_id,
        source_event_id="s6", started_at_utc=datetime(2025, 8, 15, 15, 0, tzinfo=UTC),
        title="Partial Comp", artist="SYNTHETIC Artist C", album=None,
        duration_seconds=200, completion_percent=40,
        source_type="tautulli", track_id=t_c2.id, match_confidence="high",
        duration_provenance="measured",
    )
    # Edge: exactly 30s at exactly 50% → NOT partial ("under" is strict).
    seed_play(
        session, profile_id,
        source_event_id="s7", started_at_utc=datetime(2025, 9, 1, 15, 0, tzinfo=UTC),
        title="Edge Exactly", artist="SYNTHETIC Artist D", album=None,
        duration_seconds=30, completion_percent=50,
        source_type="tautulli", track_id=t_d1.id, match_confidence="high",
        duration_provenance="measured",
    )


def test_stats_match_stored_events_exactly(session, profile_id, monkeypatch):
    # Default policy path: ensure no ambient env overrides.
    monkeypatch.delenv("STATS_PARTIAL_MIN_SECONDS", raising=False)
    monkeypatch.delenv("STATS_PARTIAL_MIN_COMPLETION_PERCENT", raising=False)
    _seed_dataset(session, profile_id)

    stats = compute_year_stats(session, profile_id, 2025)

    # --- Expected values computed INDEPENDENTLY from the seeded literals ---
    # 7 events in 2025 (s1..s7); s0 is 2024.
    known_durations = [240, 180, 300, 20, 200, 30]  # s4 duration unknown
    expected = {
        "schema_version": 1,
        "year": 2025,
        "timezone": "America/New_York",
        "policy": {"partial_min_seconds": 30, "partial_min_completion_percent": 50},
        "total_plays": 7,
        "listening_minutes": round(sum(known_durations) / 60, 1),  # 970s -> 16.2
        "coverage": {
            "events_total": 7,
            "events_with_duration": 6,
            "duration_coverage_fraction": round(6 / 7, 3),
            "label": (
                "Listening time available for sources that report per-play "
                "duration; YTM history imported via Takeout has no playback "
                "duration data"
            ),
            "by_source": [
                {"source_type": "tautulli", "plays": 5, "plays_with_duration": 5},
                {"source_type": "takeout", "plays": 1, "plays_with_duration": 0},
                {"source_type": "ytmusicapi", "plays": 1, "plays_with_duration": 1},
            ],
        },
        # Ranked by plays, ties by artist name ascending.
        "top_artists": [
            {"artist": "SYNTHETIC Artist A", "plays": 3,
             "listening_minutes": round((240 + 180) / 60, 1)},
            {"artist": "SYNTHETIC Artist C", "plays": 2,
             "listening_minutes": round((20 + 200) / 60, 1)},
            {"artist": "SYNTHETIC Artist B", "plays": 1,
             "listening_minutes": round(300 / 60, 1)},
            {"artist": "SYNTHETIC Artist D", "plays": 1,
             "listening_minutes": round(30 / 60, 1)},
        ],
        # Partials (s5, s6) EXCLUDED; canonical track groups for high-confidence;
        # s4 groups by exact (artist, title) text.
        "top_tracks": [
            {"title": "Track One", "artist": "SYNTHETIC Artist A", "album": "Album A",
             "plays": 2, "listening_minutes": round((240 + 180) / 60, 1)},
            {"title": "Track Three", "artist": "SYNTHETIC Artist A", "album": None,
             "plays": 1, "listening_minutes": 0.0},
            {"title": "Track Two", "artist": "SYNTHETIC Artist B", "album": "Album B",
             "plays": 1, "listening_minutes": round(300 / 60, 1)},
            {"title": "Edge Exactly", "artist": "SYNTHETIC Artist D", "album": None,
             "plays": 1, "listening_minutes": round(30 / 60, 1)},
        ],
        "top_albums": [
            {"album": "Album A", "artist": "SYNTHETIC Artist A", "plays": 2},
            {"album": "Album B", "artist": "SYNTHETIC Artist B", "plays": 1},
        ],
        # All 12 local months, zero-filled.
        "monthly_trends": [
            {"month": 1, "plays": 0, "listening_minutes": 0.0},
            {"month": 2, "plays": 0, "listening_minutes": 0.0},
            {"month": 3, "plays": 2, "listening_minutes": round((240 + 180) / 60, 1)},
            {"month": 4, "plays": 0, "listening_minutes": 0.0},
            {"month": 5, "plays": 0, "listening_minutes": 0.0},
            {"month": 6, "plays": 1, "listening_minutes": round(300 / 60, 1)},
            {"month": 7, "plays": 1, "listening_minutes": 0.0},
            {"month": 8, "plays": 2, "listening_minutes": round((20 + 200) / 60, 1)},
            {"month": 9, "plays": 1, "listening_minutes": round(30 / 60, 1)},
            {"month": 10, "plays": 0, "listening_minutes": 0.0},
            {"month": 11, "plays": 0, "listening_minutes": 0.0},
            {"month": 12, "plays": 0, "listening_minutes": 0.0},
        ],
        # First play in DB per artist: A=2024 (excluded), B/C/D first in 2025.
        "discoveries": [
            {"artist": "SYNTHETIC Artist B",
             "first_played_at": "2025-06-01T15:00:00+00:00", "plays": 1},
            {"artist": "SYNTHETIC Artist C",
             "first_played_at": "2025-08-01T15:00:00+00:00", "plays": 2},
            {"artist": "SYNTHETIC Artist D",
             "first_played_at": "2025-09-01T15:00:00+00:00", "plays": 1},
        ],
        "service_share": [
            {"source_type": "tautulli", "plays": 5, "percentage": round(500 / 7, 1)},
            {"source_type": "takeout", "plays": 1, "percentage": round(100 / 7, 1)},
            {"source_type": "ytmusicapi", "plays": 1, "percentage": round(100 / 7, 1)},
        ],
        # s3 (ytmusicapi) and s4 (takeout) have NULL track links.
        "unmatched_plays": 2,
    }

    assert stats == expected


def test_compute_stats_pure_function_no_db():
    """The engine is a pure function: hand-built rows, custom policy, no DB."""
    policy = StatsPolicy(partial_min_seconds=10, partial_min_completion_percent=30)
    start = datetime(2025, 1, 1, 5, 0, tzinfo=UTC)  # local midnight EST
    end = datetime(2026, 1, 1, 5, 0, tzinfo=UTC)

    events = [
        # Partial under this policy (5s < 10s): counted in totals, EXCLUDED
        # from top_tracks ranking.
        EventRecord(
            id=1, artist="P Artist", title="Short", album=None,
            duration_seconds=5, completion_percent=100,
            source_type="tautulli", track_id=11, match_confidence="high",
            started_at_utc=datetime(2025, 5, 1, 12, 0, tzinfo=UTC), month=5,
        ),
        # Non-partial, high-confidence: ranked; merges with id=4 on track 11.
        EventRecord(
            id=2, artist="P Artist", title="Short", album=None,
            duration_seconds=50, completion_percent=100,
            source_type="tautulli", track_id=11, match_confidence="high",
            started_at_utc=datetime(2025, 6, 1, 12, 0, tzinfo=UTC), month=6,
        ),
        EventRecord(
            id=4, artist="P Artist", title="Short", album=None,
            duration_seconds=60, completion_percent=100,
            source_type="tautulli", track_id=11, match_confidence="high",
            started_at_utc=datetime(2025, 7, 15, 12, 0, tzinfo=UTC), month=7,
        ),
        EventRecord(
            id=3, artist=None, title="No Artist", album=None,
            duration_seconds=None, completion_percent=None,
            source_type="takeout", track_id=None, match_confidence=None,
            started_at_utc=datetime(2025, 8, 1, 12, 0, tzinfo=UTC), month=8,
        ),
    ]
    firsts = {"P Artist": datetime(2025, 5, 1, 12, 0, tzinfo=UTC)}

    stats = compute_stats(
        events, firsts,
        year=2025, timezone_name="America/New_York", policy=policy,
        year_start_utc=start, year_end_utc=end,
    )

    # All 4 plays count (including the partial); minutes over known durations.
    assert stats["total_plays"] == 4
    assert stats["listening_minutes"] == round((5 + 50 + 60) / 60, 1)
    # Canonical grouping merged the two NON-partial high-confidence plays of
    # track 11; the 5s partial is excluded from the ranking entirely.
    assert [t["title"] for t in stats["top_tracks"]] == ["Short", "No Artist"]
    short = next(t for t in stats["top_tracks"] if t["title"] == "Short")
    assert short["plays"] == 2
    assert short["listening_minutes"] == round((50 + 60) / 60, 1)
    # Artists rank over ALL plays (partials included).
    assert [a["artist"] for a in stats["top_artists"]] == ["P Artist"]
    assert stats["top_artists"][0]["plays"] == 3
    # Discovery: first play in 2025.
    assert stats["discoveries"] == [
        {"artist": "P Artist", "first_played_at": "2025-05-01T12:00:00+00:00",
         "plays": 3}
    ]
    assert stats["unmatched_plays"] == 1
