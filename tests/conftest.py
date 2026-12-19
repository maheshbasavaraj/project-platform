"""Shared test fixtures.

The app's rate limiter is process-global and keyed by client IP. The whole
suite uses one TestClient (one client IP), so without a reset the cumulative
requests of ~300 tests exhaust the 60-token bucket and a late, unrelated test
gets a 429. Reset the buckets before every test; the rate-limit tests still
set their own capacity/refill inside the test body.
"""

from __future__ import annotations

import pytest

from platform_app import security


def _clear(limiter: object) -> None:
    buckets = getattr(limiter, "_buckets", None)
    if isinstance(buckets, dict):
        buckets.clear()


@pytest.fixture(autouse=True)
def _reset_rate_limit_buckets():
    _clear(security.limiter)
    _clear(security.failure_limiter)
    yield
