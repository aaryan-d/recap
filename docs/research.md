# Media Wrapped — research findings and recommended technical direction

**Research date:** 17 December 2026  
**Scope:** A self-hosted website/app on TrueNAS that combines Plex/Plexamp and YouTube Music listening history into a private annual recap, with a local Hermes Agent able to inspect and control approved app operations.

## Executive recommendation

Build one private web application with a persistent play-event database, two independent music-source connectors, a deterministic statistics engine, reusable animated recap pages, and a small MCP interface for Hermes Agent.

The recommended first implementation is:

- **Plex/Plexamp connector:** Tautulli API as the preferred source when Tautulli is installed; direct Plex Media Server history API as a fallback.
- **YouTube Music connector:** `ytmusicapi` for ongoing collection after a manual authenticated setup, plus Google Takeout JSON import for historical backfill and recovery.
- **Backend:** Python + FastAPI.
- **Frontend:** React + TypeScript + Vite, with reusable animated story scenes (Motion/Framer Motion or CSS/Web Animations).
- **Storage:** SQLite in a persistent TrueNAS dataset for the first single-instance version. Use WAL mode and backups. Move to PostgreSQL only if the app later needs concurrent workers, heavier multi-user use, or more complex integrations.
- **AI integration:** A narrow MCP server exposing safe application tools to Hermes Agent. Keep credentials and raw source data inside the backend, not in model prompts.
- **Recap rendering:** Prebuilt story templates and verified statistics. Let the local model write optional descriptive narration from aggregate data; do not let it invent or calculate metrics.

This avoids a collection of microservices, Redis, a separate database container, or a model process dedicated to the recap. It should fit comfortably into a Docker/Dockge deployment and reuse the local AI infrastructure already running on the server.

---

## 1. Source research

### 1.1 Plex and Plexamp

Plex Media Server exposes a documented playback-history endpoint:

`GET /status/sessions/history/all`

The official PMS API documentation describes this as the endpoint for listing playback history. It supports filters including `accountID`, `viewedAt`, `librarySectionID`, and `metadataItemID`, and explicitly says pagination should be used. Plex's normal authentication mechanism is a user token sent in the `X-Plex-Token` header. The documented sample response includes a history key, rating key, item title/type, `viewedAt`, account ID, and device ID.

**What this means:** The server itself can be queried for its retained playback history, including music tracks. It is a viable fallback even if Tautulli is not installed.

Official documentation:
- Plex Media Server API — playback history: https://developer.plex.tv/pms/
- Relevant endpoint: `/status/sessions/history/all`
- Plex token documentation: https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/

Plex recommends JSON for new API clients by sending `Accept: application/json`. Its general pagination documentation specifies `X-Plex-Container-Start` and `X-Plex-Container-Size`, with pagination information in response headers and/or the `MediaContainer` response.

Official API reference sections:
- https://developer.plex.tv/pms/ (JSON response, headers, token authentication, pagination, status/history sections)

#### Why Tautulli is the preferred Plex connector

Tautulli offers a convenient documented API endpoint:

`/api/v2?cmd=get_history`

The API can use an `X-Api-Key` header (supported in Tautulli v2.18.0 or later); the documentation explicitly prefers the header over a query-string API key. The `get_history` method supports:

- `media_type="track"` to focus on music;
- `user_id`/`user` to scope the listening profile;
- `after`, `before`, or `start_date` date filtering;
- `start` and `length` pagination;
- sorting by date, started, stopped, duration, player, product, and other fields.

Its result includes useful session-level values such as `date`, `started`, `stopped`, `play_duration`, `percent_complete`, `product`, `player`, `platform`, `rating_key`, and metadata fields. This is richer for a recap than relying only on the small sample in the direct Plex history response.

This makes Tautulli a better first choice for identifying Plexamp as the player, counting track play sessions, estimating listening time, and excluding very short skips from a “meaningful play” statistic. Confirm the exact field values from the installed Tautulli version before fixing the mapper.

Official Tautulli API reference:
- https://docs.tautulli.com/api-reference
- API authentication and `X-Api-Key`: same page, “General structure”
- `get_history`: same page, “API methods”

#### Plex-specific caveats to test

1. Verify that a normal Plexamp play appears in Tautulli history as `media_type=track` and record the exact `product`/`player` values observed on this server.
2. Verify how long Tautulli and PMS retain history. The app can only backfill history still present in those source systems.
3. Test offline/downloaded Plexamp listening separately. A play that did not reach the server at the time may not appear until the client synchronizes, or may not be captured in the same way.
4. Avoid storing IP addresses or unnecessary network/device details from Tautulli. Those fields are not required for a music recap.
5. Treat `play_duration` as the recorded session duration, not automatically as the exact audio listened to. Test pause/resume and skip cases.

