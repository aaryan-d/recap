"""Plex Media Server fallback adapter.

GET /status/sessions/history/all with X-Plex-Token header auth and
X-Plex-Container-Start/Size container pagination (the plexapi convention;
whether the server honors them is TO VERIFY on the live server — we page
until a short page anyway).

PMS history has NO duration/completion fields (verified in M1: research-
validation.md B2). Therefore: duration stays NULL and duration_provenance
is left NULL — never imputed.

Response parsing accepts JSON when the server provides it, and falls back
to the documented XML MediaContainer shape.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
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


def _parse_epoch(value: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


class PmsAdapter(BaseAdapter):
    source_type = "pms"

    def __init__(
        self,
        base_url: str,
        token: str,
        http: httpx.Client | None = None,
        page_size: int = 100,
        max_pages: int = 500,
    ):
        if not base_url:
            raise AdapterError("PMS_URL is required")
        if not token:
            raise AdapterError("PMS_TOKEN is required")
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._http = http or httpx.Client(timeout=30.0)
        self._page_size = page_size
        self._max_pages = max_pages

    def fetch_incremental(self, cursor: datetime | None) -> list[RawEvent]:
        events: list[RawEvent] = []
        start = 0
        for _ in range(self._max_pages):
            headers = {
                "X-Plex-Token": self._token,  # header auth; token never in URL
                "X-Plex-Container-Start": str(start),
                "X-Plex-Container-Size": str(self._page_size),
                "Accept": "application/json",
            }
            params: dict[str, Any] = {}
            if cursor is not None:
                # PMS supports operator filters, e.g. viewedAt>=12456789
                # (epoch seconds + 12456789 offset is Plex-epoch-specific;
                # we send plain epoch seconds — TO VERIFY on live server).
                params["viewedAt>="] = str(int(cursor.timestamp()))
            try:
                response = self._http.get(
                    f"{self._base_url}/status/sessions/history/all",
                    params=params,
                    headers=headers,
                )
            except httpx.HTTPError as exc:
                raise AdapterNetworkError(f"pms request failed: {type(exc).__name__}") from exc
            if response.status_code in (401, 403):
                raise AdapterAuthError("pms authentication failed (HTTP 401/403)")
            if response.status_code >= 400:
                raise AdapterError(f"pms HTTP {response.status_code}")

            items = self._parse_body(response)
            for item in items:
                event = self._map_item(item)
                if event is not None:
                    events.append(event)
            if len(items) < self._page_size:
                break
            start += self._page_size
        return events

    def _parse_body(self, response: httpx.Response) -> list[dict[str, Any]]:
        content_type = response.headers.get("content-type", "")
        if "json" in content_type:
            try:
                body = response.json()
            except ValueError as exc:
                raise AdapterError("pms returned non-JSON body") from exc
            container = body.get("MediaContainer") or {}
            metadata = container.get("Metadata") or []
            return [m for m in metadata if isinstance(m, dict)]
        # XML fallback (the documented native shape). ET.fromstring returns
        # the ROOT element, which is usually MediaContainer itself.
        try:
            root = ET.fromstring(response.text)
        except ET.ParseError as exc:
            raise AdapterError("pms returned unparseable body") from exc
        container = root if root.tag == "MediaContainer" else root.find("MediaContainer")
        if container is None:
            raise AdapterError("pms response missing MediaContainer")
        items: list[dict[str, Any]] = []
        for node in container.findall("Metadata"):
            items.append(dict(node.attrib))
        return items

    def _map_item(self, item: dict[str, Any]) -> RawEvent | None:
        # Music recap only: keep track rows; movies/episodes are rejected.
        if (item.get("type") or "") != "track":
            return None

        history_key = item.get("historyKey")
        if not history_key:
            log.warning("pms history item without historyKey; skipped")
            return None

        title = item.get("title")
        if not title:
            log.warning("pms history item %s without title; skipped", history_key)
            return None

        started = _parse_epoch(item.get("viewedAt"))

        payload: dict[str, Any] = {
            "historyKey": history_key,
            "rating_key": item.get("ratingKey") or item.get("key"),
            "title": title,
            # PMS history rows (empirically verified on this server): the
            # track's parent is its ALBUM and its grandparent is the ARTIST
            # (natural Plex hierarchy Artist > Album > Track).
            "artist": item.get("grandparentTitle"),
            "album": item.get("parentTitle"),
            "duration_seconds": None,  # PMS history has no duration field — never impute
            "completion_percent": None,
            "player": None,
            "product": None,
            "platform": None,
            "account_id": item.get("accountID"),
            "device_id": item.get("deviceID"),
        }
        return RawEvent(
            source_type=self.source_type,
            source_event_id=str(history_key),
            payload=payload,
            started_at_utc=started,
        )
