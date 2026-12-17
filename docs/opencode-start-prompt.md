# Media Wrapped — Implementation Start Prompt (OpenCode)

Copy everything below into OpenCode. It is self-contained: you have NOT read the prior research documents, and this prompt carries every decision you need. Where a claim is marked **TO VERIFY**, validate it empirically before building on it and report what you actually observed. Do not fabricate results.

---

## Role and mission

You are the implementing engineer for **Media Wrapped**: a private, self-hosted annual music-listening recap web app on my TrueNAS server. Your job is to build working, tested software incrementally — not to produce more research documents and not to over-engineer. Deliver a real Plex-first recap early; YouTube Music is a planned adapter that may not be viable until proven.

## What we are building

The app must:
1. Collect and preserve listening history from **Plex/Plexamp** (via Tautulli, with direct Plex Media Server history as fallback) and **YouTube Music** (via `ytmusicapi` for ongoing collection + Google Takeout JSON import for historical backfill).
2. Maintain a permanent, normalized database of listening events.
3. Compute deterministic yearly statistics: top artists, top tracks, top albums, listening time, monthly trends, discoveries, service share.
4. Present an immersive, animated, interactive annual recap ("Year in Review") — a **reusable scene renderer driven by stored statistics**, never regenerated per year.
5. Keep previous years' recaps revisitable from a homepage where I select a year.
6. Expose a narrowly scoped API (REST first, thin MCP adapter later) so my local Hermes Agent can check status, read stats, list years, trigger sync, and regenerate narrative text — **without ever touching service credentials**.
7. Function fully without any AI. AI writes narrative prose only; it never invents or computes statistics. Numbers always come from stored events.

## Hard constraints

- Self-hosted TrueNAS/Docker environment. Prefer Docker Compose. Do not assume Proxmox or a VM.
- **Inspect the actual environment** (repo, existing compose files, Docker networks, ports, datasets, existing containers) before changing anything. Do not invent container names, IPs, ports, or network names. Check for port collisions (80/443/5432/3000 are common on TrueNAS). If you cannot reach the TrueNAS host, deliver runnable code plus explicit operator instructions instead of fabricating a deployment.
- **Preserve unrelated existing services and configurations.** Do not restart, replace, or reconfigure unrelated containers. Do not run `docker compose down -v`. Do not touch Tautulli's configuration beyond read-only API use.
- **Do not expose the app publicly**; keep it LAN-private unless I explicitly ask otherwise.
- **Never put API keys, tokens, cookies, or credentials into Git, Markdown docs, logs, or test fixtures.** Detect credential *presence* via environment checks without printing values. Reference credentials by environment-variable / secret name only (e.g. `TAUTULLI_API_KEY`, `PMS_TOKEN`, `YTMUSIC_AUTH_FILE`). Provide a committed `.env.example` with placeholders.
- **Do not delete or overwrite existing data.** No destructive DB migrations without a backup and my explicit approval.
- Keep the app usable without the AI service. Design for future music-source integrations without redesigning the app. Keep it resource-efficient: no Redis, no Celery, no microservices, no separate model server.
- **Do not create `plan.md`** — I explicitly forbade it. Use `architecture.md`, `technical-decisions.md`, `implementation-roadmap.md`, `research-validation.md` when genuinely useful.
- Avoid copying Spotify's name, logo, artwork, or the trademarked "Wrapped" phrasing. Use an original "Year in Review / Recap" visual identity.

## Chosen architecture (committed — do not substitute)

