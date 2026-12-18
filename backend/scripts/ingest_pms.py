"""Ingest real Plex listening history from Plex Media Server into the recap DB.

Credentials are read from environment variables ONLY (PMS_URL, PMS_TOKEN);
secret values are never printed, logged, or stored. The source_connections row
stores the credential REFERENCE (env var name), never its value.

Usage:
    python scripts/ingest_pms.py     # ingest all + snapshot every year present

Environment:
    DATABASE_URL, PMS_URL, PMS_TOKEN, PROFILE_TIMEZONE
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select

from app.adapters.pms import PmsAdapter
from app.db import make_session_factory
from app.models import PlayEvent, Profile, SourceConnection
from app.stats.snapshot import generate_snapshot
from app.sync.engine import SyncEngine


def _years_in_profile_tz(started: list[datetime], tz_name: str) -> list[int]:
    tz = ZoneInfo(tz_name)
    years = set()
    for dt in started:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        years.add(dt.astimezone(tz).year)
    return sorted(years)


def main() -> int:
    database_url = os.environ.get("DATABASE_URL")
    pms_url = os.environ.get("PMS_URL")
    pms_token = os.environ.get("PMS_TOKEN")
    tz_name = os.environ.get("PROFILE_TIMEZONE", "UTC")
    if not database_url:
        raise SystemExit("DATABASE_URL is required")
    if not pms_url or not pms_token:
        raise SystemExit("PMS_URL and PMS_TOKEN are required")

    factory = make_session_factory()
    session = factory()
    try:
        profile = session.execute(
            select(Profile).order_by(Profile.id).limit(1)
        ).scalar_one_or_none()
        if profile is None:
            profile = Profile(name="Real Plex profile", timezone=tz_name)
            session.add(profile)
            session.commit()
            session.refresh(profile)

        conn = session.execute(
            select(SourceConnection).where(
                SourceConnection.profile_id == profile.id,
                SourceConnection.source_type == "pms",
            )
        ).scalar_one_or_none()
        if conn is None:
            conn = SourceConnection(
                profile_id=profile.id,
                source_type="pms",
                credential_ref="PMS_TOKEN",  # reference only, never the value
                config={},
            )
            session.add(conn)
            session.commit()

        adapter = PmsAdapter(base_url=pms_url, token=pms_token)
        engine = SyncEngine(session_factory=factory, adapters={"pms": adapter})
        result = engine.run(profile.id, "pms")
        print(
            f"sync pms: status={result.status} fetched={result.events_fetched} "
            f"ingested={result.events_ingested} cursor_after={result.cursor_after}"
        )
        if result.status != "ok":
            print(f"sync failed: {result.notes}")
            return 1

        started = session.execute(
            select(PlayEvent.started_at_utc).where(PlayEvent.profile_id == profile.id)
        ).scalars().all()
        years = _years_in_profile_tz(list(started), profile.timezone)
        print(f"play_events: {len(started)} spanning years {years}")

        for year in years:
            recap = generate_snapshot(session, profile.id, year)
            print(f"snapshot {year}: v{recap.version} hash={recap.stats_hash[:12]}...")
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())