# Media Wrapped — Final Architecture Verdict

**Author:** Technical Lead (Hermes Agent)
**Date:** 17 December 2026
**Inputs:** six research documents in `docs/` (read in full; originals unmodified):

| # | File (actual path) | What it is |
|---|---|---|
| 1 | `docs/hermes-agent promt.md` (4.1 KB) | Hermes Agent's own draft OpenCode prompt ("Wrapped app v1"). Note filename typo "promt". |
| 2 | `docs/hermes-agent findings.md` (11 KB) | Hermes research findings: environment facts, animation-layer research, data-path verdicts (Plex, YTM, Spotify). |
| 3 | `docs/gemini-promt.md` (3.4 KB) | The Gemini delegation brief (research-stage prompt with Qwen roster split). A *prompt*, not findings. Filename typo "promt". |
| 4 | `docs/research.md` (27.8 KB) | Consolidated research findings + recommended direction (dated 17 Dec 2026). Structurally matches the Gemini brief's requested outline; provenance between Gemini/ChatGPT runs is ambiguous — treated as one consolidated research effort. |
| 5 | `docs/README.md` (596 B) | Handoff note for the package. |
| 6 | `docs/agent-research-prompt.md` (9 KB) | OpenCode delegation brief for a three-subagent research stage (Q4 Sub / Q4B / Q4 Lite). Research-stage only; forbids code and `plan.md`. |

All six were located and read completely. None were modified. A secrets sweep (`X-Plex-Token`, `apikey`, `cookie`, `SOCS=`, `sid=`, `token=`, `password`, `secret`, `auth=`) found **no embedded credential values** in any document — only references to auth mechanisms and hygiene rules.

Independent verification performed for this verdict (live sources):
- ytmusicapi OAuth breakage: sigma67/ytmusicapi issue #813 confirmed (broken since ~29 Aug 2025); browser-header auth is the documented working path; official docs claim ~2-year validity, community reports suggest 1–3 months in practice → expect re-auth.
- Tautulli `get_history`: officially documented (docs.tautulli.com/api-reference); `media_type=track`, `start`/`length` pagination, `X-Api-Key` header (v2.18.0+); fields confirmed incl. `play_duration`, `percent_complete`, `product`, `player`, `platform`, `started`, `stopped`, `rating_key`, `row_id`.
- Plex `/status/sessions/history/all`: documented in the PMS API (developer.plex.tv/pms); filters `accountID`/`viewedAt`/`librarySectionID`/`metadataItemID`; container pagination; `historyKey` dedupe key; **no duration or completion fields**; retention undocumented; `python-plexapi` wraps it.
- react-wrapped (`@react-wrapped/kit` + gsap): real, MIT, 11 scenes / 21 charts / 19 transitions, but young (v1.0.1, ~2 months old, React 19) — evaluated as an option, not committed.

---

## 1. Best overall architecture

**One Docker Compose app: Python FastAPI backend + PostgreSQL + Vite/React/TS frontend served as static assets by the backend + in-process APScheduler.** Two containers total (app + Postgres). No Redis, no Celery, no microservices, no model server for the app itself.

Why this shape:
- **Language is decided by the connectors:** `ytmusicapi` and `plexapi`/Tautulli integration are Python. One language, one container, fewer moving parts.
- **PostgreSQL over SQLite (committed decision):** `research.md` recommended SQLite-first, but PostgreSQL wins for a long-term data app: JSONB for append-only raw event payloads, `timestamptz` for DST-correct year boundaries, window-function analytics, real constraints for data integrity, concurrent ingest + API reads, and a clean `pg_dump` backup story on a TrueNAS dataset — directly serving the stated goals of data accuracy, integrity, backups, and adding future services without redesign. The owner's simplicity preference is honored by keeping the whole app to **two containers (app + Postgres)** and rejecting Redis/Celery/microservices/model servers. **Fallback:** SQLite in WAL mode only if the TrueNAS machine is genuinely resource-constrained; the schema is designed so this is a fallback, not the target. Recorded in `technical-decisions.md`.
- **Frontend:** Vite + React + TypeScript + **Framer Motion**, built to static assets served by FastAPI `StaticFiles`. Declarative, built-in `prefers-reduced-motion` support, no Node runtime in production. GSAP remains an option if complex timelines are ever needed.
- **Boundaries (hard):** deterministic backend computes all statistics from stored events → versioned per-year JSON snapshots → frontend renders reusable scene components from those snapshots. AI (local model) writes *narrative text only*, keyed by a hash of the input statistics so regeneration is idempotent. The site is a reusable renderer; it is never regenerated per year.

## 2. Best strategy for Plexamp

**Plexamp is not a separate data source.** It is a Plex client; its plays surface through the Plex server exactly like any other client, distinguished by `product`/`player` fields. There is no Plexamp API to integrate. Any document implying otherwise is wrong.

**Committed: Tautulli `get_history` as primary connector; direct PMS `/status/sessions/history/all` as fallback/enrichment.**

