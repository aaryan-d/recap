#!/usr/bin/env python3
"""Throwaway probe: ytmusicapi get_history + deliberate auth validation.

Part of the Media Wrapped M1 connector-validation spike (see
docs/research-validation.md). Throwaway code: not part of the app.

Credentials from environment variables ONLY:

    YTMUSIC_AUTH_FILE   path to a browser-auth file (browser.json produced by
                        `ytmusicapi browser` / ytmusicapi.setup(), or a manual
                        file with Cookie/Authorization/X-Goog-AuthUser headers).
                        OAuth (oauth.json) is broken upstream since 2025-08-29
                        (sigma67/ytmusicapi#813) - do not use it for this probe.

The auth FILE contains secrets (cookies). Its path may be printed; its
contents never are. Nothing from the session (Cookie, Authorization,
SAPISIDHASH) is printed.

WHY A DELIBERATE PROBE: ytmusicapi does not reliably raise on expired/bad
auth. Library endpoints answer HTTP 200 with a logged-out payload that
unwraps to [] ("silently empty"), and get_history() can raise
YTMusicServerError(None) when YouTube returns the sign-in renderer (known
parser bug, sigma67/ytmusicapi discussion #1017). So this probe:

  1. calls get_history() and catches BOTH an empty list and odd exceptions
  2. cross-checks with get_library_playlists() (also auth-gated)
  3. measures: item count, distinct `played` values (shelf labels), duration
     field presence, videoId presence, and whether pagination parameters
     exist (they do not - issue #352: "You can't, that's all there is")

Exit codes:
    0  probe completed and auth looks plausible (history non-empty)
    1  unexpected error
    2  missing required environment variable / auth file not found
    4  auth suspect: empty history AND empty library cross-check, or an
       exception on both (likely expired/invalid browser headers)
    5  unexpected failure constructing the client or parsing results
    6  missing dependency (ytmusicapi / requests)
"""

from __future__ import annotations

import argparse
import inspect
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_MISSING_ENV = 2
EXIT_AUTH_SUSPECT = 4
EXIT_BAD_RESPONSE = 5
EXIT_MISSING_DEP = 6


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Probe ytmusicapi get_history with browser-header auth. "
        "Requires YTMUSIC_AUTH_FILE (path to browser.json) in the environment.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--library-limit", type=int, default=5,
        help="limit for the get_library_playlists cross-check (default: 5)",
    )
    return parser.parse_args(argv)


