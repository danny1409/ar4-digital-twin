"""Model settings for both agents: kdb-tools' settings plus OpenRouter routing and reasoning."""

from __future__ import annotations

from kdb_tools.config import Config, settings_from


def settings(cfg: Config) -> dict:
    s = settings_from(cfg)
    s["extra_body"] = {
        "reasoning": {"enabled": True},
        "provider": {"only": ["pearl-research/fp8"], "allow_fallbacks": False},
    }
    return s
