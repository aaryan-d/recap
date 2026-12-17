#!/usr/bin/env python3
"""Throwaway probe: Tautulli v2 API - cmd=get_history with media_type=track.

Part of the Media Wrapped M1 connector-validation spike (see
docs/research-validation.md). Throwaway code: not part of the app.

Credentials come from environment variables ONLY and are never printed:

    TAUTULLI_URL       base URL of the Tautulli server, e.g. http://192.168.0.10:8181
                       ("/api/v2" is appended automatically if missing)
    TAUTULLI_API_KEY   the Tautulli API key (32 hex chars)

Auth mechanism: X-Api-Key request header (supported since Tautulli v2.18.0,
per https://docs.tautulli.com/api-reference and the v2.18.0 release notes).
The legacy "apikey" query parameter is deliberately NOT used, so the key can
never leak into URLs, proxy logs, or server access logs.

The probe is strictly read-only (single command: get_history). It paginates
with start/length, prints redacted field names and a couple of sanitized
sample rows (user identifiers, IP addresses and titles redacted/truncated),
and reports the earliest row date and total counts.

Exit codes:
    0  probe completed successfully
    1  unexpected error
    2  missing required environment variable
    3  network/connection error
    4  authentication rejected (bad API key, API disabled, or Tautulli older
       than v2.18.0 which does not accept the X-Api-Key header)
    5  unexpected response shape (not the Tautulli API envelope)
    6  missing dependency (requests)
"""

from __future__ import annotations

import argparse
import os
import sys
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

REDACTED = "<redacted>"

# Fields that identify a person or device -> redacted in sample output.
_PERSONAL_FIELDS = {"user", "friendly_name", "user_id", "ip_address"}
# Free-text fields -> truncated in sample output.
_TITLE_FIELDS = {"title", "full_title", "parent_title", "grandparent_title"}
_MAX_TITLE_LEN = 40

# Claimed fields from claim A2 (docs.tautulli.com/api-reference get_history sample).
_CLAIMED_FIELDS = (
    "play_duration",
    "percent_complete",
    "product",
    "player",
    "platform",
    "started",
    "stopped",
    "rating_key",
    "row_id",
    "title",
    "parent_title",
    "grandparent_title",
    "date",
)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Probe Tautulli cmd=get_history (media_type=track). "
        "Requires TAUTULLI_URL and TAUTULLI_API_KEY in the environment.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--page-size", type=int, default=100,
        help="rows per get_history page (default: 100)",
    )
    parser.add_argument(
        "--max-pages", type=int, default=20,
        help="safety cap on pages fetched (default: 20)",
    )
    parser.add_argument(
        "--timeout", type=float, default=20.0,
        help="per-request timeout in seconds (default: 20)",
    )
    parser.add_argument(
        "--samples", type=int, default=2,
        help="number of sanitized sample rows to print (default: 2)",
    )
    parser.add_argument(
        "--grouping", choices=("0", "1"), default=None,
        help="send Tautulli 'grouping' explicitly (0 = one row per session, "
             "1 = grouped). Omit to use the server default.",
    )
    return parser.parse_args(argv)


