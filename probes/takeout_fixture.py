#!/usr/bin/env python3
"""Throwaway probe: Google Takeout watch-history.json parser.

Part of the Media Wrapped M1 connector-validation spike (see
docs/research-validation.md). Throwaway code: not part of the app.

Expected shape (per Google's official Takeout docs, github.com/google/takeout):
a JSON array of entries, each with some of:

    header           product name - "YouTube" or "YouTube Music"
    title            "Watched <title>" (verb prefix; NBSP possible in HTML export)
    titleUrl         watch URL (music.youtube.com for YTM plays)
    subtitles        [{"name": <channel/artist>, "url": ...}] - often missing
    description      extra info (ads carry "From Google Ads")
    time             ISO 8601 UTC timestamp of the play START
    products         e.g. ["YouTube"]
    activityControls e.g. ["YouTube watch history"]

There is NO playback-duration field in Takeout exports (claim D).

YouTube Music plays are identified by header == "YouTube Music"; ordinary
YouTube activity has header == "YouTube". This script filters on that and
prints stats. Run it against the synthetic fixture by default, or pass a real
watch-history.json path.

Exit codes:
    0  parsed successfully
    1  unexpected error
    2  file not found
    3  invalid JSON / not a JSON array / malformed entries
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_MISSING_FILE = 2
EXIT_BAD_INPUT = 3

DEFAULT_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "watch-history-sample.json"


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse a Google Takeout watch-history.json and print stats for "
                "header == 'YouTube Music' entries. Defaults to the synthetic fixture "
                "at probes/fixtures/watch-history-sample.json.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "file", nargs="?", default=None,
        help=f"path to watch-history.json (default: {DEFAULT_FIXTURE})",
    )
    return parser.parse_args(argv)


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    path = Path(args.file) if args.file else DEFAULT_FIXTURE

    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return EXIT_MISSING_FILE

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"error: could not parse JSON ({exc})", file=sys.stderr)
        return EXIT_BAD_INPUT

    if not isinstance(data, list):
        print("error: expected a JSON array at the root of watch-history.json", file=sys.stderr)
        return EXIT_BAD_INPUT

    entries = [entry for entry in data if isinstance(entry, dict)]
    malformed = len(data) - len(entries)

    header_counts: Counter[str] = Counter(str(e.get("header", "")) for e in entries)
    ytm_entries = [e for e in entries if e.get("header") == "YouTube Music"]
    yt_entries = [e for e in entries if e.get("header") == "YouTube"]

    # Duration-field scan across ALL entries (validates claim D: no duration).
    all_keys: set[str] = set()
    for entry in entries:
        all_keys.update(entry.keys())
    duration_like_keys = sorted(k for k in all_keys if "duration" in k.lower())

    # Per-YTM-entry field completeness.
    with_title = sum(1 for e in ytm_entries if str(e.get("title", "")).strip())
    with_title_url = sum(1 for e in ytm_entries if str(e.get("titleUrl", "")).strip())
    with_channel = sum(
        1 for e in ytm_entries
        if isinstance(e.get("subtitles"), list) and e["subtitles"]
        and isinstance(e["subtitles"][0], dict) and str(e["subtitles"][0].get("name", "")).strip()
    )
    times: list[datetime] = []
    unparseable_times = 0
    for e in ytm_entries:
        parsed = _parse_time(e.get("time"))
        if parsed is None:
            if e.get("time"):
                unparseable_times += 1
        else:
            times.append(parsed)

    watched_prefix = sum(
        1 for e in ytm_entries
        if str(e.get("title", "")).startswith(("Watched ", "Watched\u00a0"))
    )
    ads = sum(
        1 for e in entries
        if isinstance(e.get("details"), list)
        and any("ads" in str(d).lower() for d in e["details"])
    )

    print("=== Takeout watch-history.json fixture report ===")
    print(f"file:                 {path}")
    print(f"SYNTHETIC fixture unless a real export path was passed. "
          f"Fixture data is generated, not real viewing history.")
    print(f"total entries:        {len(entries)}  (malformed non-dict entries: {malformed})")
    print()
    print("header distribution:")
    for header, count in header_counts.most_common():
        print(f"  {header!r}: {count}")
    print()
    print(f"YouTube Music entries (header == 'YouTube Music'): {len(ytm_entries)}")
    print(f"  with title:            {with_title}/{len(ytm_entries)}")
    print(f"  with titleUrl:         {with_title_url}/{len(ytm_entries)}")
    print(f"  with channel (subtitles[0].name): {with_channel}/{len(ytm_entries)}")
    print(f"  titles starting 'Watched' (incl. NBSP variant): {watched_prefix}/{len(ytm_entries)}")
    if times:
        print(f"  time range (UTC):       {min(times).isoformat()} .. {max(times).isoformat()}")
    else:
        print("  time range:             n/a (no parseable timestamps)")
    if unparseable_times:
        print(f"  unparseable 'time' values: {unparseable_times}")
    print()
    print(f"ordinary YouTube entries (header == 'YouTube'): {len(yt_entries)}")
    print(f"entries marked as ads (details contains 'From Google Ads'): {ads}")
    print()
    print("all observed field names across entries:")
    for key in sorted(all_keys):
        print(f"  - {key}")
    print()
    if duration_like_keys:
        print(f"WARNING: duration-like field(s) found: {', '.join(duration_like_keys)} - "
              "this contradicts the documented Takeout shape; inspect the file.")
    else:
        print("claim D check: NO duration-like field found - consistent with Google's "
              "Takeout docs (github.com/google/takeout): playback duration is NOT exported.")
    return EXIT_OK


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(EXIT_ERROR)
