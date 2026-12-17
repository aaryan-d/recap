"""Demo seeder tests (M4): idempotency + snapshot generation.

Runs scripts.seed_demo.seed() twice against the throwaway test DB and
asserts: no duplicate play_events/raw_events on re-run, and a yearly_recaps
snapshot exists for the seeded year. All data is synthetic.
"""

from __future__ import annotations

from sqlalchemy import func, select

from app.models import PlayEvent, RawEvent
from app.stats.snapshot import read_snapshot
from scripts.seed_demo import DEMO_PROFILE_NAME, seed

DEMO_YEAR = 2031
TZ = "America/New_York"


def _counts(session) -> tuple[int, int]:
    raw = session.execute(select(func.count()).select_from(RawEvent)).scalar_one()
    plays = session.execute(select(func.count()).select_from(PlayEvent)).scalar_one()
    return raw, plays


def test_seed_is_idempotent_and_generates_snapshot(session_factory, session):
    first = seed(session_factory, year=DEMO_YEAR, timezone_name=TZ)
    raw_after_first, plays_after_first = _counts(session)
    assert raw_after_first > 0
    assert plays_after_first > 0
    assert first["raw_inserted"] == raw_after_first
    assert first["plays_created"] == plays_after_first

    # Re-run: zero duplicates, zero new plays.
    second = seed(session_factory, year=DEMO_YEAR, timezone_name=TZ)
    raw_after_second, plays_after_second = _counts(session)
    assert (raw_after_second, plays_after_second) == (
        raw_after_first,
        plays_after_first,
    )
    assert second["raw_inserted"] == 0
    assert second["raw_skipped"] == first["raw_inserted"]
    assert second["plays_created"] == 0

    # Snapshot: created on first run, unchanged (same version) on re-run.
    assert first["snapshot_version"] == 1
    assert second["snapshot_version"] == 1

    recap = read_snapshot(session, first["profile_id"], DEMO_YEAR)
    assert recap is not None
    stats = recap.stats
    assert stats["total_plays"] == plays_after_first
    assert stats["year"] == DEMO_YEAR
    assert stats["timezone"] == TZ
    # A year of data spanning multiple months.
    assert len(stats["monthly_trends"]) == 12
    assert sum(1 for m in stats["monthly_trends"] if m["plays"] > 0) >= 10
    # All four sources present, honestly labeled coverage.
    assert {s["source_type"] for s in stats["service_share"]} == {
        "tautulli",
        "pms",
        "ytmusicapi",
        "takeout",
    }
    assert stats["coverage"]["label"]


def test_seed_creates_synthetic_profile_once(session_factory, session):
    from app.models import Profile

    seed(session_factory, year=DEMO_YEAR, timezone_name=TZ)
    seed(session_factory, year=DEMO_YEAR, timezone_name=TZ)
    profiles = session.execute(
        select(func.count()).select_from(Profile).where(
            Profile.name == DEMO_PROFILE_NAME
        )
    ).scalar_one()
    assert profiles == 1  # get-or-create, never duplicated