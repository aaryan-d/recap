"""Timezone utilities.

All timestamps are stored UTC. Recap year/month boundaries are computed in
the profile's IANA timezone, DST-correctly (zoneinfo), and can also be
expressed as SQL expressions so stats and frontend agree (M3 will use the
SQL form).
"""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, literal, select, type_coerce
from sqlalchemy.dialects.postgresql import DATE, TIMESTAMP


def as_utc(dt: datetime) -> datetime:
    """Normalize a datetime to UTC (naive inputs are assumed UTC)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def local_year_month(ts_utc: datetime, tz_name: str) -> tuple[int, int]:
    """Return (year, month) of a UTC timestamp in the given IANA timezone."""
    local = as_utc(ts_utc).astimezone(ZoneInfo(tz_name))
    return local.year, local.month


def year_bounds_utc(year: int, tz_name: str) -> tuple[datetime, datetime]:
    """UTC bounds [start, end) of a calendar year in the given IANA timezone.

    DST-correct: bounds are midnight local on Jan 1 / Jan 1 of the next year,
    converted to UTC.
    """
    tz = ZoneInfo(tz_name)
    start_local = datetime(year, 1, 1, tzinfo=tz)
    end_local = datetime(year + 1, 1, 1, tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def local_timestamp_sql(column, tz_name: str):
    """SQL expression: convert a timestamptz column to local time in tz_name.

    Uses PostgreSQL's AT TIME ZONE so year/month bucketing in SQL matches
    the Python helpers above (DST-correct via the tz database).
    """
    return type_coerce(
        func.timezone(literal(tz_name), column),
        TIMESTAMP(timezone=False),
    )


def local_date_sql(column, tz_name: str):
    """SQL expression: local calendar date (timestamptz -> date) in tz_name."""
    return type_coerce(
        func.timezone(literal(tz_name), column),
        DATE,
    )


# Convenience re-export for callers that want a select of local year/month.
def local_year_month_select(column, tz_name: str):
    local_ts = local_timestamp_sql(column, tz_name)
    return select(func.extract("year", local_ts), func.extract("month", local_ts))
