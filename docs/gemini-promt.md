We are building a self-hosted **Combined Music Wrapped** web app/site on my server that pulls listening history from **Plex / Plexamp** (via Plex API / Tautulli) and **YouTube Music**, combines them into a yearly Wrapped experience (similar to Spotify Wrapped), and integrates with my **Hermes** agent so Hermes can control/update the app and generate/drive the yearly Wrapped animations and story flow.

### Strict Phase Rule for Right Now
- **DO NOT create `plan.md` yet.**
- First, do real research and code/environment discovery, and write our findings into **`docs/research.md`** (inside a `docs/` folder) so I can read `docs/research.md` first and then give you the prompt to create `plan.md`.
- Do not just delegate everything and sit idle—actively inspect the workspace/environment, verify library/API details, and synthesize concrete findings yourself alongside the sub-roles below.

### How to Split the Work Across My Qwen4 Roster
Use these exact role assignments in your execution plan and notes:
1. **Main Orchestrator (you, 70 tok/s, 1M context):** Coordinate the research across two distinct research tracks, synthesize findings, ensure nothing is missed, and write the final `docs/research.md`.
2. **Track A — `Q4 B` (70 tok/s, 1M context) + `Q4 Sub` (500 tok/s, 500k context):**
   - Research **Plex / Plexamp** history & stats retrieval (Plex Media Server API / `python-plexapi` and **Tautulli** API/webhooks) and **YouTube Music** data retrieval (`ytmusicapi` / Node/Python wrappers, auth/cookie lifecycle, rate limits, and pitfalls).
   - Research how to merge cross-platform listening data into a single yearly Wrapped schema and generate yearly snapshots (year buttons on the main page opening a dedicated Wrapped view/page with animations, pack-open reveal, and music/audio playback).
3. **Track B — `Q4 Lite` (130 tok/s, 250k context) + `Q4 Sub` (500 tok/s, 500k context):**
   - Research **Hermes agent integration** patterns (how Hermes can safely access/control the app, trigger syncs/rebuilds, use API keys/env vars securely without leaking secrets, and generate/update Wrapped animations & interactive story pages/hyperlinks).
   - Research the **easiest, cleanest tech stack & MVP implementation** for a self-hosted server, plus high-value future directions.

### What to Put in `docs/research.md`
Organize `docs/research.md` clearly with:
1. **Executive Summary & Easiest Implementation Path** (step-by-step MVP approach).
2. **Plex / Plexamp & Tautulli Findings** (endpoints/approaches, fields available, gotchas).
3. **YouTube Music API / Wrapper Findings** (library options, authentication/session caveats, data limits).
4. **Unified Wrapped Data Model & Year-Button / Animation Architecture** (how year buttons on the main page link to the animated Wrapped view, how "pack" opening + animations + music playback work, and how local AI generates animation/story assets).
5. **Hermes Agent Control & Secret/API Key Workflow** (how Hermes interacts with the app, runs updates, and adds new pages/links/animations safely).
6. **Open Problems to Solve & Recommended Future Directions** (deduplication, timezones, multi-year snapshots, shareable/interactive features).
7. **Agent Workload Split (`Main Orchestrator`, `Q4 B`, `Q4 Sub`, `Q4 Lite`)** for this research phase and upcoming build phases.

Start now, run both research tracks thoroughly, and write `docs/research.md` (remembering: **no `plan.md` yet**).