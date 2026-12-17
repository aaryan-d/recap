# Media Wrapped

Private, self-hosted annual listening recap: pulls history from Plex and YouTube
Music (via Tautulli), summarizes it, and renders an animated recap.

Skeleton repository — no real implementation yet. See `docs/` (owned separately)
for design notes and findings.

## Run locally

Backend (requires Python 3.12):

```sh
cd backend
python -m venv .venv
.venv\Scripts\activate      # Windows
pip install -e .
uvicorn app.main:app --reload
```

Frontend (requires Node):

```sh
cd frontend
npm install
npm run dev
```

`GET /api/health` returns `{"status":"ok"}`.