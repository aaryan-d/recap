# Wrapped — Research Findings (v1)

Status: **in progress** — two research subagents are running on the data paths (YouTube Music, Plex/Plexamp). Sections marked PENDING will be filled when they return. The architecture section is based on verified research done on the orchestrator side.

Goal: a self-hosted web app on the server that combines YouTube Music + Plex/Plexamp listening data into a Spotify-Wrapped-style annual recap. Year button on the home page → click → animated Wrapped story plays. The local AI (OpenCode fleet on the server) generates the animation/scene content; Hermes (this agent) orchestrates data ingestion, generation, and deployment.

---

## 1. Environment facts (verified on this machine)

- This host is the server: TrueNAS Linux, **125 GB RAM** (matches the "128GB DDR4" rig). No `nvidia-smi` visible here (GPU serving is on the model boxes below).
- **OpenCode fleet** (from `/opt/data/opencode.json`, `opencode-v2.json`, `opencode-v3.json`):
  - `strata` main box: `http://192.168.0.241:47831/v1` — Qwen3.8 Flash Next UD-IQ4_XS / IQ3_XXS, **256K context**, ~22–38 tok/s
  - `strata` wing box: `http://192.168.0.123:47831/v1` — Flash Next 27B (deep second opinion)
  - local llama.cpp: `127.0.0.1:8080` — Qwen 27B IQ3, 96K ctx, ~90 tok/s; also `.156:8080` (160K, ~53 t/s) and `.123:8081` (128K, ~10 t/s)
  - v1 agent roster (Unity template): `orchestrator`, `coder-iq3` (fast), `coder-flash-main` (deep), `coder-flash-wing` (deep, wing), `ui-reviewer`
  - v3 agent roster: `build` (primary orchestrator), local implementer (UD-IQ2_XS), read-only investigator, reviewer, slow auditor, UI/UX reviewer, deep design specialist
  - Naming map to your "Q4 / Q4B / Q4 Lite": deep flash agents (`.241` / `.123`, 256K) ≈ Q4/Q4B; fast local agent (`coder-iq3`) ≈ Q4 Lite. The configs don't literally contain "Q4" — if you want those names, rename the agents in `opencode.json`.
- OpenCode already supports **any OpenAI-compatible server** via provider config (`baseURL` + `apiKey` + model limits) — your configs prove this works. Subagent/task dispatch with owned-files + evidence rules is already established in v1/v3.
- Hermes (me) runs on this box and can edit the repo, run ingestion scripts, call the model endpoints, and serve the app.

## 2. Animation / Wrapped UX layer (researched)

- **react-wrapped** (github.com/BetterTyped/react-wrapped): "Year in review videos in React. Animated scenes, 21 charts, 19 transitions, a player with a timeline editor, share cards, all on one GSAP timeline." React 19 + GSAP 3.13. **Key insight: you describe the year as a list of scenes** — the library provides the stage, charts, transitions, and player. This is the single best foundation for a Wrapped-style engine: the AI generates *scene data*, not free-form animation code.
- **github-unwrapped-2025** (github.com/platret/github-unwrapped-2025): Vite + React + TS, home screen → pick year → 11 animated story slides, data fetched live. Good reference for the exact "year button → animated story" flow you want.
- **90s-wrapped** (github.com/katjpg/90s-wrapped): Next.js Spotify-Wrapped reimagining with interactive quiz, pie charts, typewriter reveals — reference for interactivity beyond passive playback.
- **Remotion** ecosystem (awesome-remotion): "Remotion Wrapped — a Spotify Wrapped-style animation"; useful if you ever want to export the recap as an MP4/share card instead of in-browser playback.
- **LLM animation codegen reality** (darekm101.com, webflow.com, arxiv AnyAni 2506.21962, dev.to):
  - AI writes the code; the renderer computes every frame. Reproducible, interactive, feeds live data.
  - Free-form complex animation from a single prompt is **unreliable** (AnyAni users report "overly simplistic and generic demos").
  - The reliable pattern: **template-first (GSAP timelines / scene components) + data-driven scenes + closed-loop visual verification** (screenshot keyframes with Playwright, fix, repeat).
  - GSAP is the standard engine for web motion; Claude/agent codegens work best with it.

**Conclusion for the animation layer:** don't ask the local model to invent animations from scratch. Use react-wrapped (or plain GSAP scene templates) as the engine, and have the local AI generate **per-year scene JSON + custom slide components** from the year's data, then verify with a screenshot loop. This is the difference between "works" and "generic demo."

## 3. Local-AI integration (researched)

- OpenCode + OpenAI-compatible providers: confirmed pattern (see env facts). Your v1 config already runs a best-of-3 ensemble with owned-files dispatch and evidence rules — reuse that discipline.
- The local model does **not** need to run the app. It generates code/scene data inside the repo; Hermes runs ingestion and serves the built app. Everything stays on your server.

## 4. Data-layer verdicts (both subagents complete)

