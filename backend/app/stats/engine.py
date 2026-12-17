"""Deterministic statistics engine — PURE functions over stored play_events.

No AI, no network, no side effects: `compute_stats()` takes plain rows
fetched by app.stats.queries and returns a JSON-serializable stats dict.
Numbers always come from stored events (docs/opencode-start-prompt.md
L19-20). Counting rules enforced here (docs/technical-decisions.md §5):

- Play count = source play events (deduped at ingest on source-event
  identity, so counting rows here is exact).
- Listening time = sum over events with KNOWN duration only; unknown
  durations are never imputed from play-start gaps. Coverage is reported
  honestly alongside the numbers.
- Partial plays (under ~30 s OR under ~50% completion — configurable via
  StatsPolicy) count toward listening minutes and total plays but are
  EXCLUDED from top-track ranking.
- Combined rankings use a canonical track ONLY on high-confidence match
  (track_id set AND match_confidence == 'high'). Plays without a track link
  are grouped by exact stored (artist, title) text — never fuzzy-merged —
  and unmatched plays are reported as a first-class statistic.
- Year/month boundaries are resolved in the profile's IANA timezone (DST
  correct). Month bucketing happens in SQL via app.timeutil helpers so the
  Python and SQL sides agree.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

from app.stats.policy import StatsPolicy

SCHEMA_VERSION = 1
TOP_N = 10

# Source families for honest coverage labeling (technical-decisions.md §5).
PLEX_SOURCES = frozenset({"tautulli", "pms"})
YTM_SOURCES = frozenset({"ytmusicapi", "takeout"})


@dataclass(frozen=True)
class EventRecord:
    """One play_event row for the stats year.

    `month` is the LOCAL month (1-12) bucketed in the profile's timezone by
    SQL (app.timeutil.local_timestamp_sql → PostgreSQL timezone()), so the
    Python and SQL sides agree and DST is handled by the tz database.
    """

    id: int
    artist: str | None
    title: str
    album: str | None
    duration_seconds: int | None
    completion_percent: int | None
    source_type: str
    track_id: int | None
    match_confidence: str | None
    started_at_utc: datetime
    month: int


def _minutes(seconds: int) -> float:
    """Minutes rounded to 1 decimal — deterministic for snapshot equality."""
    return round(seconds / 60.0, 1)


def _known_seconds(events: list[EventRecord]) -> int:
    """Sum of durations over events with KNOWN duration only (no imputation)."""
    return sum(e.duration_seconds for e in events if e.duration_seconds is not None)


def coverage_label(by_source: list[dict]) -> str:
    """Honest coverage label (technical-decisions.md §5).

    Never claims backfill completeness; names what duration data exists and
    what does not (e.g. "listening time available for Plex only", "YTM
    history imported via Takeout").
    """
    present = {s["source_type"] for s in by_source}
    known = {s["source_type"] for s in by_source if s["plays_with_duration"] > 0}
    parts: list[str] = []
    if known and known <= PLEX_SOURCES:
        parts.append("Listening time available for Plex only")
    elif known:
        parts.append(
            "Listening time available for sources that report per-play duration"
        )
    if "takeout" in present:
        parts.append("YTM history imported via Takeout has no playback duration data")
    if not parts:
        parts.append("No playback duration data available")
    return "; ".join(parts)


def compute_stats(
    events: list[EventRecord],
    first_play_by_artist: dict[str, datetime],
    *,
    year: int,
    timezone_name: str,
    policy: StatsPolicy,
    year_start_utc: datetime,
    year_end_utc: datetime,
    top_n: int = TOP_N,
) -> dict:
    """Pure: build the versioned stats snapshot dict for one profile-local
    year.

    `events` are the play_events whose started_at_utc falls in
    [year_start_utc, year_end_utc) (the profile-local calendar year, DST
    correct — computed by the caller via app.timeutil.year_bounds_utc).

    `first_play_by_artist` maps artist -> earliest started_at_utc across ALL
    stored events for the profile (any year); it drives discoveries.
    """
    total = len(events)

    # --- listening time + coverage: known durations only, never imputed ---
    with_duration = [e for e in events if e.duration_seconds is not None]
    listening_seconds = _known_seconds(events)

    by_source_map: dict[str, dict] = {}
    for e in events:
        row = by_source_map.setdefault(
            e.source_type,
            {"source_type": e.source_type, "plays": 0, "plays_with_duration": 0},
        )
        row["plays"] += 1
        if e.duration_seconds is not None:
            row["plays_with_duration"] += 1
    by_source = sorted(
        by_source_map.values(), key=lambda s: (-s["plays"], s["source_type"])
    )

    coverage = {
        "events_total": total,
        "events_with_duration": len(with_duration),
        "duration_coverage_fraction": round(len(with_duration) / total, 3)
        if total
        else 0.0,
        "label": coverage_label(by_source),
        "by_source": by_source,
    }

    # --- top artists: ALL plays (partials included), ranked by plays ---
    artist_groups: dict[str, list[EventRecord]] = defaultdict(list)
    for e in events:
        if e.artist is not None:
            artist_groups[e.artist].append(e)
    top_artists = [
        {
            "artist": artist,
            "plays": len(group),
            "listening_minutes": _minutes(_known_seconds(group)),
        }
        for artist, group in sorted(
            artist_groups.items(), key=lambda kv: (-len(kv[1]), kv[0])
        )[:top_n]
    ]

    # --- top tracks: partial plays EXCLUDED from ranking; canonical track
    # identity ONLY on high-confidence match; otherwise exact (artist, title)
    # text grouping (conservative — never fuzzy-merged). ---
    track_groups: dict[tuple, list[EventRecord]] = {}
    for e in events:
        if policy.is_partial(e.duration_seconds, e.completion_percent):
            continue
        if e.track_id is not None and e.match_confidence == "high":
            key = ("track", e.track_id)
        else:
            key = ("text", e.artist or "", e.title)
        track_groups.setdefault(key, []).append(e)

    top_tracks: list[dict] = []
    for group in track_groups.values():
        # Display identity from the earliest event in the group —
        # deterministic regardless of insertion order.
        first = min(group, key=lambda e: (e.started_at_utc, e.id))
        top_tracks.append(
            {
                "title": first.title,
                "artist": first.artist,
                "album": first.album,
                "plays": len(group),
                "listening_minutes": _minutes(_known_seconds(group)),
            }
        )
    top_tracks.sort(
        key=lambda t: (-t["plays"], t["artist"] or "", t["title"], t["album"] or "")
    )
    top_tracks = top_tracks[:top_n]

    # --- top albums: exact (album, artist) grouping; album must be known ---
    album_groups: dict[tuple, list[EventRecord]] = defaultdict(list)
    for e in events:
        if e.album is not None:
            album_groups[(e.album, e.artist)].append(e)
    top_albums = [
        {"album": album, "artist": artist, "plays": len(group)}
        for (album, artist), group in sorted(
            album_groups.items(),
            key=lambda kv: (-len(kv[1]), kv[0][0], kv[0][1] or ""),
        )[:top_n]
    ]

    # --- monthly trends: all 12 local months, zero-filled ---
    monthly_trends = []
    for month in range(1, 13):
        group = [e for e in events if e.month == month]
        monthly_trends.append(
            {
                "month": month,
                "plays": len(group),
                "listening_minutes": _minutes(_known_seconds(group)),
            }
        )

    # --- discoveries: artists whose FIRST play in the database falls within
    # this profile-local year [year_start_utc, year_end_utc) ---
    discovery_rows: list[tuple[datetime, str, int]] = []
    for artist, first_at in first_play_by_artist.items():
        if year_start_utc <= first_at < year_end_utc:
            discovery_rows.append(
                (
                    first_at,
                    artist,
                    sum(1 for e in events if e.artist == artist),
                )
            )
    discovery_rows.sort(key=lambda row: (row[0], row[1]))
    discoveries = [
        {
            "artist": artist,
            "first_played_at": first_at.astimezone(timezone.utc).isoformat(),
            "plays": plays,
        }
        for first_at, artist, plays in discovery_rows
    ]

    # --- service share ---
    share_map: dict[str, int] = defaultdict(int)
    for e in events:
        share_map[e.source_type] += 1
    service_share = [
        {
            "source_type": source_type,
            "plays": plays,
            "percentage": round(100.0 * plays / total, 1) if total else 0.0,
        }
        for source_type, plays in sorted(share_map.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    # --- unmatched plays: first-class statistic (NULL track link) ---
    unmatched_plays = sum(1 for e in events if e.track_id is None)

    return {
        "schema_version": SCHEMA_VERSION,
        "year": year,
        "timezone": timezone_name,
        "policy": policy.to_dict(),
        "total_plays": total,
        "listening_minutes": _minutes(listening_seconds),
        "coverage": coverage,
        "top_artists": top_artists,
        "top_tracks": top_tracks,
        "top_albums": top_albums,
        "monthly_trends": monthly_trends,
        "discoveries": discoveries,
        "service_share": service_share,
        "unmatched_plays": unmatched_plays,
    }
