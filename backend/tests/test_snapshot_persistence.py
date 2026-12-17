"""Snapshot persistence: the summary reflects the SNAPSHOT, not live DB state.

After generating a snapshot, mutating live play_events must NOT change what
read_snapshot / the API return. Regeneration bumps the version only when the
stats hash changed (idempotent for unchanged inputs).
"""

from datetime import datetime, timezone

from app.stats.snapshot import (
    generate_snapshot,
    list_year_snapshots,
    read_snapshot,
    regenerate_snapshot,
    stats_hash,
)
from tests.seed_stats import seed_play

UTC = timezone.utc


def _seed_two(session, profile_id: int) -> None:
    seed_play(
        session, profile_id,
        source_event_id="p1", started_at_utc=datetime(2025, 3, 1, 15, 0, tzinfo=UTC),
        title="Snap Track One", artist="SYNTHETIC Artist A", album="Album A",
        duration_seconds=240, completion_percent=100, source_type="tautulli",
    )
    seed_play(
        session, profile_id,
        source_event_id="p2", started_at_utc=datetime(2025, 4, 1, 15, 0, tzinfo=UTC),
        title="Snap Track Two", artist="SYNTHETIC Artist B", album=None,
        duration_seconds=300, completion_percent=100, source_type="tautulli",
    )


def test_snapshot_is_not_recomputed_from_live_db(session, profile_id):
    _seed_two(session, profile_id)

    recap = generate_snapshot(session, profile_id, 2025)
    assert recap.version == 1
    assert recap.stats["total_plays"] == 2
    assert len(recap.stats_hash) == 64  # sha256 hex
    assert recap.stats_hash == stats_hash(recap.stats)
    first_hash = recap.stats_hash

    # Mutate LIVE play_events after the snapshot was taken.
    seed_play(
        session, profile_id,
        source_event_id="p3", started_at_utc=datetime(2025, 5, 1, 15, 0, tzinfo=UTC),
        title="Late Arrival", artist="SYNTHETIC Artist C", album=None,
        duration_seconds=120, completion_percent=100, source_type="tautulli",
    )

    # Re-reading the snapshot must still reflect the SNAPSHOT (2 plays),
    # never the live DB (3 plays).
    again = read_snapshot(session, profile_id, 2025)
    assert again is not None
    assert again.version == 1
    assert again.stats["total_plays"] == 2
    assert again.stats_hash == first_hash

    # Regenerate: stats changed → version bumps to 2 with the new numbers.
    regenerated = regenerate_snapshot(session, profile_id, 2025)
    assert regenerated.version == 2
    assert regenerated.stats["total_plays"] == 3
    assert regenerated.stats_hash != first_hash

    # Idempotent regeneration: unchanged inputs → same hash → no new version.
    same = regenerate_snapshot(session, profile_id, 2025)
    assert same.version == 2
    assert same.stats_hash == regenerated.stats_hash

    # generate_snapshot on an existing year returns the latest WITHOUT
    # recomputing (revisiting a year never depends on live DB state).
    visited = generate_snapshot(session, profile_id, 2025)
    assert visited.version == 2

    # Both old and new versions coexist; list shows the latest per year.
    seed_play(
        session, profile_id,
        source_event_id="p4", started_at_utc=datetime(2024, 8, 1, 15, 0, tzinfo=UTC),
        title="Prior Year", artist="SYNTHETIC Artist A", album=None,
        duration_seconds=60, completion_percent=100, source_type="tautulli",
    )
    generate_snapshot(session, profile_id, 2024)
    years = list_year_snapshots(session, profile_id)
    assert [(r.year, r.version) for r in years] == [(2025, 2), (2024, 1)]
