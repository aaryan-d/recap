// Scene 8 — Repeat Anthem: the most-replayed track of the year by RAW play
// count (includes short listens, unlike the snapshot ranking), presented
// as "Your Anthem" — deliberately distinct from Track of the Year.

import { Artwork } from "../components/Artwork";
import { PlaybackControls } from "../components/PlaybackControls";
import { SceneShell } from "../components/SceneShell";
import { formatCount } from "../format";
import type { SceneProps } from "../recapData";

export function AnthemScene({ data }: SceneProps) {
  const anthem = data.anthem;

  if (!anthem) {
    return (
      <SceneShell
        kicker="Your anthem"
        heading="No replays recorded"
        backdrop={7}
      >
        <p className="empty-note">
          There are no play events for this year to crown an anthem.
        </p>
      </SceneShell>
    );
  }

  const artistLabel = anthem.artist ?? "Unknown artist";

  return (
    <SceneShell
      kicker="Your anthem"
      heading="The one you couldn't stop playing"
      backdrop={7}
    >
      <div className="anthem-hero">
        <Artwork
          url={anthem.ref?.artworkUrl ?? null}
          alt={`Cover art for ${anthem.title} by ${artistLabel}`}
          size="lg"
        />
        <div className="anthem-meta">
          <h3 className="anthem-title">{anthem.title}</h3>
          <p className="anthem-artist">{artistLabel}</p>
          <p className="anthem-count">
            <span className="anthem-number">{formatCount(anthem.plays)}</span>{" "}
            {anthem.plays === 1 ? "replay" : "replays"}
          </p>
          <PlaybackControls
            trackRef={anthem.ref}
            title={anthem.title}
            artist={anthem.artist}
          />
        </div>
      </div>
      <p className="footnote">
        The anthem counts every stored play of this track this year — including
        short listens — so it can differ from Track of the Year.
      </p>
    </SceneShell>
  );
}