#### Optional real-time Plex webhooks

Plex supports webhook events including `media.play`, `media.pause`, `media.resume`, `media.scrobble`, and `media.stop`. This could make the app update quickly while music is playing. However, Plex's support documentation says webhooks require an active Plex Pass subscription for the Plex Media Server admin/owner account. They are optional and should not be a dependency for the first version. History polling is simpler and is sufficient for annual recaps.

Official source:
- https://support.plex.tv/articles/115002267687-webhooks/

**Plex decision:** Use Tautulli `get_history` as the primary connector if available, with a direct PMS API connector behind the same interface as a fallback. Poll incrementally, but also support a full paginated backfill on first connection.

---

### 1.2 YouTube Music

#### Official API limitation

The standard YouTube Data API does not provide normal access to personal watch-history playlist entries. Google's API revision history documents the `watchHistoryNotAccessible` error for attempts to retrieve watch-history playlist items. Therefore, do not design this around a normal Google/YouTube Data API OAuth integration that is expected to return the user's complete YouTube Music listening history.

Official source:
- https://developers.google.com/youtube/data/revision_history (search the page for `watchHistoryNotAccessible`)

#### `ytmusicapi` for ongoing listening-history collection

The Python project `ytmusicapi` describes itself as an unofficial YouTube Music API client that emulates requests made by the YouTube Music web client. Its current documentation exposes:

`YTMusic.get_history()`

The method returns play history in reverse chronological order. The documentation says each playlist-item result may contain an additional `played` property indicating when the item was played. The method signature currently does not expose the same `after`/`before` date-filter or pagination parameters as Tautulli's `get_history` endpoint.

Authentication can be configured using browser request headers copied from an authenticated YouTube Music session. The documented setup uses a request to `music.youtube.com`, with headers including an Authorization value and Cookie. The docs say these credentials remain valid while the browser session remains valid (approximately two years unless the user logs out). This is a session-based, unofficial integration: it can expire, be invalidated, or break when YouTube changes its internal API.

Current documentation:
- `get_history`: https://ytmusicapi.readthedocs.io/en/latest/reference/library.html
- Browser authentication: https://ytmusicapi.readthedocs.io/en/stable/setup/browser.html
- Package overview: https://pypi.org/project/ytmusicapi/

**Design consequences:**

- Use `ytmusicapi` only behind a connector interface so it can be replaced without rewriting the app.
- Build a small proof of concept before committing to it: log in with a test configuration, fetch history, inspect the earliest returned timestamp, confirm the `played` field format, and observe how far back the API returns.
- Because the method has no documented cursor/date filter, fetch the available history periodically (for example every 10–30 minutes), overlap repeated polls, and deduplicate in the database. Tune the interval only after seeing real response size and history depth.
- Do not assume it provides a complete multi-year archive. Use Takeout to backfill old history.
- When authentication fails, mark the source as “needs reconnect” and keep the rest of the app operational. Never wipe already collected events because a connector failed.

#### Google Takeout for historical import and recovery

Google Takeout can export YouTube and YouTube Music history as JSON. The exported `watch-history.json` includes both ordinary YouTube activity and YouTube Music activity, so the importer must filter entries to YouTube Music rather than counting all YouTube videos as music plays.

Common fields described by recent tooling that reads this export include:

- `header` — identifies `YouTube Music` versus `YouTube`;
- `title` — activity/song title;
- `titleUrl` — often the music.youtube.com track/video URL;
- `subtitles` — commonly the channel or artist;
- `time` — activity timestamp, generally UTC;
- product/activity fields that help identify the activity type.

Google's export is valuable for historical backfill, but it does **not** provide accurate listening duration, skipped-versus-completed status, or reliable device/album metadata. It records the activity/play start. The import UI should explicitly label duration and completion metrics as unavailable for imported Takeout events rather than inventing estimates.

Useful export guide checked during research:
- https://depth.fm/guides/youtube-music-history
- Google Takeout: https://takeout.google.com/

Important account settings to review: YouTube history must be enabled, and auto-delete settings may already have removed older history. Paused or deleted history cannot be reconstructed by the app.

**YouTube Music decision:** Use `ytmusicapi` as a best-effort live collector and Google Takeout JSON as the reliable import/recovery path. Make the connector-health status visible so the user can see when an unofficial integration stops working.

---

## 2. Unified data model

Do not try to merge Plex and YouTube Music at the raw API-response level. Convert each source response into a common event format first.

Suggested first-version tables:

### `profiles`

