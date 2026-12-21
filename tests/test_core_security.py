"""Security contract: headers, CSP, auth hardening, proxy IPs, throttling, limits."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

import platform_app.security as security
from platform_app.app import app
from platform_app.config import settings
from platform_app.security import RateLimiter, body_limit_for, client_ip


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def _request(headers: dict[str, str] | None = None, peer: str = "127.0.0.1") -> Request:
    raw = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "root_path": "",
            "headers": raw,
            "client": (peer, 5555),
            "server": ("testserver", 80),
        }
    )


# --------------------------------------------------------------------- 81 headers
def test_security_headers_present_on_html(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["referrer-policy"]
    assert "camera=()" in response.headers["permissions-policy"]
    csp = response.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "object-src 'none'" in csp
    assert "frame-ancestors 'self'" in csp
    assert "script-src 'self' https://cdn.jsdelivr.net" in csp
    assert "'unsafe-inline'" not in csp.split("script-src", 1)[1].split(";", 1)[0], "item 90: scripts must be external"
    assert "style-src 'self' 'unsafe-inline'" in csp


def test_security_headers_present_on_api_and_module_responses(client):
    for path in ("/api/health", "/api/ready", "/swe-quiz/api/health", "/dsds/api/health"):
        response = client.get(path)
        assert response.headers.get("x-content-type-options") == "nosniff", path
        assert response.headers.get("content-security-policy"), path


def test_security_headers_present_on_error_responses(client):
    response = client.get("/swe-quiz/api/scenarios/does-not-exist")
    assert response.status_code == 404
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "SAMEORIGIN"


# ------------------------------------------------------------- 74 cache + gzip
def test_cache_control_policy_for_html_and_static(client):
    html = client.get("/")
    assert html.headers["cache-control"] == "no-cache"
    static = client.get("/static/index.html")
    assert static.status_code == 200
    assert static.headers["cache-control"] == "public, max-age=3600"
    js_or_css = client.get("/swe-quiz/static/app.js")
    assert js_or_css.status_code == 200
    assert js_or_css.headers["cache-control"] == "public, max-age=3600"


def test_gzip_compresses_text_responses(client):
    response = client.get("/swe-quiz/static/app.js", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.headers.get("content-encoding") == "gzip"
    plain = client.get("/swe-quiz/static/app.js", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers


# ------------------------------------------------------------------ 83 auth
def test_constant_time_auth_accepts_api_key_and_bearer(client, monkeypatch):
    monkeypatch.setattr(security.settings, "auth_enabled", True)
    monkeypatch.setattr(security.settings, "api_keys", {"secret-123", "other-key"})
    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    headers = {"Accept": "application/json, text/event-stream"}

    assert client.post("/game-forge/mcp/", json=body, headers=headers).status_code == 401
    assert (
        client.post("/game-forge/mcp/", json=body, headers={**headers, "X-API-Key": "secret-123"}).status_code
        == 200
    )
    assert (
        client.post(
            "/game-forge/mcp/", json=body, headers={**headers, "Authorization": "Bearer other-key"}
        ).status_code
        == 200
    )
    assert (
        client.post("/game-forge/mcp/", json=body, headers={**headers, "X-API-Key": "wrong"}).status_code
        == 401
    )


def test_authenticate_uses_compare_digest(monkeypatch):
    import hmac

    calls: list[int] = []
    real = hmac.compare_digest

    def spy(a, b):
        calls.append(1)
        return real(a, b)

    monkeypatch.setattr(security.hmac, "compare_digest", spy)
    monkeypatch.setattr(security.settings, "auth_enabled", True)
    monkeypatch.setattr(security.settings, "api_keys", {"k1", "k2", "k3"})
    assert security.authenticate(_request({"X-API-Key": "k2"})) is True
    # Every configured key is compared (no early exit on match).
    assert len(calls) == 3
    assert security.authenticate(_request({"X-API-Key": "nope"})) is False


def test_missing_key_401_shape_is_consistent(client, monkeypatch):
    monkeypatch.setattr(security.settings, "auth_enabled", True)
    monkeypatch.setattr(security.settings, "api_keys", {"secret-123"})
    response = client.post("/game-forge/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert response.status_code == 401
    body = response.json()
    assert body["status"] == 401 and body["code"] == "auth_required"
    assert body["detail"] == "Missing or invalid API key"
    assert response.headers.get("x-request-id")


# ------------------------------------------------------------------ 84 proxy ip
def test_client_ip_ignores_forwarded_header_from_untrusted_peer(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.0/8"])
    req = _request({"X-Forwarded-For": "203.0.113.9"}, peer="198.51.100.7")
    assert client_ip(req) == "198.51.100.7"
    # No proxy config at all: header is ignored even from localhost.
    monkeypatch.setattr(settings, "trusted_proxies", [])
    assert client_ip(_request({"X-Forwarded-For": "203.0.113.9"}, peer="127.0.0.1")) == "127.0.0.1"


def test_client_ip_uses_rightmost_untrusted_hop_from_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", ["10.0.0.0/8", "192.0.2.1"])
    req = _request({"X-Forwarded-For": "6.6.6.6, 203.0.113.9, 192.0.2.1"}, peer="10.0.0.5")
    assert client_ip(req) == "203.0.113.9"
    # Garbage values are skipped rather than trusted.
    bad = _request({"X-Forwarded-For": "not-an-ip"}, peer="10.0.0.5")
    assert client_ip(bad) == "10.0.0.5"


# ------------------------------------------------------------- 85 auth throttling
def test_failed_auth_is_throttled_separately(client, monkeypatch):
    monkeypatch.setattr(security.settings, "auth_enabled", True)
    monkeypatch.setattr(security.settings, "api_keys", {"secret-123"})
    monkeypatch.setattr(security.settings, "auth_failure_capacity", 3)
    monkeypatch.setattr(security.settings, "auth_failure_refill_per_second", 0.0001)
    monkeypatch.setattr(security, "failure_limiter", RateLimiter())
    monkeypatch.setattr(security.settings, "rate_limit_enabled", False)

    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    bad_headers = {"Accept": "application/json, text/event-stream", "X-API-Key": "wrong"}
    for _ in range(3):
        assert client.post("/game-forge/mcp/", json=body, headers=bad_headers).status_code == 401

    throttled = client.post(
        "/game-forge/mcp/",
        json=body,
        headers={"Accept": "application/json, text/event-stream", "X-API-Key": "secret-123"},
    )
    assert throttled.status_code == 429
    assert throttled.json()["code"] == "auth_throttled"
    assert int(throttled.headers["Retry-After"]) >= 1
    # Unprotected routes are unaffected by the auth throttle.
    assert client.get("/api/health").status_code == 200


# ---------------------------------------------------------------- 79 rate limiter
def test_rate_limiter_reports_retry_after_from_bucket_state(monkeypatch):
    monkeypatch.setattr(security.settings, "rate_limit_capacity", 2)
    monkeypatch.setattr(security.settings, "rate_limit_refill_per_second", 0.5)
    limiter = RateLimiter()
    assert limiter.allow("client-a") is True
    assert limiter.allow("client-a") is True
    assert limiter.allow("client-a") is False
    wait = limiter.retry_after("client-a")
    assert 0 < wait <= 2.0
    assert limiter.retry_after("never-seen") == 0.0


def test_rate_limiter_buckets_expire_and_dict_is_capped(client, monkeypatch):
    monkeypatch.setattr(security.settings, "rate_limit_idle_seconds", 0.0)
    monkeypatch.setattr(security.settings, "rate_limit_max_buckets", 5)
    limiter = RateLimiter()
    for i in range(50):
        limiter.allow(f"k{i}")
    assert limiter.bucket_count() <= 5
    assert limiter.sweep() == limiter.bucket_count() or limiter.bucket_count() <= 5


def test_rate_limited_response_carries_retry_after(client, monkeypatch):
    monkeypatch.setattr(security.settings, "rate_limit_enabled", True)
    monkeypatch.setattr(security.settings, "rate_limit_capacity", 2)
    monkeypatch.setattr(security.settings, "rate_limit_refill_per_second", 0.01)
    monkeypatch.setattr(security, "limiter", RateLimiter())

    statuses = [client.get("/api/health").status_code for _ in range(4)]
    assert 429 in statuses
    limited = client.get("/api/health")
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
    assert limited.json()["code"] == "rate_limited"


# ------------------------------------------------------------------ 87 body limits
def test_body_limit_middleware_returns_413_json(client):
    limit = body_limit_for("/swe-quiz/api/scenarios/x/submit")
    assert limit == settings.max_body_bytes
    assert body_limit_for("/game-forge/api/generate") == settings.max_generate_body_bytes
    assert settings.max_generate_body_bytes > settings.max_body_bytes

    oversized = client.post(
        "/swe-quiz/api/scenarios/x/submit",
        content=b"{" + b'"x": "' + b"a" * (limit + 10) + b'"' + b"}",
        headers={"Content-Type": "application/json"},
    )
    assert oversized.status_code == 413
    body = oversized.json()
    assert body["code"] == "payload_too_large"
    assert body["detail"]["limit_bytes"] == limit
    assert oversized.headers.get("x-content-type-options") == "nosniff"


def test_normal_sized_post_still_reaches_the_route(client):
    scenario_id = client.get("/swe-quiz/api/scenarios").json()["scenarios"][0]["id"]
    response = client.post(
        f"/swe-quiz/api/scenarios/{scenario_id}/submit", json={"selections": {}}
    )
    assert response.status_code == 200
