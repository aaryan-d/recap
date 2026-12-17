"""Adapter package."""

from app.adapters.base import (
    AdapterAuthError,
    AdapterError,
    AdapterNetworkError,
    BaseAdapter,
    RawEvent,
)
from app.adapters.pms import PmsAdapter
from app.adapters.tautulli import TautulliAdapter
from app.adapters.takeout import (
    PreviewEntry,
    RejectedRow,
    TakeoutParseResult,
    parse_watch_history,
    to_raw_events,
)
from app.adapters.ytmusic import YtmusicAdapter

__all__ = [
    "AdapterAuthError",
    "AdapterError",
    "AdapterNetworkError",
    "BaseAdapter",
    "RawEvent",
    "PmsAdapter",
    "TautulliAdapter",
    "YtmusicAdapter",
    "PreviewEntry",
    "RejectedRow",
    "TakeoutParseResult",
    "parse_watch_history",
    "to_raw_events",
]
