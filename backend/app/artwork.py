"""Artwork proxy + cache for the recap frontend (M4).

Plex artwork URLs require auth (X-Plex-Token), so they must NEVER be
hot-linked from the browser (docs/technical-decisions.md §8). This module
proxies Plex artwork server-side:

    GET /api/artwork/{provider_item_id}?source=<source_type>

- Plex sources (tautulli/pms): fetch metadata -> thumb from the Plex Media
  Server with the X-Plex-Token HEADER (PMS_TOKEN from env — never placed in
  a URL, never logged, never returned to the browser), cache the image
  in-memory + on disk (backend/.artwork_cache/, override via
  ARTWORK_CACHE_DIR), and return the bytes with the correct content type.
- YTM sources (ytmusicapi/takeout): redirect (302) to the PUBLIC YouTube
  thumbnail https://i.ytimg.com/vi/<videoId>/hqdefault.jpg — no
  credentials involved.
- No credentials / artwork missing / fetch failed: return a generated
  solid-color SVG placeholder (HTTP 200) so the frontend degrades
  gracefully instead of showing a broken image.
"""

from __future__ import annotations

import logging
import os
import re
from collections import OrderedDict
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
from fastapi import Depends, HTTPException, Query, Response
from fastapi.responses import RedirectResponse

log = logging.getLogger(__name__)

# backend/.artwork_cache by default; override with ARTWORK_CACHE_DIR.
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / ".artwork_cache"
MEMORY_CACHE_LIMIT = 512

PLEX_SOURCES = frozenset({"tautulli", "pms"})
YTM_SOURCES = frozenset({"ytmusicapi", "takeout"})

_YTIMG_THUMBNAIL = "https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"

# Deterministic solid-color placeholder (a simple music note) — generated
# server-side, contains no secrets and no external references.
PLACEHOLDER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300" '
    'viewBox="0 0 300 300">'
    '<rect width="300" height="300" fill="#232733"/>'
    '<circle cx="138" cy="196" r="36" fill="#5a6277"/>'
    '<rect x="166" y="66" width="14" height="130" rx="7" fill="#5a6277"/>'
    '<path d="M180 66 l56 16 v26 l-56 -16 z" fill="#5a6277"/>'
    "</svg>"
).encode("utf-8")
PLACEHOLDER_MEDIA_TYPE = "image/svg+xml"

# provider_item_id is used to build a Plex metadata URL: restrict it to a
# safe character set (no traversal, no query injection).
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate_provider_item_id(value: str) -> bool:
    return bool(_ID_RE.match(value or ""))


def ytm_thumbnail_url(video_id: str) -> str:
    """Public YouTube thumbnail URL — no credentials, safe to expose."""
    return _YTIMG_THUMBNAIL.format(video_id=video_id)


def artwork_url_for(source_type: str, provider_item_id: str | None) -> str | None:
    """Public-facing artwork URL for a play (technical-decisions.md §8).

    - YTM: the public thumbnail URL (used directly by the frontend).
    - Plex: the backend proxy URL (Plex artwork requires auth — the token
      never leaves the server).
    - None when there is no provider_item_id.
    """
    if not provider_item_id:
        return None
    if source_type in YTM_SOURCES:
        return ytm_thumbnail_url(provider_item_id)
    if source_type in PLEX_SOURCES:
        return f"/api/artwork/{quote(provider_item_id)}?source={source_type}"
    return None


