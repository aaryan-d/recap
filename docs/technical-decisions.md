# Media Wrapped — Technical Decisions

**Purpose:** Record the committed architecture decisions for the private, self-hosted annual music-listening recap (Plex/Plexamp + YouTube Music) on the TrueNAS server, with rationale and citations. Per the operative brief: "Record this decision and its rationale in `technical-decisions.md`" (`docs/opencode-start-prompt.md` L37) and "Document the chosen policy in `technical-decisions.md`" (`docs/opencode-start-prompt.md` L56).

**Sources read (not modified):** `docs/opencode-start-prompt.md` (operative implementation brief), `docs/final-architecture-verdict.md`, `docs/research-validation.md` (M1 spike, docs-only validation — no live servers contacted, `research-validation.md` L4), `docs/recon-m0.md` (docs-only environment facts). Citations are `file + line`. Nothing below is fabricated; anything not settled is marked OPEN/PENDING.

**Status legend:** `COMMITTED` = decided, build to it · `PENDING-IMPLEMENTATION` = decision fixed, code/config not yet built · `OPEN` = awaiting live-server verification or operator input.

---

## Summary decision table

| # | Decision | Status | Key citation |
|---|----------|--------|--------------|
| 1 | PostgreSQL committed; SQLite-WAL fallback only if host genuinely resource-constrained | COMMITTED | start-prompt L37; verdict L32 |
| 2 | Tautulli `get_history` primary (`media_type=track`); PMS history fallback/enrichment | COMMITTED | start-prompt L40; verdict L40–43 |
| 3 | Plexamp is NOT a separate API; plays via server/Tautulli `product`/`player`; offline flush → trailing-window re-read + dedupe | COMMITTED (~60-day window UNVERIFIED) | verdict L38, L45 |
| 4 | YTM: ytmusicapi browser-header auth (polling) + Takeout `watch-history.json` (backfill); no playback duration anywhere | COMMITTED (auth/depth UNVERIFIED) | start-prompt L41; research-validation §2.C, §2.D |
| 5 | Counting rules fixed before stats; partial-play policy DEFAULT under ~30s / <50% → minutes but excluded from ranking | COMMITTED (policy); PENDING-IMPLEMENTATION (config) | start-prompt L52–58; verdict L48 |
| 6 | Three-layer data model: raw_events → play_events → tracks/manual_overrides + supporting tables | COMMITTED | start-prompt L44–50 |
| 7 | Duration provenance; no imputation from play-start gaps | COMMITTED | start-prompt L55; verdict L56, L60 |
| 8 | Playback: YTM nocookie embed + IFrame API; Plex deep-link only; artwork via backend proxy | COMMITTED | verdict L64; start-prompt L66 |
| 9 | Vite + React + TS + Framer Motion → static assets via FastAPI StaticFiles | COMMITTED | start-prompt L38; verdict L33 |
| 10 | AI boundary: narrative prose only; stats never AI-computed; idempotent via stats hash | COMMITTED | start-prompt L20; verdict L34, L93 |
| 11 | Hermes (M5): scoped REST + thin MCP adapter over same service functions; 2 write ops; no credentials | COMMITTED | start-prompt L67; verdict L83, L93 |
| 12 | Secrets in gitignored .env/Docker secrets; referenced by NAME only; LAN-private | COMMITTED | start-prompt L28, L78–80 |
| 13 | Original "Year in Review / Recap" identity; no Spotify/Wrapped trademark copying | COMMITTED | start-prompt L32 |
| 14 | Docker Compose, two containers, LAN-private, on TrueNAS; host specifics UNKNOWN → inventory live | COMMITTED (shape); OPEN (host specifics) | verdict L28, L105; recon-m0 §1 |
| 15 | Fixture-based tests; suite run before declaring milestone complete | COMMITTED | start-prompt L69–74 |

---

## 1. Database — PostgreSQL (committed); SQLite-WAL fallback only

