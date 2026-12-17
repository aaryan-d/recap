"""Discoveries: artists whose FIRST play in the database falls within the
recap year. An artist first played in a prior year does NOT appear.

Edge: a play at 2025-01-01T04:30Z is locally 2024-12-31 23:30 EST, so its
artist is a 2024 discovery (profile-local year, DST correct), not 2025.
"""

from datetime import datetime, timezone

from app.stats.service import compute_year_stats
from tests.seed_stats import seed_play

UTC = timezone.utc


def test_discoveries_only_for_first_play_in_year(session, profile_id):
    # Old Timer: first played 2024 → never a 2025 discovery.
    seed_play(
        session, profile_id,
        source_event_id="d1", started_at_utc=datetime(2024, 5, 1, 12, 0, tzinfo=UTC),
        title="Old Timer Song", artist="SYNTHETIC Old Timer", album=None,
        duration_seconds=180, completion_percent=100, source_type="tautulli",
    )
    seed_play(
        session, profile_id,
        source_event_id="d2", started_at_utc=datetime(2025, 3, 1, 12, 0, tzinfo=UTC),
        title="Old Timer Song", artist="SYNTHETIC Old Timer", album=None,
        duration_seconds=180, completion_percent=100, source_type="tautulli",
    )
    # Newbie: first played 2025-02-01, two plays in 2025 → 2025 discovery.
    seed_play(
        session, profile_id,
        source_event_id="d3", started_at_utc=datetime(2025, 2, 1, 12, 0, tzinfo=UTC),
        title="Newbie Song", artist="SYNTHETIC Newbie", album=None,
        duration_seconds=120, completion_percent=100, source_type="tautulli",
    )
    seed_play(
        session, profile_id,
        source_event_id="d4", started_at_utc=datetime(2025, 4, 1, 12, 0, tzinfo=UTC),
        title="Newbie Song", artist="SYNTHETIC Newbie", album=None,
        duration_seconds=120, completion_percent=100, source_type="tautulli",
    )
    # NYE Edge: 2025-01-01T04:30Z == 2024-12-31 23:30 EST → first play is in
    # year 2024 locally → a 2024 discovery, NOT a 2025 one.
    seed_play(
        session, profile_id,
        source_event_id="d5", started_at_utc=datetime(2025, 1, 1, 4, 30, tzinfo=UTC),
        title="NYE Song", artist="SYNTHETIC NYE Edge", album=None,
        duration_seconds=90, completion_percent=100, source_type="tautulli",
    )

    stats_2025 = compute_year_stats(session, profile_id, 2025)
    assert stats_2025["discoveries"] == [
        {
            "artist": "SYNTHETIC Newbie",
            "first_played_at": "2025-02-01T12:00:00+00:00",
            "plays": 2,
        }
    ]

    stats_2024 = compute_year_stats(session, profile_id, 2024)
    # Sorted by first_played_at: Old Timer (May 2024) then NYE Edge
    # (2025-01-01T04:30Z, locally still 2024).
    assert stats_2024["discoveries"] == [
        {
            "artist": "SYNTHETIC Old Timer",
            "first_played_at": "2024-05-01T12:00:00+00:00",
            "plays": 1,
        },
        {
            "artist": "SYNTHETIC NYE Edge",
            "first_played_at": "2025-01-01T04:30:00+00:00",
            "plays": 1,
        },
    ]
