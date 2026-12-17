// Scene 1 — Opening: full-screen cover. Giant flat BLACK "YEAR IN REVIEW"
// wordmark + year over the cyan canvas and crossing magenta ribbons
// (original branding — no third-party logo or trademarked word).

import { motion } from "framer-motion";
import { RibbonBackdrop } from "../components/RibbonBackdrop";
import { formatCount } from "../format";
import type { SceneProps } from "../recapData";

export function OpeningScene({ data }: SceneProps) {
  const { summary } = data;
  return (
    <div className="scene-page scene-page--center">
      <RibbonBackdrop variant={0} />
      <div className="scene-body">
        <div className="scene-inner scene-inner--center">
          <motion.p
            className="opening-wordmark"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
          >
            Year in Review
          </motion.p>

          <motion.h2
            className="opening-year"
            initial={{ opacity: 0, scale: 0.94 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.6, delay: 0.1 }}
          >
            {summary.year}
          </motion.h2>

          {summary.narrative !== null && (
            <motion.p
              className="opening-narrative"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.5, delay: 0.35 }}
            >
              {summary.narrative}
              <span className="opening-narrative-note">
                Narrative text is optional prose — every number in this recap
                comes from your stored listening events.
              </span>
            </motion.p>
          )}

          <motion.p
            className="opening-hint"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.5, delay: 0.55 }}
          >
            {formatCount(summary.stats.total_plays)} plays on deck — tap
            anywhere or press → to begin.
          </motion.p>
        </div>
      </div>
    </div>
  );
}