// M3: minimal year-listing page. Clicking a year loads its persisted
// snapshot summary. No animation scenes — those arrive in M4.
import { useCallback, useEffect, useState } from "react";
import { fetchYearSummary, fetchYears } from "./api";
import type { StatsSnapshot, YearRow, YearSummary } from "./api";

const MONTH_NAMES = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

function YearSummaryView({ summary }: { summary: YearSummary }) {
  const stats: StatsSnapshot = summary.stats;
  return (
    <>
      <h2 id="summary-heading">{stats.year} in review</h2>

      <dl className="totals">
        <div>
          <dt>Plays</dt>
          <dd>{stats.total_plays}</dd>
        </div>
        <div>
          <dt>Listening time</dt>
          <dd>{stats.listening_minutes} min</dd>
        </div>
        <div>
          <dt>Unmatched plays</dt>
          <dd>{stats.unmatched_plays}</dd>
        </div>
      </dl>

      {/* Honest coverage labeling (technical-decisions.md §5). */}
      <p className="coverage-note">{stats.coverage.label}</p>

      {stats.top_artists.length > 0 && (
        <section aria-labelledby="top-artists-heading">
          <h3 id="top-artists-heading">Top artists</h3>
          <ol>
            {stats.top_artists.map((artist) => (
              <li key={artist.artist}>
                {artist.artist} — {artist.plays}{" "}
                {artist.plays === 1 ? "play" : "plays"} · {artist.listening_minutes} min
              </li>
            ))}
          </ol>
        </section>
      )}

      {stats.discoveries.length > 0 && (
        <section aria-labelledby="discoveries-heading">
          <h3 id="discoveries-heading">Artists first played this year</h3>
          <ul>
            {stats.discoveries.map((discovery) => (
              <li key={discovery.artist}>
                {discovery.artist} — first played{" "}
                {discovery.first_played_at.slice(0, 10)} · {discovery.plays}{" "}
                {discovery.plays === 1 ? "play" : "plays"}
              </li>
            ))}
          </ul>
        </section>
      )}

      {stats.service_share.length > 0 && (
        <section aria-labelledby="service-share-heading">
          <h3 id="service-share-heading">Where you listened</h3>
          <ul>
            {stats.service_share.map((share) => (
              <li key={share.source_type}>
                {share.source_type} — {share.plays}{" "}
                {share.plays === 1 ? "play" : "plays"} ({share.percentage}%)
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="monthly-heading">
        <h3 id="monthly-heading">Monthly pattern</h3>
        <table>
          <caption>
            Plays and listening minutes per local month ({stats.timezone})
          </caption>
          <thead>
            <tr>
              <th scope="col">Month</th>
              <th scope="col">Plays</th>
              <th scope="col">Minutes</th>
            </tr>
          </thead>
          <tbody>
            {stats.monthly_trends.map((trend) => (
              <tr key={trend.month}>
                <th scope="row">{MONTH_NAMES[trend.month - 1]}</th>
                <td>{trend.plays}</td>
                <td>{trend.listening_minutes}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

export default function App() {
  const [years, setYears] = useState<YearRow[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedYear, setSelectedYear] = useState<number | null>(null);
  const [summary, setSummary] = useState<YearSummary | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);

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

  const onSelectYear = useCallback(async (year: number) => {
    setSelectedYear(year);
    setSummary(null);
    setSummaryError(null);
    try {
      setSummary(await fetchYearSummary(year));
    } catch (err: unknown) {
      setSummaryError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  return (
    <div className="page">
      <header className="header">
        <h1>Year in Review</h1>
        <p className="tagline">Pick a year to see your listening recap.</p>
      </header>

      <main>
        {loadError !== null && (
          <p role="alert" className="error">
            Could not load years: {loadError}
          </p>
        )}
        {years === null && loadError === null && <p>Loading years…</p>}
        {years !== null && years.length === 0 && loadError === null && (
          <p className="empty">
            No recap years yet. Sync a source, then generate a snapshot.
          </p>
        )}

        {years !== null && years.length > 0 && (
          <section aria-label="Recap years">
            <h2>Years</h2>
            <ul className="year-list">
              {years.map((row) => (
                <li key={row.year}>
                  <button
                    type="button"
                    className={
                      row.year === selectedYear
                        ? "year-button selected"
                        : "year-button"
                    }
                    aria-pressed={row.year === selectedYear}
                    onClick={() => onSelectYear(row.year)}
                  >
                    <span className="year-number">{row.year}</span>
                    <span className="year-meta">snapshot v{row.version}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {selectedYear !== null && (
          <section
            className="summary"
            aria-labelledby="summary-heading"
            aria-live="polite"
          >
            {summaryError !== null && (
              <p role="alert" className="error">
                Could not load summary: {summaryError}
              </p>
            )}
            {summary === null && summaryError === null && (
              <p>Loading {selectedYear}…</p>
            )}
            {summary !== null && <YearSummaryView summary={summary} />}
          </section>
        )}
      </main>

      <footer className="footer">
        <p>
          Numbers come from your stored listening events — never AI-generated.
        </p>
      </footer>
    </div>
  );
}
