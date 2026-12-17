// Scene 7 — Service Share: horizontal bars per collection source with
// honest source labels (technical-decisions.md §5).

import { motion } from "framer-motion";
import { SceneShell } from "../components/SceneShell";
import { formatCount, sourceLabel } from "../format";
import type { SceneProps } from "../recapData";

const SHARE_COLORS = ["#f2b544", "#7fb4ff", "#ff8a7a", "#6fd6c3", "#b78ae8"];

export function ServiceShareScene({ data }: SceneProps) {
  const share = data.summary.stats.service_share;

  if (share.length === 0) {
    return (
      <SceneShell kicker="Service share" heading="No source data">
        <p className="empty-note">No plays were recorded for this year.</p>
      </SceneShell>
    );
  }

  return (
    <SceneShell kicker="Service share" heading="Where you listened">
      <ul className="share-list">
        {share.map((entry, i) => (
          <li key={entry.source_type}>
            <div className="share-row">
              <span className="share-name">{sourceLabel(entry.source_type)}</span>
              <span className="share-pct">{entry.percentage}%</span>
            </div>
            <div className="share-bar" aria-hidden="true">
              <motion.div
                className="share-fill"
                style={{ backgroundColor: SHARE_COLORS[i % SHARE_COLORS.length] }}
                initial={{ width: 0 }}
                animate={{ width: `${entry.percentage}%` }}
                transition={{ duration: 0.55, delay: i * 0.08 }}
              />
            </div>
            <p className="share-plays">{formatCount(entry.plays)} plays</p>
          </li>
        ))}
      </ul>
      <p className="footnote">
        Labels describe how each play was collected. Duration data availability
        differs by source — see the coverage note in the Overview.
      </p>
    </SceneShell>
  );
}