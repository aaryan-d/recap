// Presentation data for the scene renderer.
//
// Statistics ALWAYS come from the persisted yearly snapshot (never
// regenerated). Play rows from /api/plays are used only for enrichment:
// artwork lookup, playback identity (provider_item_id + source), and the
// repeat-anthem raw replay count. No credentials are involved anywhere.

import type { PlayRow, YearSummary } from "./api";

/** Playback/artwork identity for one track or album, taken from a play row. */
export interface TrackRef {
  providerItemId: string;
  sourceType: string;
  artworkUrl: string | null;
}

export interface AnthemInfo {
  title: string;
  artist: string | null;
  /** Raw replay count for the year (includes partial/short plays). */
  plays: number;
  ref: TrackRef | null;
}

export interface RecapData {
  summary: YearSummary;
  plays: PlayRow[];
  /** normalized (artist, title) -> playback/artwork identity */
  trackRefs: Map<string, TrackRef>;
  /** normalized (artist, album) -> playback/artwork identity */
  albumRefs: Map<string, TrackRef>;
  /** Most-replayed track of the year by raw play count (or null). */
  anthem: AnthemInfo | null;
}

export interface SceneProps {
  data: RecapData;
}

function norm(value: string | null): string {
  return (value ?? "").trim().toLowerCase();
}

export function trackKey(title: string, artist: string | null): string {
  return `${norm(artist)}\u0001${norm(title)}`;
}

export function albumKey(album: string, artist: string | null): string {
  return `${norm(artist)}\u0001${norm(album)}`;
}

function refFrom(play: PlayRow): TrackRef | null {
  if (!play.provider_item_id) return null;
  return {
    providerItemId: play.provider_item_id,
    sourceType: play.source_type,
    artworkUrl: play.artwork_url,
  };
}

export function buildRecapData(summary: YearSummary, plays: PlayRow[]): RecapData {
  const trackRefs = new Map<string, TrackRef>();
  const albumRefs = new Map<string, TrackRef>();
  const anthemCounts = new Map<string, AnthemInfo>();

  for (const play of plays) {
    const ref = refFrom(play);
    const tk = trackKey(play.title, play.artist);

    // First play carrying a provider identity wins (plays arrive sorted by
    // started_at_utc, id — deterministic).
    if (ref && !trackRefs.has(tk)) trackRefs.set(tk, ref);
    if (play.album) {
      const ak = albumKey(play.album, play.artist);
      if (ref && !albumRefs.has(ak)) albumRefs.set(ak, ref);
    }

    // Anthem counts EVERY stored play of this (artist, title) — including
    // short/partial listens the snapshot ranking excludes — so it can
    // genuinely differ from Track of the Year.
    const existing = anthemCounts.get(tk);
    if (existing) {
      existing.plays += 1;
      if (!existing.ref && ref) existing.ref = ref;
    } else {
      anthemCounts.set(tk, {
        title: play.title,
        artist: play.artist,
        plays: 1,
        ref,
      });
    }
  }

  // Deterministic winner: most replays, then artist name, then title.
  const anthem =
    [...anthemCounts.values()].sort(
      (a, b) =>
        b.plays - a.plays ||
        norm(a.artist).localeCompare(norm(b.artist)) ||
        a.title.localeCompare(b.title),
    )[0] ?? null;

  return { summary, plays, trackRefs, albumRefs, anthem };
}