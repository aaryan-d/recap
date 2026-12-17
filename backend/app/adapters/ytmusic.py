"""YouTube Music adapter via ytmusicapi (browser-header auth only).

Known quirks handled here (docs/research-validation.md §2.C):
- OAuth broken since Aug 2025 (issue #813); browser auth is the path. The
  auth file path comes from YTMUSIC_AUTH_FILE (a browser.json exported from
  a desktop session, mounted read-only).
- `get_history()` has NO pagination and NO date filter; `played` is a shelf
  LABEL ("Today", "This week"), not necessarily a timestamp. We parse it as
  ISO-8601 when it is one; otherwise started_at_utc stays None (the raw
  event is still stored; no play_event is created without a timestamp).
- Lapsed auth does NOT return 401: ytmusicapi silently unwraps logged-out
  payloads to [] or raises YTMusicServerError with a None message. Both
  shapes are treated as auth-suspect and raise AdapterAuthError. The sync
  engine records a failed run and never touches the cursor or stored data.
- Duration: ytmusicapi supplies only the track's canonical length metadata
  (duration_seconds), never per-play listened time. We store it with
  provenance 'canonical' ONLY because the source supplies it; otherwise
  duration stays NULL. 'estimated' is forbidden for imputation.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.adapters.base import (
    AdapterAuthError,
    AdapterError,
    BaseAdapter,
    RawEvent,
)

log = logging.getLogger(__name__)


def _parse_played(value: Any) -> datetime | None:
    """`played` may be an ISO-8601 timestamp or a shelf label like 'Today'."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class YtmusicAdapter(BaseAdapter):
    source_type = "ytmusicapi"

    def __init__(self, client: Any | None = None, auth_file: str | None = None):
        """`client` is injectable for tests (anything with get_history())."""
        self._client = client
        self._auth_file = auth_file

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self._auth_file:
            raise AdapterError("YTMUSIC_AUTH_FILE is required")
        try:
            from ytmusicapi import YTMusic  # lazy import; path from env only
        except ImportError as exc:
            raise AdapterError("ytmusicapi is not installed") from exc
        return YTMusic(self._auth_file)

    def fetch_incremental(self, cursor: datetime | None) -> list[RawEvent]:
        client = self._get_client()
        try:
            items = client.get_history()
        except AdapterError:
            raise
        except Exception as exc:
            # ytmusicapi raises YTMusicServerError with a None/garbage message
            # on lapsed auth (discussion #1017) — treat as auth-suspect.
            raise AdapterAuthError(
                f"ytmusic history fetch failed ({type(exc).__name__}); "
                "auth file may be expired — re-export browser.json"
            ) from exc

        if not items:
            # Silent empty result on bad auth is the documented norm
            # (issue #962 / sproft #55): HTTP 200, logged-out payload -> [].
            raise AdapterAuthError(
                "ytmusic get_history returned empty; this usually means the "
                "browser auth file is expired or invalid — validate before "
                "trusting it"
            )

        events: list[RawEvent] = []
        for item in items:
            event = self._map_item(item)
            if event is not None:
                events.append(event)
        return events

    def _map_item(self, item: dict[str, Any]) -> RawEvent | None:
        video_id = item.get("videoId")
        title = item.get("title")
        if not video_id or not title:
            log.warning("ytmusic item without videoId/title; skipped")
            return None

        artists = item.get("artists") or []
        artist = None
        if isinstance(artists, list) and artists:
            first = artists[0]
            if isinstance(first, dict):
                artist = first.get("name")
            elif isinstance(first, str):
                artist = first

        played_raw = item.get("played")
        started = _parse_played(played_raw)

        # Canonical track length supplied by the source metadata — stored
        # with provenance 'canonical'. Never imputed from anything else.
        duration_seconds = item.get("duration_seconds")
        if duration_seconds is not None:
            try:
                duration_seconds = int(duration_seconds)
            except (TypeError, ValueError):
                duration_seconds = None

        # ytmusic history has no unique per-play event id: two plays of the
        # same video are indistinguishable in the source. Dedupe key
        # combines videoId + the shelf label; documented limitation.
        source_event_id = f"yt:{video_id}:{played_raw if played_raw else 'unknown'}"

        payload: dict[str, Any] = {
            "videoId": video_id,
            "title": title,
            "artist": artist,
            "album": (item.get("album") or {}).get("title")
            if isinstance(item.get("album"), dict)
            else item.get("album"),
            "played": played_raw,
            "duration_seconds": duration_seconds,
            "duration_provenance": "canonical" if duration_seconds is not None else None,
        }
        return RawEvent(
            source_type=self.source_type,
            source_event_id=source_event_id,
            payload=payload,
            started_at_utc=started,
            notes={"played_is_shelf_label": started is None and played_raw is not None},
        )
