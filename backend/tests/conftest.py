"""Test configuration.

Integration tests run against a REAL PostgreSQL (throwaway container on
port 55432, started with:

    docker run -d --name recap-test-db -e POSTGRES_PASSWORD=test \
        -p 55432:5432 postgres:16-alpine

No live credentials, no network to any external service: all source APIs
are simulated with httpx.MockTransport or injected fake clients fed by
synthetic fixtures under tests/fixtures/.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

# Must be set before app.config is used anywhere.
TEST_DB_URL = "postgresql+psycopg://postgres:test@127.0.0.1:55432/recap_test"
os.environ["DATABASE_URL"] = TEST_DB_URL

import httpx
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

FIXTURES = Path(__file__).parent / "fixtures"

TRUNCATE_SQL = text(
    """
    TRUNCATE TABLE
        audit_log, yearly_recaps, sync_cursors, sync_runs, play_events,
        manual_overrides, track_source_ids, tracks, raw_events,
        source_connections, profiles
    RESTART IDENTITY CASCADE
    """
)


def load_fixture(name: str):
    path = FIXTURES / name
    if name.endswith(".json"):
        return json.loads(path.read_text(encoding="utf-8"))
    return path.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def engine():
    """Create the test database (if needed) and run the Alembic migration."""
    admin_url = TEST_DB_URL.rsplit("/", 1)[0] + "/postgres"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT", pool_pre_ping=True)
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = 'recap_test'")
        ).first()
        if not exists:
            conn.execute(text("CREATE DATABASE recap_test"))
    admin.dispose()

    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(cfg, "head")

    eng = create_engine(TEST_DB_URL, pool_pre_ping=True, future=True)
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    # Clean slate for every test.
    s = factory()
    s.execute(TRUNCATE_SQL)
    s.commit()
    s.close()
    return factory


@pytest.fixture
def session(session_factory):
    s = session_factory()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def profile_id(session):
    from app.models import Profile

    p = Profile(name="Synthetic Profile", timezone="America/New_York")
    session.add(p)
    session.commit()
    return p.id


# ---------------------------------------------------------------------------
# Fake source clients (no network)
# ---------------------------------------------------------------------------


def make_tautulli_client(rows: list[dict], page_size: int = 100):
    """httpx client whose MockTransport serves Tautulli get_history pages."""

    def handler(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params.get("start", "0"))
        length = int(request.url.params.get("length", str(page_size)))
        window = rows[start : start + length]
        body = {"response": {"data": {"rows": window}}}
        return httpx.Response(200, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def make_pms_client(body_text: str, content_type: str = "application/xml"):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=body_text, headers={"content-type": content_type})

    return httpx.Client(transport=httpx.MockTransport(handler))


def make_tautulli_adapter(rows: list[dict] | None = None):
    from app.adapters.tautulli import TautulliAdapter

    rows = rows if rows is not None else load_fixture("tautulli_history.json")["response"]["data"]["rows"]
    return TautulliAdapter(
        base_url="http://tautulli.invalid",
        api_key="SYNTHETIC-KEY-NOT-REAL",
        http=make_tautulli_client(rows),
    )


def make_pms_adapter():
    from app.adapters.pms import PmsAdapter

    return PmsAdapter(
        base_url="http://pms.invalid",
        token="SYNTHETIC-TOKEN-NOT-REAL",
        http=make_pms_client(load_fixture("pms_history.xml")),
    )


def make_sync_engine(session_factory, adapters: dict):
    from app.sync.engine import SyncEngine

    return SyncEngine(session_factory=session_factory, adapters=adapters)
