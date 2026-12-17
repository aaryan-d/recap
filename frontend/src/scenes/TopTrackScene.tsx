// Scene 4 — Top Track: "Track of the Year" (snapshot top_tracks[0]) with
// artwork and a source-appropriate playback affordance.

import { Artwork } from "../components/Artwork";
import { PlaybackControls } from "../components/PlaybackControls";
import { SceneShell } from "../components/SceneShell";
import { formatCount, formatMinutes } from "../format";
import { trackKey } from "../recapData";
import type { SceneProps } from "../recapData";

export function TopTrackScene({ data }: SceneProps) {
  const stats = data.summary.stats;
  const track = stats.top_tracks[0];

  if (!track) {
    return (
      <SceneShell
        kicker="Track of the year"
        heading="No track data"
        backdrop={3}
      >
        <p className="empty-note">
          No plays qualified for the ranking this year (short listens are
          excluded from rankings but still count toward totals).
        </p>
      </SceneShell>
    );
  }

  const ref = data.trackRefs.get(trackKey(track.title, track.artist)) ?? null;
  const artistLabel = track.artist ?? "Unknown artist";

  return (
    <SceneShell
      kicker="Track of the year"
      heading={track.title}
      backdrop={3}
    >
      <div className="track-hero">
        <Artwork
          url={ref?.artworkUrl ?? null}
          alt={`Cover art for ${track.title} by ${artistLabel}`}
          size="lg"
        />
        <div className="track-meta">
          <p className="track-artist">{artistLabel}</p>
          {track.album && <p className="track-album">{track.album}</p>}
          <p className="track-stats">
            {formatCount(track.plays)} plays ·{" "}
            {formatMinutes(track.listening_minutes)}
          </p>
          <PlaybackControls
            trackRef={ref}
            title={track.title}
            artist={track.artist}
          />
        </div>
      </div>
      <p className="footnote">
        Ranking counts plays of at least {stats.policy.partial_min_seconds} s
        with at least {stats.policy.partial_min_completion_percent}% completion —
        shorter listens count toward totals, not rankings.
      </p>
    </SceneShell>
  );
}