### YouTube Music — primary: Google Takeout `watch-history.json`
**No official listening-history API exists.** Verdicts:
- **Google Takeout watch-history.json — HIGH.** Official, complete, full-year coverage. One JSON entry per play: title, titleUrl (→ videoId), subtitles (channel/artist), ISO 8601 timestamp; product/header labels filter music vs regular videos. **No playback durations** → estimate from play-start gaps + YouTube Data API v3 video durations. Manual export per run (email link, slow for large archives); watch history must have been enabled.
- **ytmusicapi — MEDIUM.** `get_history()` hits InnerTube browseId `FEmusic_history` but returns only the most recent page (no pagination → cannot cover a year). OAuth is broken for private endpoints since ~Sept 2025 (sigma67/ytmusicapi#813); only browser-cookie headers work (valid ~2 yrs). Use as a *live/recent* layer + liked songs, throttled ~5 req/2s with 429 backoff — never for full-year backfill.
- **Direct InnerTube scraping — MEDIUM/fragile.** Works with cookies + continuation tokens but unofficial; 429 quota errors and bot detection ("Sign in to confirm you're not a bot") aggressive on server IPs.
- **Playback — HIGH.** YTM tracks share standard 11-char YouTube video IDs → embed `https://www.youtube.com/embed/<videoId>` (or youtube-nocookie.com) + IFrame Player API; oEmbed resolves music.youtube.com watch URLs (verified live). music.youtube.com itself has no embed. Rights-restricted videos / private library uploads can't embed; ToS requires a Referer header.
- **Reference projects** (reuse parsing/aggregation): vaaibhavmishra/ytmusic-stats, Dantekam/YouTubeRecap, ArthurRavel/rewindary, cinfulsinamon/ytmusic_wrapped.

### Plex / Plexamp — primary: native history endpoint
- **GET /status/sessions/history/all + owner X-Plex-Token — HIGH (recommended MVP).** Per-play events for all users: historyKey (dedupe), ratingKey, librarySectionID, title, type=track, viewedAt epoch, accountID, deviceID. Offline Plexamp plays flush back to the server (retries up to ~60 days) → re-read a trailing window + dedupe on historyKey. No per-play duration → derive minutes from library track metadata (album/artist via parent/grandparent). python-plexapi `PlexServer.history()`.
- **Tautulli `cmd=get_history` (media_type=track) — HIGH, richer.** Adds duration, percentComplete, platform, player, product='Plexamp', album/artist titles; plus get_home_stats(top_music), get_plays_per_month/hourofday charts. Only data since install date; separate service to run.
- **Official Last.fm scrobbler — MEDIUM.** Link at plex.tv/users/other-services; ListenBrainz `/1/stats/user/{u}/year-in-music/{year}` available.
- **Reference projects:** shiruken/plex-music-wrapped (native history, zero deps, MIT — fork/adapt); kirarpit/plexwrap, jmazur/plex-wrapped, Ombrelin/plex-wrapped (Tautulli-based).
- **Risks:** native history misses partial plays (<~90% completion threshold), late offline sync, undocumented retention depth; X-Plex-Token grants broad server access → store in env, never client-side.

### Spotify — optional side panel only
`/me/top/tracks` + `/me/top/artists`, scope `user-top-read`, time_range short/medium/long_term (long ≈ 1 yr rolling), limit max 50. **Confirmed: no per-year historical data, no Wrapped data via API.** Rate limits unpublished (rolling 30s window, 429 + Retry-After). Side panel only — do not plan per-year Spotify Wrapped.

## 5. Preliminary architecture — easiest path

```
wrapped/
  backend/          FastAPI + SQLite
    ingestion/      plex.py (Tautulli/PlexAPI), ytm.py (ytmusicapi/Takeout)
    aggregation/    per-year summary → JSON (top tracks/artists/genres, minutes, monthly heatmap, streaks)
    api/            /api/year/{year}, /api/plays
  frontend/         Vite + React + TS
    scenes/         react-wrapped scene data + custom slides (AI-generated per year)
    Years.tsx       home: year grid buttons
  data/wrapped.db
  docs/             findings.md, opencode_prompt.md
```

1. **Plex first** — self-hosted, no Google auth pain. Primary: native `GET /status/sessions/history/all` with owner X-Plex-Token (dedupe on historyKey, trailing-window re-read for offline Plexamp sync); Tautulli `get_history` optional for richer per-play duration/platform data.
2. **YouTube Music second** — primary source is Google Takeout `watch-history.json` (drop-in parse, full-year coverage); ytmusicapi browser-header auth only as a throttled live/recent layer. Durations estimated via YouTube Data API v3.
3. **Aggregation → per-year JSON** — the contract the animation layer consumes.
4. **Frontend** — year grid → react-wrapped story plays in-browser; music playback via YouTube iframe embed (`youtube-nocookie.com/embed/<videoId>` + IFrame Player API). Plex web playback's Plex Pass requirement is still unverified.
5. **Local AI** — OpenCode agents on the server generate scene data/slides per year; Hermes orchestrates ingestion + regeneration + deploy behind a reverse proxy.

**Why this is the easiest:** the data layer is solid and self-hosted (Plex), the animation layer is template-driven (react-wrapped/GSAP), and the AI does data→scene generation rather than free-form animation — which research shows is where LLM codegen actually succeeds.

## 6. Open questions / risks

- **YTM listening history** resolved: no official API → Google Takeout `watch-history.json` is the primary path (manual export, no durations); ytmusicapi OAuth broken for private endpoints since Sept 2025 — browser cookies only.
- **Spotify**: no public Wrapped/history API — only `/me/top/tracks|artists` over time ranges. Spotify is the *inspiration*, not a data source, unless you want "top over last N months" style.
- **Playback**: YTM iframe embed is free; full Plex web playback may require Plex Pass.
- **Model quality**: 23–27B local models are fine for codegen *with templates + iteration*; don't expect polished free-form animation from one prompt.
