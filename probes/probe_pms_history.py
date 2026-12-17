#!/usr/bin/env python3
"""Throwaway probe: Plex Media Server playback history.

GET {PMS_URL}/status/sessions/history/all, authenticated with the X-Plex-Token
request header. The official PMS API notes that "Pagination should be used on
this endpoint" (https://developer.plex.tv/pms/); container pagination is done
via the X-Plex-Container-Start / X-Plex-Container-Size headers (the convention
used by python-plexapi). JSON is requested via Accept; XML is parsed as a
fallback if the server ignores it.

Credentials from environment variables ONLY and never printed:

    PMS_URL     e.g. http://192.168.0.10:32400
    PMS_TOKEN   Plex token (owner account recommended - admins see all users,
                non-admins only their own history)

Read-only. Prints field names and counts ONLY - no titles, account IDs, or
device IDs. Also reports:
  * a type histogram (movie/episode/track/...) to confirm type=track rows
  * the viewedAt range (earliest/latest epoch -> UTC ISO)
  * historyKey uniqueness (dedupe-field claim B1)
  * whether any duration/completion-like field exists (claim B2)

Exit codes:
    0  probe completed successfully
    1  unexpected error
    2  missing required environment variable
    3  network/connection error
    4  authentication rejected (bad token)
    5  unexpected response shape (neither JSON MediaContainer nor XML)
    6  missing dependency (requests)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from typing import Any

try:
    import requests
except ImportError:  # pragma: no cover
    print("error: 'requests' is required (pip install requests)", file=sys.stderr)
    sys.exit(6)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_MISSING_ENV = 2
EXIT_NETWORK = 3
EXIT_AUTH = 4
EXIT_BAD_RESPONSE = 5
EXIT_MISSING_DEP = 6

# Claimed fields from claim B1 (developer.plex.tv / plexapi.dev / Plexopedia).
_CLAIMED_FIELDS = (
    "historyKey",
    "ratingKey",
    "librarySectionID",
    "title",
    "type",
    "thumb",
    "viewedAt",
    "accountID",
    "deviceID",
)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Probe GET /status/sessions/history/all on a Plex Media Server. "
        "Requires PMS_URL and PMS_TOKEN in the environment.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--page-size", type=int, default=50,
        help="container page size (default: 50)",
    )
    parser.add_argument(
        "--max-pages", type=int, default=10,
        help="safety cap on pages fetched (default: 10)",
    )
    parser.add_argument(
        "--timeout", type=float, default=20.0,
        help="per-request timeout in seconds (default: 20)",
    )
    parser.add_argument(
        "--sort", default="viewedAt:asc",
        help="sort parameter, e.g. 'viewedAt:asc' or 'viewedAt:desc' (default: viewedAt:asc)",
    )
    return parser.parse_args(argv)


def _epoch_to_iso(value: Any) -> str | None:
    try:
        ts = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _parse_json_page(text: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    body = json.loads(text)
    container = body.get("MediaContainer")
    if not isinstance(container, dict):
        raise ValueError("JSON body has no MediaContainer object")
    items = [item for item in (container.get("Metadata") or []) if isinstance(item, dict)]
    return container, items


def _parse_xml_page(text: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    root = ET.fromstring(text)
    if root.tag != "MediaContainer":
        raise ValueError(f"XML root is {root.tag!r}, expected MediaContainer")
    items = [dict(child.attrib) for child in root if child.tag != "MediaContainer"]
    return root.attrib, items


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    base_url = os.environ.get("PMS_URL", "").strip()
    token = os.environ.get("PMS_TOKEN", "").strip()
    missing = [
        name for name, value in (("PMS_URL", base_url), ("PMS_TOKEN", token)) if not value
    ]
    if missing:
        print(f"error: missing required environment variable(s): {', '.join(missing)}", file=sys.stderr)
        print("Set them in the environment only (never in files/commits). "
              "See docs/research-validation.md for the credential checklist.", file=sys.stderr)
        return EXIT_MISSING_ENV

    url = base_url.rstrip("/") + "/status/sessions/history/all"
    headers = {
        "X-Plex-Token": token,
        "Accept": "application/json",
    }

    print(f"probing {url}")
    print("auth: X-Plex-Token header (token value never printed)")
    print(f"sort: {args.sort}")

    offset = 0
    pages = 0
    rows_fetched = 0
    total_size: int | None = None
    field_names: set[str] = set()
    type_counts: Counter[str] = Counter()
    history_keys: set[str] = set()
    earliest: int | None = None
    latest: int | None = None
    pagination_honored = True

    while pages < args.max_pages:
        headers["X-Plex-Container-Start"] = str(offset)
        headers["X-Plex-Container-Size"] = str(args.page_size)

        try:
            response = requests.get(url, params={"sort": args.sort}, headers=headers, timeout=args.timeout)
        except requests.RequestException as exc:
            print(f"error: network failure talking to PMS ({type(exc).__name__}). "
                  "Check PMS_URL and reachability.", file=sys.stderr)
            return EXIT_NETWORK

        if response.status_code in (401, 403):
            print(f"error: HTTP {response.status_code} - authentication rejected. "
                  "Check PMS_TOKEN (owner token recommended).", file=sys.stderr)
            return EXIT_AUTH

        container: dict[str, Any]
        items: list[dict[str, Any]]
        content_type = response.headers.get("Content-Type", "")
        if "json" in content_type.lower():
            try:
                container, items = _parse_json_page(response.text)
            except (ValueError, json.JSONDecodeError):
                print("error: JSON response did not contain a MediaContainer object.", file=sys.stderr)
                return EXIT_BAD_RESPONSE
        else:
            try:
                container, items = _parse_xml_page(response.text)
            except ET.ParseError:
                print(f"error: response is neither JSON nor XML (HTTP {response.status_code}). "
                      "Wrong URL or a proxy in front?", file=sys.stderr)
                return EXIT_BAD_RESPONSE

        try:
            reported_total = container.get("totalSize")
            if reported_total is not None:
                total_size = int(reported_total)
            reported_offset = container.get("offset")
            if reported_offset is not None:
                offset = int(reported_offset)
        except (TypeError, ValueError):
            pass

        pages += 1
        if not items:
            break

        for item in items:
            field_names.update(item.keys())
            item_type = item.get("type")
            if item_type is not None:
                type_counts[str(item_type)] += 1
            history_key = item.get("historyKey")
            if history_key is not None:
                history_keys.add(str(history_key))
            try:
                ts = int(item.get("viewedAt"))
            except (TypeError, ValueError):
                continue
            if earliest is None or ts < earliest:
                earliest = ts
            if latest is None or ts > latest:
                latest = ts

        rows_fetched += len(items)
        next_offset = offset + len(items)
        if total_size is not None and next_offset >= total_size:
            break
        if next_offset <= offset:
            pagination_honored = False
            print("warning: server did not advance the container offset - "
                  "X-Plex-Container-* headers appear ignored; stopping after one page.",
                  file=sys.stderr)
            break
        offset = next_offset
    else:
        print(f"warning: stopped after {args.max_pages} pages (safety cap); "
              "history may be longer than fetched.", file=sys.stderr)

    print()
    print("=== PMS /status/sessions/history/all probe report ===")
    print(f"pages fetched:  {pages}")
    print(f"rows fetched:   {rows_fetched}")
    print(f"totalSize:      {total_size}")
    print(f"pagination:     {'container headers honored' if pagination_honored else 'NOT honored (single page only)'}")
    if earliest is not None:
        print(f"earliest viewedAt: {earliest}  ({_epoch_to_iso(earliest)})")
        print(f"latest viewedAt:   {latest}  ({_epoch_to_iso(latest)})")
    else:
        print("earliest viewedAt: n/a (no dated rows fetched)")
    print()
    print("type histogram (count of history rows per type):")
    if type_counts:
        for item_type, count in type_counts.most_common():
            print(f"  {item_type}: {count}")
        track_count = type_counts.get("track", 0)
        print(f"  -> type=track rows present: {'YES' if track_count else 'NO'}")
    else:
        print("  (none)")
    print()
    print("field names observed (values NOT printed):")
    if field_names:
        for name in sorted(field_names):
            print(f"  - {name}")
    else:
        print("  (none)")
    print()
    present = [f for f in _CLAIMED_FIELDS if f in field_names]
    missing_fields = [f for f in _CLAIMED_FIELDS if f not in field_names]
    print(f"claim B1 fields present: {', '.join(present) or '(none)'}")
    print(f"claim B1 fields missing: {', '.join(missing_fields) or '(none)'}")
    print()
    print(f"historyKey uniqueness (dedupe claim): {len(history_keys)} unique of {rows_fetched} rows")
    duration_like = sorted(
        name for name in field_names
        if any(part in name.lower() for part in ("duration", "percent", "complete", "viewOffset"))
    )
    print(f"duration/completion-like fields (claim B2 says none): {', '.join(duration_like) or '(none found)'}")
    return EXIT_OK


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(EXIT_ERROR)
