# Media Wrapped — M0 Recon (docs-only environment facts)

**Method:** All 8 files in `docs/` read in full, read-only: `research.md`, `final-architecture-verdict.md`, `hermes-agent findings.md`, `hermes-agent promt.md`, `gemini-promt.md`, `agent-research-prompt.md`, `opencode-start-prompt.md`, `README.md`. Citations are `file + line`. Anything not stated in the docs is marked **UNKNOWN** — nothing fabricated. No credential values exist anywhere in the docs (confirmed by the verdict's secrets sweep, `final-architecture-verdict.md` L16).

**Observed during this recon (not a doc claim):** `docs/` contains only the 8 markdown files. There is no code, no Compose file, no `.env`, no `docs/agent-reports/`, no `technical-decisions.md`, no `research-validation.md` in the workspace.

---

## 1. TARGET ENVIRONMENT FACTS (TrueNAS host)

### Host identity & hardware
| Fact | Value | Citation |
|---|---|---|
| OS | TrueNAS Linux | hermes-agent findings.md L11 |
| OS/version (exact TrueNAS release) | UNKNOWN | not stated anywhere |
| Hostname | UNKNOWN | not stated anywhere |
| Host's own IP / LAN URL | UNKNOWN (see subnet note below) | not stated |
| RAM | 125 GB ("matches the 128GB DDR4 rig") | hermes-agent findings.md L11 |
| GPU on this host | None visible (`nvidia-smi` not present; GPU serving is on separate model boxes) | hermes-agent findings.md L11 |
| LAN subnet | 192.168.0.x *implied* by model-box IPs (.241/.123/.156), but the TrueNAS host's own address is never given | hermes-agent findings.md L13–15; research.md L386 says LAN hostname must be discovered, not guessed |

### Software running on this host (per docs)
- Hermes Agent runs on this box and can edit the repo, run ingestion scripts, call model endpoints, and serve the app (hermes-agent findings.md L20). Version: UNKNOWN.
- OpenCode fleet config files: `/opt/data/opencode.json`, `opencode-v2.json`, `opencode-v3.json` (hermes-agent findings.md L12). Agent rosters v1/v3 described (hermes-agent findings.md L16–18).
- Local llama.cpp server on this host: `127.0.0.1:8080` (Qwen 27B IQ3, 96K ctx, ~90 tok/s) — hermes-agent findings.md L15. **Port 8080 is confirmed in use on this host.**
- Remote model boxes (NOT this host): strata main `192.168.0.241:47831` (256K ctx), strata wing `192.168.0.123:47831`, plus `192.168.0.156:8080` and `192.168.0.123:8081` (hermes-agent findings.md L13–15).

### Docker setup
- **UNKNOWN.** No doc states Docker is installed, its version, or its configuration. `research.md` L20 recommends "a Docker/Dockge deployment" and `final-architecture-verdict.md` L28 commits to a two-container Compose app (app + Postgres) — both are recommendations/targets, not observations of the current host.

### Existing containers / services
| Service | Status per docs | Citation |
|---|---|---|
| **Tautulli** | **Install status explicitly unconfirmed.** research.md L319: "Do not invent IP addresses or assume Tautulli is installed." Verdict L44: "Tautulli may not be installed." Verdict L77 (M0): "is Tautulli even installed?" Start prompt L40: TO VERIFY. Service name / port / version / API key: **UNKNOWN**. hf L53 notes Tautulli is "a separate service to run" retaining "only data since install date" — conditional, not confirmation. |
| **Plex Media Server** | **UNKNOWN.** No doc states PMS is installed on this host. research.md L311 mentions "Existing Plex and Tautulli containers" as deployment guidance only; hf L51–56 discusses the PMS API generically. Service name/port: UNKNOWN. |
| **Hermes Agent** | Runs on this box (hf L20). Version UNKNOWN; MCP transport support to be checked (agent-research-prompt.md L54). |
| **OpenCode fleet** | Configured on this box (hf L12–18). |
| Anything else running | UNKNOWN — must be inventoried live (verdict L77). |

### Ports
- Confirmed in use on this host: **8080** (local llama.cpp, hf L15).
- Docs warn 80/443/5432/3000 are "common on TrueNAS" / "likely collisions" (verdict L77; opencode-start-prompt.md L25) — a general warning, **not** an observed list of bound ports.
- Full list of ports in use: **UNKNOWN**.

### Dataset layout
- **UNKNOWN.** research.md L309 gives `/mnt/apps/apps/media-wrapped/data:/data` only as an *example* ("for example"). Verdict L77 lists dataset layout as an M0 inspection target.

### Existing Docker networks
- **UNKNOWN.** research.md L386: "Which LAN hostname/URL and Docker network should the app use… must be discovered from the real environment, not guessed."

---

## 2. CREDENTIAL INVENTORY (names only — never values)

| Credential | Reference name in docs | Where docs say it will live | Current status per docs |
|---|---|---|---|
| Tautulli API key (`X-Api-Key` header, requires Tautulli v2.18.0+) | `TAUTULLI_API_KEY` (start prompt L28) | gitignored `.env` / Docker secrets (start prompt L78); backend secret store (research.md L291) | Presence **unconfirmed**; hermes promt L38 (P0) requires verifying "Tautulli reachable + API token" |
| Plex `X-Plex-Token` | `PMS_TOKEN` (start prompt L28) | env var (hf L56: "store in env, never client-side"); backend secrets (research.md L291) | Presence **unconfirmed** |
| YouTube Music browser auth (Authorization header + Cookie) | `YTMUSIC_AUTH_FILE` (start prompt L28) | one-off cookie/header export from user's desktop, mounted read-only on the server (start prompt L41); backend secret store (research.md L291, L312) | **Not yet supplied** — verdict L79: probe "only after the owner supplies a browser-auth file (ask, don't fabricate)" |
| App encryption key | no name given | backend secret store / Docker secrets (research.md L291) | **Undefined/missing** |
| Hermes REST bearer token (scopes: `stats:read`, `recap:read`, `sync:trigger`, `admin:perform`) | no name given | to be created at M5 (start prompt L67) | **Missing** (future) |
| Spotify API (optional side panel only, scope `user-top-read`) | no env var named | n/a | Not committed anywhere; hf L58–59 marks Spotify side-panel-only, out of v1 scope |
| MusicBrainz | no key needed (research.md L190) | n/a — User-Agent required, 1 req/s rate limit | Not a secret |

