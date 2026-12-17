"""SQL data access for the statistics engine.

Year filtering uses timeutil.year_bounds_utc (DST-correct profile-local year
bounds expressed in UTC). Month bucketing uses the same SQL expression family
as the Python helpers (timeutil.local_timestamp_sql → PostgreSQL
timezone()), so stats and frontend agree. Window functions are used where
they earn their keep: first-play-per-artist for discoveries.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import PlayEvent
from app.stats.engine import EventRecord
from app.timeutil import local_timestamp_sql, year_bounds_utc


def fetch_events_for_year(
    session: Session, profile_id: int, year: int, tz_name: str
) -> list[EventRecord]:
    """All play_events for the profile-local year, month-bucketed in SQL."""
    start, end = year_bounds_utc(year, tz_name)
    local_month = func.extract(
        "month", local_timestamp_sql(PlayEvent.started_at_utc, tz_name)
    )
    rows = session.execute(
        select(
            PlayEvent.id,
            PlayEvent.artist,
            PlayEvent.title,
            PlayEvent.album,
            PlayEvent.duration_seconds,
            PlayEvent.completion_percent,
            PlayEvent.source_type,
            PlayEvent.track_id,
            PlayEvent.match_confidence,
            PlayEvent.started_at_utc,
            local_month,
        )
        .where(
            PlayEvent.profile_id == profile_id,
            PlayEvent.started_at_utc >= start,
            PlayEvent.started_at_utc < end,
        )
        .order_by(PlayEvent.started_at_utc, PlayEvent.id)
    ).all()
    return [
        EventRecord(
            id=r[0],
            artist=r[1],
            title=r[2],
            album=r[3],
            duration_seconds=r[4],
            completion_percent=r[5],
            source_type=r[6],
            track_id=r[7],
            match_confidence=r[8],
            started_at_utc=r[9],
            month=int(r[10]),
        )
        for r in rows
    ]


def fetch_first_play_by_artist(session: Session, profile_id: int) -> dict[str, datetime]:
    """Artist -> earliest started_at_utc across ALL stored events (any year).

    Window functions: row_number() OVER (PARTITION BY artist ORDER BY
    started_at_utc, id) picks the first play per artist deterministically
    (the id tiebreak keeps repeated same-timestamp plays stable).
    """
    rn = func.row_number().over(
        partition_by=PlayEvent.artist,
        order_by=(PlayEvent.started_at_utc, PlayEvent.id),
    ).label("rn")
    sub = (
        select(
            PlayEvent.artist.label("artist"),
            PlayEvent.started_at_utc.label("started_at_utc"),
            rn,
        )
        .where(PlayEvent.profile_id == profile_id, PlayEvent.artist.isnot(None))
        .subquery()
    )
    rows = session.execute(
        select(sub.c.artist, sub.c.started_at_utc).where(sub.c.rn == 1)
    ).all()
    return {artist: ts for artist, ts in rows}