- Tautulli wins because its API is documented, paginated (`start`/`length`), filterable (`media_type=track`, `after`/`before`, `user_id`), and returns richer session data than PMS history: `play_duration`, `percent_complete`, `product` (identifies Plexamp), `player`, `platform`, `started`/`stopped`.
- PMS native history is documented but lacks duration/completion, has undocumented retention, and misses partial plays — useful as a fallback and for cross-checking, not as the spine.
- **Verify, don't assume:** Tautulli may not be installed; if present, confirm version, API key, Docker service name/port, and the *earliest* history row (Tautulli only retains data since its install date — backfill depth is bounded by that). Confirm empirically what `product`/`player` values Plexamp sessions actually produce on this server.
- Offline Plexamp plays flush back to the server with retries (~60 days per Hermes findings) → re-read a trailing window and dedupe on `historyKey`/`row_id`.
- Tautulli rows carry album/artist titles directly (`parent_title`, `grandparent_title`) — no metadata enrichment round-trips needed for basic recap stats. MusicBrainz enrichment is a later, optional layer.
- Webhooks (`media.play` etc.) require Plex Pass per Plex support docs — optional, not a v1 dependency. History polling is sufficient for annual recaps.
- Measurement policy must be fixed explicitly before stats are computed: which timestamp is authoritative (`started` vs completion), whether partial plays (<~30s or <50%) count toward listening minutes vs top-track ranking (recommended: counted in minutes, excluded from ranking, configurable).

## 3. Best strategy for YouTube Music

This is the project's #1 technical risk. The honest position:

