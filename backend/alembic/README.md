# Alembic migrations

Migrations live in `alembic/versions/`. The database URL is NOT in
`alembic.ini` — `alembic/env.py` reads `DATABASE_URL` from the environment
(see `app/config.py`). Never commit real credentials.

Run from `backend/`:

    alembic upgrade head      # apply
    alembic downgrade -1      # revert one revision

Current revisions:
- `0001_initial_schema` — full M2 schema (profiles, source_connections,
  raw_events, tracks, track_source_ids, manual_overrides, play_events,
  sync_runs, sync_cursors, yearly_recaps, audit_log).
