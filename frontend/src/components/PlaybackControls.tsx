// Chooses the playback affordance for a track based on its source family:
// YTM sources -> embedded nocookie player; Plex sources -> Plexamp
// deep-link button only. Unknown sources -> honest "not available" note.

import { PLEX_SOURCES, YTM_SOURCES } from "../api";
import type { TrackRef } from "../recapData";
import { PlexPlayButton } from "./PlexPlayButton";
import { YtmPlayer } from "./YtmPlayer";

interface PlaybackControlsProps {
  trackRef: TrackRef | null;
  title: string;
  artist: string | null;
}

export function PlaybackControls({
  trackRef,
  title,
  artist,
}: PlaybackControlsProps) {
  if (!trackRef) {
    return (
      <p className="playback-note">
        No playable source was recorded for this track, so there's nothing to
        play here.
      </p>
    );
  }

  const label = artist ? `${title} — ${artist}` : title;

  if (YTM_SOURCES.has(trackRef.sourceType)) {
    return (
      <YtmPlayer
        videoId={trackRef.providerItemId}
        watchUrl={`https://music.youtube.com/watch?v=${encodeURIComponent(trackRef.providerItemId)}`}
        trackLabel={label}
      />
    );
  }

  if (PLEX_SOURCES.has(trackRef.sourceType)) {
    return <PlexPlayButton title={title} artist={artist} />;
  }

  return (
    <p className="playback-note">
      Playback isn't available for source “{trackRef.sourceType}”.
    </p>
  );
}