- `id`
- `display_name`
- `timezone`
- created/updated timestamps

This allows the app to add household profiles later without requiring a schema redesign. In the first version, map one Plex/Tautulli user and one YouTube Music account to the primary profile.

### `source_connections`

- `id`, `profile_id`, `source_type` (`tautulli`, `plex`, `ytmusicapi`, `takeout`)
- non-secret connection metadata, last successful sync, last error, enabled status
- credential reference (never the credential value in an API response)

### `play_events`

- `id`, `profile_id`, `source_type`
- `source_event_id` or deterministic `dedupe_key` with a uniqueness constraint
- `started_at_utc`
- `provider_item_id` (Plex rating key, YouTube video ID, or URL-derived ID)
- `title`, `artist`, `album`
- `duration_seconds` (track length, when known)
- `listened_seconds` (session duration, only when source supplies a meaningful value)
- `completion_percent` (only when source supplies it)
- `player` / `device_label` (when useful and available)
- import/sync timestamp and minimal source provenance

Avoid storing unnecessary IP/network fields. Keep source payload retention minimal; if raw payloads are retained temporarily for debugging, redact secrets and network identifiers and provide a retention policy.

### `tracks` and `track_source_ids`

A normalized track table can associate different provider IDs with the same recording. Matching should be conservative:

1. Prefer a trusted stable identifier such as ISRC or MusicBrainz Recording ID when available.
2. Otherwise compare normalized title + normalized artist, optionally album and duration.
3. Store match confidence and allow a manual override.
4. Do not automatically merge uncertain matches. A false merge corrupts artist/song rankings.

MusicBrainz offers a public metadata Web Service and no API key is required for ordinary lookups, but it requires a meaningful User-Agent and is rate-limited to at most one request per second per application. Treat it as an optional enrichment layer, not a mandatory dependency.

Sources:
- https://musicbrainz.org/doc/MusicBrainz_API
- https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting

### `sync_runs` and `sync_cursors`

Record each sync attempt, source, start/end, count fetched/inserted/ignored, result, and error summary. Maintain a per-source cursor if supported. For APIs without cursors, store the most recent observed event timestamp and use overlapping fetches plus deduplication.

### `yearly_recaps`

Persist a generated snapshot by `(profile_id, year, version)`. This preserves what was shown in an annual recap even if a source later deletes or changes its history. Keep the source data as the truth; snapshots are derived and can be regenerated explicitly.

---

## 3. Counting rules and honest statistics

A core design requirement is not to pretend all sources expose the same level of detail.

- **Play count:** count source play events. Deduplicate repeated imports from the *same source*; do not deduplicate a genuine listen on Plex against a separate listen to the same song on YouTube Music.
- **Listening time:** use Tautulli's session-level duration where it is present and tested. Google Takeout does not provide true listening duration. Keep YouTube Music time unknown for imported entries unless another source provides a defensible duration. Do not silently infer it from the time until the next song; that can be wrong when the user pauses, switches apps, or leaves music playing.
- **Completion/skips:** only calculate completion for sources that supply a meaningful completion percentage. Takeout entries count as opened/listened events, not confirmed completed songs.
- **Top artist/song/album:** count normalized play events, but show data coverage and any source exclusions.
- **Year boundaries:** store timestamps in UTC; calculate the recap year using the profile's configured IANA timezone. The year should be chosen based on the user's local listening date.
- **Cross-service matching:** the same track played on both services contributes two listens to combined platform usage, but should map to one canonical recording for combined top-track rankings if the match is high-confidence.

The recap should show caveats such as “listening time available for Plexamp only” or “YouTube Music history imported through Takeout” when that is the truth.

---

## 4. Website experience and animations

### Recommended navigation

- `/` — Media Wrapped home with year cards, source-connection health and latest sync.
- `/wrapped/:year` — the full-screen story for the selected year.
- `/settings/sources` — connector status, setup/reconnect, import Google Takeout ZIP.
- `/history` — optional searchable listening history for debugging and trust.

### Suggested recap sequence

1. Opening cover: “Your Year in Sound — 2026”.
2. Combined listening overview: plays and minutes with explicit source coverage.
3. Your top artist.
4. Your top track, with a play/open action.
5. Your top albums.
6. Month-by-month listening pattern.
7. Plexamp versus YouTube Music share.
8. A “repeat anthem” / most replayed track moment.
9. A surprise insight based on validated statistics.
10. Final recap card with restart, share/export, and year navigation.

Use a consistent story-scene component with progress, keyboard/touch navigation, reduced-motion support, accessible pause controls, and a visible “skip animation” option. Keep it responsive for phone and desktop.

### How to handle music playback

