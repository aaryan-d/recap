# probes/ — throwaway connector-validation scripts (M1 spike)

Owned by the research-validation task; see `docs/research-validation.md` for
the full findings, verdicts, and source citations. These scripts are
**throwaway** — not part of the app. They were compiled and exercised for
`--help`/missing-env/fixture paths only; they have NOT been run against live
services (no credentials existed at validation time).

## Scripts

| Script | Purpose | Env vars |
|--------|---------|----------|
| `probe_tautulli.py` | Tautulli `cmd=get_history` (media_type=track): pagination, fields, earliest row | `TAUTULLI_URL`, `TAUTULLI_API_KEY` |
| `probe_pms_history.py` | PMS `GET /status/sessions/history/all`: fields, type histogram, historyKey uniqueness | `PMS_URL`, `PMS_TOKEN` |
| `probe_ytmusicapi.py` | ytmusicapi auth validation + history depth/`played`/duration measurement | `YTMUSIC_AUTH_FILE` |
| `takeout_fixture.py` | Parse Takeout `watch-history.json`, filter `header == "YouTube Music"` | none (file argument) |

## Rules

- Credentials come from environment variables ONLY; secret values are never
  printed (Tautulli key is sent as an `X-Api-Key` header, never a query
  param; ytmusicapi auth file contents are never logged).
- Python 3.12+; stdlib + `requests` only (the ytmusicapi probe imports
  `ytmusicapi`, the library under test).
- Exit codes: `0` ok, `1` unexpected error, `2` missing env/file, `3` network,
  `4` auth rejected/suspect, `5` bad response shape, `6` missing dependency.

## Quick start

```powershell
python -m py_compile probes\*.py          # syntax check
python probes\takeout_fixture.py          # runs against the synthetic fixture
python probes\probe_tautulli.py --help    # then set env vars and run for real
```

`fixtures/watch-history-sample.json` is SYNTHETIC data (titles and IDs are
fake), shaped after Google's documented Takeout activity-record schema.
