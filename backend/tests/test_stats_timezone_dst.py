"""Timezone/DST correctness of the stats engine.

Year/month bucketing in America/New_York (the conftest profile's timezone)
must match expected boundaries — including the year boundary that falls on
different local dates depending on DST offset, and the spring-forward day.
The SQL-side bucketing (used by the engine) is cross-checked against the
Python timeutil helper, same approach as test_timezone_dst.py.
"""

from datetime import datetime, timezone

from app.stats.service import compute_year_stats
from app.timeutil import local_year_month, year_bounds_utc
from tests.seed_stats import seed_play

UTC = timezone.utc


def _seed_boundary_events(session, profile_id: int) -> None:
    # 2025-01-01T04:30Z == 2024-12-31 23:30 EST → year 2024, month 12.
    seed_play(
        session, profile_id,
        source_event_id="tz1", started_at_utc=datetime(2025, 1, 1, 4, 30, tzinfo=UTC),
        title="NYE Late", artist="SYNTHETIC Artist T", album=None,
        duration_seconds=60, completion_percent=100, source_type="tautulli",
    )
    # 2025-01-01T05:00Z == 2025-01-01 00:00 EST → year 2025, month 1.
    seed_play(
        session, profile_id,
        source_event_id="tz2", started_at_utc=datetime(2025, 1, 1, 5, 0, tzinfo=UTC),
        title="New Year Early", artist="SYNTHETIC Artist T", album=None,
        duration_seconds=60, completion_percent=100, source_type="tautulli",
    )
    # Spring-forward day 2024-03-10: 06:59Z == 01:59 EST; 07:00Z == 03:00 EDT.
    seed_play(
        session, profile_id,
        source_event_id="tz3", started_at_utc=datetime(2024, 3, 10, 6, 59, tzinfo=UTC),
        title="Before Spring Forward", artist="SYNTHETIC Artist T", album=None,
        duration_seconds=60, completion_percent=100, source_type="tautulli",
    )
    seed_play(
        session, profile_id,
        source_event_id="tz4", started_at_utc=datetime(2024, 3, 10, 7, 0, tzinfo=UTC),
        title="After Spring Forward", artist="SYNTHETIC Artist T", album=None,
        duration_seconds=60, completion_percent=100, source_type="tautulli",
    )


def test_year_and_month_bucketing_dst_correct(session, profile_id):
    _seed_boundary_events(session, profile_id)

    stats_2024 = compute_year_stats(session, profile_id, 2024)
    stats_2025 = compute_year_stats(session, profile_id, 2025)

    # 2024 contains tz1 (local 2024-12-31 23:30 EST) + both March events.
    assert stats_2024["total_plays"] == 3
    monthly_2024 = {m["month"]: m for m in stats_2024["monthly_trends"]}
    assert monthly_2024[12]["plays"] == 1  # December = the NYE-late event
    assert monthly_2024[3]["plays"] == 2  # March = spring-forward day pair

    # 2025 contains ONLY tz2 — the 04:30Z event belongs to 2024 locally.
    assert stats_2025["total_plays"] == 1
    monthly_2025 = {m["month"]: m for m in stats_2025["monthly_trends"]}
    assert monthly_2025[1]["plays"] == 1
    assert sum(m["plays"] for m in stats_2025["monthly_trends"]) == 1

    # Cross-check: SQL-side bucketing agrees with the Python timeutil helper.
    tz = "America/New_York"
    assert local_year_month(datetime(2025, 1, 1, 4, 30, tzinfo=UTC), tz) == (2024, 12)
    assert local_year_month(datetime(2025, 1, 1, 5, 0, tzinfo=UTC), tz) == (2025, 1)
    assert local_year_month(datetime(2024, 3, 10, 7, 0, tzinfo=UTC), tz) == (2024, 3)

    # Year bounds themselves are DST-correct (Jan 1 midnight EST = 05:00Z).
    start, end = year_bounds_utc(2025, tz)
    assert start == datetime(2025, 1, 1, 5, 0, tzinfo=UTC)
    assert end == datetime(2026, 1, 1, 5, 0, tzinfo=UTC)
