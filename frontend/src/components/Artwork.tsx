// Artwork with graceful placeholder fallback (technical-decisions.md §8).
// URLs come from /api/plays (Plex -> backend proxy, YTM -> public
// thumbnail). A broken/missing image degrades to an inline SVG placeholder.

import { useState } from "react";

export function ArtworkPlaceholder() {
  return (
    <svg
      className="artwork-placeholder"
      viewBox="0 0 300 300"
      aria-hidden="true"
      focusable="false"
    >
      <rect width="300" height="300" fill="#ffd7ec" />
      <circle cx="138" cy="196" r="36" fill="#ff2d95" />
      <rect x="166" y="66" width="14" height="130" rx="7" fill="#e0177a" />
      <path d="M180 66 l56 16 v26 l-56 -16 z" fill="#e0177a" />
    </svg>
  );
}

interface ArtworkProps {
  url: string | null;
  alt: string;
  size?: "lg" | "sm";
}

export function Artwork({ url, alt, size = "lg" }: ArtworkProps) {
  const [failed, setFailed] = useState(false);
  const className = `artwork artwork--${size}`;

  if (!url || failed) {
    return (
      <div className={className} role="img" aria-label={alt}>
        <ArtworkPlaceholder />
      </div>
    );
  }

  return (
    <img
      className={className}
      src={url}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={() => setFailed(true)}
    />
  );
}