- For YouTube Music tracks, save the underlying video ID when available. The official YouTube IFrame Player API supports embedding and controlling a YouTube player from a website, including queue/play/pause and player events. This is the realistic first option for in-page playback of tracks with available embeddable YouTube videos. It is an embedded YouTube player, not an unrestricted YouTube Music stream. Browser autoplay rules mean playback should be initiated by a user action.
- For Plexamp/local tracks, the MVP should provide an “Open in Plexamp” or “Open in Plex” action where a reliable link/URI is available. Do not expose a raw Plex token in the browser or assume a direct stream URL is safe. Full in-page Plex playback/control can be investigated as a later feature using Plex's documented player/queue APIs and the user's chosen player.

Official YouTube IFrame API:
- https://developers.google.com/youtube/iframe_api_reference

### The role of the local AI in visual design

Do not ask the LLM to generate arbitrary code or a brand-new page every time somebody opens a year. That would be slower, less consistent, harder to test, and could make the statistics untrustworthy.

Better separation:

- OpenCode/local AI builds and improves the React story components, animations, theme, illustrations, and layout at development time.
- The app's statistics engine computes exact values from stored events.
- The local LLM can optionally generate short “your listening personality” text or captions from a compact JSON summary containing only verified metrics.
- The frontend renders the recap with prebuilt components and the persisted yearly snapshot.

This produces the interactive Wrapped experience while keeping AI out of the critical arithmetic path.

---

## 5. Hermes Agent integration

Hermes should be an operator of the app, not the place where the app's data or credentials live.

Current Hermes Agent documentation describes MCP support for local stdio servers and remote HTTP MCP servers. MCP tools can be filtered so the agent sees only selected operations. The project should expose a small, purpose-built MCP surface, not the database or shell.

Suggested read tools:

- `get_media_wrapped_status`
- `list_recap_years`
- `get_year_summary(year)`
- `get_source_health`
- `get_recent_sync_runs`

Suggested controlled actions:

- `sync_source(source, dry_run)`
- `preview_recap(year)`
- `recompute_recap(year)`
- `regenerate_recap_narrative(year)`

Require confirmation for actions that change configuration, delete data, alter profile mappings, or overwrite a saved recap. Do not provide general SQL execution or arbitrary file write/delete tools through this MCP server.

**Credential boundary:** Plex tokens, Tautulli API keys, YouTube Music browser headers/cookies, and the app's encryption key must remain in the backend's secret store or Docker secrets. Hermes should receive only tool results. A tool such as `sync_source("ytmusic")` should make the backend use its own stored credentials; the secret itself must never be returned to Hermes.

Hermes MCP documentation:
- https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mcp.md
- https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/mcp-config-reference.md

OpenCode's current agent documentation describes primary agents and subagents, project-level `.opencode/agents/` definitions, and launching child sessions through the subagent tool. The local orchestrator prompt should ask it to delegate independent research to the configured Qwen agents and then reconcile their findings.

OpenCode source:
- https://opencode.ai/docs/agents/

---

## 6. TrueNAS/Docker deployment recommendation

Keep the first deployment intentionally small:

- One app container that serves the built frontend, FastAPI routes, scheduled sync and recap generation.
- One persistent dataset mount, for example `/mnt/apps/apps/media-wrapped/data:/data`.
- SQLite database stored under `/data` with WAL enabled.
- Existing Plex and Tautulli containers accessed over a trusted internal Docker network or their stable LAN addresses.
- YouTube Music auth configuration mounted as a read-only secret file or supplied through a secure setup process.
- Optional MCP endpoint exposed only on the internal Docker network to the Hermes Agent container.

No Redis, separate Postgres container, vector database, or new model container is needed for the MVP. If the app later becomes multi-user/heavy-concurrency, migrate from SQLite to PostgreSQL at that point.

Keep the web UI private to the LAN initially. If accessed remotely, use an authenticated reverse proxy with HTTPS. Do not publish connector credentials to the client or write credentials to logs. Avoid host networking unless there is a concrete network-discovery problem.

For the actual Compose file, the local agent must inspect the current TrueNAS app directory and existing Docker networks before deciding service names, ports, and network declarations. Do not invent IP addresses or assume Tautulli is installed.

---

## 7. Implementation/test sequence recommended for the local coding agents

This is a technical direction, not a finalized implementation plan. The project owner should review it before code is generated.

### Phase A — Connector feasibility spike

