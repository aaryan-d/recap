"""Partial-play policy (docs/technical-decisions.md §5).

DEFAULT (committed): plays under ~30 s OR under ~50% completion count toward
listening minutes and total plays, but are EXCLUDED from top-track ranking.

Configurable via environment (names only, no secrets):
  STATS_PARTIAL_MIN_SECONDS            (default 30)
  STATS_PARTIAL_MIN_COMPLETION_PERCENT (default 50)

Thresholds are strict: a play of exactly 30 s at exactly 50% completion is
NOT partial ("under ~30s OR under ~50%"). Unknown duration/completion can
never be judged partial — nothing is imputed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_PARTIAL_MIN_SECONDS = 30
DEFAULT_PARTIAL_MIN_COMPLETION_PERCENT = 50


@dataclass(frozen=True)
class StatsPolicy:
    partial_min_seconds: int = DEFAULT_PARTIAL_MIN_SECONDS
    partial_min_completion_percent: int = DEFAULT_PARTIAL_MIN_COMPLETION_PERCENT

    @classmethod
    def from_env(cls) -> "StatsPolicy":
        return cls(
            partial_min_seconds=int(
                os.environ.get("STATS_PARTIAL_MIN_SECONDS", str(DEFAULT_PARTIAL_MIN_SECONDS))
            ),
            partial_min_completion_percent=int(
                os.environ.get(
                    "STATS_PARTIAL_MIN_COMPLETION_PERCENT",
                    str(DEFAULT_PARTIAL_MIN_COMPLETION_PERCENT),
                )
            ),
        )

    def is_partial(
        self, duration_seconds: int | None, completion_percent: int | None
    ) -> bool:
        """True when a KNOWN duration is under the threshold OR a KNOWN
        completion is under the threshold. Unknown values are never judged
        (and never imputed)."""
        if duration_seconds is not None and duration_seconds < self.partial_min_seconds:
            return True
        if (
            completion_percent is not None
            and completion_percent < self.partial_min_completion_percent
        ):
            return True
        return False

    def to_dict(self) -> dict:
        """The policy actually used, embedded in the snapshot so a year's
        numbers are always reproducible from the snapshot alone."""
        return {
            "partial_min_seconds": self.partial_min_seconds,
            "partial_min_completion_percent": self.partial_min_completion_percent,
        }
