"""Application settings.

Credentials are read from environment variables ONLY. Values are never
printed, logged, or stored in the database — `source_connections` stores
the *name* of the env var holding the credential (`credential_ref`), never
its value.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Environment variable names that hold credentials (names only, never values).
CREDENTIAL_ENV_VARS = {
    "tautulli": "TAUTULLI_API_KEY",
    "pms": "PMS_TOKEN",
    "ytmusicapi": "YTMUSIC_AUTH_FILE",
}


@dataclass(frozen=True)
class Settings:
    database_url: str
    tautulli_url: str | None
    tautulli_api_key: str | None
    pms_url: str | None
    pms_token: str | None
    ytmusic_auth_file: str | None
    profile_timezone: str

    def credential_presence(self) -> dict[str, bool]:
        """Report credential presence by env-var NAME. Never returns values."""
        return {
            name: bool(os.environ.get(name))
            for name in CREDENTIAL_ENV_VARS.values()
        }


def _opt(name: str) -> str | None:
    value = os.environ.get(name)
    return value if value else None


def get_settings() -> Settings:
    database_url = _opt("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Point it at the PostgreSQL database, "
            "e.g. postgresql+psycopg://user:password@host:5432/recap"
        )
    return Settings(
        database_url=database_url,
        tautulli_url=_opt("TAUTULLI_URL"),
        tautulli_api_key=_opt("TAUTULLI_API_KEY"),
        pms_url=_opt("PMS_URL"),
        pms_token=_opt("PMS_TOKEN"),
        ytmusic_auth_file=_opt("YTMUSIC_AUTH_FILE"),
        profile_timezone=os.environ.get("PROFILE_TIMEZONE", "UTC"),
    )
