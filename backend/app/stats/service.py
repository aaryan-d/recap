"""Orchestration: read stored events (SQL) + pure computation (engine).

compute_year_stats() is the read-only entry point used by snapshot
generation. It never writes; persistence lives in app.stats.snapshot.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Profile
from app.stats.engine import TOP_N, compute_stats
from app.stats.policy import StatsPolicy
from app.stats.queries import fetch_events_for_year, fetch_first_play_by_artist
from app.timeutil import year_bounds_utc


def compute_year_stats(
    session: Session,
    profile_id: int,
    year: int,
    policy: StatsPolicy | None = None,
    top_n: int = TOP_N,
) -> dict:
    """Deterministic stats snapshot dict for (profile_id, year).

    Reads only: stored play_events + the profile's IANA timezone. The
    partial-play policy defaults to StatsPolicy.from_env() (30 s / 50%).
    """
    profile = session.get(Profile, profile_id)
    if profile is None:
        raise ValueError(f"unknown profile_id={profile_id}")
    if policy is None:
        policy = StatsPolicy.from_env()
    start, end = year_bounds_utc(year, profile.timezone)
    events = fetch_events_for_year(session, profile_id, year, profile.timezone)
    firsts = fetch_first_play_by_artist(session, profile_id)
    return compute_stats(
        events,
        firsts,
        year=year,
        timezone_name=profile.timezone,
        policy=policy,
        year_start_utc=start,
        year_end_utc=end,
        top_n=top_n,
    )
