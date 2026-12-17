"""Partial-play policy (technical-decisions.md §5, DEFAULT):

A 20 s play counts toward listening_minutes and total_plays but is EXCLUDED
from top_tracks. A 60%-completion full play IS included. Thresholds are
configurable (constructor + env vars).
"""

from datetime import datetime, timezone

from app.stats.policy import StatsPolicy
from app.stats.service import compute_year_stats
from tests.seed_stats import seed_play, seed_track

UTC = timezone.utc


def _seed_two_plays(session, profile_id: int):
    t_short = seed_track(session, "synthetic artist p|short skirt")
    t_full = seed_track(session, "synthetic artist p|full play")
    seed_play(
        session, profile_id,
        source_event_id="q1", started_at_utc=datetime(2025, 3, 1, 15, 0, tzinfo=UTC),
        title="Short Skirt", artist="SYNTHETIC Artist P", album=None,
        duration_seconds=20, completion_percent=100,
        source_type="tautulli", track_id=t_short.id, match_confidence="high",
        duration_provenance="measured",
    )
    seed_play(
        session, profile_id,
        source_event_id="q2", started_at_utc=datetime(2025, 3, 2, 15, 0, tzinfo=UTC),
        title="Full Play", artist="SYNTHETIC Artist P", album=None,
        duration_seconds=200, completion_percent=60,
        source_type="tautulli", track_id=t_full.id, match_confidence="high",
        duration_provenance="measured",
    )


def test_default_policy_excludes_partial_from_top_tracks(session, profile_id, monkeypatch):
    monkeypatch.delenv("STATS_PARTIAL_MIN_SECONDS", raising=False)
    monkeypatch.delenv("STATS_PARTIAL_MIN_COMPLETION_PERCENT", raising=False)
    _seed_two_plays(session, profile_id)

    stats = compute_year_stats(session, profile_id, 2025)

    # Both plays count toward totals and minutes...
    assert stats["total_plays"] == 2
    assert stats["listening_minutes"] == round(220 / 60, 1)  # 20s + 200s
    # ...but only the 60%-completion full play is ranked.
    assert [t["title"] for t in stats["top_tracks"]] == ["Full Play"]
    assert stats["policy"] == {
        "partial_min_seconds": 30,
        "partial_min_completion_percent": 50,
    }


def test_configurable_thresholds_via_constructor(session, profile_id):
    _seed_two_plays(session, profile_id)

    # 10s / 30% thresholds: the 20 s play is no longer partial.
    relaxed = StatsPolicy(partial_min_seconds=10, partial_min_completion_percent=30)
    stats = compute_year_stats(session, profile_id, 2025, policy=relaxed)
    assert [t["title"] for t in stats["top_tracks"]] == ["Full Play", "Short Skirt"]
    assert stats["policy"]["partial_min_seconds"] == 10


def test_thresholds_configurable_via_env(monkeypatch):
    monkeypatch.delenv("STATS_PARTIAL_MIN_SECONDS", raising=False)
    monkeypatch.delenv("STATS_PARTIAL_MIN_COMPLETION_PERCENT", raising=False)
    default = StatsPolicy.from_env()
    assert default.partial_min_seconds == 30
    assert default.partial_min_completion_percent == 50

    monkeypatch.setenv("STATS_PARTIAL_MIN_SECONDS", "15")
    monkeypatch.setenv("STATS_PARTIAL_MIN_COMPLETION_PERCENT", "25")
    configured = StatsPolicy.from_env()
    assert configured.partial_min_seconds == 15
    assert configured.partial_min_completion_percent == 25
