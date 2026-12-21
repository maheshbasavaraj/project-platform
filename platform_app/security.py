"""Security middleware: headers, API-key auth, rate limiting, request hygiene.

Authentication and rate limiting are opt-in via configuration. When disabled
(the local-dev default for keys), they pass requests through unchanged so
existing tests and local work keep running. Enable with PLATFORM_API_KEYS /
PLATFORM_AUTH_ENABLED for any shared or public deployment.

Middleware stack pieces (each a small pure-ASGI class):

* :class:`SecurityHeadersMiddleware` — hardening headers, CSP, cache policy.
* :class:`BodySizeLimitMiddleware` — 413 for oversized request bodies.
* :class:`RequestIdMiddleware` — ``X-Request-Id`` on every response.
* :class:`IdempotencyMiddleware` — ``Idempotency-Key`` replay for POSTs.
* :class:`SecurityMiddleware` — auth + rate limit.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import re
import threading
import time
import uuid
from typing import Any

from fastapi import Request
from starlette.datastructures import MutableHeaders

from platform_app.config import settings
from platform_app.store import store

# --------------------------------------------------------------------- logging
logger = logging.getLogger("learning-platform.security")

# --------------------------------------------------------------------- headers
CSP_POLICY = "; ".join(
    [
        "default-src 'self'",
        # Scripts are all external files (hub.js, theme.js, mount.js, viz-demo.js):
        # no inline <script> or event-handler attributes remain, so 'unsafe-inline'
        # is not needed for scripts (item 90). Inline style attributes are still
        # used by the visualisers, so style-src keeps 'unsafe-inline'.
        # cdn.jsdelivr.net is the FastAPI Swagger UI bundle used by /docs.
        "script-src 'self' https://cdn.jsdelivr.net",
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net",
        "font-src 'self' data:",
        "img-src 'self' data: https://fastapi.tiangolo.com",
        "media-src 'self' data:",
        "connect-src 'self'",
        "frame-src 'self'",
        "frame-ancestors 'self'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
    ]
)

SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"x-frame-options", b"SAMEORIGIN"),
    (
        b"permissions-policy",
        b"accelerometer=(), autoplay=(), camera=(), geolocation=(), gyroscope=(), "
        b"magnetometer=(), microphone=(), payment=(), usb=()",
    ),
    (b"content-security-policy", CSP_POLICY.encode("latin-1")),
)


def _cache_control(path: str, content_type: str) -> str | None:
    """Static assets are cacheable for an hour; HTML must revalidate."""
    if "/static/" in path:
        return "public, max-age=3600"
    if content_type.startswith("text/html"):
        return "no-cache"
    return None


class SecurityHeadersMiddleware:
    """Adds hardening headers (and Cache-Control where it is safe) to responses."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS:
                    headers.setdefault(name.decode("latin-1"), value.decode("latin-1"))
                if "cache-control" not in headers:
                    policy = _cache_control(path, headers.get("content-type", ""))
                    if policy:
                        headers["Cache-Control"] = policy
            await send(message)

        await self.app(scope, receive, send_wrapper)


# ------------------------------------------------------------------- request id
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def request_id_of(request: Request) -> str | None:
    """Request id assigned by :class:`RequestIdMiddleware`, if any."""
    return getattr(request.state, "request_id", None)