- **Decision:** PostgreSQL, one container, is the build target. SQLite in WAL mode is a **fallback only**, and only if the TrueNAS machine is genuinely resource-constrained. (`opencode-start-prompt.md` L37; `final-architecture-verdict.md` L32)
- **Rationale:** JSONB for append-only raw event payloads; `timestamptz` for DST-correct year boundaries; window functions for analytics; real constraints for integrity; concurrent ingest + API reads; clean `pg_dump` backup story on a TrueNAS dataset (`verdict` L32; `start-prompt` L37, L50). Simplicity preference is honored by capping the stack at two containers — no Redis, no Celery, no microservices, no model server (`verdict` L32; `start-prompt` L30).
- **Flagged contradiction (resolved):** `final-architecture-verdict.md` is internally inconsistent — §6's disagreement table resolves to "**SQLite WAL v1** per owner's explicit simplicity preference" (`verdict` L91), while §1/§8 commit to PostgreSQL (`verdict` L32, L105). Earlier docs pushed SQLite-first (`research.md` L16, L315; hermes promt L10; agent-research-prompt L66 — per `recon-m0.md` L91). The **operative start prompt (L37) commits to PostgreSQL**, and `recon-m0.md` L91 records the resolution: "Build for Postgres; record the decision in `technical-decisions.md`."
- **Fallback trigger check:** host has 125 GB RAM per docs (`recon-m0.md` L18), so "genuinely resource-constrained" is unlikely, but CPU/disk/other workload is UNKNOWN (`recon-m0.md` L118). **OPEN:** confirm live before ever invoking the fallback.
- **Status: COMMITTED.** PostgreSQL is the build target; the schema is designed so SQLite-WAL is a fallback, not the target (`verdict` L32).

## 2. Plex primary source — Tautulli `cmd=get_history` primary, PMS fallback/enrichment

