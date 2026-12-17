// Scene 6 — Monthly Pattern: 12-month bar chart (plays or listening
// minutes). The visual chart is aria-hidden; an accessible table carries
// the same data for screen readers.

import { motion } from "framer-motion";
import { useState } from "react";
import { SceneShell } from "../components/SceneShell";
import { formatCount, MONTH_FULL, MONTH_NAMES } from "../format";
import type { SceneProps } from "../recapData";

type Metric = "plays" | "minutes";

export function MonthlyScene({ data }: SceneProps) {
  const stats = data.summary.stats;
  const trends = stats.monthly_trends;
  const [metric, setMetric] = useState<Metric>("plays");

  const valueOf = (t: { plays: number; listening_minutes: number }) =>
    metric === "plays" ? t.plays : t.listening_minutes;

  const max = Math.max(...trends.map(valueOf), 1);
  const peak = trends.reduce(
    (best, t) => (valueOf(t) > valueOf(best) ? t : best),
    trends[0],
  );

  return (
    <SceneShell
      kicker="Monthly pattern"
      heading="How the year moved"
      backdrop={5}
    >
      <div className="metric-toggle" role="group" aria-label="Chart metric">
        <button
          type="button"
          aria-pressed={metric === "plays"}
          onClick={() => setMetric("plays")}
        >
          Plays
        </button>
        <button
          type="button"
          aria-pressed={metric === "minutes"}
          onClick={() => setMetric("minutes")}
        >
          Listening minutes
        </button>
      </div>

      <div className="chart" aria-hidden="true">
        {trends.map((t) => {
          const pct = Math.max(Math.round((valueOf(t) / max) * 100), 2);
          return (
            <div key={t.month} className="chart-col">
              <div className="chart-track">
                <motion.div
                  className="chart-bar"
                  initial={{ height: 0 }}
                  animate={{ height: `${pct}%` }}
                  transition={{ duration: 0.5 }}
                />
              </div>
              <span className="chart-label">{MONTH_NAMES[t.month - 1]}</span>
            </div>
          );
        })}
      </div>

      <p className="chart-caption">
        Busiest month: {MONTH_FULL[peak.month - 1]} —{" "}
        {formatCount(valueOf(peak))}{" "}
        {metric === "plays" ? "plays" : "listening minutes"}. Months are in
        your local timezone ({stats.timezone}).
      </p>

      {/* Accessible equivalent of the chart above. */}
      <table className="sr-only">
        <caption>
          Monthly plays and listening minutes for {stats.year}
        </caption>
        <thead>
          <tr>
            <th scope="col">Month</th>
            <th scope="col">Plays</th>
            <th scope="col">Listening minutes</th>
          </tr>
        </thead>
        <tbody>
          {trends.map((t) => (
            <tr key={t.month}>
              <th scope="row">{MONTH_FULL[t.month - 1]}</th>
              <td>{t.plays}</td>
              <td>{t.listening_minutes}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </SceneShell>
  );
}