class RequestIdMiddleware:
    """Ensures every response carries ``X-Request-Id`` and exposes it to logs."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return

        incoming = ""
        for raw_name, raw_value in scope.get("headers", []):
            if raw_name == b"x-request-id":
                incoming = raw_value.decode("latin-1").strip()
                break
        request_id = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["X-Request-Id"] = request_id
            await send(message)

        await self.app(scope, receive, send_wrapper)


# ------------------------------------------------------------------ body limits
def _json_error(
    status: int, code: str, message: str, detail: Any = None, extra: dict[str, str] | None = None
) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    body: dict[str, Any] = {"status": status, "code": code, "message": message}
    if detail is not None:
        body["detail"] = detail
    payload = json.dumps(body).encode("utf-8")
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(payload)).encode("latin-1")),
    ]
    for name, value in (extra or {}).items():
        headers.append((name.lower().encode("latin-1"), value.encode("latin-1")))
    return status, headers, payload


def body_limit_for(path: str) -> int:
    """Byte cap for a request path (generation requests get a bigger budget)."""
    if path == "/game-forge/api/generate":
        return settings.max_generate_body_bytes
    return settings.max_body_bytes


class BodySizeLimitMiddleware:
    """Rejects oversized request bodies with a 413 JSON error.

    Declared ``Content-Length`` is checked first; bodies without one (chunked)
    are counted while being read and buffered up to the cap before the
    downstream app sees them.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("method") in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        limit = body_limit_for(path)
        if limit <= 0:
            await self.app(scope, receive, send)
            return

        declared = ""
        for raw_name, raw_value in scope.get("headers", []):
            if raw_name == b"content-length":
                declared = raw_value.decode("latin-1").strip()
                break
        if declared.isdigit() and int(declared) > limit:
            await self._reject(scope, receive, send, limit)
            return

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > limit:
                await self._reject(scope, receive, send, limit)
                return
            if chunk:
                chunks.append(chunk)
            if not message.get("more_body", False):
                break

        body = b"".join(chunks)
        delivered = False

        async def replay() -> dict[str, Any]:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    async def _reject(self, scope, receive, send, limit: int) -> None:
        status, headers, payload = _json_error(
            413,
            "payload_too_large",
            "Request body too large",
            {"limit_bytes": limit},
        )
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": payload, "more_body": False})


# ------------------------------------------------------------------ idempotency
_MAX_CACHE_BYTES = 256 * 1024


