"""Service share + unmatched-play count.

Cross-service same track = two play events; a cross-source repeat keeps
match_confidence 'low' with a NULL track link (never auto-merged, see
test_uncertain_match.py) and counts as an unmatched play.
"""

from datetime import datetime, timezone

from app.stats.service import compute_year_stats
from tests.seed_stats import seed_play, seed_track

UTC = timezone.utc


def test_service_share_and_unmatched_plays(session, profile_id):
    t1 = seed_track(session, "synthetic artist s|shared song")

    # tautulli: one high-confidence linked play, one unmatched.
    seed_play(
        session, profile_id,
        source_event_id="sh1", started_at_utc=datetime(2025, 2, 1, 12, 0, tzinfo=UTC),
        title="Shared Song", artist="SYNTHETIC Artist S", album=None,
        duration_seconds=200, completion_percent=100,
        source_type="tautulli", track_id=t1.id, match_confidence="high",
        duration_provenance="measured",
    )
    seed_play(
        session, profile_id,
        source_event_id="sh2", started_at_utc=datetime(2025, 2, 2, 12, 0, tzinfo=UTC),
        title="Solo Plex", artist="SYNTHETIC Artist S", album=None,
        duration_seconds=None, completion_percent=None,
        source_type="tautulli", track_id=None, match_confidence=None,
    )
    # pms: cross-source repeat of the same fingerprint → uncertain (low),
    # NULL track link — counts toward plays and unmatched.
    seed_play(
        session, profile_id,
        source_event_id="sh3", started_at_utc=datetime(2025, 2, 3, 12, 0, tzinfo=UTC),
        title="Shared Song", artist="SYNTHETIC Artist S", album=None,
        duration_seconds=None, completion_percent=None,
        source_type="pms", track_id=None, match_confidence="low",
    )
    # takeout: YTM import, no duration, unmatched.
    seed_play(
        session, profile_id,
        source_event_id="sh4", started_at_utc=datetime(2025, 2, 4, 12, 0, tzinfo=UTC),
        title="YTM Import", artist="SYNTHETIC Artist Y", album=None,
        duration_seconds=None, completion_percent=None,
        source_type="takeout", track_id=None, match_confidence=None,
    )

    stats = compute_year_stats(session, profile_id, 2025)

    assert stats["total_plays"] == 4
    # Ranked by plays desc, source_type asc for ties.
    assert stats["service_share"] == [
        {"source_type": "tautulli", "plays": 2, "percentage": 50.0},
        {"source_type": "pms", "plays": 1, "percentage": 25.0},
        {"source_type": "takeout", "plays": 1, "percentage": 25.0},
    ]
    # Percentages sum to 100 and plays sum to total_plays.
    assert sum(s["percentage"] for s in stats["service_share"]) == 100.0
    assert sum(s["plays"] for s in stats["service_share"]) == stats["total_plays"]

    # Unmatched plays (NULL track link) are a first-class statistic.
    assert stats["unmatched_plays"] == 3

    # Coverage honesty: only the one tautulli play has a duration.
    assert stats["coverage"]["events_with_duration"] == 1
    assert stats["coverage"]["duration_coverage_fraction"] == 0.25
    assert stats["coverage"]["label"] == (
        "Listening time available for Plex only; "
        "YTM history imported via Takeout has no playback duration data"
    )