- Inspect the current project directory and Docker network names without printing secrets.
- Verify a Tautulli `get_history` request can return music track history and useful duration/player fields.
- Verify the PMS history endpoint as a fallback and confirm pagination.
- Test `ytmusicapi.get_history()` using a supplied auth configuration, record history depth and `played` field shape, and confirm whether repeated polls overlap.
- Build/inspect a Takeout JSON fixture, filter `header == "YouTube Music"`, and test timezone conversion.
- Do not use live credentials in source code, fixtures, screenshots or agent reports.

### Phase B — Data model and ingestion

- Implement provider adapters that normalize events into `play_events`.
- Use unique dedupe keys and overlap polling.
- Add Takeout ZIP/JSON import with a preview of entries and rejected rows before import.
- Add sync-run reporting and connector health.
- Ensure a repeated sync imports zero duplicates.

### Phase C — Statistics and data quality

- Implement year/timezone bucketing, artist/song aggregation, service-share breakdown and month patterns.
- Separate exact metrics from estimates and unavailable data.
- Add tests for duplicate imports, repeated same-song plays, DST/timezone boundaries, missing artists and uncertain track matches.
- Persist yearly snapshots.

### Phase D — Website and recap

- Build home/year cards, story route, responsive story-scene player, touch/keyboard navigation, reduced motion and pause/skip controls.
- Use the deterministic statistics output as the only metric input.
- Add YouTube embed playback where allowed and Plexamp/Plex open actions for local tracks.
- Add visual fixtures/sample data so the UI can be designed before real source credentials are connected.

### Phase E — Hermes MCP integration

- Expose the small allowlisted MCP tool set.
- Keep all source credentials backend-only.
- Test that Hermes can query years/status, request sync, and preview a recap.
- Test that the agent cannot read tokens, execute arbitrary SQL, or silently delete/overwrite data.

### Acceptance tests for the first usable version

1. A Plexamp test play appears in the database with the expected player, artist, track and timestamp.
2. A YouTube Music Takeout file imports only YouTube Music entries, not regular YouTube video history.
3. A subsequent sync/import of the same records creates no duplicate plays.
4. One play of the same canonical track on each service counts as two service plays and one combined canonical-track ranking event per play (two total plays).
5. The app labels duration as unavailable where the source does not supply it.
6. The year route is generated from stored snapshot data and still works if a source API is temporarily offline.
7. No API key, cookie, token, or secret appears in browser responses, logs, model prompts, or recap exports.
8. Hermes can inspect status and request safe actions through MCP without receiving source credentials.

---

## 8. Risks and open questions for the local server audit

- Is Tautulli already installed, and if so, what is its internal Docker service name/port and version?
- Does its history contain the desired Plexamp user and the full historical range you want?
- Does the YouTube Music account's `ytmusicapi.get_history()` response go back far enough for the desired backfill? If not, Takeout is necessary.
- Is YouTube Music history enabled, and what auto-delete period is configured?
- Should the first version be strictly personal, or do you want separate profiles from day one?
- Do you want playback inside the recap for both providers in the first release, or is YouTube embedded playback plus Plexamp deep-link acceptable initially?
- Which LAN hostname/URL and Docker network should the app use to reach Hermes, Strata, Plex and Tautulli? These must be discovered from the real environment, not guessed.

## 9. Research source index

1. Plex Media Server API — https://developer.plex.tv/pms/
2. Plex authentication token — https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/
3. Tautulli API reference — https://docs.tautulli.com/api-reference
4. Plex Webhooks — https://support.plex.tv/articles/115002267687-webhooks/
5. YouTube Data API revision history (`watchHistoryNotAccessible`) — https://developers.google.com/youtube/data/revision_history
6. ytmusicapi Library API (`get_history`) — https://ytmusicapi.readthedocs.io/en/latest/reference/library.html
7. ytmusicapi browser authentication — https://ytmusicapi.readthedocs.io/en/stable/setup/browser.html
8. ytmusicapi package — https://pypi.org/project/ytmusicapi/
9. YouTube Music Google Takeout history notes — https://depth.fm/guides/youtube-music-history
10. YouTube IFrame Player API — https://developers.google.com/youtube/iframe_api_reference
11. MusicBrainz API — https://musicbrainz.org/doc/MusicBrainz_API
12. MusicBrainz rate limiting — https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting
13. Hermes Agent MCP guide — https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mcp.md
14. Hermes Agent MCP config reference — https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/mcp-config-reference.md
15. OpenCode agents/subagents — https://opencode.ai/docs/agents/

---

## Bottom line

The easiest trustworthy first version is **Tautulli + `ytmusicapi` + Google Takeout + FastAPI/React + SQLite + Hermes MCP**. Keep sync and statistics deterministic; let the local AI build the visual story and write optional narration. Make YouTube Music connector health and source-data limitations visible, and keep every credential on the server side.