class IdempotencyMiddleware:
    """Replays the first successful response for a repeated ``Idempotency-Key``.

    Scope: POST requests that carry an ``Idempotency-Key`` header. Only 2xx JSON
    responses are remembered, keyed by ``(key, path)``, for
    ``settings.idempotency_ttl_seconds``.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or not settings.idempotency_enabled
        ):
            await self.app(scope, receive, send)
            return

        key = ""
        for raw_name, raw_value in scope.get("headers", []):
            if raw_name == b"idempotency-key":
                key = raw_value.decode("latin-1").strip()
                break
        if not key or len(key) > 200:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        cached = None
        try:
            cached = store.get_idempotent(key, path)
        except Exception:  # pragma: no cover - cache must never break traffic
            logger.warning("idempotency lookup failed for %s", path)

        if cached is not None:
            headers = [
                (b"content-type", cached["content_type"].encode("latin-1")),
                (b"content-length", str(len(cached["body"])).encode("latin-1")),
                (b"idempotent-replayed", b"true"),
            ]
            if cached.get("encoding"):
                headers.append((b"content-encoding", cached["encoding"].encode("latin-1")))
            await send({"type": "http.response.start", "status": cached["status"], "headers": headers})
            await send({"type": "http.response.body", "body": cached["body"], "more_body": False})
            return

        chunks: list[bytes] = []
        status_code = 0
        content_type = ""
        content_encoding = ""
        cacheable = True
        saved = False

        async def capture(message) -> None:
            nonlocal status_code, content_type, content_encoding, cacheable, saved
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                for raw_name, raw_value in message.get("headers", []):
                    if raw_name.lower() == b"content-type":
                        content_type = raw_value.decode("latin-1")
                    elif raw_name.lower() == b"content-encoding":
                        content_encoding = raw_value.decode("latin-1")
                await send(message)
                return
            if message["type"] == "http.response.body":
                body = message.get("body", b"")
                if body:
                    chunks.append(body)
                    if sum(len(part) for part in chunks) > _MAX_CACHE_BYTES:
                        cacheable = False
                if not message.get("more_body", False) and not saved:
                    saved = True
                    if (
                        cacheable
                        and 200 <= status_code < 300
                        and content_type.startswith("application/json")
                    ):
                        try:
                            store.save_idempotent(
                                key,
                                path,
                                status_code,
                                content_type,
                                b"".join(chunks),
                                content_encoding,
                            )
                        except Exception:  # pragma: no cover
                            logger.warning("idempotency store failed for %s", path)
            await send(message)

        await self.app(scope, receive, capture)


# ---------------------------------------------------------------- rate limiting
class _TokenBucket:
    """Thread-safe token bucket. Refill rate configurable per bucket."""

    def __init__(self, capacity: float, refill_per_second: float) -> None:
        self.capacity = capacity
        self.refill = refill_per_second
        self._tokens = capacity
        now = time.monotonic()
        self._updated = now
        self.last_used = now
        self._lock = threading.Lock()

    def _refill_locked(self, now: float) -> None:
        elapsed = max(0.0, now - self._updated)
        self._tokens = min(self.capacity, self._tokens + elapsed * max(self.refill, 1e-9))
        self._updated = now

    def take(self) -> bool:
        with self._lock:
            now = time.monotonic()
            self._refill_locked(now)
            self.last_used = now
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return True
            return False

    def retry_after(self) -> float:
        """Seconds until one token is available (0.0 when the bucket has room)."""
        with self._lock:
            now = time.monotonic()
            self._refill_locked(now)
            if self._tokens >= 1.0:
                return 0.0
            return (1.0 - self._tokens) / max(self.refill, 1e-9)


class RateLimiter:
    """Per-key rate limiting with a strict budget for the generate endpoint.

    Buckets idle for longer than ``settings.rate_limit_idle_seconds`` are
    reset/swept and the dict never grows past ``settings.rate_limit_max_buckets``.
    """

    def __init__(self) -> None:
        self._buckets: dict[str, _TokenBucket] = {}
        self._lock = threading.Lock()
        self._ops = 0

    # -- internals
    def _limits(
        self, strict: bool, capacity: float | None, refill: float | None
    ) -> tuple[float, float]:
        if capacity is not None and refill is not None:
            return capacity, refill
        if strict:
            return (
                settings.generate_rate_capacity,
                settings.generate_rate_refill_per_second,
            )
        return settings.rate_limit_capacity, settings.rate_limit_refill_per_second

    @staticmethod
    def _name(key: str, *, strict: bool, custom: bool) -> str:
        if custom:
            return key
        return key + ":gen" if strict else key

    def _evict_locked(self, now: float, max_buckets: int) -> None:
        idle = settings.rate_limit_idle_seconds
        for name in [n for n, b in self._buckets.items() if now - b.last_used > idle]:
            self._buckets.pop(name, None)
        while len(self._buckets) >= max_buckets and self._buckets:
            oldest = min(self._buckets, key=lambda n: self._buckets[n].last_used)
            self._buckets.pop(oldest, None)

    def _bucket(self, name: str, capacity: float, refill: float) -> _TokenBucket:
        now = time.monotonic()
        idle = settings.rate_limit_idle_seconds
        max_buckets = max(1, settings.rate_limit_max_buckets)
        with self._lock:
            self._ops += 1
            bucket = self._buckets.get(name)
            if bucket is not None and bucket.capacity == capacity:
                if now - bucket.last_used <= idle:
                    return bucket
                # Expired: treat as a brand-new client.
                bucket = _TokenBucket(capacity, refill)
                self._buckets[name] = bucket
                return bucket
            if len(self._buckets) >= max_buckets:
                self._evict_locked(now, max_buckets)
            bucket = _TokenBucket(capacity, refill)
            self._buckets[name] = bucket
            return bucket

    # -- public API
    def allow(
        self,
        key: str,
        *,
        strict: bool = False,
        capacity: float | None = None,
        refill: float | None = None,
    ) -> bool:
        cap, rate = self._limits(strict, capacity, refill)
        name = self._name(key, strict=strict, custom=capacity is not None and refill is not None)
        return self._bucket(name, cap, rate).take()

    def retry_after(
        self,
        key: str,
        *,
        strict: bool = False,
        capacity: float | None = None,
        refill: float | None = None,
    ) -> float:
        """Seconds until ``key`` may retry (0.0 when it has budget)."""
        cap, rate = self._limits(strict, capacity, refill)
        name = self._name(key, strict=strict, custom=capacity is not None and refill is not None)
        return self._bucket(name, cap, rate).retry_after()

    def sweep(self) -> int:
        """Drop buckets idle longer than the configured TTL; returns count removed."""
        now = time.monotonic()
        idle = settings.rate_limit_idle_seconds
        with self._lock:
            stale = [n for n, b in self._buckets.items() if now - b.last_used > idle]
            for name in stale:
                self._buckets.pop(name, None)
            return len(stale)

    def bucket_count(self) -> int:
        with self._lock:
            return len(self._buckets)


limiter = RateLimiter()
# Failed auth attempts get their own budget so brute force is throttled
# separately from normal traffic.
failure_limiter = RateLimiter()


def _failure_budget() -> tuple[float, float]:
    return settings.auth_failure_capacity, settings.auth_failure_refill_per_second


def record_auth_failure(key: str) -> None:
    """Consume one token from the client's failed-auth budget."""
    capacity, refill = _failure_budget()
    failure_limiter.allow(key, capacity=capacity, refill=refill)