- **Backend:** Python 3.12 + FastAPI + SQLAlchemy + Alembic. In-process **APScheduler** for periodic sync (no Celery/Redis). Python is chosen because the connectors (`ytmusicapi`, `plexapi`/Tautulli) are Python — one language, one container.
- **Database:** **PostgreSQL** (one container). JSONB for append-only raw event payloads; `timestamptz` for timestamps; window functions for analytics; real constraints for integrity; clean `pg_dump` backup story on a TrueNAS dataset. *Fallback only if the TrueNAS machine is genuinely resource-constrained:* SQLite in WAL mode — but build for Postgres. Record this decision and its rationale in `technical-decisions.md`.
- **Frontend:** Vite + React + TypeScript + **Framer Motion**, built to static assets served by FastAPI `StaticFiles` (no Node runtime in production). Reusable scene components render versioned per-year recap JSON. Respect `prefers-reduced-motion`, keyboard navigation, focus management, ARIA. Mobile-first responsive.
- **Connectors:** a common adapter interface `fetch_incremental(cursor) -> raw events`:
  - **Plex/Plexamp:** **Tautulli `cmd=get_history`** primary (`media_type=track`, `start`/`length` pagination, `X-Api-Key` header on v2.18.0+). Direct PMS `GET /status/sessions/history/all` (with `X-Plex-Token`) as fallback/enrichment — it is documented and paginated but lacks duration/completion and has undocumented retention. **Plexamp is NOT a separate API**: its plays surface through the Plex server/Tautulli, distinguished by `product`/`player` fields. (TO VERIFY on this server: is Tautulli installed? version? API key? Docker service name/port? earliest history row — backfill depth is bounded by Tautulli's install date? what `product`/`player` values do Plexamp sessions actually produce here?) Tautulli rows already carry `title`/`parent_title`/`grandparent_title`, so no metadata enrichment round-trips are needed for basic recap stats. Offline Plexamp plays flush back to the server (~60-day retry window) → re-read a trailing window and dedupe on `historyKey`/`row_id`. If Tautulli's API retention is shorter than the desired historical window, a one-off read-only bulk read of Tautulli's SQLite history DB is a pragmatic escape hatch — script it, get explicit approval first, and keep it behind the same adapter interface.
  - **YouTube Music:** **`ytmusicapi`** (browser-header auth only — OAuth is broken since Aug 2025, issue #813, verified) for ongoing low-frequency polling; **Google Takeout `watch-history.json`** for historical backfill (filter `header == "YouTube Music"` to exclude ordinary YouTube activity; no playback duration). The official YouTube Data API does **NOT** expose personal listening history (`watchHistoryNotAccessible`) — do not design around it. (TO VERIFY: actual retrievable history depth, `played` timestamp presence, duration presence, pagination behavior, auth persistence headless. Browser-auth docs claim ~2-year validity; community reports suggest 1–3 months — expect re-auth. On a headless server, use a one-off cookie/header export from the user's desktop session, mounted read-only, with a documented refresh procedure. Validate auth with a deliberate probe call — ytmusicapi silently returns empty results on bad auth.)
  - **Optional future/redundancy adapter (not v1):** Plex can scrobble to Last.fm; Last.fm's official `user.getRecentTracks` API is stable, timestamped, and free — a good parallel redundant trail and concrete proof that new services plug in without redesign.

## Data model (three layers — non-destructive reprocessing)

- `raw_events` — append-only, immutable, source-qualified, JSONB payload, unique dedupe key on `(source, source_event_id)`. Never dedupe on `(artist, title, timestamp)` — legitimate repeated plays must survive.
- `play_events` — normalized canonical facts derived from `raw_events`: `profile_id`, `source_type`, `started_at_utc`, `provider_item_id`, `title`/`artist`/`album`, nullable `duration_seconds`, nullable `listened_seconds`, nullable `completion_percent`, `player`, `track_id` (nullable FK), `match_confidence`, duration provenance enum (`measured`/`canonical`/`estimated`).
- `tracks` / `track_source_ids` / `manual_overrides` — conservative cross-source identity (ISRC/MBID when available, else normalized title+artist fingerprint); unmatched plays retained with NULL track link and reported as a first-class statistic; never auto-merge uncertain matches. Defer fuzzy/MusicBrainz matching out of v1.
- `profiles` (timezone), `source_connections` (credential *reference* only, never value), `sync_runs`/`sync_cursors`, `yearly_recaps` (`profile_id`, `year`, `version`, stats JSON snapshot, narrative text nullable, `stats_hash`, `generated_at`), `audit_log` for mutations.
- Store all timestamps UTC; compute recap year/month boundaries in the profile's configured IANA timezone (DST-correct) **in SQL** so stats and frontend agree. Persist the computed stats snapshot inside the recap row so revisiting a year never depends on live DB state.

## Counting rules (fix before computing stats)

- Play count = source play events, deduped on source-event identity only.
- Listening time = computed only over events with known duration; mark unknown-duration events explicitly (Takeout/YTM imported). Never silently impute from gaps to the next song.
- Partial plays: configurable policy — recommended: plays under ~30s or under ~50% completion count toward listening minutes but are excluded from top-track ranking. Document the chosen policy in `technical-decisions.md`.
- Cross-service same track = two play events, one canonical track (if high-confidence match) for combined rankings. Plex-local-file plays and YTM-stream plays are genuinely different events from the user's perspective; cross-source aggregation is approximate by nature.
- Label data coverage honestly in the UI and docs ("listening time available for Plex only", "YTM history imported via Takeout"). Never claim backfill completeness.

## Milestone sequence with acceptance criteria

- **M0 — Environment reconnaissance (read-only, immediate).** Inspect repo, existing compose files, Docker networks/ports, datasets, whether Tautulli is installed. Produce a credential *inventory* (what's missing, where it will live as env var/secret names — never values). No changes.
- **M1 — Time-boxed connector validation spike (explicit gate).** Throwaway probe scripts: Tautulli `get_history` (if present) recording real fields + pagination + earliest row; PMS history fallback probe; `ytmusicapi` probe (ONLY after I supply a browser-auth file — ask, don't fabricate) measuring real depth/`played`/duration/pagination; Takeout fixture parser test. Deliverable: `docs/research-validation.md` with real, redacted captured output and a pass/fail table per assumption. Time-boxed (hours, not weeks). **Gate logic:** if validation passes → proceed to M2; if credentials missing → do NOT stall, build schema/adapters/stats/frontend against recorded fixtures and deliver a precise redacted credential checklist; if YTM infeasible → ship Plex-first recap, YTM stays a planned adapter.
- **M2 — Schema + ingestion.** Alembic migrations; adapter interface; Plex ingest end-to-end into `raw_events` → `play_events`; Takeout import with preview of entries + rejected rows; watermark-based incremental sync; idempotent re-runs proven by tests. Acceptance: a repeated sync imports zero duplicates; a Plex test play lands with expected player/artist/track/timestamp.
- **M3 — Statistics engine + read API.** Deterministic pure-function stats over stored events → versioned per-year JSON snapshots; endpoints `/api/year/{year}/summary`, `/api/years`, `/api/plays?year=&source=`; year-listing homepage. Acceptance: stats match stored events exactly; snapshots persist so revisiting a year never depends on live DB state.
- **M4 — Recap renderer.** Reusable scene components (opening, overview, top artist, top track, top albums, monthly pattern, service share, repeat anthem, closing) fed by snapshot JSON; Framer Motion transitions; reduced-motion/keyboard/ARIA; responsive; **Plex artwork via a backend image proxy/cache** (Plex artwork URLs require auth — don't hot-link); YTM playback via `youtube-nocookie.com/embed/<videoId>` + IFrame API (user-initiated; handle non-embeddable gracefully); Plex playback = deep-link/"Open in Plexamp" only — **NO in-app audio engine in v1**. Acceptance: open the app, select a year, an animated recap plays with real stored data; screenshot-verify keyframes.
- **M5 — Hermes integration.** REST API with scoped bearer token (`stats:read`, `recap:read`, `sync:trigger`, `admin:perform`), OpenAPI schema, audit log on mutations; then a thin MCP adapter over the SAME service functions (no second surface). Only `sync_source` and `regenerate_recap_narrative` are write ops; confirmation required for config changes/deletes/overwrites. No SQL execution or arbitrary file tools. Acceptance: Hermes can inspect status/list years/request sync/preview recap without receiving source credentials.

## Testing requirements

- Fixture-based tests (recorded/sanitized API responses, VCR-style) — no live credentials or network in tests.
- Idempotency tests (repeated sync = zero duplicates), dedupe tests (legitimate repeat plays survive), timezone/DST-boundary tests, missing-artist tests, uncertain-match tests, duration-provenance tests.
- Connector-health check surfaced in UI; auth-failure handling never wipes collected events.
- Run the test suite before declaring any milestone complete; report actual command output.

## Security rules

- Secrets only in gitignored `.env` / Docker secrets; committed `.env.example` with placeholders only. Never in Git, Markdown, logs, fixtures, or model prompts.
- Backend owns all external credentials; Hermes receives only tool results.
- LAN-private by default; authenticated reverse proxy + HTTPS only if remote access is later requested.
- No destructive DB migrations without backup + explicit approval.

## Honesty clause (non-negotiable)

- Do not report a connection as working unless you actually executed it and can cite the observed output.
- Do not fabricate successful API connections, test results, or data.
- Log unresolved blockers in `docs/research-validation.md`; mark unverified claims with `TO VERIFY` rather than stating them as fact.
- If a credential is missing, fail loudly and produce a redacted credentials checklist (what variable/secret, where to put it, why) — never hardcode secrets or invent a working setup.
- If your own memory conflicts with what you find in live documentation, trust the live documentation and flag the conflict.

## First action

Start with **M0** (read-only environment reconnaissance). Do not begin building the website or writing migrations until M0/M1 findings are recorded. Begin M2 immediately once M1 passes or fixtures are in place. Ship a real Plex-first recap before YTM is proven.
