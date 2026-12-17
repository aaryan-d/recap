"""Versioned snapshot persistence (yearly_recaps).

Revisiting a year NEVER depends on live DB state: the read API serves the
stored JSONB snapshot (read_snapshot / list_year_snapshots). stats_hash is a
stable SHA-256 over the canonical JSON of the input statistics, so narrative
regeneration is idempotent and a year whose inputs did not change never gets
a new version (technical-decisions.md §10).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import YearlyRecap
from app.stats.policy import StatsPolicy
from app.stats.service import compute_year_stats


def canonical_stats_json(stats: dict) -> str:
    """Canonical, stable serialization of the stats dict (for hashing)."""
    return json.dumps(
        stats, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str
    )


def stats_hash(stats: dict) -> str:
    """Stable hash of the input statistics — idempotency key for narrative
    regeneration."""
    return hashlib.sha256(canonical_stats_json(stats).encode("utf-8")).hexdigest()


def read_snapshot(session: Session, profile_id: int, year: int) -> YearlyRecap | None:
    """Latest persisted snapshot for (profile, year). Never recomputed —
    reading a snapshot must not touch live play_events semantics."""
    return session.execute(
        select(YearlyRecap)
        .where(YearlyRecap.profile_id == profile_id, YearlyRecap.year == year)
        .order_by(YearlyRecap.version.desc())
        .limit(1)
    ).scalar_one_or_none()


def list_year_snapshots(session: Session, profile_id: int) -> list[YearlyRecap]:
    """Latest version per year, newest year first."""
    rows = session.execute(
        select(YearlyRecap)
        .where(YearlyRecap.profile_id == profile_id)
        .order_by(YearlyRecap.year.desc(), YearlyRecap.version.desc())
    ).scalars().all()
    latest: dict[int, YearlyRecap] = {}
    for row in rows:
        latest.setdefault(row.year, row)
    return list(latest.values())


def generate_snapshot(
    session: Session, profile_id: int, year: int, policy: StatsPolicy | None = None
) -> YearlyRecap:
    """Idempotent create: if a snapshot already exists for (profile, year),
    return the latest WITHOUT recomputing — revisiting a year never depends
    on live DB state. Otherwise compute from stored events and persist as
    version 1."""
    existing = read_snapshot(session, profile_id, year)
    if existing is not None:
        return existing
    stats = compute_year_stats(session, profile_id, year, policy=policy)
    recap = YearlyRecap(
        profile_id=profile_id,
        year=year,
        version=1,
        stats=stats,
        narrative=None,
        stats_hash=stats_hash(stats),
        generated_at=datetime.now(timezone.utc),
    )
    session.add(recap)
    session.commit()
    session.refresh(recap)
    return recap


def regenerate_snapshot(
    session: Session, profile_id: int, year: int, policy: StatsPolicy | None = None
) -> YearlyRecap:
    """Recompute stats from live stored events; bump version ONLY if the
    stats hash changed. Idempotent: unchanged inputs → same hash → the
    existing latest snapshot is returned, no new version."""
    latest = read_snapshot(session, profile_id, year)
    stats = compute_year_stats(session, profile_id, year, policy=policy)
    digest = stats_hash(stats)
    if latest is not None and latest.stats_hash == digest:
        return latest
    version = (latest.version + 1) if latest is not None else 1
    recap = YearlyRecap(
        profile_id=profile_id,
        year=year,
        version=version,
        stats=stats,
        narrative=None,
        stats_hash=digest,
        generated_at=datetime.now(timezone.utc),
    )
    session.add(recap)
    session.commit()
    session.refresh(recap)
    return recap
