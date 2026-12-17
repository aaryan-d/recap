"""Tautulli adapter (PRIMARY Plex source).

Uses cmd=get_history with media_type=track, start/length pagination and
X-Api-Key header auth (preferred since Tautulli v2.18.0; the key never
appears in URLs or logs).

Field mapping is DEFENSIVE per docs/research-validation.md:
- duration may arrive as `play_duration` (current docs) or `duration` (older
  mirrors); numbers may be strings; falsy values may be ""; strings may be
  HTML-escaped.
- History rows carry parent_title=artist, grandparent_title=album per the
  Plexopedia history attribute table (inverted vs. the usual library
  hierarchy) — flagged TO VERIFY empirically on the live server.
- Dedupe key: row_id (fallback historyKey if present).
"""

from __future__ import annotations

import html
import logging
from datetime import datetime, timezone
from typing import Any

import httpx

from app.adapters.base import (
    AdapterAuthError,
    AdapterError,
    AdapterNetworkError,
    BaseAdapter,
    RawEvent,
)

log = logging.getLogger(__name__)


def _to_number(value: Any) -> float | None:
    """Defensively coerce numbers-as-strings / '' / None to int|float|None."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    num = _to_number(value)
    if num is None:
        return None
    return int(num)


def _clean_str(value: Any) -> str | None:
    """HTML-unescape and strip; '' -> None."""
    if value is None:
        return None
    text = html.unescape(str(value)).strip()
    return text or None


def _parse_epoch(value: Any) -> datetime | None:
    num = _to_number(value)
    if num is None:
        return None
    return datetime.fromtimestamp(int(num), tz=timezone.utc)


def _parse_date_string(value: Any) -> datetime | None:
    """Tautulli `date` fields look like '2026-12-17 21:03:45' (server-local).

    Only used as a fallback when `started` epoch is absent; treated as UTC
    because Tautulli emits server-local time and we cannot know the offset —
    flagged in payload notes.
    """
    text = _clean_str(value)
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


class TautulliAdapter(BaseAdapter):
    source_type = "tautulli"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        http: httpx.Client | None = None,
        page_size: int = 100,
        max_pages: int = 200,
    ):
        if not base_url:
            raise AdapterError("TAUTULLI_URL is required")
        if not api_key:
            raise AdapterError("TAUTULLI_API_KEY is required")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._http = http or httpx.Client(timeout=30.0)
        self._page_size = page_size
        self._max_pages = max_pages

    def fetch_incremental(self, cursor: datetime | None) -> list[RawEvent]:
        events: list[RawEvent] = []
        start = 0
        for _ in range(self._max_pages):
            params: dict[str, Any] = {
                "cmd": "get_history",
                "media_type": "track",  # NOT 'music' — verified in M1 docs
                "start": start,
                "length": self._page_size,
            }
            if cursor is not None:
                # Tautulli `after` is date-granular (YYYY-MM-DD, inclusive);
                # the sync engine applies the precise trailing-window filter.
                params["after"] = cursor.date().isoformat()
            rows = self._fetch_page(params)
            for row in rows:
                event = self._map_row(row)
                if event is not None:
                    events.append(event)
            if len(rows) < self._page_size:
                break
            start += self._page_size
        return events

    def _fetch_page(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            response = self._http.get(
                f"{self._base_url}/api/v2",
                params=params,
                headers={"X-Api-Key": self._api_key},  # header auth, key never in URL
            )
        except httpx.HTTPError as exc:
            raise AdapterNetworkError(f"tautulli request failed: {type(exc).__name__}") from exc
        if response.status_code in (401, 403):
            raise AdapterAuthError("tautulli authentication failed (HTTP 401/403)")
        if response.status_code >= 400:
            raise AdapterError(f"tautulli HTTP {response.status_code}")
        try:
            body = response.json()
        except ValueError as exc:
            raise AdapterError("tautulli returned non-JSON body") from exc
        data = (body.get("response") or {}).get("data") or {}
        rows = data.get("rows")
        if not isinstance(rows, list):
            raise AdapterError("tautulli response missing data.rows")
        return rows

    def _map_row(self, row: dict[str, Any]) -> RawEvent | None:
        row_id = _clean_str(row.get("row_id")) or _clean_str(row.get("historyKey"))
        if not row_id:
            log.warning("tautulli row without row_id/historyKey; skipped")
            return None

        title = _clean_str(row.get("title"))
        if not title:
            log.warning("tautulli row %s without title; skipped", row_id)
            return None

        # Duration: play_duration (current) or duration (older mirrors).
        duration = _to_number(row.get("play_duration"))
        if duration is None:
            duration = _to_number(row.get("duration"))
        duration_field = "play_duration" if row.get("play_duration") not in (None, "") else (
            "duration" if row.get("duration") not in (None, "") else None
        )

        started = _parse_epoch(row.get("started")) or _parse_epoch(row.get("date"))
        if started is None:
            started = _parse_date_string(row.get("date"))

        percent = _to_number(row.get("percent_complete"))

        payload: dict[str, Any] = {
            "row_id": row_id,
            "rating_key": _clean_str(row.get("rating_key")),
            "title": title,
            # History rows: parent_title=artist, grandparent_title=album
            # (Plexopedia attribute table; TO VERIFY empirically on live server).
            "artist": _clean_str(row.get("parent_title")),
            "album": _clean_str(row.get("grandparent_title")),
            "duration_seconds": int(duration) if duration is not None else None,
            "duration_field": duration_field,
            "completion_percent": int(percent) if percent is not None else None,
            "player": _clean_str(row.get("player")),
            "product": _clean_str(row.get("product")),
            "platform": _clean_str(row.get("platform")),
            "transcode_decision": _clean_str(row.get("transcode_decision")),
            "user": _clean_str(row.get("friendly_name") or row.get("user")),
            "full_title": _clean_str(row.get("full_title")),
        }
        return RawEvent(
            source_type=self.source_type,
            source_event_id=row_id,
            payload=payload,
            started_at_utc=started,
        )
