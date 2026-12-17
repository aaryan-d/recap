// Scene 2 — Overview: totals, honest coverage, and the year's overall shape.

import { motion } from "framer-motion";
import { SceneShell } from "../components/SceneShell";
import { formatCount } from "../format";
import type { SceneProps } from "../recapData";

export function OverviewScene({ data }: SceneProps) {
  const stats = data.summary.stats;
  const coveragePct = Math.round(stats.coverage.duration_coverage_fraction * 100);
  const shape = stats.monthly_trends;
  const maxPlays = Math.max(...shape.map((t) => t.plays), 1);
  const activeMonths = shape.filter((t) => t.plays > 0).length;

  return (
    <SceneShell
      kicker="Overview"
      heading={`The shape of ${stats.year}`}
      backdrop={1}
    >
      <div className="stat-cards">
        <div className="stat-card">
          <p className="stat-value">{formatCount(stats.total_plays)}</p>
          <p className="stat-label">plays</p>
        </div>
        <div className="stat-card">
          <p className="stat-value">
            {formatCount(Math.round(stats.listening_minutes))}
          </p>
          <p className="stat-label">listening minutes</p>
        </div>
        <div className="stat-card">
          <p className="stat-value">{formatCount(stats.unmatched_plays)}</p>
          <p className="stat-label">unmatched plays</p>
        </div>
      </div>

      <div className="coverage">
        <div className="coverage-bar" aria-hidden="true">
          <motion.div
            className="coverage-fill"
            initial={{ width: 0 }}
            animate={{ width: `${coveragePct}%` }}
            transition={{ duration: 0.6 }}
          />
        </div>
        <p className="coverage-note">
          Duration data covers {formatCount(stats.coverage.events_with_duration)}{" "}
          of {formatCount(stats.coverage.events_total)} plays ({coveragePct}%).{" "}
          {stats.coverage.label}
        </p>
      </div>

      <div className="shape" aria-hidden="true">
        {shape.map((t) => (
          <div key={t.month} className="shape-col">
            <motion.div
              className="shape-bar"
              initial={{ height: 0 }}
              animate={{ height: `${Math.max((t.plays / maxPlays) * 100, 3)}%` }}
              transition={{ duration: 0.5 }}
            />
          </div>
        ))}
      </div>
      <p className="footnote">
        Listening spanned {activeMonths} of 12 months — bars show monthly play
        counts. Listening time is computed only over plays with known duration.
      </p>
    </SceneShell>
  );
}