def auth_failure_wait(key: str) -> float:
    """Seconds until ``key`` may attempt authentication again (0.0 = allowed)."""
    capacity, refill = _failure_budget()
    return failure_limiter.retry_after(key, capacity=capacity, refill=refill)


# ------------------------------------------------------------- client identity
def _is_trusted_proxy(ip: str) -> bool:
    for entry in settings.trusted_proxies:
        try:
            if "/" in entry:
                if ipaddress.ip_address(ip) in ipaddress.ip_network(entry, strict=False):
                    return True
            elif ip == entry:
                return True
        except ValueError:
            continue
    return False


def _valid_ip(candidate: str) -> bool:
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return False
    return True


def client_ip(request: Request) -> str:
    """Real client IP: ``X-Forwarded-For`` only when the peer is a trusted proxy."""
    peer = request.client.host if request.client else "unknown"
    if not settings.trusted_proxies or not _is_trusted_proxy(peer):
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    candidates = [part.strip() for part in forwarded.split(",") if part.strip()]
    for candidate in reversed(candidates):
        if _valid_ip(candidate) and not _is_trusted_proxy(candidate):
            return candidate
    return peer


_client_key = client_ip  # backwards-compatible private alias


# ------------------------------------------------------------------------ auth
def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def _extract_key(request: Request) -> str | None:
    header = request.headers.get("x-api-key")
    if not header:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            header = auth[7:].strip()
    return header or None


def authenticate(request: Request) -> bool:
    """Return True when the request is allowed through.

    When auth is disabled, everything passes. When enabled, the request must
    carry a valid ``X-API-Key`` header (or ``Authorization: Bearer``). The
    comparison hashes both sides and uses :func:`hmac.compare_digest` over
    every configured key so timing does not leak key material. Key values are
    never logged.
    """
    if not settings.auth_enabled:
        return True

    provided = _extract_key(request)
    if not provided:
        return False
    provided_digest = _digest(provided)
    matched = False
    for configured in settings.api_keys:
        # No early exit: every configured key is compared in constant time.
        matched |= hmac.compare_digest(provided_digest, _digest(configured))
    return matched


class SecurityMiddleware:
    """Composes auth + rate limiting into a single ASGI middleware."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive)
        path = request.url.path

        # Authentication-guard the MCP endpoint and the generation endpoint.
        protected = path.startswith("/game-forge/mcp") or path == "/game-forge/api/generate"
        if protected and settings.auth_enabled:
            key = client_ip(request)
            wait = auth_failure_wait(key)
            if wait > 0:
                status, headers, payload = _json_error(
                    429,
                    "auth_throttled",
                    "Too many failed authentication attempts. Try again later.",
                    {"retry_after_seconds": round(wait, 1)},
                    {"Retry-After": str(max(1, int(wait + 0.999)))},
                )
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": payload, "more_body": False})
                return
            if not authenticate(request):
                record_auth_failure(key)
                status, headers, payload = _json_error(
                    401, "auth_required", "Missing or invalid API key", "Missing or invalid API key"
                )
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": payload, "more_body": False})
                return

        # Rate-limit everything; use the strict budget for generation.
        if settings.rate_limit_enabled:
            key = client_ip(request)
            strict = path == "/game-forge/api/generate"
            if not limiter.allow(key, strict=strict):
                wait = limiter.retry_after(key, strict=strict)
                status, headers, payload = _json_error(
                    429,
                    "rate_limited",
                    "Too many requests. Slow down and try again.",
                    "Too many requests. Slow down and try again.",
                    {"Retry-After": str(max(1, int(wait + 0.999)))},
                )
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": payload, "more_body": False})
                return

        await self.app(scope, receive, send)
