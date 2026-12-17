"""Demo seeder — synthetic profile + a year of synthetic play events +
a yearly recap snapshot (M4 demo/development data).

ALL DATA IS SYNTHETIC and clearly labeled: fake artist/track names, fake
Plex rating keys (9000xx) and fake YouTube videoIds (SYNTHVIDxxxxxx).
No credentials, no network, no real listening data.

Idempotent: raw events dedupe on (source_type, source_event_id) exactly
like the live sync engine (append-only, ON CONFLICT DO NOTHING semantics),
so re-running inserts ZERO duplicates, and snapshot generation returns
the existing row (app.stats.snapshot.generate_snapshot is idempotent).

Run with (DATABASE_URL from the environment — never hardcoded):

    python scripts/seed_demo.py

Optional environment variables:
    PROFILE_TIMEZONE  IANA timezone for the demo profile
                      (default: America/New_York)
    DEMO_YEAR         calendar year to seed (default: current UTC year)
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

# Allow `python scripts/seed_demo.py` from anywhere: put backend/ on the path.
_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy import select

from app.adapters.base import RawEvent
from app.models import Profile
from app.models import RawEvent as RawEventModel
from app.stats.snapshot import generate_snapshot
from app.sync.normalize import build_play_event, resolve_track

DEMO_PROFILE_NAME = "Demo Profile (synthetic)"
DEFAULT_TIMEZONE = "America/New_York"

# Synthetic catalog — obviously fake, no real artists/tracks.
_CATALOG = [
    ("SYNTH Delta", "Test Tone", "Mock Pressings Vol. 1"),
    ("SYNTH Delta", "Waveform Study", "Mock Pressings Vol. 1"),
    ("SYNTH Echo", "Loop Garden", "Synthetic Sessions"),
    ("SYNTH Echo", "Phase Drift", "Synthetic Sessions"),
    ("SYNTH Echo", "Flatline Interlude", None),
    ("SYNTH Foxtrot", "Preset Parade", None),
    ("SYNTH Golf", "Oscillator Waltz", "Test Bench Tapes"),
    ("SYNTH Hotel", "Night Ramp", None),
]

# Deterministic per-slot source pattern covering all four sources.
_SOURCE_PATTERN = (
    "tautulli",
    "tautulli",
    "pms",
    "ytmusicapi",
    "takeout",
    "ytmusicapi",
    "tautulli",
    "pms",
    "takeout",
)
_EVENTS_PER_MONTH = len(_SOURCE_PATTERN)  # 9 -> 108 events/year


@dataclass(frozen=True)
class DemoEvent:
    source_type: str
    source_event_id: str
    started_at_utc: datetime
    payload: dict


def _demo_event(year: int, month: int, slot: int) -> DemoEvent:
    """One synthetic play event — fully deterministic (no randomness)."""
    idx = (month - 1) * _EVENTS_PER_MONTH + slot
    source = _SOURCE_PATTERN[slot]
    artist, title, album = _CATALOG[idx % len(_CATALOG)]
    if idx % 23 == 0:
        artist = None  # some plays have no artist (missing-artist case)

    day = 1 + (slot * 3 + month) % 27
    hour = 8 + idx % 12
    started = datetime(year, month, day, hour, (idx * 7) % 60, tzinfo=timezone.utc)

    duration: int | None = None
    completion: int | None = None
    provenance: str | None = None
    player: str | None = None
    product: str | None = None
    platform: str | None = None
    rating_key: str | None = None
    video_id: str | None = None

    if source == "tautulli":
        rating_key = str(900000 + idx)  # synthetic Plex rating key
        if idx % 11 == 0:
            duration, completion = 18, 25  # partial play (<30s, <50%)
        else:
            duration = 95 + (idx % 7) * 25
            completion = 100
        provenance = "measured"
        player = "Plexamp" if idx % 2 else "Web"
        product = "Plexamp" if idx % 2 else "Plex"
        platform = "iOS" if idx % 3 == 0 else "Windows"
    elif source == "pms":
        rating_key = str(900000 + idx)
        # PMS history has no duration/completion — never imputed.
        player = "Plex Web"
        platform = "Linux"
    elif source == "ytmusicapi":
        video_id = f"SYNTHVID{idx:06d}"  # synthetic, clearly fake videoId
        if idx % 3 == 0:
            duration = 150 + (idx % 5) * 20  # canonical track length
            provenance = "canonical"
        # otherwise duration stays NULL (YTM without duration)
    else:  # takeout
        video_id = f"SYNTHVID{idx:06d}"
        # Takeout has no playback duration — never imputed.

    payload = {
        "title": title,
        "artist": artist,
        "album": album,
        "rating_key": rating_key,
        "videoId": video_id,
        "duration_seconds": duration,
        "completion_percent": completion,
        "duration_provenance": provenance,
        "player": player,
        "product": product,
        "platform": platform,
    }
    return DemoEvent(
        source_type=source,
        source_event_id=f"demo-{year}-{source}-{idx:04d}",
        started_at_utc=started,
        payload=payload,
    )


def build_demo_events(year: int) -> list[DemoEvent]:
    """A synthetic year of plays spanning all 12 local months."""
    return [
        _demo_event(year, month, slot)
        for month in range(1, 13)
        for slot in range(_EVENTS_PER_MONTH)
    ]


def seed(
    session_factory,
    *,
    year: int | None = None,
    timezone_name: str | None = None,
) -> dict:
    """Idempotently seed the demo profile + events + yearly snapshot.

    Returns a summary dict (no secrets). Safe to re-run: existing raw
    events are skipped by (source_type, source_event_id), and the snapshot
    is only generated when none exists for the year.
    """
    year = year if year is not None else datetime.now(timezone.utc).year
    tz = timezone_name or os.environ.get("PROFILE_TIMEZONE") or DEFAULT_TIMEZONE
    events = build_demo_events(year)

    session = session_factory()
    try:
        profile = session.execute(
            select(Profile).where(Profile.name == DEMO_PROFILE_NAME)
        ).scalar_one_or_none()
        if profile is None:
            profile = Profile(name=DEMO_PROFILE_NAME, timezone=tz)
            session.add(profile)
            session.commit()

        raw_inserted = 0
        raw_skipped = 0
        plays_created = 0
        for event in events:
            existing = session.execute(
                select(RawEventModel.id).where(
                    RawEventModel.source_type == event.source_type,
                    RawEventModel.source_event_id == event.source_event_id,
                )
            ).scalar_one_or_none()
            if existing is not None:
                raw_skipped += 1
                continue
            raw = RawEventModel(
                source_type=event.source_type,
                source_event_id=event.source_event_id,
                profile_id=profile.id,
                payload=event.payload,
            )
            session.add(raw)
            session.flush()
            raw_inserted += 1
            # Same normalization path as the live sync engine.
            adapter_event = _as_raw(event)
            track_id, confidence = resolve_track(session, adapter_event)
            play = build_play_event(adapter_event, profile.id, raw.id)
            play.track_id = track_id
            play.match_confidence = confidence
            session.add(play)
            plays_created += 1
        session.commit()

        snapshot = generate_snapshot(session, profile.id, year)
        return {
            "profile_id": profile.id,
            "year": year,
            "timezone": profile.timezone,
            "raw_inserted": raw_inserted,
            "raw_skipped": raw_skipped,
            "plays_created": plays_created,
            "snapshot_version": snapshot.version,
            "snapshot_total_plays": snapshot.stats.get("total_plays"),
        }
    finally:
        session.close()


def _as_raw(event: DemoEvent) -> RawEvent:
    """Adapter-level RawEvent for the normalize helpers."""
    return RawEvent(
        source_type=event.source_type,
        source_event_id=event.source_event_id,
        payload=event.payload,
        started_at_utc=event.started_at_utc,
    )


def main() -> None:
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit(
            "DATABASE_URL is not set — point it at the PostgreSQL database "
            "(e.g. postgresql+psycopg://user:password@host:5432/recap)"
        )
    from app.db import make_session_factory

    factory = make_session_factory()
    result = seed(factory)
    print(
        "Demo seed complete: profile_id={profile_id} year={year} timezone={timezone} | "
        "raw_events inserted={raw_inserted} skipped={raw_skipped} | "
        "play_events created={plays_created} | snapshot v{snapshot_version} "
        "({snapshot_total_plays} plays)".format(**result)
    )


if __name__ == "__main__":
    main()