Notes:
- Docs reference credentials only by env-var/secret name and require a committed `.env.example` with placeholders (start prompt L28, L78).
- The verdict's secrets sweep found **no embedded credential values** in any doc (verdict L16).
- No doc states which credentials currently exist on the server → all presence statuses above are unconfirmed; the live host must confirm (start prompt L62: M0 produces the inventory of "what is missing").

---

## 3. COMMITTED DECISIONS (M2–M5)

Primary source: `final-architecture-verdict.md`, cross-checked against `opencode-start-prompt.md` (the operative implementation brief).

- **Stack:** One Docker Compose app — Python 3.12 + FastAPI + SQLAlchemy + Alembic + in-process APScheduler (no Celery/Redis); Vite + React + TypeScript + **Framer Motion** built to static assets served by FastAPI `StaticFiles` (no Node runtime in production). Two containers total (app + Postgres). No Redis, no Celery, no microservices, no model server. (verdict L28, L30–34; start prompt L36–38, L30)
- **Database:** **PostgreSQL committed** — JSONB for append-only raw payloads, `timestamptz`, window-function analytics, real constraints, `pg_dump` backup on a TrueNAS dataset. SQLite in WAL mode is a **fallback only** if the machine is genuinely resource-constrained. Decision to be recorded in `technical-decisions.md` (verdict L32; start prompt L37). [See Contradiction #1 — that file does not exist yet.]
- **Connectors:** common adapter interface `fetch_incremental(cursor) -> raw events` (start prompt L39).
  - **Plex:** Tautulli `cmd=get_history` **primary** (`media_type=track`, `start`/`length` pagination, `X-Api-Key` header on v2.18.0+); direct PMS `GET /status/sessions/history/all` as fallback/enrichment (documented, paginated, but no duration/completion, undocumented retention) (verdict L40–43; start prompt L40). **Plexamp is NOT a separate API** — plays surface through the server/Tautulli distinguished by `product`/`player` (verdict L38; start prompt L40). Offline Plexamp plays flush back with a ~60-day retry window → re-read trailing window, dedupe on `historyKey`/`row_id` (verdict L45; hf L52). Webhooks optional, require Plex Pass (verdict L47; research.md L79). Tautulli rows carry `title`/`parent_title`/`grandparent_title` — no metadata enrichment round-trips for basic stats (verdict L46).
  - **YouTube Music:** `ytmusicapi` **browser-header auth only** for ongoing low-frequency polling (OAuth broken since Aug 2025, issue #813) (verdict L55; start prompt L41); **Google Takeout `watch-history.json`** for historical backfill, filter `header == "YouTube Music"`, no playback duration (verdict L56; start prompt L41). Official YouTube Data API does NOT expose personal history (`watchHistoryNotAccessible`) (verdict L54; research.md L92). Last.fm scrobbler = optional future redundancy adapter, not v1 (verdict L42, L98; start prompt L42).
- **Counting rules:** play count = source play events, deduped on source-event identity only — never on (artist, title, timestamp) (verdict L73; start prompt L46, L54). Listening time computed only over events with known duration; Takeout/YTM imported durations marked unknown, never imputed (verdict L56, L60; start prompt L55). Partial plays: configurable policy — recommended: plays under ~30s or under ~50% completion count toward listening minutes but are excluded from top-track ranking (verdict L48; start prompt L56). Cross-service same track = two play events, one canonical track (high-confidence match only) for combined rankings (start prompt L57; verdict L71). Timestamps stored UTC; recap year/month boundaries computed in the profile's IANA timezone **in SQL** (verdict L72; start prompt L50). Coverage labeled honestly in UI/docs (verdict L62; start prompt L58).
- **Data-model layers (non-destructive reprocessing):** `raw_events` (append-only, immutable, JSONB, unique `(source, source_event_id)`) → `play_events` (normalized; nullable duration/listened_seconds/completion; duration provenance enum `measured`/`canonical`/`estimated`) → `tracks`/`track_source_ids`/`manual_overrides` (conservative identity: ISRC/MBID when available, else normalized title+artist fingerprint; `match_confidence`; never auto-merge uncertain matches; unmatched plays retained with NULL track link as a first-class statistic) (verdict L59–60, L71; start prompt L44–48). Supporting tables: `profiles` (timezone), `source_connections` (credential *reference* only, never value), `sync_runs`/`sync_cursors`, `yearly_recaps` (`profile_id`, `year`, `version`, stats JSON snapshot, `stats_hash`, nullable narrative), `audit_log` (start prompt L49; research.md L151–202). Stats snapshot persisted in the recap row so revisiting a year never depends on live DB state (verdict L34; start prompt L50, L65).
- **Milestone gates:** M0 read-only recon (verdict L77; start prompt L62). M1 time-boxed connector-validation spike → `docs/research-validation.md` with redacted captured output and pass/fail table (verdict L79; start prompt L63). **Gate logic:** validation passes → M2; credentials missing → do NOT stall, build schema/adapters/stats/frontend against recorded fixtures + deliver a redacted credential checklist; YTM infeasible → Plex-only recap still shippable, YTM stays a planned adapter (verdict L81; start prompt L63). Then M2 schema/migrations/ingestion (idempotent re-runs proven by tests) → M3 deterministic stats + read API + year-listing homepage → M4 recap renderer (screenshot-verified keyframes) → M5 Hermes REST + thin MCP adapter (verdict L83; start prompt L64–67). Ship a real Plex-first recap before YTM is proven (verdict L105; start prompt L93).
- **Playback strategy:** YTM via `youtube-nocookie.com/embed/<videoId>` + IFrame Player API, user-initiated (autoplay rules), non-embeddable tracks handled gracefully (verdict L64; hf L48; start prompt L66). Plex playback = deep-link/"Open in Plexamp" only; **no in-app audio engine in v1**; no token exposed to the browser (verdict L64, L94; research.md L248; start prompt L66). Plex artwork served via a backend image proxy/cache (Plex artwork URLs require auth — no hot-linking) (start prompt L66).
- **Hermes boundary:** the app is self-contained (owns ingestion, credentials, stats); Hermes operates via scoped REST (bearer token with `stats:read`, `recap:read`, `sync:trigger`, `admin:perform`) and later a thin MCP adapter over the SAME service functions; write ops limited to `sync_source` and `regenerate_recap_narrative`; confirmation required for config changes/deletes/overwrites; no SQL execution or arbitrary file tools; Hermes never receives source credentials (verdict L93; start prompt L67, L79; research.md L289–291). AI writes narrative text only, keyed by a hash of input statistics for idempotent regeneration (verdict L34; start prompt L20).

---

## 4. CONTRADICTIONS BETWEEN DOCS (must be flagged)

1. **Database — SQLite vs PostgreSQL.** research.md L16 recommends SQLite-first and L315 says "No… separate Postgres container… is needed for the MVP"; hermes promt L10 and hf L65 fix "FastAPI + SQLite"; agent-research-prompt.md L66 forbids adding PostgreSQL "without a demonstrated need." The verdict commits to PostgreSQL in §1/§8 (verdict L32, L105) **but its own disagreement table (§6, verdict L91) resolves to "SQLite WAL v1 per owner's explicit simplicity preference"** — an internal inconsistency inside `final-architecture-verdict.md`. The operative start prompt (L37) commits to **PostgreSQL**, SQLite WAL as fallback only. → Build for Postgres; record the decision in `technical-decisions.md` (which does not yet exist).
2. **Plex primary source.** hf L51–52/L76 recommend native PMS `/status/sessions/history/all` as "recommended MVP"; research.md L84 and verdict L40/L89 commit to **Tautulli `get_history` primary**, PMS fallback/enrichment (PMS lacks duration/completion, undocumented retention); start prompt L40 agrees.
3. **YTM primary.** hf L43/L77 position Takeout as primary HIGH and ytmusicapi as live/recent-only; research.md L141 and verdict L55–56/L90 commit to **ytmusicapi (browser auth) for ongoing polling + Takeout for backfill** — verdict explicitly calls these complementary, not contradictory (verdict L90). Emphasis differs across docs; the committed shape is both.
4. **Duration imputation.** hf L45 recommends estimating Takeout durations "from play-start gaps + YouTube Data API v3 video durations"; research.md L211, verdict L56/L60, and start prompt L55 **forbid imputation** (duration unknown unless source supplies it; never infer from gaps). The no-imputation rule wins in the committed docs.
5. **Animation engine.** hermes promt L11 fixes **react-wrapped** (`@react-wrapped/kit` + gsap) as "do not substitute"; hf L24/L34 recommends it; research.md L15 and verdict L33/L92 commit to **custom scene components + Framer Motion** (react-wrapped verified real but young/React 19/single-maintainer risk; evaluate in M4); start prompt L38 commits to Framer Motion.
6. **Hermes role.** hermes promt L13/L43: Hermes runs ingestion cron and serves the app; hf L20/L39/L80: Hermes orchestrates ingestion; research.md L270/L291 and verdict L93 commit to **app self-contained, Hermes = narrow scoped REST/MCP operator only**; start prompt L19/L67 agrees.
7. **Tautulli `media_type` value.** hermes promt L12 says `media_type=music`; research.md L54, verdict L20/L42, and start prompt L40 all say `media_type=track`. Flag for the M1 probe to confirm against the installed version.
8. **Browser-auth validity.** research.md L105 and hf L46 claim ~2-year validity; verdict L19/L100 notes community reports of 1–3 months and says expect re-auth; start prompt L41 carries both. Operative stance: expect frequent re-auth, validate with a deliberate probe (ytmusicapi silently returns empty results on bad auth — verdict L55, start prompt L41).
9. **Plex playback.** hf L79 floats Plex web playback with "Plex Pass requirement still unverified"; research.md L248 and verdict L94 commit to **deep-link only in v1**, no in-app audio, no token in browser.
10. **ytmusicapi history depth.** hf L46 asserts `get_history()` "returns only the most recent page (no pagination → cannot cover a year)"; verdict L98 marks this plausible but **TO VERIFY empirically**; research.md L103 only notes the method exposes no documented date-filter/pagination params. Resolve in M1, not by folklore (verdict L63).
11. **Referenced artifacts missing.** The verdict references `technical-decisions.md` (verdict L32, L48, L69) and `docs/research-validation.md` (verdict L79); agent-research-prompt.md L76–78 requires `docs/agent-reports/plex-tautulli.md`, `youtube-music.md`, `recap-ui-animation.md`. **None exist in `docs/`** (observed in this recon). M0/M1 must create them.
12. **Branding (minor).** hermes promt and hf use the project name "Wrapped" throughout; start prompt L32 forbids copying the trademarked "Wrapped" phrasing and requires an original "Year in Review / Recap" identity.

---

## 5. OPEN QUESTIONS — answerable only on the live server

1. **Is Tautulli installed?** If yes: version (needs ≥ v2.18.0 for the `X-Api-Key` header), Docker service name, internal port, and whether an API key exists (research.md L380; verdict L44, L77; start prompt L40).
2. **Tautulli retention depth:** the earliest history row — backfill is bounded by install date (verdict L44; hf L53; research.md L72). If retention is shorter than the desired window, the approved escape hatch is a one-off read-only bulk read of Tautulli's SQLite history DB, behind the same adapter interface, with explicit approval (verdict L70; start prompt L40).
3. **Plexamp field values:** what `product`/`player` values Plexamp sessions actually produce on this server (verdict L44; research.md L71).
4. **Is Plex Media Server installed/reachable on this host?** Install status is UNKNOWN per docs; X-Plex-Token presence also unconfirmed (research.md L34 treats the PMS fallback as viable but does not confirm installation here).
5. **Offline Plexamp playback behavior** on this server: sync lag, whether plays appear until client sync (research.md L73).
6. **Docker environment inventory:** existing Compose files, Docker networks, dataset layout, and every existing container/service that must be preserved untouched (verdict L77; start prompt L25–26; research.md L319, L386).
7. **Port collisions:** what is actually bound on 80/443/5432/3000 and any other ports on this host (verdict L77; start prompt L25). Only 8080 (llama.cpp) is confirmed in use per the docs (hf L15).
8. **Host identity on the LAN:** the TrueNAS host's own hostname/IP and which Docker network/LAN URL the app should use to reach Hermes, Strata, Plex, and Tautulli (research.md L386).
9. **YouTube Music specifics:** actual retrievable `get_history()` depth, `played` timestamp presence, duration presence, pagination behavior, auth persistence headless (verdict L63; start prompt L41); whether YouTube history is enabled and its auto-delete period (research.md L139, L383); whether live history reaches far enough back or Takeout is required (research.md L382). Also: bot-detection behavior on server IPs (hf L47; verdict L68).
10. **Hermes installed version and MCP transport support** (agent-research-prompt.md L54).
11. **Resource headroom:** whether the host is "genuinely resource-constrained" (the only condition triggering the SQLite fallback) — 125 GB RAM is stated (hf L11), but CPU/disk/other workload is UNKNOWN (verdict L32).
12. **Is Docker/Dockge actually installed and configured?** The docs recommend it (research.md L20) but never confirm it (verdict L77 lists Docker environment as M0 reconnaissance).