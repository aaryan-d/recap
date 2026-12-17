// Scene registry — the reusable "Year in Review" sequence. The renderer is
// driven entirely by the stored snapshot JSON; nothing here is per-year
// code (docs/opencode-start-prompt.md L17).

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
  Component: ComponentType<SceneProps>;
}

export const SCENES: SceneDef[] = [
  { id: "opening", navLabel: "Opening", Component: OpeningScene },
  { id: "overview", navLabel: "Overview", Component: OverviewScene },
  { id: "top-artist", navLabel: "Top artist", Component: TopArtistScene },
  { id: "top-track", navLabel: "Track of the year", Component: TopTrackScene },
  { id: "top-albums", navLabel: "Top albums", Component: TopAlbumsScene },
  { id: "monthly", navLabel: "Monthly pattern", Component: MonthlyScene },
  { id: "service-share", navLabel: "Service share", Component: ServiceShareScene },
  { id: "anthem", navLabel: "Your anthem", Component: AnthemScene },
  { id: "closing", navLabel: "Closing", Component: ClosingScene },
];