def _sniff_content_type(data: bytes) -> str:
    """Content type from magic bytes (the disk cache stores raw bytes)."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


class ArtworkCache:
    """In-memory (LRU-ish) + on-disk artwork cache.

    Disk stores raw bytes only; the content type is sniffed on read
    (deterministic for the common image types Plex serves).
    """

    def __init__(
        self, directory: Path | None = None, memory_limit: int = MEMORY_CACHE_LIMIT
    ):
        self._directory = Path(directory) if directory else DEFAULT_CACHE_DIR
        self._memory_limit = memory_limit
        self._memory: OrderedDict[str, tuple[bytes, str]] = OrderedDict()

    # -- memory --

    def get_memory(self, key: str) -> tuple[bytes, str] | None:
        return self._memory.get(key)

    def set_memory(self, key: str, data: bytes, content_type: str) -> None:
        self._memory[key] = (data, content_type)
        self._memory.move_to_end(key)
        while len(self._memory) > self._memory_limit:
            self._memory.popitem(last=False)

    # -- disk --

    def get_disk(self, key: str) -> tuple[bytes, str] | None:
        try:
            data = self._disk_path(key).read_bytes()
        except OSError:
            return None
        if not data:
            return None
        return data, _sniff_content_type(data)

    def set_disk(self, key: str, data: bytes) -> None:
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            self._disk_path(key).write_bytes(data)
        except OSError as exc:
            # Disk cache is best-effort; memory cache still works.
            log.warning(
                "artwork disk cache write failed (%s); memory cache only",
                type(exc).__name__,
            )

    def _disk_path(self, key: str) -> Path:
        # key is already restricted to [A-Za-z0-9_-] by the endpoint.
        return self._directory / f"{key}.img"


class ArtworkService:
    """Server-side Plex artwork fetcher. The token is used as an HTTP
    HEADER only — never in a URL, never logged, never returned."""

    def __init__(
        self,
        pms_url: str | None = None,
        token: str | None = None,
        http: httpx.Client | None = None,
        cache: ArtworkCache | None = None,
    ):
        self._pms_url = (pms_url or "").rstrip("/")
        self._token = token
        self._http = http or httpx.Client(timeout=30.0)
        self._cache = cache or ArtworkCache()

    def fetch_plex_artwork(self, rating_key: str) -> tuple[bytes, str] | None:
        """Return (bytes, content_type) or None when unavailable.

        Cache order: memory -> disk -> PMS fetch. A None result means the
        caller should serve the placeholder.
        """
        cached = self._cache.get_memory(rating_key)
        if cached is not None:
            return cached
        on_disk = self._cache.get_disk(rating_key)
        if on_disk is not None:
            data, content_type = on_disk
            self._cache.set_memory(rating_key, data, content_type)
            return on_disk
        if not self._pms_url or not self._token:
            # No credentials configured: graceful placeholder, no network.
            return None
        fetched = self._fetch_from_pms(rating_key)
        if fetched is None:
            return None
        data, content_type = fetched
        self._cache.set_memory(rating_key, data, content_type)
        self._cache.set_disk(rating_key, data)
        return fetched

    def _fetch_from_pms(self, rating_key: str) -> tuple[bytes, str] | None:
        # 1) Metadata lookup: GET /library/metadata/<rating_key> (header auth).
        try:
            meta = self._http.get(
                f"{self._pms_url}/library/metadata/{rating_key}",
                headers={"X-Plex-Token": self._token, "Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            log.warning(
                "plex artwork metadata fetch failed (%s)", type(exc).__name__
            )
            return None
        if meta.status_code != 200:
            log.info(
                "plex artwork metadata HTTP %s for item %s",
                meta.status_code,
                rating_key,
            )
            return None

        thumb = None
        try:
            metadata = meta.json().get("MediaContainer", {}).get("Metadata") or []
            if metadata and isinstance(metadata[0], dict):
                thumb = metadata[0].get("thumb")
        except ValueError:
            thumb = None
        if not thumb:
            return None

        # 2) Fetch the thumbnail image (still header auth).
        url = (
            thumb
            if thumb.startswith(("http://", "https://"))
            else self._pms_url + thumb
        )
        headers: dict[str, str] = {}
        # Send the token ONLY to the Plex server's own origin — never to a
        # different host, and never as a URL query parameter.
        if urlsplit(url).netloc == urlsplit(self._pms_url).netloc:
            headers["X-Plex-Token"] = self._token
        try:
            image = self._http.get(url, headers=headers)
        except httpx.HTTPError as exc:
            log.warning(
                "plex artwork image fetch failed (%s)", type(exc).__name__
            )
            return None
        if image.status_code != 200 or not image.content:
            return None
        content_type = (image.headers.get("content-type") or "").split(";")[0].strip()
        if not content_type.startswith("image/"):
            content_type = _sniff_content_type(image.content)
        return image.content, content_type


# Shared across service instances so the in-memory cache persists between
# requests within one process.
_shared_cache = ArtworkCache()
_service: ArtworkService | None = None


def get_artwork_service() -> ArtworkService:
    """FastAPI dependency. Built lazily from env settings (PMS_URL,
    PMS_TOKEN, ARTWORK_CACHE_DIR). Tests override this via
    app.dependency_overrides."""
    global _service
    if _service is None:
        from app.config import get_settings

        settings = get_settings()
        cache_dir = os.environ.get("ARTWORK_CACHE_DIR")
        _service = ArtworkService(
            pms_url=settings.pms_url,
            token=settings.pms_token,
            cache=ArtworkCache(Path(cache_dir)) if cache_dir else _shared_cache,
        )
    return _service