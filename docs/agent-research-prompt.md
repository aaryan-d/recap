# OpenCode prompt — delegate the Media Wrapped research and prepare the next-step specification

You are the main OpenCode orchestrator for a new self-hosted project called **Media Wrapped**. Read `docs/research.md` first. The goal is a private TrueNAS/Docker web app that combines Plex/Plexamp and YouTube Music listening history into an animated annual recap, with Hermes Agent able to inspect and control approved app operations.

**This is still the research and technical-validation stage. Do not start building the app yet. Do not create `plan.md` (the owner explicitly does not want a `plan.md` at this stage).** Produce source-backed findings, verify assumptions against the actual repository/server configuration where possible, and prepare a clear implementation brief for the owner's review.

## Required delegation — use all three configured Qwen subagents

Launch these as independent parallel subagent tasks using the actual configured OpenCode subagent tool. Use the model/agent identities already configured in this workspace; do not edit model settings or invent model IDs. If the listed display names differ slightly, inspect the available agent list and map to the closest exact agent ID. If subagent execution is unavailable, report that clearly and continue your own research rather than pretending delegation happened.

### 1) `Q4 Sub` — Plex/Plexamp/Tautulli research

Give this agent the Plex/Tautulli connector task:

- Verify the current official Plex Media Server playback-history API, filters, pagination, authentication and what the response actually contains for music tracks.
- Verify current Tautulli `get_history` API parameters and exact returned fields for `media_type=track`, including `play_duration`, `percent_complete`, `started`, `stopped`, `product`, `player`, date filters and pagination.
- Research how Plexamp playback is represented in the server/Tautulli history and identify edge cases such as offline playback, pause/resume, skipped tracks and missing history retention.
- Recommend the simplest, safest connector strategy and a test matrix.
- Do not request or print real Plex tokens or Tautulli API keys. Do not write secrets to files or logs.
- Save the report to `docs/agent-reports/plex-tautulli.md` with exact source links and a short confidence/unknowns section.

### 2) `Q4B` — YouTube Music API and history collection research

Give this agent the YouTube Music task:

- Verify the current official YouTube Data API limitations for personal watch/listening history.
- Verify the latest stable `ytmusicapi` release/docs, `get_history()` return structure, `played` timestamp, authentication options and known limitations (especially lack of documented date-filter/cursor pagination).
- Verify Google Takeout's YouTube/YouTube Music JSON format, how to filter music-only records, what fields are available and what metrics cannot be calculated.
- Design an incremental polling + deduplication strategy that does not assume history completeness. State how to recover from expired browser credentials and connector breakage.
- Research whether OAuth or browser-header auth is the better current path for the history method; distinguish documented facts from assumptions.
- Do not use real account cookies or credentials. If a parser test is possible, use synthetic/fixture data only.
- Save the report to `docs/agent-reports/youtube-music.md` with exact source links, current version/date and confidence/unknowns.

### 3) `Q4 Lite` — Recap UI, animation and playback experience

Give this agent the frontend/product experience task:

- Research a practical React-based full-screen annual recap/story experience with animated scenes, progress, mobile/touch/keyboard navigation, accessibility, reduced-motion support, pause/skip controls and responsive layout.
- Investigate the official YouTube IFrame Player API for playing available YouTube videos in a recap and identify restrictions/autoplay behavior.
- Recommend the safest practical way to open Plexamp/Plex tracks initially; do not assume unrestricted direct streaming from Plex is appropriate.
- Produce a scene-by-scene annual recap outline that would feel like a polished Spotify-Wrapped-style experience without copying its protected branding/artwork.
- Recommend a small frontend stack, not a large collection of services.
- Save the report to `docs/agent-reports/recap-ui-animation.md` with source links and implementation trade-offs.

## Main orchestrator work — do this while the subagents work

Do not sit idle waiting for the subagents. Independently:

1. Inspect the current workspace/repository and identify whether a codebase already exists. Summarize languages, frameworks, Docker Compose files, existing docs, and current deployment assumptions.
2. Inspect relevant existing configuration only as needed. **Never print, copy, summarize, or include secret values from `.env`, secret mounts, API-key files, browser cookie files, or Hermes credentials.** Report only that a secret exists and its variable/file name if needed.
3. Determine which TrueNAS/Docker networking details can be established safely from checked-in configuration. Do not invent container names, IP addresses, ports or network names. Do not run destructive commands, delete files, redeploy stacks, or change live services.
4. Independently assess the architecture: FastAPI + React/TypeScript + SQLite first, Tautulli + direct Plex fallback, `ytmusicapi` + Takeout, deterministic yearly aggregation, reusable animated story scenes, and a narrow Hermes MCP surface. Challenge this recommendation if repository or source evidence supports a better option.
5. Think through a common play-event data model, provider-specific deduplication, cross-service track identity matching, user/timezone rules, exact-vs-estimated listening time, source coverage, yearly recap snapshots and data retention.
6. Check whether Hermes Agent's installed version supports MCP tools over the transport you propose. Prefer a small allowlisted MCP server that returns app data/accepts a few bounded commands, rather than database access or general shell access.
7. Check OpenCode's current subagent configuration/permissions only if delegation cannot start. Do not reconfigure the user's agent models without asking.

## Shared requirements for all agents

- Cite sources with direct URLs and say when a statement is a test result, documented fact, or inference.
- Compare documentation currency/release date where relevant.
- Distinguish official APIs from unofficial/reverse-engineered methods.
- Do not claim a connector is reliable if it has not been tested.
- Do not assume the app has Plex Pass, Tautulli, or a working YouTube Music credential until confirmed.
- Do not send secrets to any model, agent report, browser bundle, log, or generated example.
- Keep all personal listening data on the user's server.
- Do not add Redis, PostgreSQL, vector storage, extra model servers, or complex microservices without a demonstrated need.
- The annual story must be driven by database metrics; an LLM may write commentary but may not invent play counts, listening time, ranks, or top tracks.
- For YouTube Takeout, clearly disclose that history entries do not establish true listening duration or completion.
- For cross-provider song matching, use high-confidence identifiers when available; keep uncertain matches separate or mark them for manual review.

## Required files to produce

Create the following, updating existing files only if appropriate:

- `docs/research.md` — consolidate and update the initial research in the supplied research document. Preserve useful findings and add any corrections.
- `docs/agent-reports/plex-tautulli.md` — Q4 Sub report.
- `docs/agent-reports/youtube-music.md` — Q4B report.
- `docs/agent-reports/recap-ui-animation.md` — Q4 Lite report.
- `docs/technical-decisions.md` — recommended architecture, proposed schema, sync strategy, runtime boundaries, and open questions.
- `docs/research-validation.md` — a small audit log of what was actually checked against this repository/server and what remains unverified.

**Do not create `plan.md`, `implementation-plan.md`, Docker Compose files, application source code, migrations, or credentials during this research task.** The owner will review the research before asking for the implementation plan.

## Final response format

When done, report:

1. Which three subagents were actually launched and their report paths.
2. The most important findings and any disagreements between reports.
3. The recommended first implementation architecture and why it is the simplest safe choice.
4. What was verified against the real workspace/server versus what remains unknown.
5. Any decisions the owner needs to make before the implementation plan.
6. Confirm that no secrets were exposed and that no `plan.md` or application code was created.

Do not say work was completed by a subagent unless its returned report was actually read and incorporated.
