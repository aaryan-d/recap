// App shell: home page lists recap years (GET /api/years); selecting a
// year opens the animated "Year in Review" scene player. MotionConfig with
// reducedMotion="user" makes every Framer Motion animation respect the OS
// prefers-reduced-motion setting automatically.

import { MotionConfig } from "framer-motion";
import { useEffect, useState } from "react";
import { fetchYears } from "./api";
import type { YearRow } from "./api";
import { RecapPlayer } from "./components/RecapPlayer";

export default function App() {
  const [years, setYears] = useState<YearRow[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedYear, setSelectedYear] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchYears()
      .then((rows) => {
        if (!cancelled) setYears(rows);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : String(err));
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (selectedYear !== null) {
    return (
      <MotionConfig reducedMotion="user">
        <RecapPlayer year={selectedYear} onExit={() => setSelectedYear(null)} />
      </MotionConfig>
    );
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="page">
        <header className="header">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="28" height="28" focusable="false">
              <circle cx="16" cy="16" r="13" fill="none" stroke="#f2b544" strokeWidth="2.5" />
              <circle cx="16" cy="16" r="4.5" fill="#f2b544" />
            </svg>
          </span>
          <h1>Year in Review</h1>
          <p className="tagline">
            Your listening history, replayed as a story. Pick a year.
          </p>
        </header>

        <main>
          {loadError !== null && (
            <p role="alert" className="error">
              Could not load years: {loadError}
            </p>
          )}
          {years === null && loadError === null && (
            <p role="status">Loading years…</p>
          )}
          {years !== null && years.length === 0 && loadError === null && (
            <p className="empty">
              No recap years yet. Sync a source, then generate a snapshot.
            </p>
          )}

          {years !== null && years.length > 0 && (
            <section aria-label="Recap years">
              <ul className="year-list">
                {years.map((row) => (
                  <li key={row.year}>
                    <button
                      type="button"
                      className="year-button"
                      onClick={() => setSelectedYear(row.year)}
                    >
                      <span className="year-number">{row.year}</span>
                      <span className="year-meta">
                        snapshot v{row.version} ·{" "}
                        {new Date(row.generated_at).toLocaleDateString()}
                      </span>
                      <span className="year-open" aria-hidden="true">
                        Play recap →
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </main>

        <footer className="footer">
          <p>
            Numbers come from your stored listening events — never AI-generated.
          </p>
        </footer>
      </div>
    </MotionConfig>
  );
}