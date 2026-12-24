"""Translation backend shim powered exclusively by Antigravity CLI (`agy`).

All OpenAI/Anthropic/DeepSeek HTTP API transport has been removed per project owner decision
(2026-12-23). This module keeps the small compatibility surface imported by `cloud_translate.py`,
`describe.py`, `vision_speakers.py`, and tests.
"""

from agy_client import (
    AgyClient,
    AgyError,
    DEFAULT_MAX_CONCURRENT,
    DEFAULT_MODEL,
    MAX_CONCURRENT_LIMIT,
    SETTING_NAME,
    check,
    load_settings,
    request_log_path,
    settings_db,
    stored_settings,
    strip_verbatim_prefix,
)

# Backwards-compatible alias so `except CloudError` catches every `agy` error.
CloudError = AgyError
Client = AgyClient

REASONING = ("none", "low", "medium", "high")
DEFAULT_REASONING = "medium"


def reasoning_effort():
    return DEFAULT_REASONING


def load_config(path=None):
    return load_settings(path)


def require_config(config=None):
    return config or load_settings()


__all__ = [
    "Client",
    "CloudError",
    "DEFAULT_MAX_CONCURRENT",
    "DEFAULT_MODEL",
    "DEFAULT_REASONING",
    "MAX_CONCURRENT_LIMIT",
    "REASONING",
    "SETTING_NAME",
    "check",
    "load_config",
    "load_settings",
    "reasoning_effort",
    "request_log_path",
    "require_config",
    "settings_db",
    "stored_settings",
    "strip_verbatim_prefix",
]