def _try_version() -> str:
    try:
        from importlib.metadata import version
        return version("ytmusicapi")
    except Exception:  # pragma: no cover
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    auth_file = os.environ.get("YTMUSIC_AUTH_FILE", "").strip()
    if not auth_file:
        print("error: missing required environment variable: YTMUSIC_AUTH_FILE", file=sys.stderr)
        print("Point it at a browser.json auth file (created via `ytmusicapi browser`). "
              "The file path is fine to log; its contents are secrets.", file=sys.stderr)
        return EXIT_MISSING_ENV

    path = Path(auth_file).expanduser()
    if not path.is_file():
        print(f"error: auth file not found: {path}", file=sys.stderr)
        return EXIT_MISSING_ENV

    try:
        import ytmusicapi  # noqa: F401
        from ytmusicapi import YTMusic
    except ImportError:
        print("error: 'ytmusicapi' is required (pip install ytmusicapi)", file=sys.stderr)
        return EXIT_MISSING_DEP

    print(f"ytmusicapi version: {_try_version()}")
    print(f"auth file: {path}  (contents never printed)")

    # --- construct client -------------------------------------------------
    try:
        yt = YTMusic(auth=str(path))
    except Exception as exc:
        print(f"error: failed to construct YTMusic client ({type(exc).__name__}): {exc}",
              file=sys.stderr)
        print("If this is an oauth.json: OAuth is broken upstream (#813) and also "
              "requires oauth_credentials - use browser.json instead.", file=sys.stderr)
        return EXIT_BAD_RESPONSE

    # --- deliberate auth probe --------------------------------------------
    history: list[dict[str, Any]] | None = None
    history_exc: BaseException | None = None
    try:
        history = yt.get_history()
    except Exception as exc:
        # YTMusicServerError(None) is a known parser bug when YouTube returns
        # the signed-out renderer instead of history shelves (discussion #1017).
        history_exc = exc

    library: list[Any] | None = None
    library_exc: BaseException | None = None
    try:
        library = yt.get_library_playlists(limit=args.library_limit)
    except Exception as exc:
        library_exc = exc

    print()
    print("=== auth probe ===")
    if history_exc is not None:
        print(f"get_history() raised {type(history_exc).__name__}: {history_exc!r}")
        print("  (a YTMusicServerError with None/empty message on a signed-out response "
              "is a known parser bug - treat as auth failure, not a code bug)")
    if library_exc is not None:
        print(f"get_library_playlists() raised {type(library_exc).__name__}: {library_exc!r}")

    history_empty = history is not None and len(history) == 0
    library_empty = library is not None and len(library) == 0

    if history is not None and len(history) > 0:
        auth_verdict = "OK (history returned non-empty)"
        exit_code = EXIT_OK
    elif history_exc is not None and library_exc is not None:
        auth_verdict = ("SUSPECT BAD AUTH - both auth-gated calls raised. "
                        "Likely expired/invalid browser headers; re-export via `ytmusicapi browser`.")
        exit_code = EXIT_AUTH_SUSPECT
    elif history_empty and library_empty:
        auth_verdict = ("SUSPECT BAD AUTH - history AND library both returned empty lists. "
                        "ytmusicapi silently unwraps logged-out HTTP 200 payloads to []; "
                        "re-export browser headers and retry.")
        exit_code = EXIT_AUTH_SUSPECT
    elif history_empty and library is not None and len(library) > 0:
        auth_verdict = ("AMBIGUOUS - library non-empty but history empty. "
                        "Auth works; the account may genuinely have no history, or the "
                        "history endpoint changed shape. Inspect manually.")
        exit_code = EXIT_OK
    else:
        auth_verdict = "INCONCLUSIVE - inspect the messages above."
        exit_code = EXIT_AUTH_SUSPECT
    print(f"auth verdict: {auth_verdict}")

    # --- history measurements ---------------------------------------------
    print()
    print("=== get_history measurements ===")
    sig = inspect.signature(yt.get_history)
    print(f"get_history signature: {sig}  (no limit/continuation params => no pagination, #352)")

    if history is None:
        print("history: unavailable (call raised)")
        return exit_code

    print(f"items returned: {len(history)}")

    if history:
        first = history[0]
        if isinstance(first, dict):
            print("first item field names (values NOT printed):")
            for name in sorted(first.keys()):
                print(f"  - {name}")

        played_values = Counter(str(item.get("played")) for item in history if isinstance(item, dict))
        played_present = sum(1 for item in history if isinstance(item, dict) and item.get("played"))
        print(f"items with 'played': {played_present}/{len(history)}")
        print("distinct 'played' values (shelf labels, e.g. 'Today'/'This week' - NOT exact timestamps):")
        for value, count in played_values.most_common():
            print(f"  {value!r}: {count}")

        with_duration = sum(
            1 for item in history
            if isinstance(item, dict) and (item.get("duration") or item.get("duration_seconds"))
        )
        print(f"items with track-length fields (duration/duration_seconds): {with_duration}/{len(history)}")
        print("  NOTE: that is the TRACK's length, not per-play listening duration; "
              "no per-play duration field exists in ytmusicapi history.")

        with_video_id = sum(
            1 for item in history
            if isinstance(item, dict) and item.get("videoId")
        )
        print(f"items with videoId (usable for embeds): {with_video_id}/{len(history)}")

    print()
    print("depth notes:")
    print("  - get_history() performs ONE browse (FEmusic_history) request; the maintainer "
          "confirmed there is no way to page deeper than the history page itself (#352).")
    print("  - Retrievable depth is therefore 'whatever the YTM history page shows'; "
          "the '~2 years' figure in earlier research is UNDOCUMENTED - verify empirically.")
    return exit_code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(EXIT_ERROR)
