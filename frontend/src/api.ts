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
