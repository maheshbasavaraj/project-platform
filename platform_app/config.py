"""Centralised, environment-driven configuration for the learning platform.

Every knob lives here instead of scattered hardcoded literals across modules.
Values come from environment variables with safe local-dev defaults, or from an
explicit mapping passed to :class:`Settings` so tests can build isolated
configurations without mutating global state.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

_TRUTHY = {"1", "true", "yes", "on"}


def _env_bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in _TRUTHY


def _env_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_list(env: Mapping[str, str], name: str) -> list[str]:
    return [item.strip() for item in env.get(name, "").split(",") if item.strip()]


class Settings:
    """Runtime configuration.

    ``Settings()`` reads ``os.environ``; ``Settings(env={...})`` builds an
    isolated instance from the given mapping (missing keys fall back to the
    documented defaults, never to the process environment).
    """

    def __init__(self, env: Mapping[str, str] | None = None) -> None:
        source: Mapping[str, str] = os.environ if env is None else env

        # Persistence
        self.data_dir = Path(source.get("PLATFORM_DATA_DIR", str(ROOT / "data")))
        self.database_path = Path(
            source.get("PLATFORM_DB_PATH", str(self.data_dir / "platform.db"))
        )

        # Authentication
        self.api_keys: set[str] = set(_env_list(source, "PLATFORM_API_KEYS"))
        self.auth_enabled = _env_bool(
            source, "PLATFORM_AUTH_ENABLED", bool(self.api_keys)
        )
        # Failed-auth budget: 10 attempts per minute per client by default.
        self.auth_failure_capacity = _env_int(source, "PLATFORM_AUTH_FAILURE_CAPACITY", 10)
        self.auth_failure_refill_per_second = _env_float(
            source, "PLATFORM_AUTH_FAILURE_REFILL", 10.0 / 60.0
        )

        # Reverse proxies whose X-Forwarded-For header is trusted (IPs / CIDRs).
        self.trusted_proxies = _env_list(source, "PLATFORM_TRUSTED_PROXIES")

        # Rate limiting (per-IP, in-memory token bucket)
        self.rate_limit_enabled = _env_bool(source, "PLATFORM_RATE_LIMIT_ENABLED", True)
        self.rate_limit_capacity = _env_int(source, "PLATFORM_RATE_LIMIT_CAPACITY", 60)
        self.rate_limit_refill_per_second = _env_float(
            source, "PLATFORM_RATE_LIMIT_REFILL", 1.0
        )
        # Buckets idle for longer than this are dropped; the dict is capped.
        self.rate_limit_idle_seconds = _env_float(
            source, "PLATFORM_RATE_LIMIT_IDLE", 600.0
        )
        self.rate_limit_max_buckets = _env_int(source, "PLATFORM_RATE_LIMIT_MAX_BUCKETS", 10_000)
        # Stricter budget for the expensive generation endpoint.
        self.generate_rate_capacity = _env_int(source, "PLATFORM_GENERATE_RATE_CAPACITY", 5)
        self.generate_rate_refill_per_second = _env_float(
            source, "PLATFORM_GENERATE_RATE_REFILL", 0.1
        )

        # Request-body caps (bytes). Generation requests get a larger budget.
        self.max_body_bytes = _env_int(source, "PLATFORM_MAX_BODY_BYTES", 1_048_576)
        self.max_generate_body_bytes = _env_int(
            source, "PLATFORM_MAX_GENERATE_BODY_BYTES", 2_097_152
        )

        # Idempotency-Key replay cache
        self.idempotency_enabled = _env_bool(source, "PLATFORM_IDEMPOTENCY_ENABLED", True)
        self.idempotency_ttl_seconds = _env_int(
            source, "PLATFORM_IDEMPOTENCY_TTL", 24 * 60 * 60
        )

        # Game Forge generation
        self.ollama_url = source.get("OLLAMA_URL", "http://127.0.0.1:11434")
        self.ollama_model = source.get("OLLAMA_MODEL", "gemma4:12b")
        # /api/ready only probes Ollama when explicitly enabled (keeps probes fast).
        self.ready_check_ollama = _env_bool(source, "PLATFORM_READY_CHECK_OLLAMA", False)
        self.ollama_probe_timeout = _env_float(source, "PLATFORM_OLLAMA_PROBE_TIMEOUT", 0.5)

        # CORS (comma-separated origins; empty = same-origin only)
        self.cors_origins = _env_list(source, "PLATFORM_CORS_ORIGINS")

        # Operational
        self.debug = _env_bool(source, "PLATFORM_DEBUG", False)
        self.environment = source.get("PLATFORM_ENV", "development")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """Build a settings instance from ``env`` (or a copy of os.environ)."""
        return cls(dict(os.environ) if env is None else env)

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def as_dict(self) -> dict[str, Any]:
        """Serialisable view (API keys redacted) for debug output and tests."""
        data = dict(vars(self))
        data["api_keys"] = f"<{len(self.api_keys)} key(s)>"
        data["data_dir"] = str(self.data_dir)
        data["database_path"] = str(self.database_path)
        return data


settings = Settings()
settings.ensure_directories()
