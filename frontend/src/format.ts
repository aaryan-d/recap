// Display formatting helpers — presentation only. All numbers come from
// the stored snapshot / play events via the API, never computed here.

export const MONTH_NAMES = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
] as const;

export const MONTH_FULL = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
] as const;

export function formatCount(n: number): string {
  return n.toLocaleString();
}

/** Minutes are the snapshot's unit; add an hours equivalent when large. */
export function formatMinutes(minutes: number): string {
  const rounded = Math.round(minutes);
  if (rounded >= 600) {
    return `${formatCount(rounded)} min (≈ ${(minutes / 60).toFixed(1)} h)`;
  }
  return `${formatCount(rounded)} min`;
}

/** Honest, human labels for collection sources (technical-decisions.md §5). */
export function sourceLabel(sourceType: string): string {
  switch (sourceType) {
    case "tautulli":
      return "Plex (via Tautulli)";
    case "pms":
      return "Plex (direct history)";
    case "ytmusicapi":
      return "YouTube Music";
    case "takeout":
      return "YouTube Music (Takeout import)";
    default:
      return sourceType;
  }
}