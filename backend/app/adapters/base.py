"""Adapter interface: every source implements fetch_incremental(cursor)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class RawEvent:
    """A single raw event as fetched from a source, before normalization.

    started_at_utc may be None when the source does not supply a reliable
    play timestamp (e.g. ytmusicapi `played` shelf labels). Raw events with
    no timestamp are still stored append-only; they simply do not produce a
    play_event (which requires started_at_utc).
    """

    source_type: str
    source_event_id: str
    payload: dict[str, Any]
    started_at_utc: datetime | None = None
    notes: dict[str, Any] = field(default_factory=dict)


class AdapterError(Exception):
    """Base adapter failure."""


class AdapterAuthError(AdapterError):
    """Authentication/authorization failure. Never wipes collected events."""


class AdapterNetworkError(AdapterError):
    """Transport-level failure (timeout, DNS, connection refused)."""


class BaseAdapter(ABC):
    source_type: str

    @abstractmethod
    def fetch_incremental(self, cursor: datetime | None) -> list[RawEvent]:
        """Return raw events at/after `cursor` (None = fetch everything the
        source exposes). Must not delete or mutate anything."""
