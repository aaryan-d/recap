"""Timezone/DST correctness: year+month boundaries in the profile's IANA
timezone (America/New_York), both in Python (zoneinfo) and in SQL
(PostgreSQL AT TIME ZONE / timezone()), so stats and frontend agree.
"""

from datetime import datetime, timezone

from sqlalchemy import func, select

from app.models import PlayEvent, RawEvent
from app.timeutil import local_year_month, year_bounds_utc

UTC = timezone.utc


def test_year_month_boundaries_python():
    tz = "America/New_York"

    # 2025-01-01T04:30Z == 2024-12-31 23:30 EST → belongs to year 2024.
    assert local_year_month(datetime(2025, 1, 1, 4, 30, tzinfo=UTC), tz) == (2024, 12)
    # One minute later in UTC crosses the local midnight → 2025.
    assert local_year_month(datetime(2025, 1, 1, 5, 0, tzinfo=UTC), tz) == (2025, 1)

    # Summer (EDT, UTC-4): 2024-07-01T03:30Z == 2024-07-01 00:30 EDT... wait,
    # 03:30Z - 4h = 2024-06-30 23:30 EDT → belongs to June!
    assert local_year_month(datetime(2024, 7, 1, 3, 30, tzinfo=UTC), tz) == (2024, 6)
    # 2024-07-01T04:00Z == 00:00 EDT → July.
    assert local_year_month(datetime(2024, 7, 1, 4, 0, tzinfo=UTC), tz) == (2024, 7)

    # DST spring-forward day (2024-03-10): 07:00Z == 03:00 EDT (2:00 skipped).
    assert local_year_month(datetime(2024, 3, 10, 7, 0, tzinfo=UTC), tz) == (2024, 3)
    # DST fall-back day (2024-11-03): 05:30Z == 01:30 EDT; 06:30Z == 01:30 EST.
    assert local_year_month(datetime(2024, 11, 3, 5, 30, tzinfo=UTC), tz) == (2024, 11)
    assert local_year_month(datetime(2024, 11, 3, 6, 30, tzinfo=UTC), tz) == (2024, 11)


def test_year_bounds_are_dst_correct():
    start, end = year_bounds_utc(2024, "America/New_York")
    # Jan 1 2024 midnight local is EST (UTC-5) → 05:00Z.
    assert start == datetime(2024, 1, 1, 5, 0, tzinfo=UTC)
    # Jan 1 2025 midnight local is EST (UTC-5) → 05:00Z.
    assert end == datetime(2025, 1, 1, 5, 0, tzinfo=UTC)


def test_sql_year_month_bucketing_matches_profile_timezone(session, session_factory, profile_id):
    """The DB-side bucketing (used by M3 stats) agrees with the Python helper."""
    raw = RawEvent(
        source_type="tautulli",
        source_event_id="tz-boundary-1",
        profile_id=profile_id,
        payload={"title": "SYNTHETIC TZ Boundary", "artist": "SYNTHETIC Artist A"},
    )
    session.add(raw)
    session.flush()
    # 2025-01-01T04:30Z == 2024-12-31 23:30 in America/New_York.
    session.add(
        PlayEvent(
            profile_id=profile_id,
            source_type="tautulli",
            started_at_utc=datetime(2025, 1, 1, 4, 30, tzinfo=UTC),
            title="SYNTHETIC TZ Boundary",
            artist="SYNTHETIC Artist A",
            raw_event_id=raw.id,
        )
    )
    session.commit()

    year, month = session.execute(
        select(
            func.extract("year", func.timezone("America/New_York", PlayEvent.started_at_utc)),
            func.extract("month", func.timezone("America/New_York", PlayEvent.started_at_utc)),
        )
    ).one()
    assert int(year) == 2024
    assert int(month) == 12

    # And via the timeutil SQL helper (same expression the stats engine will use).
    from app.timeutil import local_timestamp_sql

    local_ts = session.execute(
        select(local_timestamp_sql(PlayEvent.started_at_utc, "America/New_York"))
    ).scalar_one()
    assert (local_ts.year, local_ts.month) == (2024, 12)
    assert local_ts.hour == 23
