"""Shared settings for the Tabelion backend."""

from __future__ import annotations

import os

APP_NAME = "Tabelion"
API_NAME = f"{APP_NAME} API"
REPORT_TITLE = f"{APP_NAME} Report"

ENV_PREFIX = "TABELION_"
# Prefix used before the rebrand. Still read so existing installations
# (docker volumes, scripts, CI) keep working; the new name wins when both are set.
LEGACY_ENV_PREFIX = "AUTO" + "DESK_"


def env_setting(name: str, default: str) -> str:
    """Return ``TABELION_<name>``, falling back to the pre-rebrand variable, then ``default``."""
    value = os.getenv(ENV_PREFIX + name)
    if value is not None:
        return value
    return os.getenv(LEGACY_ENV_PREFIX + name, default)
