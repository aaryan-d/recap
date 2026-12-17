// Scene 3 — Top Artist: #1 highlighted, followed by the next few.

import { motion } from "framer-motion";
import { SceneShell } from "../components/SceneShell";
import { formatCount, formatMinutes } from "../format";
import type { SceneProps } from "../recapData";

export function TopArtistScene({ data }: SceneProps) {
  const { top_artists } = data.summary.stats;

  if (top_artists.length === 0) {
    return (
      <SceneShell kicker="Top artist" heading="No artist data" backdrop={2}>
        <p className="empty-note">
          No artist could be attributed to this year's plays.
        </p>
      </SceneShell>
    );
  }

  const [first, ...rest] = top_artists;

  return (
    <SceneShell
      kicker="Top artist"
      heading="Your most-played artist"
      backdrop={2}
    >
      <motion.div
        className="artist-hero"
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45 }}
      >
        <p className="artist-rank">#1</p>
        <h3 className="artist-name">{first.artist}</h3>
        <p className="artist-stats">
          {formatCount(first.plays)} plays · {formatMinutes(first.listening_minutes)}
        </p>
      </motion.div>

      {rest.length > 0 && (
        <ol className="rank-list">
          {rest.slice(0, 4).map((artist, i) => (
            <motion.li
              key={artist.artist}
              initial={{ opacity: 0, x: -12 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.35, delay: 0.15 + i * 0.08 }}
            >
              <span className="rank-num">#{i + 2}</span>
              <span className="rank-name">{artist.artist}</span>
              <span className="rank-stats">
                {formatCount(artist.plays)} plays ·{" "}
                {formatMinutes(artist.listening_minutes)}
              </span>
            </motion.li>
          ))}
        </ol>
      )}
    </SceneShell>
  );
}