"""Statistics engine: deterministic per-year stats snapshots.

Pure computation (engine.py) over stored play_events (queries.py), persisted
as versioned snapshots (snapshot.py). No AI, no network — numbers always
come from stored events (docs/opencode-start-prompt.md L19-20). Counting
rules are fixed in docs/technical-decisions.md §5.
"""

from app.stats.engine import EventRecord, compute_stats
from app.stats.policy import StatsPolicy
from app.stats.snapshot import (
    generate_snapshot,
    list_year_snapshots,
    read_snapshot,
    regenerate_snapshot,
    stats_hash,
)
from app.stats.service import compute_year_stats

__all__ = [
    "EventRecord",
    "StatsPolicy",
    "compute_stats",
    "compute_year_stats",
    "generate_snapshot",
    "list_year_snapshots",
    "read_snapshot",
    "regenerate_snapshot",
    "stats_hash",
]