- **Decision:** Tautulli `cmd=get_history` is the **primary** connector: `media_type=track`, `start`/`length` pagination, `X-Api-Key` header auth on v2.18.0+. Direct PMS `GET /status/sessions/history/all` (with `X-Plex-Token`) is **fallback/enrichment** only. (`start-prompt` L40; `verdict` L40–43)
- **Rationale:** Tautulli exposes the fields the recap needs — `play_duration`, `percent_complete`, `product`, `player`, `platform`, `started`/`stopped`, plus `title`/`parent_title`/`grandparent_title` so no metadata enrichment round-trips are needed for basic stats (`verdict` L42, L46; validated `research-validation.md` A1/A2, L36–52). PMS history is documented and paginated but **lacks duration/completion** and has **undocumented retention** (`verdict` L43; `research-validation.md` B2, L96–99). Listening-time stats depend on duration, so Tautulli-primary is the defensible choice (`research-validation.md` §3.1, L198).
- **`media_type=track`, NOT `music`:** the valid value is `track`; "Music" is only a UI label. `hermes-agent promt.md` L12's `media_type=music` is wrong and must not propagate (`research-validation.md` L40; `recon-m0.md` L97, contradiction #7).
- **Flagged contradiction (resolved):** `hermes-agent findings.md` recommended native PMS `/status/sessions/history/all` as "recommended MVP" primary (`research-validation.md` §3.1, L195; `recon-m0.md` L92, contradiction #2). The committed docs (`start-prompt` L40; `verdict` L40, L89; `research-validation.md` §3.1, L196–198) resolve to Tautulli-primary. The deciding factor is duration/completion data, which only Tautulli provides (`research-validation.md` L198).
- **Caveats carried forward (OPEN):** header auth is *preferred* since v2.18.0 but not strictly required (`research-validation.md` A3, L63–71); duration field may be named `play_duration` or `duration` depending on version (L55); PMS `type=track` rows confirmed via community docs, not the official schema sample (L94); Tautulli retention is bounded by install date and plays shorter than the "Ignore interval" (default ~120 s) are not recorded (L73–82). Escape hatch if retention is too short: one-off read-only bulk read of Tautulli's SQLite history DB, behind the same adapter interface, with explicit approval (`start-prompt` L40; `verdict` L70).
- **Status: COMMITTED** (ordering + field values); live probe items OPEN.

## 3. Plexamp is NOT a separate API

- **Decision:** There is no Plexamp API. Plexamp is a Plex client; its plays surface through the Plex server / Tautulli exactly like any other client, distinguished by `product`/`player` fields. "Any document implying otherwise is wrong." (`verdict` L38; `start-prompt` L40)
- **Offline-play handling:** offline Plexamp plays flush back to the server with retries — **re-read a trailing window and dedupe on `historyKey`/`row_id`** (`verdict` L45; `start-prompt` L40). Dedupe keys: source-event identity, never (artist, title, timestamp) (`verdict` L73; `start-prompt` L46).
- **UNVERIFIED:** the "**~60-day retry window**" figure comes from Hermes findings (hf L52 per `recon-m0.md` L79) and **no official source was found**; keep it UNVERIFIED and test empirically before relying on it (`research-validation.md` §3.2 #8, L211; live test item §4 #6, L226).
- **Also OPEN on this server:** what `product`/`player` values Plexamp sessions actually produce (`verdict` L44; `research-validation.md` §4 #1, L221; `recon-m0.md` L110).
- **Status: COMMITTED** (architecture); retry-window figure OPEN/UNVERIFIED.

## 4. YouTube Music — ytmusicapi (browser auth) for polling + Takeout for backfill

- **Decision:** Two complementary paths, not either/or (`verdict` L90):
  - **Ongoing collection:** `ytmusicapi` — **browser-header auth only**, because OAuth is broken since **2025-08-29** (issue **#813**, maintainer-filed, still open, pinned workaround "use browser based auth instead of oauth"; breakage date per discussion #812) (`research-validation.md` C1, L107–112; `verdict` L19, L55; `start-prompt` L41). Low-frequency polite polling, overlapping fetches + DB dedupe (`verdict` L58).
  - **Historical backfill:** Google **Takeout `watch-history.json`**, filtering `header == "YouTube Music"` to exclude ordinary YouTube activity; drop ad entries (`details: ["From Google Ads"]`); `time` is play-start UTC; no duration field exists (`research-validation.md` D, L152–165; `verdict` L56; `start-prompt` L41).
- **Corrected expectations recorded here (per `research-validation.md`):**
  - Repo is **`sigma67/ytmusicapi`**, not `spherr/ytmusicapi` (L112; §3.2 #1, L204).
  - `get_history` has **NO pagination** — single `browse` request on `FEmusic_history`; maintainer: "You can't, that's all there is" (issue #352) (L120; §3.2 #5, L208). There is no `mget_history` (L119).
  - **`played` is a shelf label** (relative labels like "Today"/"This week"), **not an exact timestamp** — materially affects date-bucketing; probe before relying on it (L122; §3.2 #6, L209).
  - **Auth validity is UNCONFIRMED:** official docs claim ~2 years ("not a Google guarantee", L127–129); community reports are **shorter** than the often-quoted "1–3 months" — hours to half a day (#1016/#1017) and ~4 days (sproft #55) (L129–130); and **cookies copied across machines break** — `browser.json` from a desktop on a headless server yields a guest session (`logged_in: 0`) due to rotating `__Secure-*PSIDTS` anti-hijacking tokens (issue **#962**) (L132; §3.2 #4, L207). Planning stance: **expect frequent re-authentication (days, not months); test the auth file on the actual server before committing ytmusicapi as an ongoing collector** (L133).
  - "**~2-year retrievable depth**" is **UNVERIFIED** — no documentation basis; likely conflation with the auth-validity claim; measure empirically (L121; §3.2 #5, L208).
  - Silent auth failure is the norm (HTTP 200 logged-out payload unwrapped to `[]`), with the caveat that `get_history` can raise `YTMusicServerError(None)` instead; validate auth with a deliberate probe cross-checked against library endpoints (L135–138; `verdict` L55).
- **YTM playback durations are NOT available** — from either source: ytmusicapi's `duration`/`duration_seconds` is track-length metadata only, never per-play listening time (L123); Takeout has no duration field at all ("records when a play started, not how long you listened") (L163). Imported YTM events count with duration marked unknown, never imputed (`verdict` L56).
- **Not designed around:** the official YouTube Data API does **not** expose personal listening history (`watchHistoryNotAccessible`) (`verdict` L54; `research-validation.md` §2.D context).
- **Status: COMMITTED** (shape); auth persistence, depth, `played` semantics OPEN pending live probe (`research-validation.md` §4 #3, L223).

## 5. Counting rules (fixed before computing stats)

- **Play count:** source play events, **deduped on source-event identity only** (`source` + `source_event_id`/`row_id`/`historyKey`) — **never** on (artist, title, timestamp); legitimate repeated plays must survive (`start-prompt` L46, L54; `verdict` L73).
- **Listening time:** computed **only over events with known duration**; unknown-duration events (Takeout/YTM imports) marked explicitly; **never silently imputed from gaps to the next song** (`start-prompt` L55; `verdict` L56, L60).
- **Partial-play policy — DEFAULT (configurable, PENDING-IMPLEMENTATION):** plays **under ~30 s OR under ~50% completion** count toward **listening minutes** but are **EXCLUDED from top-track ranking**. Configurable; the chosen policy must be documented here (`start-prompt` L56; `verdict` L48). Related open measurement question: which timestamp is authoritative (`started` vs completion) (`verdict` L48) — PENDING-IMPLEMENTATION, to fix in M2/M3.
- **Cross-service same track:** **two play events**, one canonical track only on **high-confidence match** for combined rankings; Plex-local-file plays and YTM-stream plays are genuinely different events; cross-source aggregation is approximate by nature (`start-prompt` L57; `verdict` L71).
- **Unmatched plays:** retained with **NULL track link** and reported as a **first-class statistic**; **never auto-merge uncertain matches** (`start-prompt` L48; `verdict` L71).
- **Honest coverage labeling:** UI/docs must state coverage honestly ("listening time available for Plex only", "YTM history imported via Takeout"); never claim backfill completeness (`start-prompt` L58; `verdict` L62).
- **Status: COMMITTED** (rules); partial-play config + authoritative-timestamp choice PENDING-IMPLEMENTATION (M2/M3).

## 6. Data model — three layers (non-destructive reprocessing)

- **`raw_events`** — append-only, immutable, source-qualified, JSONB payload, unique dedupe key on **`(source, source_event_id)`**; re-parsing always possible after connector changes (`start-prompt` L46; `verdict` L59).
- **`play_events`** — normalized canonical facts derived from `raw_events`: `profile_id`, `source_type`, `started_at_utc`, `provider_item_id`, `title`/`artist`/`album`, **nullable** `duration_seconds`/`listened_seconds`/`completion_percent`, `player`, nullable `track_id` FK, `match_confidence`, duration provenance enum `measured`/`canonical`/`estimated` (`start-prompt` L47; `verdict` L60).
- **`tracks` / `track_source_ids` / `manual_overrides`** — conservative cross-source identity: **ISRC/MBID when available, else normalized title+artist fingerprint**; `match_confidence`; manual override table; unmatched plays kept with NULL track link; never auto-merge; **fuzzy/MusicBrainz matching deferred out of v1** (MusicBrainz is a later optional layer) (`start-prompt` L48; `verdict` L46, L71).
- **Supporting tables:** `profiles` (IANA timezone), `source_connections` (credential **reference only**, never value), `sync_runs`/`sync_cursors`, `yearly_recaps` (`profile_id`, `year`, `version`, stats JSON snapshot, nullable narrative, **`stats_hash`**, `generated_at`), `audit_log` for mutations (`start-prompt` L49; `verdict` L34).
- **Time rules:** all timestamps stored **UTC**; recap year/month boundaries computed in the profile's configured IANA timezone (DST-correct) **in SQL** so stats and frontend agree; stats snapshot persisted inside the recap row so revisiting a year never depends on live DB state (`start-prompt` L50; `verdict` L34, L72).
- **Status: COMMITTED.**

## 7. Duration provenance / no-imputation rule

- **Decision:** duration is **unknown unless the source supplies it**; **never infer from play-start gaps**. Provenance is explicit via the `duration_provenance` enum (`measured`/`canonical`/`estimated`); listening-time stats computed only over known durations (`start-prompt` L55; `verdict` L56, L60).
- **Evidence:** Takeout supplies **no** per-play listening duration (L163); ytmusicapi supplies track-length metadata but **no** per-play duration (L123). Therefore Takeout/YTM-imported events carry duration marked unknown by design.
- **Flagged contradiction (resolved):** hermes findings recommended estimating Takeout durations "from play-start gaps + YouTube Data API v3 video durations"; `research.md` L211, `verdict` L56/L60, and `start-prompt` L55 **forbid imputation** — the no-imputation rule wins in the committed docs (`recon-m0.md` L94, contradiction #4).
- **Status: COMMITTED.**

## 8. Playback strategy

- **YouTube Music:** `https://youtube-nocookie.com/embed/<videoId>` + IFrame Player API, **user-initiated** (autoplay rules require `mute=1`); handle `onError` at playback time — codes **100** (not found/removed/private), **101** and **150** (embedding disabled / rights restriction), **153** (missing Referer/client identification; use `referrerpolicy="strict-origin-when-cross-origin"`) — with graceful fallbacks ("not playable here" + "Watch on YouTube" link; removed/private message) (`verdict` L64; `start-prompt` L66; `research-validation.md` E, L171–187). Caveats: the Data API `embeddable` flag is an imperfect pre-filter (rights/age restrictions can surface only at playback, L183); CSP/firewalls must allowlist `youtube-nocookie.com` (L185); per-video embeddability is a live-test item (`research-validation.md` §4 #5, L225).
- **Plex:** **deep-link / "Open in Plexamp" ONLY** — **no in-app audio engine in v1** (auth + Plex Pass complexity), and **no Plex token exposed to the browser** (`verdict` L64, L94; `start-prompt` L66). Flagged contradiction resolved: hermes findings floated Plex web playback with unverified Plex Pass requirement; committed docs say deep-link only (`recon-m0.md` L99, contradiction #9).
- **Artwork:** Plex artwork served via a **backend image proxy/cache** — Plex artwork URLs require auth, so no hot-linking (`start-prompt` L66; `verdict` context L64).
- **Status: COMMITTED.**

## 9. Frontend / animation

- **Decision:** Vite + React + TypeScript + **Framer Motion**, built to static assets served by FastAPI `StaticFiles` (no Node runtime in production). Reusable scene components render **versioned per-year recap JSON**; the site is a reusable renderer, never regenerated per year (`start-prompt` L38; `verdict` L33–34).
- **Accessibility:** respect `prefers-reduced-motion`, keyboard navigation, focus management, ARIA; mobile-first responsive (`start-prompt` L38; `verdict` L33; M4 acceptance in `start-prompt` L66).
- **Flagged contradiction (resolved):** hermes promt L11 fixed **react-wrapped** (`@react-wrapped/kit` + gsap) as "do not substitute"; the committed decision is **custom scene components + Framer Motion** — react-wrapped is verified real but young (v1.0.1, ~2 months old, React 19, single-maintainer risk), so the valuable pattern (typed scene data + reusable renderer) is implemented directly; react-wrapped may be *evaluated* in M4, not substituted (`verdict` L92; `recon-m0.md` L95, contradiction #5). GSAP remains an option only if complex timelines are ever needed (`verdict` L33).
- **Status: COMMITTED.**

## 10. AI boundary

- **Decision:** the app is **self-contained** — it owns ingestion, credentials, and statistics. **AI writes narrative prose ONLY**; it never computes or invents statistics. **Numbers always come from stored events.** The app functions **fully without any AI** (`start-prompt` L19–20; `verdict` L34, L93).
- **Idempotency:** narrative regeneration is keyed by a **hash of the input statistics** (`stats_hash`) so regeneration is idempotent and revisiting a year never depends on live DB state (`verdict` L34; `start-prompt` L20, L50).
- **Status: COMMITTED.**

## 11. Hermes integration (M5)

- **Decision:** narrow, scoped **REST** API with bearer token — scopes `stats:read`, `recap:read`, `sync:trigger`, `admin:perform` — plus OpenAPI schema and audit log on mutations; then a **thin MCP adapter over the SAME service functions** (no second surface) (`start-prompt` L67; `verdict` L83, L93).
- **Write ops:** only **`sync_source`** and **`regenerate_recap_narrative`**; **confirmation required** for config changes, deletes, and overwrites (`start-prompt` L67).
- **Hard limits:** **no SQL execution, no arbitrary file tools**; Hermes **never receives source credentials** — it receives only tool results; the backend owns all external credentials (`start-prompt` L19, L67, L79; `verdict` L93).
- **Flagged contradiction (resolved):** hermes promt/findings positioned Hermes as running ingestion cron and serving the app; committed docs make the **app self-contained with Hermes as a narrow scoped operator only** (`recon-m0.md` L96, contradiction #6).
- **OPEN:** Hermes installed version and MCP transport support on the host (`recon-m0.md` L117); bearer token does not exist yet — to be created at M5 (`recon-m0.md` L61).
- **Status: COMMITTED** (design); implementation PENDING-IMPLEMENTATION (M5).

## 12. Security

- **Secrets:** only in gitignored `.env` / Docker secrets; committed **`.env.example` with placeholders only**; never in Git, Markdown, logs, fixtures, or model prompts; detect credential *presence* via environment checks without printing values (`start-prompt` L28, L78; `recon-m0.md` L66).
- **Credential reference names** (names only, never values — `research-validation.md` L229): `TAUTULLI_URL`, `TAUTULLI_API_KEY`, `PMS_URL`, `PMS_TOKEN`, `YTMUSIC_AUTH_FILE` (path to `browser.json` generated via `ytmusicapi browser`), plus app encryption key (name undefined in docs — `recon-m0.md` L60) and the Hermes bearer token (created at M5 — `recon-m0.md` L61). **Note:** `DATABASE_URL` is not named in any source doc; it is an implementation-time addition following the same naming convention for the SQLAlchemy connection string (PENDING-IMPLEMENTATION).
- **Storage:** credentials referenced by env-var/secret **NAME only** (`source_connections` stores reference, never value — `start-prompt` L49); backend secret store / Docker secrets (`recon-m0.md` L57–59). YTM auth file: one-off cookie/header export from the user's desktop, mounted **read-only**, with a documented refresh procedure (`start-prompt` L41).
- **Network:** **LAN-private by default; never expose publicly**; authenticated reverse proxy + HTTPS only if remote access is later requested (`start-prompt` L27, L80; `verdict` L105).
- **Destructive-change rule:** no destructive DB migrations without backup + explicit approval; do not delete/overwrite existing data (`start-prompt` L29, L81).
- **Status: COMMITTED.**

## 13. Branding

- **Decision:** original **"Year in Review / Recap"** identity. Do **NOT** copy Spotify's name, logo, artwork, or the trademarked "Wrapped" phrasing (`start-prompt` L32).
- **Flagged contradiction (noted):** hermes promt/findings use the project name "Wrapped" throughout; the start prompt (L32) forbids the trademarked phrasing — the original identity wins (`recon-m0.md` L102, contradiction #12).
- **Status: COMMITTED.**

## 14. Deployment

- **Decision shape:** **Docker Compose, two containers (app + Postgres), LAN-private, on TrueNAS** (`verdict` L28, L105; `start-prompt` L24). Prefer Docker Compose; do not assume Proxmox or a VM (`start-prompt` L24).
- **Host environment is UNKNOWN — do not invent specifics.** `recon-m0.md` records: Docker install status/version/config UNKNOWN (L29); existing containers/services beyond Hermes/OpenCode UNKNOWN (L31–38); dataset layout UNKNOWN — `/mnt/apps/apps/media-wrapped/data:/data` appears only as an *example* (L46); Docker networks UNKNOWN (L48–49); full bound-port list UNKNOWN (L43). **Ports, networks, and dataset path must be inventoried live before deploying** (`start-prompt` L25; `verdict` L77; `recon-m0.md` L113–115). Preserve unrelated existing services; do not run `docker compose down -v`; do not touch Tautulli's configuration beyond read-only API use (`start-prompt` L26).
- **Confirmed port fact:** only **8080** (local llama.cpp on this host) is confirmed in use per the docs (`recon-m0.md` L25, L41). Docs warn 80/443/5432/3000 are common TrueNAS collision candidates — a general warning, not an observed list (`recon-m0.md` L42). If the TrueNAS host is unreachable, deliver runnable code plus explicit operator instructions instead of fabricating a deployment (`start-prompt` L25).
- **Status: COMMITTED** (shape); **OPEN** (all host specifics — live inventory required).

## 15. Testing

- **Decision:** **fixture-based tests** (recorded/sanitized API responses, VCR-style) — **no live credentials or network in tests** (`start-prompt` L71). Synthetic Takeout fixture exists at `probes/fixtures/watch-history-sample.json`, clearly fake data with no duration field (`research-validation.md` L244).
- **Required test coverage:** idempotency (repeated sync = zero duplicates), dedupe (legitimate repeat plays survive), timezone/DST-boundary tests, missing-artist tests, uncertain-match tests, duration-provenance tests (`start-prompt` L72). Connector-health check surfaced in UI; auth-failure handling never wipes collected events (`start-prompt` L73; `verdict` L61).
- **Gate:** run the test suite **before declaring any milestone complete**, and report actual command output (`start-prompt` L74).
- **Status: COMMITTED.**

---

## Open items pending live-server verification

Per `research-validation.md` §4 (L215–229) — nothing in §2 was tested against a running system; probes compile but were not run (`research-validation.md` L5, L246). Cross-referenced with `recon-m0.md` §5 (L106–119):

1. **Tautulli:** installed? version (header auth guidance needs ≥ v2.18.0)? API key present? earliest history row (real backfill depth, bounded by install date)? duration field name (`play_duration` vs `duration`)? actual `product`/`player` values Plexamp produces? `parent_title`/`grandparent_title` semantics for tracks? (`research-validation.md` §4 #1, #7; `recon-m0.md` L108–110)
2. **PMS:** reachable with owner token? `type=track` rows returned? container pagination honored? real retention depth? absence of duration-like fields on the live server? (`research-validation.md` §4 #2)
3. **ytmusicapi browser auth on the headless server itself** (issue #962 cross-machine invalidation risk)? real retrievable depth? actual `played` values (shelf labels vs timestamps)? duration-field presence? silent-empty vs `YTMusicServerError(None)` behavior? Requires `YTMUSIC_AUTH_FILE` — ask the owner, don't fabricate (`research-validation.md` §4 #3; `start-prompt` L41, L63).
4. **Real Takeout export shape:** localized verb prefixes, missing-field rates, ad entries, actual header values (`research-validation.md` §4 #4).
5. **Embeddability of specific YTM videoIds** (rights-restricted tracks, error 101/150) — M4 browser test (`research-validation.md` §4 #5).
6. **Plexamp offline-play flush behavior** — the "~60-day retry window" claim; manual test: play offline, reconnect, re-read history (`research-validation.md` §4 #6; §3.2 #8).
7. **Host inventory (recon-m0 §5):** Docker/Dockge actually installed? existing Compose files, networks, dataset layout, every existing container to preserve; ports actually bound on 80/443/5432/3000 and elsewhere; TrueNAS host's own hostname/IP and LAN URL; Hermes version + MCP transport support; resource headroom (the only SQLite-fallback trigger) (`recon-m0.md` L113–119).

**Credential checklist (names only, never values):** `TAUTULLI_URL`, `TAUTULLI_API_KEY`, `PMS_URL`, `PMS_TOKEN`, `YTMUSIC_AUTH_FILE` — all from env / gitignored `.env` / Docker secrets (`research-validation.md` L229); plus app encryption key and Hermes bearer token, names TBD (`recon-m0.md` L60–61).