def _sanitize(row: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a history row safe to print."""
    clean: dict[str, Any] = {}
    for key, value in row.items():
        if key in _PERSONAL_FIELDS:
            clean[key] = REDACTED
        elif key in _TITLE_FIELDS and isinstance(value, str):
            clean[key] = value if len(value) <= _MAX_TITLE_LEN else value[: _MAX_TITLE_LEN - 1] + "..."
        else:
            clean[key] = value
    return clean


def _epoch_to_iso(value: Any) -> str | None:
    try:
        ts = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    base_url = os.environ.get("TAUTULLI_URL", "").strip()
    api_key = os.environ.get("TAUTULLI_API_KEY", "").strip()
    missing = [
        name
        for name, value in (("TAUTULLI_URL", base_url), ("TAUTULLI_API_KEY", api_key))
        if not value
    ]
    if missing:
        print(f"error: missing required environment variable(s): {', '.join(missing)}", file=sys.stderr)
        print("Set them in the environment only (never in files/commits). "
              "See docs/research-validation.md for the credential checklist.", file=sys.stderr)
        return EXIT_MISSING_ENV

    url = base_url.rstrip("/")
    if not url.endswith("/api/v2"):
        url += "/api/v2"

    headers = {"X-Api-Key": api_key, "Accept": "application/json"}

    print(f"probing {url}  (cmd=get_history, media_type=track)")
    print("auth: X-Api-Key header (key value never printed)")

    start = 0
    pages = 0
    rows_fetched = 0
    field_names: set[str] = set()
    earliest: int | None = None
    latest: int | None = None
    sample_rows: list[dict[str, Any]] = []
    records_total: Any = None
    records_filtered: Any = None
    total_duration: Any = None
    play_duration_rows = 0
    duration_only_rows = 0

    while pages < args.max_pages:
        params: dict[str, str] = {
            "cmd": "get_history",
            "media_type": "track",
            "include_activity": "0",
            "order_column": "date",
            "order_dir": "asc",
            "start": str(start),
            "length": str(args.page_size),
        }
        if args.grouping is not None:
            params["grouping"] = args.grouping

        try:
            response = requests.get(url, params=params, headers=headers, timeout=args.timeout)
        except requests.RequestException as exc:
            print(f"error: network failure talking to Tautulli ({type(exc).__name__}). "
                  "Check TAUTULLI_URL and reachability.", file=sys.stderr)
            return EXIT_NETWORK

        if response.status_code in (401, 403):
            print(f"error: HTTP {response.status_code} - authentication rejected. "
                  "Check TAUTULLI_API_KEY; note header auth requires Tautulli >= v2.18.0 "
                  "(older servers only accept the apikey query parameter).", file=sys.stderr)
            return EXIT_AUTH

        try:
            body = response.json()
        except ValueError:
            print(f"error: non-JSON response (HTTP {response.status_code}). "
                  "Wrong URL, or a reverse proxy in front?", file=sys.stderr)
            return EXIT_BAD_RESPONSE

        envelope = body.get("response") if isinstance(body, dict) else None
        if not isinstance(envelope, dict):
            print("error: response is not a Tautulli API envelope (expected {'response': {...}}).",
                  file=sys.stderr)
            return EXIT_BAD_RESPONSE

        result = envelope.get("result")
        if result != "success":
            message = str(envelope.get("message") or "")
            if "apikey" in message.lower():
                print(f"error: Tautulli rejected the API key: {message}", file=sys.stderr)
                return EXIT_AUTH
            print(f"error: Tautulli returned result={result!r}: {message}", file=sys.stderr)
            return EXIT_BAD_RESPONSE

        data = envelope.get("data")
        if not isinstance(data, dict):
            print("error: unexpected get_history payload (expected object with a 'data' list).",
                  file=sys.stderr)
            return EXIT_BAD_RESPONSE

        if records_total is None:
            records_total = data.get("recordsTotal")
            records_filtered = data.get("recordsFiltered")
            total_duration = data.get("total_duration")

        rows = data.get("data") or []
        pages += 1
        if not rows:
            break

        for row in rows:
            if not isinstance(row, dict):
                continue
            field_names.update(row.keys())
            if row.get("play_duration") is not None:
                play_duration_rows += 1
            elif row.get("duration") is not None:
                duration_only_rows += 1
            try:
                ts = int(row.get("date"))
            except (TypeError, ValueError):
                continue
            if earliest is None or ts < earliest:
                earliest = ts
            if latest is None or ts > latest:
                latest = ts

        if len(sample_rows) < args.samples:
            for row in rows[: args.samples - len(sample_rows)]:
                if isinstance(row, dict):
                    sample_rows.append(_sanitize(row))

        rows_fetched += len(rows)
        start += len(rows)

        if records_filtered is not None:
            try:
                if start >= int(records_filtered):
                    break
            except (TypeError, ValueError):
                pass
        if len(rows) < args.page_size:
            break
    else:
        print(f"warning: stopped after {args.max_pages} pages (safety cap); "
              "history may be longer than fetched.", file=sys.stderr)

    print()
    print("=== Tautulli get_history probe report ===")
    print(f"pages fetched:           {pages}")
    print(f"rows fetched:            {rows_fetched}")
    print(f"recordsTotal:            {records_total}")
    print(f"recordsFiltered (track): {records_filtered}")
    print(f"total_duration (server): {total_duration}")
    if earliest is not None:
        print(f"earliest row date:       {earliest}  ({_epoch_to_iso(earliest)})")
        print(f"latest row date:         {latest}  ({_epoch_to_iso(latest)})")
    else:
        print("earliest row date:       n/a (no dated rows fetched)")
    print(f"rows with play_duration: {play_duration_rows}")
    print(f"rows with 'duration' only (older doc alias): {duration_only_rows}")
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
    print(f"claim A2 fields present: {', '.join(present) or '(none)'}")
    print(f"claim A2 fields missing: {', '.join(missing_fields) or '(none)'}")
    print()
    print("sanitized sample rows (user/IP redacted, titles truncated):")
    if sample_rows:
        for i, row in enumerate(sample_rows, 1):
            print(f"  sample {i}: {row}")
    else:
        print("  (no rows)")
    return EXIT_OK


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(EXIT_ERROR)
