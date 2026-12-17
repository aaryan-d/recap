// YouTube playback via youtube-nocookie embed + IFrame Player API
// (docs/technical-decisions.md §8):
// - USER-INITIATED only: the iframe mounts after an explicit Play click and
//   playback starts from onReady — no autoplay attribute.
// - onError codes handled gracefully: 100 (removed/private/not found),
//   101/150 (embedding disabled / rights), 153 (missing referer) ->
//   "not playable here" message + "Watch on YouTube" fallback link.
// - referrerpolicy="strict-origin-when-cross-origin" on the iframe.

import { useEffect, useRef, useState } from "react";

interface YTPlayerInstance {
  playVideo(): void;
  destroy(): void;
}

interface YTNamespace {
  Player: new (
    element: HTMLElement,
    options: {
      events: {
        onReady?: () => void;
        onError?: (event: { data: unknown }) => void;
      };
    },
  ) => YTPlayerInstance;
}

declare global {
  interface Window {
    YT?: YTNamespace;
    onYouTubeIframeAPIReady?: () => void;
  }
}

let apiLoad: Promise<boolean> | null = null;

/** Load https://www.youtube.com/iframe_api once; resolves false on failure. */
function loadYouTubeApi(): Promise<boolean> {
  if (window.YT?.Player) return Promise.resolve(true);
  if (apiLoad) return apiLoad;
  apiLoad = new Promise<boolean>((resolve) => {
    const script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.async = true;
    const previous = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      previous?.();
      resolve(Boolean(window.YT?.Player));
    };
    script.onerror = () => resolve(false);
    document.head.appendChild(script);
  });
  return apiLoad;
}

const ERROR_MESSAGES: Record<number, string> = {
  100: "This video isn't available — it may have been removed, made private, or the ID isn't valid.",
  101: "The owner has disabled playback of this video outside YouTube.",
  150: "The owner has disabled playback of this video outside YouTube.",
  153: "Playback configuration failed (missing referrer). Opening it on YouTube directly should work.",
};

type Phase = "idle" | "playing" | "error";

interface YtmPlayerProps {
  videoId: string;
  /** "Watch on YouTube" fallback link (music.youtube.com for YTM sources). */
  watchUrl: string;
  trackLabel: string;
}

export function YtmPlayer({ videoId, watchUrl, trackLabel }: YtmPlayerProps) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [errorCode, setErrorCode] = useState<number | null>(null);
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const playerRef = useRef<YTPlayerInstance | null>(null);

  // Wire the IFrame API to the mounted iframe for playback + error events.
  useEffect(() => {
    if (phase !== "playing") return;
    let cancelled = false;
    void loadYouTubeApi().then((apiReady) => {
      const yt = window.YT;
      if (cancelled || !apiReady || !yt?.Player) return;
      if (!iframeRef.current || playerRef.current) return;
      try {
        playerRef.current = new yt.Player(iframeRef.current, {
          events: {
            onReady: () => {
              // Playback starts from the user-initiated mount (Play was
              // clicked) — respects browser autoplay rules.
              try {
                playerRef.current?.playVideo();
              } catch {
                /* player already gone — nothing to do */
              }
            },
            onError: (event) => {
              if (cancelled) return;
              setErrorCode(typeof event.data === "number" ? event.data : null);
              setPhase("error");
            },
          },
        });
      } catch {
        // API wiring failed: the plain embed remains and the visitor can
        // press play inside it. Error events are simply unavailable.
      }
    });
    return () => {
      cancelled = true;
      try {
        playerRef.current?.destroy();
      } catch {
        /* iframe already removed */
      }
      playerRef.current = null;
    };
  }, [phase]);

  if (phase === "idle") {
    return (
      <div className="playback">
        <button
          type="button"
          className="btn btn-play"
          onClick={() => setPhase("playing")}
        >
          <span aria-hidden="true">▶</span> Play
        </button>
        <p className="playback-note">
          Embedded playback in YouTube privacy-enhanced mode. Nothing starts
          until you press Play.
        </p>
      </div>
    );
  }

  if (phase === "error") {
    const message =
      errorCode !== null && ERROR_MESSAGES[errorCode]
        ? ERROR_MESSAGES[errorCode]
        : "This track couldn't be played here.";
    return (
      <div className="playback playback--error" role="status">
        <p className="playback-error-message">{message}</p>
        <p className="playback-note">
          <a href={watchUrl} rel="noopener noreferrer" target="_blank">
            Watch on YouTube ↗
          </a>
        </p>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={() => {
            setErrorCode(null);
            setPhase("idle");
          }}
        >
          Try again
        </button>
      </div>
    );
  }

  return (
    <div className="playback">
      <iframe
        ref={iframeRef}
        className="ytm-embed"
        src={`https://www.youtube-nocookie.com/embed/${encodeURIComponent(videoId)}?enablejsapi=1&playsinline=1&rel=0`}
        title={`Video player for ${trackLabel}`}
        referrerPolicy="strict-origin-when-cross-origin"
        allow="autoplay; encrypted-media; picture-in-picture"
        allowFullScreen
      />
      <div className="playback-actions">
        <button type="button" className="btn btn-ghost" onClick={() => setPhase("idle")}>
          Close player
        </button>
      </div>
    </div>
  );
}