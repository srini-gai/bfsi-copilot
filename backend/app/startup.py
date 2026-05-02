"""Startup validation helpers — keeps config.py untouched."""
from __future__ import annotations

import logging

log = logging.getLogger("bfsi.startup")


def validate_env() -> None:
    """Warn on missing required environment variables. Never crashes the app."""
    from config import settings

    missing: list[str] = []
    if not settings.anthropic_api_key:
        missing.append("ANTHROPIC_API_KEY")

    for var in missing:
        log.warning("Missing required env var: %s — some features will not work", var)

    if not missing:
        log.info("Environment validated OK")
