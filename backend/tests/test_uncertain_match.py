"""Uncertain cross-source match → NO auto-merge.

The same normalized title+artist seen under a DIFFERENT source (PMS vs
Tautulli) is uncertain identity: track_id stays NULL, match_confidence
'low', the play is retained, and no cross-source track_source_id link is
created. Same-source repeats link with high confidence.
"""

from sqlalchemy import func, select

from app.models import PlayEvent, Track, TrackSourceId
from tests.conftest import make_pms_adapter, make_sync_engine, make_tautulli_adapter


def test_cross_source_match_is_not_auto_merged(session, session_factory, profile_id):
    engine = make_sync_engine(
        session_factory,
        {"tautulli": make_tautulli_adapter(), "pms": make_pms_adapter()},
    )
    engine.run(profile_id, "tautulli")
    result = engine.run(profile_id, "pms")
    assert result.status == "ok"
    assert result.events_ingested == 2  # movie row filtered out

    # PMS row 501 has the same artist/title as Tautulli rows 101/102.
    pms_play = session.execute(
        select(PlayEvent)
        .where(
            PlayEvent.source_type == "pms",
            PlayEvent.title == "SYNTHETIC Track One",
        )
    ).scalar_one()
    assert pms_play.track_id is None  # NO auto-merge
    assert pms_play.match_confidence == "low"

    # PMS row 502 is a new fingerprint in a new source → its own track,
    # linked high-confidence (first sighting, exact normalized match).
    pms_only = session.execute(
        select(PlayEvent)
        .where(PlayEvent.source_type == "pms", PlayEvent.title == "SYNTHETIC PMS Only")
    ).scalar_one()
    assert pms_only.track_id is not None
    assert pms_only.match_confidence == "high"

    # Still exactly 3 tracks: no merge happened between sources.
    assert session.execute(select(func.count(Track.id))).scalar_one() == 3

    # track_source_ids: tautulli track has one (tautulli, 9001); row 104's
    # track has (tautulli, 9004); the new pms track has (pms, 9005). The pms
    # play of "SYNTHETIC Track One" added nothing — no cross-source merge.
    links = session.execute(
        select(TrackSourceId.source_type, TrackSourceId.provider_item_id)
    ).all()
    assert sorted(links) == [("pms", "9005"), ("tautulli", "9001"), ("tautulli", "9004")]
