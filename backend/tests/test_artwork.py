"""Artwork proxy tests (M4).

Plex artwork fetch is mocked with httpx.MockTransport — no network, no
live credentials. Token values used here are synthetic placeholders only.
Verifies: proxy returns the cached image; disk cache serves without PMS;
YTM sources redirect to the public thumbnail; placeholder fallback when
artwork/credentials are missing; and the PMS token NEVER appears in any
response (body or headers) nor in any outbound URL.
"""

from __future__ import annotations

import base64

import httpx
import pytest
from fastapi.testclient import TestClient

from app.artwork import ArtworkCache, ArtworkService, get_artwork_service
from app.main import app

# 1x1 transparent PNG — synthetic bytes, not a real image asset.
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
FAKE_TOKEN = "SYNTHETIC-TOKEN-NOT-REAL"  # clearly fake, for assertion only


def make_pms_client(
    log: list, *, metadata_status: int = 200, with_thumb: bool = True
) -> httpx.Client:
    """MockTransport PMS: metadata lookup -> thumb URL -> image bytes."""

    def handler(request: httpx.Request) -> httpx.Response:
        # Record URL + headers so tests can assert the token never rides
        # in a URL and is sent as a header.
        log.append((str(request.url), dict(request.headers)))
        path = request.url.path
        if path == "/library/metadata/900001":
            if metadata_status != 200:
                return httpx.Response(metadata_status)
            if not with_thumb:
                return httpx.Response(
                    200, json={"MediaContainer": {"Metadata": [{"ratingKey": 900001}]}}
                )
            return httpx.Response(
                200,
                json={
                    "MediaContainer": {
                        "Metadata": [
                            {"thumb": "/library/metadata/900001/thumb/synthetic.png"}
                        ]
                    }
                },
            )
        if path.startswith("/library/metadata/900001/thumb"):
            return httpx.Response(
                200, content=PNG_BYTES, headers={"content-type": "image/png"}
            )
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def client_factory():
    """Override the artwork service dependency; restore afterwards."""

    def _make(service: ArtworkService) -> TestClient:
        app.dependency_overrides[get_artwork_service] = lambda: service
        return TestClient(app)

    yield _make
    app.dependency_overrides.pop(get_artwork_service, None)


def test_plex_proxy_returns_image_and_caches_in_memory(tmp_path, client_factory):
    log: list = []
    service = ArtworkService(
        pms_url="http://pms.invalid",
        token=FAKE_TOKEN,
        http=make_pms_client(log),
        cache=ArtworkCache(tmp_path),
    )
    client = client_factory(service)

    r1 = client.get("/api/artwork/900001", params={"source": "tautulli"})
    assert r1.status_code == 200
    assert r1.content == PNG_BYTES
    assert r1.headers["content-type"].startswith("image/png")
    assert len(log) == 2  # metadata lookup + thumbnail fetch

    # Second request: served from the in-memory cache — no new PMS calls.
    r2 = client.get("/api/artwork/900001", params={"source": "tautulli"})
    assert r2.status_code == 200
    assert r2.content == PNG_BYTES
    assert len(log) == 2


def test_disk_cache_serves_without_touching_pms(tmp_path, client_factory):
    log1: list = []
    service1 = ArtworkService(
        pms_url="http://pms.invalid",
        token=FAKE_TOKEN,
        http=make_pms_client(log1),
        cache=ArtworkCache(tmp_path),
    )
    client_factory(service1).get("/api/artwork/900001", params={"source": "pms"})
    assert len(log1) == 2
    assert (tmp_path / "900001.img").exists()  # persisted on disk

    # Fresh service (empty memory cache) pointed at the same disk dir.
    log2: list = []
    service2 = ArtworkService(
        pms_url="http://pms.invalid",
        token=FAKE_TOKEN,
        http=make_pms_client(log2),
        cache=ArtworkCache(tmp_path),
    )
    client = client_factory(service2)
    r = client.get("/api/artwork/900001", params={"source": "pms"})
    assert r.status_code == 200
    assert r.content == PNG_BYTES
    assert r.headers["content-type"].startswith("image/png")  # sniffed on read
    assert log2 == []  # disk hit — PMS never contacted


