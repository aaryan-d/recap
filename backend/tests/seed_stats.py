"""Seeding helpers for M3 stats tests.

Synthetic data only — no network, no credentials. Every PlayEvent needs a
RawEvent (FK), so seed both. Tracks are seeded explicitly when a test needs
high-confidence canonical grouping.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import PlayEvent, RawEvent, Track


def seed_track(session: Session, fingerprint: str) -> Track:
    track = Track(fingerprint=fingerprint)
    session.add(track)
    session.commit()
    return track


def seed_play(
    session: Session,
    profile_id: int,
    *,
    source_event_id: str,
    started_at_utc: datetime,
    title: str = "SYNTHETIC Track",
    artist: str | None = "SYNTHETIC Artist",
    album: str | None = None,
    duration_seconds: int | None = None,
    completion_percent: int | None = None,
    source_type: str = "tautulli",
    provider_item_id: str | None = None,
    track_id: int | None = None,
    match_confidence: str | None = None,
    duration_provenance: str | None = None,
) -> PlayEvent:
    raw = RawEvent(
        source_type=source_type,
        source_event_id=source_event_id,
        profile_id=profile_id,
        payload={
            "title": title,
            "artist": artist,
            "album": album,
            "rating_key": provider_item_id if source_type in ("tautulli", "pms") else None,
            "videoId": provider_item_id if source_type in ("ytmusicapi", "takeout") else None,
        },
    )
    session.add(raw)
    session.flush()
    play = PlayEvent(
        profile_id=profile_id,
        source_type=source_type,
        started_at_utc=started_at_utc,
        provider_item_id=provider_item_id,
        title=title,
        artist=artist,
        album=album,
        duration_seconds=duration_seconds,
        completion_percent=completion_percent,
        track_id=track_id,
        match_confidence=match_confidence,
        duration_provenance=duration_provenance,
        raw_event_id=raw.id,
    )
    session.add(play)
    session.commit()
    return play
