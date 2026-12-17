// Typed access to the M3 read API. No secrets ever touch the client.

export interface YearRow {
  year: number;
  version: number;
  generated_at: string;
}

export interface CoverageInfo {
  events_total: number;
  events_with_duration: number;
  duration_coverage_fraction: number;
  label: string;
  by_source: Array<{
    source_type: string;
    plays: number;
    plays_with_duration: number;
  }>;
}

export interface StatsSnapshot {
  schema_version: number;
  year: number;
  timezone: string;
  policy: {
    partial_min_seconds: number;
    partial_min_completion_percent: number;
  };
  total_plays: number;
  listening_minutes: number;
  coverage: CoverageInfo;
  top_artists: Array<{
    artist: string;
    plays: number;
    listening_minutes: number;
  }>;
  top_tracks: Array<{
    title: string;
    artist: string | null;
    album: string | null;
    plays: number;
    listening_minutes: number;
  }>;
  top_albums: Array<{ album: string; artist: string | null; plays: number }>;
  monthly_trends: Array<{ month: number; plays: number; listening_minutes: number }>;
  discoveries: Array<{ artist: string; first_played_at: string; plays: number }>;
  service_share: Array<{ source_type: string; plays: number; percentage: number }>;
  unmatched_plays: number;
}

export interface YearSummary {
  year: number;
  version: number;
  generated_at: string;
  stats_hash: string;
  narrative: string | null;
  stats: StatsSnapshot;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`Request failed (${response.status}) for ${path}`);
  }
  return (await response.json()) as T;
}

export function fetchYears(): Promise<YearRow[]> {
  return getJson<YearRow[]>("/api/years");
}

export function fetchYearSummary(year: number): Promise<YearSummary> {
  return getJson<YearSummary>(`/api/year/${year}/summary`);
}

// --- M4: play events (artwork + playback enrichment) -------------------

/** Source families (backend app/artwork.py / stats/engine.py). */
export const YTM_SOURCES: ReadonlySet<string> = new Set(["ytmusicapi", "takeout"]);
export const PLEX_SOURCES: ReadonlySet<string> = new Set(["tautulli", "pms"]);

export interface PlayRow {
  id: number;
  started_at_utc: string;
  source_type: string;
  /** YouTube videoId (ytmusicapi/takeout) or Plex rating key (tautulli/pms). */
  provider_item_id: string | null;
  /** YTM -> public thumbnail URL; Plex -> backend proxy URL; null if none. */
  artwork_url: string | null;
  title: string;
  artist: string | null;
  album: string | null;
  duration_seconds: number | null;
  completion_percent: number | null;
  track_id: number | null;
  match_confidence: string | null;
}

export interface PlayPage {
  year: number;
  timezone: string;
  source: string | null;
  total: number;
  limit: number;
  offset: number;
  plays: PlayRow[];
}

export function fetchPlays(
  year: number,
  options: { source?: string; limit?: number; offset?: number } = {},
): Promise<PlayPage> {
  const params = new URLSearchParams({
    year: String(year),
    limit: String(options.limit ?? 50),
    offset: String(options.offset ?? 0),
  });
  if (options.source) params.set("source", options.source);
  return getJson<PlayPage>(`/api/plays?${params.toString()}`);
}

/**
 * Fetch every play event for a year (paginated, 200/page — the API max),
 * capped at maxPlays rows to keep huge years bounded. Used by the scene
 * renderer for artwork/playback lookup and the repeat-anthem count.
 */
export async function fetchAllPlays(year: number, maxPlays = 4000): Promise<PlayRow[]> {
  const plays: PlayRow[] = [];
  const limit = 200;
  for (let offset = 0; offset < maxPlays; offset += limit) {
    const page = await fetchPlays(year, { limit, offset });
    plays.push(...page.plays);
    if (page.plays.length < limit || plays.length >= page.total) break;
  }
  return plays;
}
