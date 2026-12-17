// Scene 5 — Top Albums: list with artwork where a provider identity exists.

import { Artwork } from "../components/Artwork";
import { SceneShell } from "../components/SceneShell";
import { formatCount } from "../format";
import { albumKey } from "../recapData";
import type { SceneProps } from "../recapData";

const SHOWN = 8;

export function TopAlbumsScene({ data }: SceneProps) {
  const albums = data.summary.stats.top_albums;

  if (albums.length === 0) {
    return (
      <SceneShell kicker="Top albums" heading="No album data" backdrop={4}>
        <p className="empty-note">
          No album metadata was recorded for this year's plays.
        </p>
      </SceneShell>
    );
  }

  return (
    <SceneShell
      kicker="Top albums"
      heading="Records you kept returning to"
      backdrop={4}
    >
      <ul className="album-grid">
        {albums.slice(0, SHOWN).map((album) => {
          const ref =
            data.albumRefs.get(albumKey(album.album, album.artist)) ?? null;
          const artistLabel = album.artist ?? "Unknown artist";
          return (
            <li key={`${album.album}\u0001${album.artist ?? ""}`}>
              <Artwork
                url={ref?.artworkUrl ?? null}
                alt={`Cover art for ${album.album} by ${artistLabel}`}
                size="sm"
              />
              <p className="album-name">{album.album}</p>
              <p className="album-artist">{artistLabel}</p>
              <p className="album-plays">{formatCount(album.plays)} plays</p>
            </li>
          );
        })}
      </ul>
      {albums.length > SHOWN && (
        <p className="footnote">
          Plus {albums.length - SHOWN} more in the full ranking.
        </p>
      )}
    </SceneShell>
  );
}