"""Google Takeout watch-history.json importer (historical backfill).

Schema (verified in docs/research-validation.md §2.D): root is a JSON array
of flat entries with header/title/titleUrl/subtitles/time/products/details.
Filter `header == "YouTube Music"`. NO playback duration exists — imported
events count as plays with duration unknown; never imputed.

This module produces a PREVIEW of accepted entries plus a list of REJECTED
rows (malformed, ads, non-YTM) before anything is written.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from app.adapters.base import RawEvent

log = logging.getLogger(__name__)

VIDEO_URL_RE = re.compile(r"[?&]v=([^&\s]+)")


@dataclass(frozen=True)
class PreviewEntry:
    title: str
    artist: str | None
    started_at_utc: datetime
    video_id: str | None
    source_event_id: str


@dataclass(frozen=True)
class RejectedRow:
    reason: str
    index: int
    excerpt: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TakeoutParseResult:
    entries: list[PreviewEntry]
    rejected: list[RejectedRow]


def _extract_video_id(title_url: Any) -> str | None:
    if not isinstance(title_url, str):
        return None
    match = VIDEO_URL_RE.search(title_url)
    if match:
        return match.group(1)
    try:
        qs = parse_qs(urlparse(title_url).query)
    except ValueError:
        return None
    values = qs.get("v")
    return values[0] if values else None


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_ad(entry: dict[str, Any]) -> bool:
    details = entry.get("details")
    if isinstance(details, list):
        return any("google ads" in str(d).lower() for d in details)
    return False


def _strip_verb_prefix(title: str) -> str:
    # Titles look like "Watched <title>"; the verb prefix is localized.
    # Strip a leading "<word> " only when the remainder still looks like a title.
    parts = title.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() in {"watched", "listened", "viewed"}:
        return parts[1]
    return title


def _artist_from_subtitles(subtitles: Any) -> str | None:
    if isinstance(subtitles, list) and subtitles:
        first = subtitles[0]
        if isinstance(first, dict) and first.get("name"):
            return str(first["name"])
    return None


def _stable_source_event_id(entry: dict[str, Any]) -> str:
    """Takeout entries have no ids — derive a deterministic dedupe key."""
    canonical = json.dumps(
        {
            "title": entry.get("title"),
            "titleUrl": entry.get("titleUrl"),
            "time": entry.get("time"),
            "subtitles": entry.get("subtitles"),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]
    return f"takeout:{digest}"


def parse_watch_history(path: str | Path) -> TakeoutParseResult:
    """Parse watch-history.json into (accepted preview entries, rejected rows)."""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot read takeout file: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"takeout file is not valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("takeout watch-history.json root must be a JSON array")

    entries: list[PreviewEntry] = []
    rejected: list[RejectedRow] = []

    for index, entry in enumerate(data):
        excerpt = entry if isinstance(entry, dict) else {"value": str(entry)[:200]}
        if not isinstance(entry, dict):
            rejected.append(RejectedRow("malformed:not-an-object", index, excerpt))
            continue
        header = entry.get("header")
        if header != "YouTube Music":
            rejected.append(RejectedRow(f"non-ytm:header={header!r}", index, excerpt))
            continue
        if _is_ad(entry):
            rejected.append(RejectedRow("ad:marked-by-google", index, excerpt))
            continue
        title = entry.get("title")
        if not isinstance(title, str) or not title.strip():
            rejected.append(RejectedRow("malformed:missing-title", index, excerpt))
            continue
        started = _parse_time(entry.get("time"))
        if started is None:
            rejected.append(RejectedRow("malformed:missing-or-bad-time", index, excerpt))
            continue

        entries.append(
            PreviewEntry(
                title=_strip_verb_prefix(title.strip()),
                artist=_artist_from_subtitles(entry.get("subtitles")),
                started_at_utc=started,
                video_id=_extract_video_id(entry.get("titleUrl")),
                source_event_id=_stable_source_event_id(entry),
            )
        )

    return TakeoutParseResult(entries=entries, rejected=rejected)


def to_raw_events(result: TakeoutParseResult) -> list[RawEvent]:
    """Convert accepted preview entries into RawEvents for ingestion."""
    events: list[RawEvent] = []
    for entry in result.entries:
        payload: dict[str, Any] = {
            "title": entry.title,
            "artist": entry.artist,
            "album": None,
            "videoId": entry.video_id,
            # Takeout has NO duration field — duration unknown, never imputed.
            "duration_seconds": None,
            "duration_provenance": None,
            "source": "google-takeout",
        }
        events.append(
            RawEvent(
                source_type="takeout",
                source_event_id=entry.source_event_id,
                payload=payload,
                started_at_utc=entry.started_at_utc,
            )
        )
    return events
