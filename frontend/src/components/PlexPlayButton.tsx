// Plex playback: deep-link ONLY (docs/technical-decisions.md §8) — no
// in-app audio engine in v1, and no PMS token ever reaches the browser.
//
// NOTE: the backend deliberately does not expose a PMS server URL, so a
// track-level deep link cannot be constructed here. This button opens the
// Plexamp app itself via the plexamp:// scheme (registered by Plexamp
// 4.12.1+); the visitor finds the track in their own library.

interface PlexPlayButtonProps {
  title: string;
  artist: string | null;
}

export function PlexPlayButton({ title, artist }: PlexPlayButtonProps) {
  const findLine = artist
    ? `— look for “${title}” by ${artist}.`
    : `— look for “${title}.”`;
  return (
    <div className="playback">
      <a className="btn" href="plexamp://">
        Open in Plexamp
      </a>
      <p className="playback-note">
        In-app audio isn't part of this recap. This opens Plexamp, where the
        track lives in your library {findLine}
      </p>
    </div>
  );
}