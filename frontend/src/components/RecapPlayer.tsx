// The reusable scene player: loads the persisted snapshot + play rows for
// one year, then steps through SCENES with Framer Motion transitions.
//
// Accessibility:
// - keyboard: ← / → (prev/next), Home / End (first/last scene)
// - focus management: focus moves to the scene region on every change
// - ARIA: each scene is a labelled slide; a polite live region announces
//   scene changes; nav dots are labelled buttons with aria-current.

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchAllPlays, fetchYearSummary } from "../api";
import type { PlayRow, YearSummary } from "../api";
import { buildRecapData } from "../recapData";
import { SCENES } from "../scenes";

const sceneVariants = {
  enter: (direction: number) => ({ opacity: 0, x: direction > 0 ? 56 : -56 }),
  center: { opacity: 1, x: 0 },
  exit: (direction: number) => ({ opacity: 0, x: direction < 0 ? 56 : -56 }),
};

interface RecapPlayerProps {
  year: number;
  onExit: () => void;
}

export function RecapPlayer({ year, onExit }: RecapPlayerProps) {
  const [summary, setSummary] = useState<YearSummary | null>(null);
  const [plays, setPlays] = useState<PlayRow[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [direction, setDirection] = useState(1);
  const sceneRef = useRef<HTMLElement | null>(null);
  const reducedMotion = useReducedMotion();

  // Load snapshot + play events once per year. The snapshot is the stored
  // JSON — never recomputed (technical-decisions.md §10).
  useEffect(() => {
    let cancelled = false;
    setSummary(null);
    setPlays(null);
    setLoadError(null);
    setIndex(0);
    setDirection(1);
    Promise.all([fetchYearSummary(year), fetchAllPlays(year)])
      .then(([snapshot, rows]) => {
        if (!cancelled) {
          setSummary(snapshot);
          setPlays(rows);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : String(err));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [year]);

  const data = useMemo(
    () => (summary !== null && plays !== null ? buildRecapData(summary, plays) : null),
    [summary, plays],
  );

  const handleNext = useCallback(() => {
    setDirection(1);
    setIndex((i) => Math.min(i + 1, SCENES.length - 1));
  }, []);

  const handlePrev = useCallback(() => {
    setDirection(-1);
    setIndex((i) => Math.max(i - 1, 0));
  }, []);

  const handleGoTo = useCallback(
    (target: number) => {
      if (target === index) return;
      setDirection(target > index ? 1 : -1);
      setIndex(target);
    },
    [index],
  );

  // Keyboard navigation (ignored while typing or when modifiers are held).
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) {
        return;
      }
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (event.key === "ArrowRight") {
        event.preventDefault();
        handleNext();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        handlePrev();
      } else if (event.key === "Home") {
        event.preventDefault();
        handleGoTo(0);
      } else if (event.key === "End") {
        event.preventDefault();
        handleGoTo(SCENES.length - 1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleNext, handlePrev, handleGoTo]);

  // Focus management: move focus into the scene on change (and on first
  // load). The scene is a focusable region, not part of the tab order.
  useEffect(() => {
    if (data === null) return;
    sceneRef.current?.focus();
  }, [index, data]);

  if (loadError !== null) {
    return (
      <div className="player player--message">
        <p role="alert" className="error">
          Could not load the {year} recap: {loadError}
        </p>
        <button type="button" className="btn btn-ghost" onClick={onExit}>
          ← All years
        </button>
      </div>
    );
  }

  if (data === null) {
    return (
      <div className="player player--message">
        <p role="status">Loading the {year} recap…</p>
        <button type="button" className="btn btn-ghost" onClick={onExit}>
          ← All years
        </button>
      </div>
    );
  }

  const scene = SCENES[index];
  const Scene = scene.Component;

  return (
    <div className="player">
      <h1 className="sr-only">
        Year in Review {year} — recap player
      </h1>

      <header className="player-top">
        <button type="button" className="btn btn-ghost" onClick={onExit}>
          ← All years
        </button>
        <p className="player-brand">Year in Review · {year}</p>
        <p className="player-counter" aria-hidden="true">
          {index + 1} / {SCENES.length}
        </p>
      </header>

      <p className="sr-only" role="status" aria-live="polite">
        Scene {index + 1} of {SCENES.length}: {scene.navLabel}
      </p>

      <div className="stage">
        <AnimatePresence initial={false} custom={direction} mode="popLayout">
          <motion.section
            key={scene.id}
            ref={sceneRef}
            tabIndex={-1}
            role="group"
            aria-roledescription="slide"
            aria-label={`Scene ${index + 1} of ${SCENES.length}: ${scene.navLabel}`}
            className="scene"
            custom={direction}
            variants={sceneVariants}
            initial="enter"
            animate="center"
            exit="exit"
            transition={{
              duration: reducedMotion ? 0.15 : 0.35,
              ease: "easeOut",
            }}
          >
            <Scene data={data} />
          </motion.section>
        </AnimatePresence>
      </div>

      <nav className="player-nav" aria-label="Recap scenes">
        <button
          type="button"
          className="btn"
          onClick={handlePrev}
          disabled={index === 0}
        >
          ← Prev
        </button>
        <ol className="dots">
          {SCENES.map((s, i) => (
            <li key={s.id}>
              <button
                type="button"
                className={i === index ? "dot dot--active" : "dot"}
                aria-label={`Go to scene ${i + 1}: ${s.navLabel}`}
                aria-current={i === index ? "true" : undefined}
                onClick={() => handleGoTo(i)}
              />
            </li>
          ))}
        </ol>
        <button
          type="button"
          className="btn"
          onClick={handleNext}
          disabled={index === SCENES.length - 1}
        >
          Next →
        </button>
      </nav>
    </div>
  );
}