def test_ytm_sources_redirect_to_public_thumbnail():
    client = TestClient(app)  # no override needed: YTM path needs no service
    for source, vid in (
        ("ytmusicapi", "SYNTHVID000003"),
        ("takeout", "SYNTHVID000004"),
    ):
        # follow_redirects=False: assert on the 302 itself (the thumbnail
        # URL is public; no service/credential involved).
        r = client.get(
            f"/api/artwork/{vid}",
            params={"source": source},
            follow_redirects=False,
        )
        assert r.status_code == 302
        assert r.headers["location"] == f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"


def test_placeholder_when_no_credentials(tmp_path):
    log: list = []
    service = ArtworkService(
        pms_url=None,
        token=None,
        http=make_pms_client(log),
        cache=ArtworkCache(tmp_path),
    )
    client = TestClient(app)
    app.dependency_overrides[get_artwork_service] = lambda: service
    try:
        r = client.get("/api/artwork/900001", params={"source": "tautulli"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/svg+xml")
        assert b"<svg" in r.content
        assert log == []  # no network without credentials
    finally:
        app.dependency_overrides.pop(get_artwork_service, None)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"metadata_status": 404},  # item not found on PMS
        {"with_thumb": False},  # metadata without a thumb attribute
    ],
)
def test_placeholder_when_fetch_fails(tmp_path, kwargs):
    log: list = []
    service = ArtworkService(
        pms_url="http://pms.invalid",
        token=FAKE_TOKEN,
        http=make_pms_client(log, **kwargs),
        cache=ArtworkCache(tmp_path),
    )
    app.dependency_overrides[get_artwork_service] = lambda: service
    try:
        r = TestClient(app).get("/api/artwork/900001", params={"source": "tautulli"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/svg+xml")
        assert b"<svg" in r.content
    finally:
        app.dependency_overrides.pop(get_artwork_service, None)


def test_token_never_exposed(tmp_path):
    """The PMS token must never appear in a response body/header, and must
    be sent as an HTTP header — never as a URL query parameter."""
    log: list = []
    service = ArtworkService(
        pms_url="http://pms.invalid",
        token=FAKE_TOKEN,
        http=make_pms_client(log),
        cache=ArtworkCache(tmp_path),
    )
    app.dependency_overrides[get_artwork_service] = lambda: service
    try:
        client = TestClient(app)
        responses = [
            client.get("/api/artwork/900001", params={"source": "tautulli"}),
            client.get("/api/artwork/900001", params={"source": "pms"}),  # cache hit
            client.get("/api/artwork/999999", params={"source": "tautulli"}),  # 404 path
        ]
        for r in responses:
            assert FAKE_TOKEN not in r.text
            assert FAKE_TOKEN not in str(r.headers)

        # Outbound requests: header auth only, token never in any URL.
        assert len(log) >= 2
        for url, headers in log:
            assert FAKE_TOKEN not in url
            assert headers.get("x-plex-token") == FAKE_TOKEN
    finally:
        app.dependency_overrides.pop(get_artwork_service, None)


def test_bad_source_and_bad_id_rejected(tmp_path):
    service = ArtworkService(
        pms_url="http://pms.invalid",
        token=FAKE_TOKEN,
        http=make_pms_client([]),
        cache=ArtworkCache(tmp_path),
    )
    app.dependency_overrides[get_artwork_service] = lambda: service
    try:
        client = TestClient(app)
        # Unknown source -> 400
        assert client.get("/api/artwork/900001", params={"source": "spotify"}).status_code == 400
        # Missing source -> 422
        assert client.get("/api/artwork/900001").status_code == 422
        # Path-traversal-ish id -> 400
        assert client.get(
            "/api/artwork/..%2Fetc%2Fpasswd", params={"source": "pms"}
        ).status_code in (400, 404)
    finally:
        app.dependency_overrides.pop(get_artwork_service, None)