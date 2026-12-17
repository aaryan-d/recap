// Scene registry — the reusable "Year in Review" sequence. The renderer is
// driven entirely by the stored snapshot JSON; nothing here is per-year
// code (docs/opencode-start-prompt.md L17).
//
// theme: "light" = cyan canvas + black display type (opening cover);
//        "dark"  = black page + magenta 3D forms + white display type
//                  (story pages). The player themes its overlay controls
//                  (ghost buttons, dots, hint) to match the current page.

import type { ComponentType } from "react";
import type { SceneProps } from "../recapData";
import { AnthemScene } from "./AnthemScene";
import { ClosingScene } from "./ClosingScene";
import { MonthlyScene } from "./MonthlyScene";
import { OpeningScene } from "./OpeningScene";
import { OverviewScene } from "./OverviewScene";
import { ServiceShareScene } from "./ServiceShareScene";
import { TopAlbumsScene } from "./TopAlbumsScene";
import { TopArtistScene } from "./TopArtistScene";
import { TopTrackScene } from "./TopTrackScene";

export interface SceneDef {
  id: string;
  /** Short label for nav dots / aria announcements. */
  navLabel: string;
  /** Page theme — see header comment. */
  theme: "light" | "dark";
  Component: ComponentType<SceneProps>;
}

export const SCENES: SceneDef[] = [
  { id: "opening", navLabel: "Opening", theme: "light", Component: OpeningScene },
  { id: "overview", navLabel: "Overview", theme: "dark", Component: OverviewScene },
  { id: "top-artist", navLabel: "Top artist", theme: "dark", Component: TopArtistScene },
  { id: "top-track", navLabel: "Track of the year", theme: "dark", Component: TopTrackScene },
  { id: "top-albums", navLabel: "Top albums", theme: "dark", Component: TopAlbumsScene },
  { id: "monthly", navLabel: "Monthly pattern", theme: "dark", Component: MonthlyScene },
  { id: "service-share", navLabel: "Service share", theme: "dark", Component: ServiceShareScene },
  { id: "anthem", navLabel: "Your anthem", theme: "dark", Component: AnthemScene },
  { id: "closing", navLabel: "Closing", theme: "dark", Component: ClosingScene },
];