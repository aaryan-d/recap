"""Missing-artist handling: plays without an artist are retained, never
linked to a track, and never fingerprinted into a bogus track.
"""

from sqlalchemy import func, select

from app.models import PlayEvent, Track, TrackSourceId
from tests.conftest import make_sync_engine, make_tautulli_adapter


def test_missing_artist_play_retained_unlinked(session, session_factory, profile_id):
    engine = make_sync_engine(session_factory, {"tautulli": make_tautulli_adapter()})
    result = engine.run(profile_id, "tautulli")
    assert result.events_ingested == 4

    # Fixture row 103 has an empty parent_title (artist) and grandparent_title.
    play = session.execute(
        select(PlayEvent).where(PlayEvent.title == "SYNTHETIC & Escape")
    ).scalar_one()

    assert play.artist is None
    assert play.album is None
    assert play.track_id is None
    assert play.match_confidence is None

    # No track was created for the artist-less event: only the two
    # artist-bearing fingerprints exist (rows 101/102 share one, row 104 one).
    tracks = session.execute(select(Track.fingerprint)).scalars().all()
    assert sorted(tracks) == [
        "synthetic artist a|synthetic track one",
        "synthetic artist b|synthetic no duration",
    ]
    # No track_source_id was created without a track link either.
    assert session.execute(select(func.count(TrackSourceId.id))).scalar_one() == 2
