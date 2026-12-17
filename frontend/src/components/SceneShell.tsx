// Shared full-screen page wrapper for recap scenes: decorative magenta
// backdrop + kicker label + chunky heading + content. The page fills the
// viewport; content is vertically centered when it fits and scrolls safely
// when it doesn't (margin-block:auto centering never clips the top).

import type { ReactNode } from "react";
import { RibbonBackdrop } from "./RibbonBackdrop";

interface SceneShellProps {
  kicker: string;
  heading: string;
  children: ReactNode;
  /** Backdrop composition index (0–8) — varied per scene. */
  backdrop?: number;
  /** "center" centers the content column (title-card style scenes). */
  align?: "start" | "center";
}

export function SceneShell({
  kicker,
  heading,
  children,
  backdrop = 0,
  align = "start",
}: SceneShellProps) {
  return (
    <div
      className={`scene-page scene-page--dark${align === "center" ? " scene-page--center" : ""}`}
    >
      <RibbonBackdrop variant={backdrop} />
      <div className="scene-body">
        <div className="scene-inner">
          <p className="scene-kicker">{kicker}</p>
          <h2 className="scene-heading">{heading}</h2>
          <div className="scene-content">{children}</div>
        </div>
      </div>
    </div>
  );
}