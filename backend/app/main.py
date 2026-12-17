"""FastAPI app: health check + M3 read API.

Endpoints (all read-only; no credentials or secrets in any response):
  GET /api/health            liveness
  GET /api/years             years with a persisted recap snapshot
  GET /api/year/{y}/summary  the persisted stats snapshot (NOT recomputed)
  GET /api/stats/coverage    honest coverage label from the latest snapshot
  GET /api/plays             play events for a year, optional source filter

The profile is resolved as the first (and, for a single-user self-hosted
app, only) profile row. Snapshot reads come from yearly_recaps — revisiting
a year never depends on live DB state (technical-decisions.md §10).
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import make_session_factory
from app.models import PlayEvent, Profile, YearlyRecap
from app.stats.snapshot import list_year_snapshots, read_snapshot
from app.timeutil import year_bounds_utc

app = FastAPI(title="Media Wrapped")

_session_factory = None


def _get_session_factory():
    """Lazily built from DATABASE_URL (never hardcoded, never logged)."""
    global _session_factory
    if _session_factory is None:
        _session_factory = make_session_factory()
    return _session_factory


def get_session() -> Iterator[Session]:
    factory = _get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def _default_profile(session: Session) -> Profile | None:
    return session.execute(
        select(Profile).order_by(Profile.id).limit(1)
    ).scalar_one_or_none()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/years")
def list_years(session: Session = Depends(get_session)) -> list[dict]:
    profile = _default_profile(session)
    if profile is None:
        return []
    return [
        {
            "year": recap.year,
            "version": recap.version,
            "generated_at": recap.generated_at.isoformat(),
        }
        for recap in list_year_snapshots(session, profile.id)
    ]


@app.get("/api/year/{year}/summary")
def year_summary(year: int, session: Session = Depends(get_session)) -> dict:
    profile = _default_profile(session)
    if profile is None:
        raise HTTPException(status_code=404, detail="No profile configured")
    recap = read_snapshot(session, profile.id, year)
    if recap is None:
        raise HTTPException(
            status_code=404, detail=f"No recap snapshot for year {year}"
        )
    return {
        "year": recap.year,
        "version": recap.version,
        "generated_at": recap.generated_at.isoformat(),
        "stats_hash": recap.stats_hash,
        "narrative": recap.narrative,
        "stats": recap.stats,
    }


@app.get("/api/stats/coverage")
def stats_coverage(session: Session = Depends(get_session)) -> dict:
    """Honest coverage labeling from the latest persisted snapshot."""
    profile = _default_profile(session)
    if profile is None:
        raise HTTPException(status_code=404, detail="No profile configured")
    latest = session.execute(
        select(YearlyRecap)
        .where(YearlyRecap.profile_id == profile.id)
        .order_by(YearlyRecap.year.desc(), YearlyRecap.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest is None:
        raise HTTPException(status_code=404, detail="No recap snapshots yet")
    return {
        "year": latest.year,
        "version": latest.version,
        "coverage": latest.stats.get("coverage"),
    }


@app.get("/api/plays")
def list_plays(
    year: int = Query(..., description="Calendar year in the profile's timezone"),
    source: str | None = Query(
        None, description="Optional source_type filter (tautulli/pms/ytmusicapi/takeout)"
    ),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    """Play events for a year (profile-local bounds, DST correct), paginated."""
    profile = _default_profile(session)
    if profile is None:
        raise HTTPException(status_code=404, detail="No profile configured")
    start, end = year_bounds_utc(year, profile.timezone)
    conditions = [
        PlayEvent.profile_id == profile.id,
        PlayEvent.started_at_utc >= start,
        PlayEvent.started_at_utc < end,
    ]
    if source is not None:
        conditions.append(PlayEvent.source_type == source)

    total = session.execute(
        select(func.count()).select_from(PlayEvent).where(*conditions)
    ).scalar_one()
    rows = session.execute(
        select(PlayEvent)
        .where(*conditions)
        .order_by(PlayEvent.started_at_utc, PlayEvent.id)
        .limit(limit)
        .offset(offset)
    ).scalars().all()

    return {
        "year": year,
        "timezone": profile.timezone,
        "source": source,
        "total": total,
        "limit": limit,
        "offset": offset,
        "plays": [
            {
                "id": p.id,
                "started_at_utc": p.started_at_utc.isoformat(),
                "source_type": p.source_type,
                "title": p.title,
                "artist": p.artist,
                "album": p.album,
                "duration_seconds": p.duration_seconds,
                "completion_percent": p.completion_percent,
                "track_id": p.track_id,
                "match_confidence": p.match_confidence,
            }
            for p in rows
        ],
    }