- **No official API exists.** Google's YouTube Data API v3 does *not* expose personal YouTube Music listening history (`watchHistoryNotAccessible`, documented in Google's API revision history). No document should be trusted that implies otherwise.
- **ytmusicapi is the live collector** — unofficial InnerTube client, **browser-header auth only** (OAuth broken since Aug 2025, issue #813, verified). `get_history()` returns recent history newest-first; documented without date filters/cursor pagination; `played` timestamps may be present; **duration is frequently absent**. Expect auth expiry (docs say ~2 years; practice suggests re-auth every 1–3 months) and connector breakage when Google changes endpoints. Silent auth failures (empty results instead of errors) are a known quirk — validate auth with a deliberate probe call.
- **Google Takeout is the historical backfill/recovery path**, not the live one: manual export, JSON (`watch-history.json`), must filter `header == "YouTube Music"` to exclude ordinary YouTube activity, **no playback duration** — imported events count as opens/listened events with duration marked unknown, never imputed.
- **Strategy that survives connector failure:**
  1. Low-frequency polite polling (start ~30–60 min, tune after observing real response size/depth), overlapping fetches + DB dedupe.
  2. Append-only `raw_events` landing table → re-parsing always possible after connector changes.
  3. Nullable duration with explicit provenance (`measured` / `canonical` / `estimated`); listening-time stats computed only over known durations.
  4. Connector-health surfaced in the UI ("needs reconnect") — never wipe collected events because a connector failed.
  5. Coverage windows labeled honestly in docs and recap UI; never claim backfill completeness.
- **Milestone 1 must empirically measure**: actual retrievable history depth, field presence (`played`, duration), pagination behavior, and auth persistence on the headless server. Accept no folklore numbers.
- **Playback:** YTM tracks share YouTube video IDs → `youtube-nocookie.com/embed/<videoId>` + IFrame Player API, user-initiated (autoplay rules). Some tracks are non-embeddable (rights restrictions) — handle gracefully. Plex playback: deep-link/"Open in Plexamp" action only; no in-app Plex audio engine in v1 (auth + Plex Pass complexity). **In-app audio engine explicitly out of scope for the first release.**

## 4. Biggest technical risks (ranked)

1. **YTM viability:** timestamp/duration availability, auth expiry, InnerTube breakage, bot detection on server IPs. Mitigation: probe first, fixture-based development, Takeout fallback, health monitoring.
2. **Double-counting & partial-play policy:** silent corruption of every downstream stat if undefined. Mitigation: explicit configurable policy, documented in `technical-decisions.md`.
3. **Tautulli retention depth:** backfill limited to since-install. Mitigation: verify earliest row; one-off read-only SQLite bulk backfill as an explicitly approved escape hatch behind the same adapter interface.
4. **Cross-source track identity:** inherently fuzzy. Mitigation: conservative matching (ISRC/MBID when available, else normalized title+artist fingerprint), `match_confidence`, manual override table, unmatched plays retained with NULL track link and reported as a first-class statistic. Never auto-merge uncertain matches.
5. **Timezone/year boundaries:** store UTC, compute recap year in the profile's configured IANA timezone with DST correctness, in SQL so stats and frontend agree.
6. **Dedupe correctness:** dedupe on source-event identity (`source` + `source_event_id`/`row_id`/`historyKey`), never on (artist, title, timestamp) — legitimate repeated plays must survive.

## 5. Recommended first development milestone

**M0 (immediate, read-only):** environment reconnaissance — inspect the actual repository, Docker environment, networks, ports (80/443/5432/3000 collisions likely), existing containers (is Tautulli even installed?), dataset layout. Produce a credential *inventory* (what is missing, where it will live as env var/secret names — never values).

**M1 (time-boxed connector validation spike — explicit gate):** throwaway probe scripts hitting Tautulli (if present) and PMS history; ytmusicapi probe *only after* the owner supplies a browser-auth file (ask, don't fabricate); Takeout fixture parser test. Deliverable: `docs/research-validation.md` with real, redacted captured output and a pass/fail table per assumption. Time-boxed (hours, not weeks).

**Gate logic:** if validation passes → proceed straight to M2 (schema + ingestion). If credentials are missing → do NOT stall: build schema, adapters, statistics engine, and frontend against recorded fixtures; deliver a precise credential checklist to the owner; wire live connectors when credentials arrive. If YTM proves infeasible → Plex-only recap is still shippable; YTM stays a planned adapter.

Then: M2 schema/migrations/ingestion (fixture-based tests, idempotent re-runs) → M3 deterministic stats + read API + year-listing homepage → M4 recap scene renderer on real data → M5 Hermes REST (+ thin MCP adapter) + optional narrative.

## 6. Most important disagreements between the documents

| Topic | Position A | Position B | Resolution |
|---|---|---|---|
| Plex primary source | Hermes findings: native PMS `/status/sessions/history/all` = recommended MVP | research.md: Tautulli `get_history` primary, PMS fallback | **Tautulli primary.** Verified richer documented fields (duration, completion, product=Plexamp) + pagination; PMS history lacks duration/completion and has undocumented retention. PMS kept as fallback/enrichment. |
| YTM primary | Hermes findings: Takeout = primary HIGH, ytmusicapi = live/recent only | research.md: ytmusicapi = live collector, Takeout = backfill/recovery | **Complementary, not contradictory:** ytmusicapi (browser auth) for ongoing polling; Takeout for historical backfill. Both agree: no official API, no duration, OAuth broken. |
| Database | Hermes docs + research.md: SQLite | (reference models: Postgres) | **SQLite WAL v1** per owner's explicit simplicity preference; Postgres exit path documented. |
| Animation engine | Hermes docs: react-wrapped @react-wrapped/kit | research.md: Framer Motion / CSS | **Custom scene components + Framer Motion.** react-wrapped verified real but young/React 19/single-maintainer risk; the valuable pattern (typed scene data + reusable renderer) is implemented directly. react-wrapped may be evaluated in M4. |
| Hermes role | Hermes promt: Hermes runs ingestion cron and serves the app | research.md: app owns sync; Hermes = narrow MCP operator | **App is self-contained** (owns ingestion, credentials, stats); Hermes operates via scoped REST/MCP. App fully functional without AI — stated architectural requirement. |
| Plex playback | Hermes findings: Plex web playback, Plex Pass unverified | research.md: deep-link only, no token in browser | **Deep-link/"Open in Plexamp" only in v1**; no in-app audio, no token exposure. |

## 7. What only one effort discovered / unsupported claims

- **Only Hermes findings:** Last.fm scrobbler as an official parallel channel for Plex listening — worth keeping as a future redundancy adapter and as a concrete proof that new services plug in without redesign (Last.fm's `user.getRecentTracks` is official, stable, timestamped, and free); reference-project list; react-wrapped/GSAP ecosystem; YouTube embed via shared video IDs (verified plausible); "get_history returns only the most recent page" (plausible per ytmusicapi docs — TO VERIFY empirically).
- **Only research.md:** official `watchHistoryNotAccessible` confirmation; MusicBrainz rate-limit details; Plex webhooks require Plex Pass; profile/timezone model; falsifiable acceptance-test list.
- **Unsupported/needs correction:** browser-auth "~2 years" validity (docs claim it; community reports 1–3 months — expect re-auth); any suggestion that Google's official Data API provides personal listening history (none of the six does — verified); any suggestion of a separate "Plexamp API" (doesn't exist); the claim that Plex exposes no historical playback endpoint (false — `/status/sessions/history/all` is documented and paginated, though it lacks duration/completion and has undocumented retention; verified against developer.plex.tv/pms mirrors, plexopedia, python-plexapi, and Plex forums).
- **Provenance note:** `gemini-promt.md` is a delegation brief, not findings; `research.md` follows its requested outline but also matches the ChatGPT-labeled package. The comparison treats them as a consolidated research effort; this does not change any verdict.

## 8. Bottom line

Tautulli + ytmusicapi + Takeout backfill, FastAPI + PostgreSQL + React/Framer Motion static frontend, deterministic versioned stats snapshots, AI for narrative text only, narrow scoped Hermes REST/MCP surface, two containers (app + Postgres), LAN-private, every credential server-side. Validate connectors first (time-boxed), build against fixtures in parallel, ship a real Plex-first recap before YTM is proven.
