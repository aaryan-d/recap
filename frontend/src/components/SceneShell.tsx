// Shared layout wrapper for recap scenes: kicker label + heading + content.

import type { ReactNode } from "react";

interface SceneShellProps {
  kicker: string;
  heading: string;
  children: ReactNode;
  /** "center" for title-card style scenes (opening/closing). */
  variant?: "default" | "center";
}

export function SceneShell({
  kicker,
  heading,
  children,
  variant = "default",
}: SceneShellProps) {
  return (
    <div
      className={`scene-body${variant === "center" ? " scene-body--center" : ""}`}
    >
      <p className="scene-kicker">{kicker}</p>
      <h2 className="scene-heading">{heading}</h2>
      <div className="scene-content">{children}</div>
    </div>
  );
}