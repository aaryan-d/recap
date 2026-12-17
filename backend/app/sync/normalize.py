"""Normalization: raw events -> play_events + conservative track identity.

Rules (committed in docs/opencode-start-prompt.md and the verdict):
- Play count dedupes on source-event identity ONLY. Never on
  (artist, title, timestamp) — legitimate repeat plays survive.
- Track identity is conservative: exact normalized title+artist fingerprint
  within the SAME source links with high confidence. Cross-source matches
  are UNCERTAIN: no auto-merge — track_id stays NULL, match_confidence
  'low', and the play is retained (unmatched plays are a first-class stat).
- Duration provenance: 'measured' when the source measured the session
  (Tautulli), 'canonical' only when the source supplies canonical length
  metadata (ytmusicapi duration_seconds), NULL otherwise. 'estimated' is
  never assigned — imputation is forbidden.
"""

from __future__ import annotations

import html
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.adapters.base import RawEvent
from app.models import PlayEvent, Track, TrackSourceId

_FINGERPRINT_STRIP_RE = re.compile(r"[^a-z0-9 ]+")


def normalize_fingerprint(title: str | None, artist: str | None) -> str | None:
    """Normalized 'artist|title' fingerprint. None when artist is missing.

    Missing-artist events never link to a track (conservative identity).
    """
    if not title or not artist:
        return None

    def _norm(value: str) -> str:
        text = html.unescape(value).lower()
        text = _FINGERPRINT_STRIP_RE.sub(" ", text)
        return re.sub(r"\s+", " ", text).strip()

    artist_n = _norm(artist)
    title_n = _norm(title)
    if not artist_n or not title_n:
        return None
    return f"{artist_n}|{title_n}"


def duration_provenance_for(raw: RawEvent) -> str | None:
    """Provenance decision per source — no imputation, ever."""
    if raw.source_type == "tautulli":
        # Tautulli play_duration is the measured session duration.
        return "measured" if raw.payload.get("duration_seconds") is not None else None
    if raw.source_type == "ytmusicapi":
        # Only 'canonical' when the source itself supplies the length.
        return raw.payload.get("duration_provenance")
    # pms / takeout: no duration information at all.
    return None


def resolve_track(session: Session, raw: RawEvent) -> tuple[int | None, str | None]:
    """Return (track_id, match_confidence) for a raw event, conservatively."""
    fingerprint = normalize_fingerprint(raw.payload.get("title"), raw.payload.get("artist"))
    if fingerprint is None:
        return None, None

    track = session.execute(
        select(Track).where(Track.fingerprint == fingerprint)
    ).scalar_one_or_none()

    if track is None:
        # First sighting of this fingerprint: create it and link with high
        # confidence (exact normalized match within this source).
        stmt = (
            pg_insert(Track)
            .values(fingerprint=fingerprint)
            .on_conflict_do_nothing(index_elements=["fingerprint"])
        )
        session.execute(stmt)
        track = session.execute(
            select(Track).where(Track.fingerprint == fingerprint)
        ).scalar_one()
        session.flush()
        session.add(
            TrackSourceId(
                track_id=track.id,
                source_type=raw.source_type,
                provider_item_id=raw.payload.get("rating_key")
                or raw.payload.get("videoId")
                or raw.source_event_id,
            )
        )
        return track.id, "high"

    # Track exists: is this source already represented on it?
    provider_item_id = (
        raw.payload.get("rating_key") or raw.payload.get("videoId") or raw.source_event_id
    )
    existing = session.execute(
        select(TrackSourceId).where(
            TrackSourceId.track_id == track.id,
            TrackSourceId.source_type == raw.source_type,
        )
    ).scalars().first()

    if existing is not None:
        # Same source already linked to this track → high-confidence match.
        return track.id, "high"

    # Same fingerprint seen under a DIFFERENT source only: cross-source
    # identity is uncertain. NEVER auto-merge: link NULL, confidence low.
    return None, "low"


def build_play_event(raw: RawEvent, profile_id: int, raw_event_id: int) -> PlayEvent:
    """Construct a PlayEvent from a raw event (track resolution done by caller)."""
    return PlayEvent(
        profile_id=profile_id,
        source_type=raw.source_type,
        started_at_utc=raw.started_at_utc,
        provider_item_id=raw.payload.get("rating_key") or raw.payload.get("videoId"),
        title=raw.payload.get("title"),
        artist=raw.payload.get("artist"),
        album=raw.payload.get("album"),
        duration_seconds=raw.payload.get("duration_seconds"),
        listened_seconds=None,  # M3 policy decision; not imputed here
        completion_percent=raw.payload.get("completion_percent"),
        player=raw.payload.get("player"),
        product=raw.payload.get("product"),
        platform=raw.payload.get("platform"),
        duration_provenance=duration_provenance_for(raw),
        raw_event_id=raw_event_id,
    )
