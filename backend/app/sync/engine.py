"""Watermark-based incremental sync engine.

Per (source_type, profile_id):
1. Read the stored watermark (sync_cursors).
2. Re-read a TRAILING WINDOW before the watermark so late-arriving events
   (e.g. offline Plexamp plays flushing back with retries) are recaptured.
3. Dedupe on (source_type, source_event_id) via the UNIQUE constraint +
   ON CONFLICT DO NOTHING — repeated syncs import ZERO duplicates.
4. Normalize each NEW raw event into a play_event (1:1 via raw_event_id).
5. On success: record sync_runs (ok) and advance the watermark to the max
   started_at_utc seen. On auth/network failure: record sync_runs (failed),
   leave the cursor untouched, and NEVER wipe or modify stored events.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.base import AdapterError, BaseAdapter, RawEvent
from app.models import PlayEvent, RawEvent, SyncCursor, SyncRun
from app.sync.normalize import build_play_event, resolve_track

log = logging.getLogger(__name__)

DEFAULT_TRAILING_WINDOW = timedelta(days=7)


@dataclass(frozen=True)
class SyncResult:
    status: str  # 'ok' | 'failed'
    events_fetched: int
    events_ingested: int  # newly inserted raw events (0 on re-runs)
    cursor_before: str | None
    cursor_after: str | None
    notes: str | None = None


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class SyncEngine:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        adapters: dict[str, BaseAdapter],
        trailing_window: timedelta = DEFAULT_TRAILING_WINDOW,
    ):
        self._session_factory = session_factory
        self._adapters = adapters
        self._trailing_window = trailing_window

    def run(self, profile_id: int, source_type: str) -> SyncResult:
        adapter = self._adapters.get(source_type)
        if adapter is None:
            raise ValueError(f"no adapter registered for source_type={source_type!r}")

        session = self._session_factory()
        try:
            return self._run(session, profile_id, source_type, adapter)
        finally:
            session.close()

    def _run(
        self,
        session: Session,
        profile_id: int,
        source_type: str,
        adapter: BaseAdapter,
    ) -> SyncResult:
        run = SyncRun(
            source_type=source_type,
            profile_id=profile_id,
            status="failed",
            events_ingested=0,
            started_at=datetime.now(timezone.utc),
        )
        session.add(run)

        cursor_row = session.execute(
            select(SyncCursor).where(
                SyncCursor.source_type == source_type,
                SyncCursor.profile_id == profile_id,
            )
        ).scalar_one_or_none()
        watermark = _parse_iso(cursor_row.watermark) if cursor_row else None
        run.cursor_before = _iso(watermark)

        # Trailing window re-read for late flushes (offline Plexamp etc.).
        cursor = watermark - self._trailing_window if watermark is not None else None

        try:
            events = adapter.fetch_incremental(cursor)
        except AdapterError as exc:
            # Auth/network failure: record the failed run, keep cursor and
            # all stored events untouched (append-only — nothing is wiped).
            run.status = "failed"
            run.finished_at = datetime.now(timezone.utc)
            run.cursor_after = run.cursor_before
            run.notes = str(exc)
            session.commit()
            log.warning(
                "sync failed for %s/profile %s: %s", source_type, profile_id, exc
            )
            return SyncResult(
                status="failed",
                events_fetched=0,
                events_ingested=0,
                cursor_before=run.cursor_before,
                cursor_after=run.cursor_before,
                notes=run.notes,
            )

        max_started = watermark
        ingested = 0
        for event in events:
            raw_event_id = self._insert_raw_event(session, profile_id, event)
            if raw_event_id is None:
                continue  # duplicate source-event identity — zero duplicates
            ingested += 1
            if event.started_at_utc is None:
                # Raw event stored append-only; no play_event without a
                # reliable timestamp (e.g. ytmusic shelf-label `played`).
                continue
            track_id, confidence = resolve_track(session, event)
            play_event = build_play_event(event, profile_id, raw_event_id)
            play_event.track_id = track_id
            play_event.match_confidence = confidence
            session.add(play_event)
            if max_started is None or event.started_at_utc > max_started:
                max_started = event.started_at_utc

        # Watermark advances only on success, to the newest event seen.
        if cursor_row is None:
            session.add(
                SyncCursor(
                    source_type=source_type,
                    profile_id=profile_id,
                    watermark=_iso(max_started),
                )
            )
        else:
            cursor_row.watermark = _iso(max_started)
            cursor_row.updated_at = datetime.now(timezone.utc)

        run.status = "ok"
        run.finished_at = datetime.now(timezone.utc)
        run.events_ingested = ingested
        run.cursor_after = _iso(max_started)
        session.commit()
        return SyncResult(
            status="ok",
            events_fetched=len(events),
            events_ingested=ingested,
            cursor_before=run.cursor_before,
            cursor_after=run.cursor_after,
        )

    def _insert_raw_event(
        self, session: Session, profile_id: int, event: RawEvent
    ) -> int | None:
        """Insert append-only; returns the new row id, or None if duplicate."""
        stmt = (
            pg_insert(RawEvent)
            .values(
                source_type=event.source_type,
                source_event_id=event.source_event_id,
                profile_id=profile_id,
                payload=event.payload,
            )
            .on_conflict_do_nothing(constraint="uq_raw_events_source_event")
            .returning(RawEvent.id)
        )
        row = session.execute(stmt).first()
        if row is None:
            return None
        session.flush()
        return row[0]
