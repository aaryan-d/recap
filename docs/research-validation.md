# Media Wrapped — Connector Research Validation (M1 spike)

- **Date:** 2026-12-17
- **Method:** Every claim below was validated against **live documentation** (official docs, release notes, source code, and issue trackers) via web search/fetch on this date. No live servers were contacted and no credentials exist yet, so nothing was validated against a running system — that is listed separately under "TO VERIFY EMPIRICALLY".
- **Honesty statement:** Verdicts reflect what the cited sources actually say. Where a claim could not be confirmed, it is marked UNVERIFIED/PARTIAL with what would verify it. Probe scripts in `probes/` compile clean (`python -m py_compile`, Python 3.14.2, syntax targets 3.12+) but were **not run against live services**.
- **Scope:** Claims A (Tautulli), B (Plex Media Server), C (ytmusicapi), D (Google Takeout), E (YouTube embed), as handed off in the validation task.

---

## 1. Verdict summary

| ID | Claim (short) | Verdict |
|----|---------------|---------|
| A1 | Tautulli `cmd=get_history` exists; `media_type=track`, start/length pagination, before/after date filters, user_id filter | **PASS** |
| A2 | Returned fields include play_duration, percent_complete, product, player, platform, started, stopped, rating_key, row_id, title, parent_title, grandparent_title, date | **PASS** (naming caveat) |
| A3 | X-Api-Key **header** auth *required* since v2.18.0 | **PARTIAL** (added & preferred in 2.18.0, but query param still works — not required) |
| A4 | Tautulli only retains history since its install date (backfill bounded) | **PASS** |
| B1 | PMS `GET /status/sessions/history/all` with X-Plex-Token; filters; container pagination; historyKey dedupe; type=track rows | **PASS** (track rows confirmed via community docs, not the official schema sample) |
| B2 | PMS history lacks per-play duration/completion fields; retention undocumented | **PASS** |
| C1 | ytmusicapi OAuth broken since Aug 2025 (issue #813); browser-header auth is the supported path | **PASS** (repo is `sigma67/ytmusicapi`, not `spherr/ytmusicapi`) |
| C2 | History endpoints (get_history / mget_history); ~2-year depth; `played` timestamps; playback duration | **PARTIAL** (get_history exists; no mget_history; no pagination; `played` is a shelf label, not a timestamp; no per-play duration; "~2 years depth" is UNDOCUMENTED) |
| C3 | Auth validity: docs claim ~2 years; community reports 1–3 months | **PARTIAL** (docs claim verified verbatim; the "1–3 months" figure is NOT confirmed — actual reports are *shorter*: hours to ~4 days, plus cross-machine invalidation) |
| C4 | ytmusicapi silently returns empty results on bad auth | **PASS** (with caveat: `get_history` can raise `YTMusicServerError(None)` instead) |
| C5 | Current package version; how browser auth headers are supplied | **PASS** (1.12.4 on PyPI; `browser.json` file path or header dict) |
| D | Takeout `watch-history.json`: filter `header == "YouTube Music"`; fields; NO playback duration | **PASS** |
| E | `youtube-nocookie.com/embed/<videoId>` + IFrame Player API; handle non-embeddable gracefully | **PASS** |

**Totals: 10 PASS, 3 PARTIAL, 0 FAIL, 0 fully-UNVERIFIED claims** (one sub-claim inside C2 — the "~2 years retrievable depth" — is UNVERIFIED; see §3.C2).

---

## 2. Detailed findings

### A. Tautulli API

#### A1 — `cmd=get_history` parameters — **PASS**

The official API reference documents `get_history` with exactly the claimed parameters:

- `media_type` — valid values `"movie", "episode", "track", "live", "collection", "playlist"`. **Note:** the value for music is `track`, *not* `music` ("Music" is only the UI label). `docs/hermes-agent promt.md` (line 12) says `media_type=music` — that is wrong and should not propagate.
- `start` (int, row to start from, default 0) and `length` (int, default 25) — offset pagination confirmed.
- `before` / `after` — "History before/after and including the date, `YYYY-MM-DD`" (inclusive), plus `start_date` for an exact date.
- `user_id` — comma-separated user ids; also `user` (usernames, ignored when user_id given).
- Also available: `section_id`, `rating_key`, `parent_rating_key`, `grandparent_rating_key`, `transcode_decision`, `guid`, `order_column`/`order_dir`, `search`, `grouping`, `include_activity`, `include_archived`.

Sources:
- https://docs.tautulli.com/api-reference (get_history section)
- https://github.com/Tautulli/Tautulli/wiki/Tautulli-API-Reference (wiki mirror, same parameters incl. before/after)

#### A2 — Returned fields — **PASS** (naming caveat)

The official sample response for `get_history` contains every claimed field: `date`, `play_duration`, `percent_complete`, `platform`, `product`, `player`, `started`, `stopped`, `rating_key`, `row_id`, `title`, `parent_title`, `grandparent_title` (plus `friendly_name`, `full_title`, `media_type`, `user`, `user_id`, `guid`, `thumb`, `transcode_decision`, `watched_status`, `year`, etc.).

Caveats:
- **Field-name drift:** the current docs.tautulli.com sample uses `play_duration`, but older mirrors (docs.tautulli.com `llms-full.txt` snapshot, some wiki copies) show `duration` instead. The probe checks for both. Verify empirically which name the installed version emits.
- Community research (dupearr) reports response strings are HTML-escaped and numbers may arrive as strings with falsy values as `""` — treat field values defensively.
- `parent_title`/`grandparent_title` semantics for tracks need empirical confirmation: the Plex library hierarchy is artist → album → track, but Plexopedia's history-page attribute table describes history rows as parent=artist, grandparent=album (inverted vs. the usual hierarchy). Resolve with `probe_tautulli.py` sample rows.

Sources:
- https://docs.tautulli.com/api-reference
- https://github.com/sl0wz3r/dupearr/blob/main/docs/research/watch-history.md (community research: escaping, string values, ignore-interval, keep_history)

#### A3 — X-Api-Key header auth — **PARTIAL**

What the sources actually say:

- Official docs: "The API key can be passed as an `X-Api-Key` header (**in v2.18.0 or greater**) or as an `apikey` parameter. **The header is preferred for security reasons.**" → https://docs.tautulli.com/api-reference
- v2.18.0 release notes (2026-08-25): "**New: Allow X-Api-Key header to be used instead of the API key parameter.**" → https://github.com/Tautulli/Tautulli/releases/tag/v2.18.0
- Source (`plexpy/api2.py`, `_api_validate`): accepts `apikey` kwarg **or** `X-Api-Key` header; error when neither: "Parameter apikey is required or X-Api-Key header is required" (HTTP 401). → https://github.com/Tautulli/Tautulli/blob/nightly/plexpy/api2.py

So: header auth **exists and is preferred** since v2.18.0, but it is **not required** — the `apikey` query parameter still works. The claim's "required since v2.18.0" is inaccurate; the start-prompt's operational guidance ("X-Api-Key header on v2.18.0+") is fine, and the probe deliberately uses header-only auth (key never appears in URLs/logs). A later Tautulli release also restricts the X-Api-Key header to the `/api` and `/auth/signin` paths (releases page) — our probes send it to the API path, so they are unaffected. Community note (dupearr): when both are present the parameter wins (their own "UNVERIFIED" flag — don't rely on it).

#### A4 — Retention bounded by install date — **PASS**

- Official FAQ: "Q: Can Tautulli import history from before it was installed? **A: No, Tautulli can only start logging history after it is installed.**" and "Tautulli cannot 'see' your Plex activity if it isn't running, or retroactively import old history." → https://docs.tautulli.com/support/frequently-asked-questions
- Feature request to import historical Plex play history was closed **not planned** (issue #2181, Oct 2023). → https://github.com/Tautulli/Tautulli/issues/2181

Caveats (retention is a *ceiling*, not a guarantee):
- Plays shorter than the "Ignore interval" (default 120 s per setup guides) are not recorded.
- Per-user and per-library "Keep History" toggles suppress recording.
- Sessions during Tautulli downtime are lost (no backfill).
- History rows can be deleted manually/via API; third-party guides mention configurable DB pruning.

---

### B. Plex Media Server API

#### B1 — `/status/sessions/history/all` — **PASS**

- Endpoint + auth: `GET /status/sessions/history/all`; `X-Plex-Token` (header per plexapi.dev schema; Plexopedia shows it as a query parameter — both accepted). "Admin can see all users, others can only see their own." → https://developer.plex.tv/pms/ , https://plexapi.dev/api-reference/status/list-playback-history , https://www.plexopedia.com/plex-media-server/api/server/session-history/
- Filters confirmed: `accountID`, `viewedAt` (operator form, e.g. `viewedAt>=12456789`), `librarySectionID`, `metadataItemID` (translated internally to `metadata_items.id`/`parents.id`/`grandparents.id`; note: "may not be used" together with `sort`), plus `sort` (`field:asc|desc`, comma-separated).
- Pagination: official docs state "**Pagination should be used on this endpoint**"; response carries `MediaContainer` `offset`/`size`/`totalSize`. python-plexapi's `PlexServer.history()` fetches in batches of `X_PLEX_CONTAINER_SIZE` and maps `mindate` → `viewedAt>`. Container pagination headers `X-Plex-Container-Start`/`X-Plex-Container-Size` are the plexapi convention — the probe tests whether the server honors them. → https://python-plexapi.readthedocs.io/en/latest/_modules/plexapi/server.html
- `historyKey` — documented as "the unique identifier the history record" (e.g. `/status/sessions/history/12`); suitable as dedupe key.
- `type=track` rows: Plexopedia documents a **Track attributes** table for music history rows (historyKey, key, ratingKey, librarySectionID, parentKey=artist, grandparentKey=album, title, parentTitle, grandparentTitle, type). **Caveat:** the official developer.plex.tv sample only shows a `type: "movie"` row; track rows are confirmed by community documentation and PMS behavior, not by the official schema. Confirm empirically with `probe_pms_history.py` (type histogram).

#### B2 — No duration/completion fields; retention undocumented — **PASS**

- The documented field set across all three schema sources (developer.plex.tv sample, plexapi.dev schema, Plexopedia attribute tables) is: `historyKey`, `key`, `ratingKey`, `librarySectionID`, `title`, `type`, `thumb`, `viewedAt`, `accountID`, `deviceID`, plus parent/grandparent keys/titles and `originallyAvailableAt`. **No duration, viewOffset, or completion/percent field appears anywhere.**
- Retention: **official Plex documentation is silent** on how long history is kept — the claim "retention is undocumented" is accurate. Community sources assert the DB retains everything (Plexopedia blog: "Everything streamed from your Plex server for all users is retained in the database" — https://www.plexopedia.com/blog/get-session-history/), but that is not official, and admins can delete history (a `DELETE /status/sessions/history/{historyId}` operation exists). The dupearr research likewise marks PMS retention UNVERIFIED.
- The probe additionally scans observed field names for any duration/percent/complete-like key to confirm absence on the live server.
- Related unverified sub-claim (from Hermes findings, not in this claim set): "native history misses partial plays (<~90% completion threshold)" — no official source found; treat as unverified.

---

### C. ytmusicapi

#### C1 — OAuth broken since Aug 2025; browser auth is the supported path — **PASS**

- Issue **#813** "oauth authentication: Request contains an invalid argument" — opened 2025-09-02 by the maintainer, labels `bug`, `help wanted`, `yt-update` ("A server-side change caused this issue"), **still open** (last updated 2026-11-29), with a pinned note: "**Recommended workaround: use browser based auth instead of oauth.**" → https://github.com/sigma67/ytmusicapi/issues/813
- Breakage date: **2025-08-29** (originally reported in discussion #812: "Since last Friday, August 29th 2025, suddenly my code stopped working" — HTTP 400 "Bad Request. Request contains an invalid argument." on every authenticated call). → https://github.com/sigma67/ytmusicapi/discussions/812
- Fix attempt PR #815 was closed **unmerged**; duplicate #921 closed 2026-06-15 pointing back to #813. → https://github.com/sigma67/ytmusicapi/pull/815 , https://github.com/sigma67/ytmusicapi/issues/921
- **Repo-name correction:** the claim cites `spherr/ytmusicapi`; the canonical repository is **`sigma67/ytmusicapi`** (confirmed via PyPI `project_urls` → https://pypi.org/project/ytmusicapi/). Cite `sigma67/ytmusicapi` in all docs.

#### C2 — History endpoints, depth, `played`, duration — **PARTIAL**

Broken into parts:

- **Endpoints:** `YTMusic.get_history()` exists — "Gets your play history in reverse chronological order"; returns playlistItems plus `played` and `feedbackToken`. Also `add_history_item()` and `remove_history_items()`. → https://ytmusicapi.readthedocs.io/en/stable/reference/library.html
- **`mget_history`: does not exist.** Not in the reference docs or in the source (`mixins/library.py`). The claim's "e.g. get_history / mget_history" should be corrected to just `get_history`.
- **No pagination.** The implementation performs a single `browse` request (`browseId=FEmusic_history`) and never processes continuations. Maintainer on issue #352 ("How do I get more than 200 songs from get_history?"): "**You can't, that's all there is.** https://music.youtube.com/history" → https://github.com/sigma67/ytmusicapi/issues/352 ; source: https://raw.githubusercontent.com/sigma67/ytmusicapi/main/ytmusicapi/mixins/library.py
- **Retrievable depth "~2 years": UNVERIFIED.** No official or community source states a depth figure. The "~2 years" in the start-prompt appears to be a conflation with the *auth validity* claim (C3). Actual depth = whatever the single FEmusic_history response contains (dated shelves). `probe_ytmusicapi.py` measures this empirically.
- **`played` timestamps: PARTIAL.** Docs say "the additional property `played` indicates when the playlistItem was played", but the implementation sets `song["played"] = nav(content["musicShelfRenderer"], TITLE_TEXT)` — i.e. the **shelf title** (relative labels like "Today"/"This week", per the Rust port's source commentary and discussion #1017), **not an exact timestamp**. This materially affects recap date-bucketing; verify the actual values empirically before relying on `played`.
- **Playback duration: NO.** `parse_playlist_item` adds `duration` (e.g. "3:25") and `duration_seconds` **only as the track's length metadata** (source: https://raw.githubusercontent.com/sigma67/ytmusicapi/main/ytmusicapi/parsers/playlists.py). There is no per-play "how long was it listened" field. Same situation as Takeout (claim D).

#### C3 — Auth validity: docs "~2 years" vs community "1–3 months" — **PARTIAL**

- **Docs claim: verified verbatim.** "These credentials remain valid as long as your YTMusic browser session is valid (**about 2 years unless you log out**)." → https://ytmusicapi.readthedocs.io/en/stable/setup/browser.html
- **Community reports exist, but are SHORTER than "1–3 months" — the specific 1–3-month figure is UNCONFIRMED:**
  - Issues #1016 / discussion #1017 (Sept 2026): browser-auth sessions invalidate "anywhere from **a couple hours to half a day**", unpredictably, with no sign-out event. The discussion explicitly notes the docs' "about 2 years" is "an estimate based on cookie expirations, **not a Google guarantee**". → https://github.com/sigma67/ytmusicapi/issues/1016 , https://github.com/sigma67/ytmusicapi/discussions/1017
  - sproft/ytmusic-free-provider issue #55 (Aug 2026): "Cookie fails after about **4 days**". → https://github.com/sproft/ytmusic-free-provider/issues/55
  - sproft/music-assistant-ytmusic issue #15 (2026): cookie snapshots go stale because `__Secure-3PSIDCC`/`__Secure-1PSIDTS`/`__Secure-3PSIDTS` rotate server-side; OAuth is blocked upstream (#813), so cookie auth is "the supported path" with re-pasting. → https://github.com/sproft/music-assistant-ytmusic/issues/15
  - **Critical for the headless TrueNAS plan:** issue #962 — `browser.json` captured on a desktop and copied to a **different machine/headless server** yields `logged_in: 0` (guest session): library endpoints return `[]`, playlist creation gets 401. Rotating `__Secure-*PSIDTS` tokens appear to be invalidated cross-machine (anti-hijacking). → https://github.com/sigma67/ytmusicapi/issues/962
- **Planning implication:** expect frequent re-authentication (days, not months), and **test the auth file on the actual server before committing** ytmusicapi as an ongoing collector. Update the start-prompt's "1–3 months" expectation downward or mark it unconfirmed.

#### C4 — Silent empty results on bad auth — **PASS** (with caveat)

- Confirmed by multiple sources: a lapsed session does **not** produce 401 — YouTube answers HTTP 200 with a logged-out payload that ytmusicapi unwraps to `[]`. sproft/ytmusic-free-provider #55 maintainer: "A lapsed YouTube session does not answer 401, it answers HTTP 200 with a logged-out payload that ytmusicapi unwraps to `[]`." Issue #962 reproduces it: `get_library_playlists(3)` → `[]`. → https://github.com/sproft/ytmusic-free-provider/issues/55 , https://github.com/sigma67/ytmusicapi/issues/962
- **Caveat:** `get_history()` specifically may raise `YTMusicServerError` with a `None` message when YouTube returns the sign-in renderer (known parser bug, discussion #1017) — i.e. "silent empty" is the norm for library/browse endpoints, but history can fail loudly-with-garbage-message instead. The probe catches both shapes and treats either as auth-suspect when cross-checked against `get_library_playlists()`.

#### C5 — Version and auth supply — **PASS**

- **Current version: 1.12.4** (PyPI `info.version` and `release_url` → https://pypi.org/project/ytmusicapi/ ; docs "latest" shows `1.12.4.dev5+g4aeaf7d0a`, a post-1.12.4 dev build). Requires Python ≥3.10 (our target 3.12 is fine), dependency `requests>=2.22`.
- **Browser auth supply** (all confirmed in the setup docs, https://ytmusicapi.readthedocs.io/en/stable/setup/browser.html):
  - Interactive CLI: `ytmusicapi browser` → writes `browser.json`.
  - Programmatic: `ytmusicapi.setup(filepath="browser.json", headers_raw="<copied headers>")`.
  - Manual `browser.json` with headers: `Accept`, `Authorization` (SAPISIDHASH), `Content-Type`, `X-Goog-AuthUser`, `x-origin`, `Cookie`.
  - `YTMusic(auth)` accepts a **file path (str) or a dict of headers** (reference signature: `YTMusic(auth: str | Dict | None = None, ...)`).
  - Gotcha (issue #781): a `browser.json` missing the `Authorization` header can be misdetected as OAuth type and raise `YTMusicUserError`; use the CLI/setup flow rather than hand-editing where possible.

---

### D. Google Takeout `watch-history.json` — **PASS**

- **Official schema:** Google's Takeout documentation lists the Activity-record fields as `header`, `title`, `titleUrl`, `subtitles`, `description`, `time`, `products` — and explicitly warns "Data fields produced in an export vary by service and user action." **No duration field is in the official list.** → https://github.com/google/takeout
- **Confirmed structure (multiple independent analyses):**
  - Root is a JSON **array** of flat entries.
  - `header` — `"YouTube Music"` for YTM plays, `"YouTube"` for ordinary videos → the `header == "YouTube Music"` filter is the documented discriminator.
  - `title` — verb prefix + title, e.g. `"Watched <title>"` (in the HTML export the space may be a **no-break space**; JSON exports use a normal space per the field-reference analysis).
  - `titleUrl` — `music.youtube.com/watch?v=...` for YTM plays (videoId extractable; there is no separate videoId field).
  - `subtitles` — `[{name, url}]` = channel; for music, typically `"<Artist> - Topic"`. **Often missing** (deleted videos, some ads).
  - `time` — ISO 8601 UTC, e.g. `2023-08-23T03:49:28.734Z`; records when the play **started**.
  - `products`, `activityControls` — internal metadata; `details: ["From Google Ads"]` marks ads (drop them).
- **NO playback duration:** confirmed — "There is no watch duration and no video length, so how long you watched cannot be derived either" (field-by-field analysis of a 22,812-entry export); "The file records when a play started, not how long you listened." → https://smallwebapps.com/guides/youtube-watch-history-json-format , https://playbackstats.com/guides/youtube-watch-history-json , https://depth.fm/guides/youtube-music-history , https://listenality.com/guides/download-youtube-music-history
- Claim wording note: "subtitle/painter" → the field is `subtitles[].name` (channel/artist name); "time" is the play-start timestamp.
- Operational caveats: history must have been enabled (auto-delete gaps are absent from the export); Takeout folder/file names are localized (e.g. German `Wiedergabeverlauf.json`) — detect by content, not filename; HTML vs JSON format choice matters for tooling (choose JSON).

Sources: https://github.com/google/takeout , https://playbackstats.com/guides/youtube-watch-history-json , https://smallwebapps.com/guides/youtube-watch-history-json-format , https://depth.fm/guides/youtube-music-history , https://listenality.com/guides/download-youtube-music-history

---

### E. YouTube embed (`youtube-nocookie.com` + IFrame Player API) — **PASS**

- **Privacy-enhanced embed domain is official:** YouTube Help "Embed videos & playlists" documents Privacy Enhanced Mode: change the embed URL domain from `https://youtube.com` to `https://youtube-nocookie.com` (e.g. `https://youtube-nocookie.com/embed/<videoId>`); network admins must allowlist `youtube-nocookie.com`; child-directed apps must self-designate per the API ToS even in privacy-enhanced mode. → https://support.google.com/youtube/answer/171780
- **IFrame Player API error handling (official reference):** `onError` event codes:
  - `2` — invalid parameter (e.g. malformed video ID)
  - `5` — HTML5 player error
  - `100` — video not found (removed or private)
  - `101` — "The owner of the requested video does not allow it to be played in embedded players."
  - `150` — "same as 101. It's just a 101 error in disguise!"
  - `153` — request missing HTTP Referer / API client identification (see YouTube "required minimum functionality" for embedded players; use `referrerpolicy="strict-origin-when-cross-origin"`).
  → https://developers.google.com/youtube/iframe_api_reference , https://developers.google.com/youtube/terms/required-minimum-functionality#embedded-player-api-client-identity
- **Graceful handling guidance (validated by community practice):** handle `onError` at playback time (not just pre-filter): 101/150 → show "not playable here" + "Watch on YouTube" fallback link; 100 → removed/private message. Caveats found:
  - The Data API `status.embeddable` flag is an **imperfect pre-filter** — community sampling found videos with `embeddable: true` still returning 150 (rights/age restrictions can surface only at playback). → https://flowoodz.com/blog/2026-11-28-youtube-embed-error-150-embeddable
  - Error 150 can also appear for nonexistent video IDs (indistinguishable from embedding-disabled). → https://tech.ldas.jp/ja/posts/youtube-nocookie-embed-error-150
  - CSP/firewalls must allow `youtube-nocookie.com` or the player renders blank (one environment even had DNS failures for the `www.` variant). → https://github.com/ItzCrazyKns/Perplexica/issues/799
  - Autoplay requires `mute=1`, and autoplayed embeds don't increment view counts (YouTube Help).
- Start-prompt alignment: "YTM playback via `youtube-nocookie.com/embed/<videoId>` + IFrame API (user-initiated; handle non-embeddable gracefully)" — confirmed viable; music.youtube.com itself has no embed, but YTM tracks share standard 11-char YouTube video IDs (Hermes finding, consistent with oEmbed behavior).

---

## 3. Conflicts and contradictions

### 3.1 Doc-level conflict: which Plex source is PRIMARY (flagged as requested)

- **`docs/hermes-agent findings.md`** recommends the **native PMS endpoint as MVP primary**: §4 "Plex / Plexamp — primary: native history endpoint … GET /status/sessions/history/all + owner X-Plex-Token — HIGH (recommended MVP)", and §5 step 1: "Primary: native `GET /status/sessions/history/all` … Tautulli `get_history` optional for richer per-play duration/platform data."
- **`docs/opencode-start-prompt.md`** (committed architecture, line 40) commits to the **opposite ordering**: "**Tautulli `cmd=get_history`** primary … Direct PMS `GET /status/sessions/history/all` … as fallback/enrichment." Same in `docs/research.md` (line 84) and `docs/final-architecture-verdict.md` (line 40).
- **Resolution already recorded** in `docs/final-architecture-verdict.md` (line 89): Tautulli primary, because it exposes richer documented fields (`play_duration`, `percent_complete`, `product`/`player` incl. Plexamp) and stable pagination, while PMS history lacks duration/completion and has undocumented retention.
- **This validation supports that resolution:** A1/A2 confirm Tautulli's parameter and field set; B1/B2 confirm PMS history has no duration/completion fields. Since the recap's listening-time stats depend on duration, Tautulli-primary is the defensible choice; PMS remains a legitimate fallback/cross-check (it needs no extra service). **Action:** treat the start-prompt ordering as the committed decision; if Hermes revisits, the deciding factor is duration/completion data, which only Tautulli provides.

### 3.2 Other conflicts with the claims handed to me

| # | Conflict | Detail | Action |
|---|----------|--------|--------|
| 1 | Repo name | Claim cites `spherr/ytmusicapi`; canonical repo is `sigma67/ytmusicapi` | Fix citations |
| 2 | `media_type=music` | `docs/hermes-agent promt.md` line 12 uses `media_type=music`; valid value is `track` | Fix before reuse |
| 3 | OAuth break date | Hermes says "~Sept 2025"; actual break 2025-08-29 (issue filed Sep 2) | Minor; use Aug 29 |
| 4 | "1–3 months" auth validity | Not confirmed anywhere; reports say hours–half-day (#1016/#1017), ~4 days (sproft #55), and immediate invalidation when copied across machines (#962) | Lower the expectation; test on-server before committing |
| 5 | "~2 years retrievable depth" (ytmusicapi history) | No documentation basis; `get_history` has no pagination (#352: "You can't, that's all there is") | Mark UNVERIFIED; probe empirically |
| 6 | `played` = timestamp | Docs say it "indicates when … played"; implementation stores the shelf title (relative label) | Probe empirically before date-bucketing |
| 7 | Tautulli duration field name | Current docs: `play_duration`; older mirrors: `duration` | Probe checks both |
| 8 | Hermes sub-claims not in my claim set | "Offline Plexamp plays flush back (~60-day retry window)" and "native history misses partial plays (<~90%)" — no official source found | Keep as UNVERIFIED; test empirically if relied upon |

---

## 4. TO VERIFY EMPIRICALLY (needs live credentials)

Nothing in §2 was tested against a running system. The following require a live server or auth file; each maps to a probe script in `probes/`:

| # | What to verify | Probe | Required credentials (env vars) | What to record |
|---|----------------|-------|---------------------------------|----------------|
| 1 | Tautulli installed? version? API works? earliest history row (real backfill depth)? which duration field name (`play_duration` vs `duration`)? actual `product`/`player` values Plexamp produces? `parent_title`/`grandparent_title` semantics for tracks? grouping default behavior? | `probes/probe_tautulli.py` | `TAUTULLI_URL`, `TAUTULLI_API_KEY` | field list, earliest/latest date, row counts, sanitized samples, A2 present/missing list |
| 2 | PMS reachable with owner token? `type=track` rows actually returned? container pagination headers honored? real retention depth (earliest `viewedAt`)? absence of duration-like fields on the live server? | `probes/probe_pms_history.py` | `PMS_URL`, `PMS_TOKEN` | field list, type histogram, historyKey uniqueness, viewedAt range, pagination status |
| 3 | ytmusicapi browser auth **on the headless server itself** (issue #962 risk: cookies copied from a desktop may be invalidated cross-machine)? real retrievable depth? actual `played` values (shelf labels vs timestamps)? `duration`/`duration_seconds` presence? silent-empty vs `YTMusicServerError(None)` behavior? | `probes/probe_ytmusicapi.py` | `YTMUSIC_AUTH_FILE` (+ `pip install ytmusicapi`) | item count, distinct `played` values, duration-field counts, auth verdict |
| 4 | Real Takeout export shape: localized verb prefix, missing-field rates, ad entries, actual header values | `probes/takeout_fixture.py <real watch-history.json>` | none (file only) | stats output vs synthetic fixture |
| 5 | Embeddability of specific YTM videoIds (rights-restricted tracks, error 101/150) | frontend/M4 browser test | none | per-video embed outcome |
| 6 | Plexamp offline-play flush behavior (~60-day retry claim) | manual test: play offline, reconnect, re-read history | same as #2 | whether late plays appear |
| 7 | Tautulli version specifically (header auth needs ≥ v2.18.0) | Tautulli UI or `cmd=get_status` (not covered by the get_history probe) | `TAUTULLI_URL`, `TAUTULLI_API_KEY` | version string |

**Credential checklist (names only, never values):** `TAUTULLI_URL`, `TAUTULLI_API_KEY`, `PMS_URL`, `PMS_TOKEN`, `YTMUSIC_AUTH_FILE` (path to a `browser.json` generated via `ytmusicapi browser`). All must come from the environment / `.env` (gitignored) / Docker secrets.

---

## 5. Probe scripts (throwaway, M1 spike)

Location: `probes/` (owned by this validation task; the rest of the repo skeleton belongs to another agent). All are Python 3.12+ (compiled clean on 3.14.2), stdlib + `requests` only (the ytmusicapi probe additionally imports `ytmusicapi` — the library under test — with a graceful ImportError path). Credentials from env vars ONLY; secret values are never printed; all support `--help`; meaningful exit codes.

| Script | Env vars | Exit codes | Reports |
|--------|----------|------------|---------|
| `probe_tautulli.py` | `TAUTULLI_URL`, `TAUTULLI_API_KEY` | 0 ok · 1 error · 2 missing env · 3 network · 4 auth · 5 bad response · 6 missing dep | paginated `get_history` (media_type=track, start/length), redacted field names, ≤2 sanitized sample rows, earliest/latest row date, record counts, A2 field checklist |
| `probe_pms_history.py` | `PMS_URL`, `PMS_TOKEN` | same scheme | `GET /status/sessions/history/all` via X-Plex-Token header, container pagination, field names + counts only, type histogram, historyKey uniqueness, duration-field scan |
| `probe_ytmusicapi.py` | `YTMUSIC_AUTH_FILE` | 0 ok · 1 error · 2 missing env/file · 4 auth suspect · 5 bad response · 6 missing dep | deliberate auth validation (history + library cross-check), depth measurement, `played` values, duration presence, pagination signature |
| `takeout_fixture.py` | none (file arg) | 0 ok · 1 error · 2 file missing · 3 bad input | parses watch-history.json (default: synthetic fixture), filters `header == "YouTube Music"`, stats + duration-field check |

Synthetic fixture: `probes/fixtures/watch-history-sample.json` — clearly fake data (titles say "synthetic fixture", IDs are `SYNTH0000xx`), shaped after the documented Takeout schema; contains 4 YTM entries (one with missing titleUrl/subtitles, like a removed video), 2 ordinary YouTube entries, and 1 ad-marked entry; deliberately has **no** duration field.

**Status:** compiled and exercised for `--help` / missing-env / fixture paths only. **Not run against live services** (no credentials exist yet).

---

## 6. Sources (full list)

**Tautulli**
- https://docs.tautulli.com/api-reference
- https://docs.tautulli.com/support/frequently-asked-questions
- https://github.com/Tautulli/Tautulli/releases/tag/v2.18.0
- https://github.com/Tautulli/Tautulli/blob/nightly/plexpy/api2.py
- https://github.com/Tautulli/Tautulli/wiki/Tautulli-API-Reference
- https://github.com/Tautulli/Tautulli/issues/2181
- https://github.com/sl0wz3r/dupearr/blob/main/docs/research/watch-history.md

**Plex Media Server**
- https://developer.plex.tv/pms/
- https://plexapi.dev/api-reference/status/list-playback-history
- https://www.plexopedia.com/plex-media-server/api/server/session-history/
- https://www.plexopedia.com/blog/get-session-history/
- https://python-plexapi.readthedocs.io/en/latest/_modules/plexapi/server.html

**ytmusicapi**
- https://github.com/sigma67/ytmusicapi/issues/813
- https://github.com/sigma67/ytmusicapi/discussions/812
- https://github.com/sigma67/ytmusicapi/pull/815
- https://github.com/sigma67/ytmusicapi/issues/921
- https://github.com/sigma67/ytmusicapi/issues/352
- https://github.com/sigma67/ytmusicapi/issues/962
- https://github.com/sigma67/ytmusicapi/issues/1016 and /discussions/1017
- https://github.com/sigma67/ytmusicapi/issues/781
- https://ytmusicapi.readthedocs.io/en/stable/reference/library.html
- https://ytmusicapi.readthedocs.io/en/stable/setup/browser.html
- https://ytmusicapi.readthedocs.io/en/stable/faq.html
- https://raw.githubusercontent.com/sigma67/ytmusicapi/main/ytmusicapi/mixins/library.py
- https://raw.githubusercontent.com/sigma67/ytmusicapi/main/ytmusicapi/parsers/playlists.py
- https://pypi.org/project/ytmusicapi/
- https://github.com/sproft/ytmusic-free-provider/issues/55
- https://github.com/sproft/music-assistant-ytmusic/issues/15

**Google Takeout**
- https://github.com/google/takeout
- https://playbackstats.com/guides/youtube-watch-history-json
- https://smallwebapps.com/guides/youtube-watch-history-json-format
- https://depth.fm/guides/youtube-music-history
- https://listenality.com/guides/download-youtube-music-history

**YouTube embed**
- https://support.google.com/youtube/answer/171780
- https://developers.google.com/youtube/iframe_api_reference
- https://developers.google.com/youtube/terms/required-minimum-functionality#embedded-player-api-client-identity
- https://flowoodz.com/blog/2026-11-28-youtube-embed-error-150-embeddable
- https://tech.ldas.jp/ja/posts/youtube-nocookie-embed-error-150
- https://github.com/ItzCrazyKns/Perplexica/issues/799
