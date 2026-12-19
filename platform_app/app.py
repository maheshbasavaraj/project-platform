"""Single-origin FastAPI application for all three learning projects."""

from __future__ import annotations

import mimetypes
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from platform_app.config import settings
from platform_app.observability import (
    configure_logging,
    install_error_handlers,
    log_request,
    logger,
)
from platform_app.security import (
    BodySizeLimitMiddleware,
    IdempotencyMiddleware,
    RequestIdMiddleware,
    SecurityHeadersMiddleware,
    SecurityMiddleware,
)
from platform_app.store import store

# Self-hosted fonts (item 12): Windows' mimetypes registry does not always know
# woff2, and StaticFiles would then serve it as application/octet-stream.
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("font/woff2", ".woff")
mimetypes.add_type("application/manifest+json", ".webmanifest")

ROOT = Path(__file__).resolve().parents[1]
DSDS_PACKAGE = ROOT / "dsds"
if str(DSDS_PACKAGE) not in sys.path:
    sys.path.insert(0, str(DSDS_PACKAGE))

from dsds.cases import all_cases  # noqa: E402
from dsds.web.app import app as dsds_app  # noqa: E402

from platform_app.game_forge import app as game_forge_app  # noqa: E402
from platform_app.game_forge import mcp_app as game_mcp_app  # noqa: E402
from platform_app.kernel_arcade import app as kernel_arcade_app  # noqa: E402
from platform_app.swe_quiz import app as swe_quiz_app  # noqa: E402

configure_logging()

STATIC = ROOT / "platform_app" / "static"
# FastMCP's Streamable HTTP session manager needs its lifespan driven by the
# top-level ASGI application. Mounted-app lifespans are not enough.
app = FastAPI(
    title="Learning Platform",
    version="1.1.0",
    lifespan=game_mcp_app.lifespan,
    description=(
        "One origin for the Super Learning World hub and its four modules: "
        "Game Forge (`/game-forge/`), Data Structure Design Studio (`/dsds/`), "
        "SWE Quiz (`/swe-quiz/`) and Kernel Arcade (`/kernel-arcade/`). "
        "Each mounted module exposes its own "
        "OpenAPI document and interactive docs under `<prefix>/docs`."
    ),
    openapi_tags=[
        {
            "name": "platform",
            "description": "Aggregate health, readiness and the module registry for the hub.",
        },
    ],
)

MODULES = ["game-forge", "dsds", "swe-quiz", "kernel-arcade"]
#: Monotonic timestamp captured at import time; drives ``uptime_seconds`` in /api/stats.
_STARTED_AT = time.monotonic()
MODULE_APPS: dict[str, FastAPI] = {
    "game-forge": game_forge_app,
    "dsds": dsds_app,
    "swe-quiz": swe_quiz_app,
    "kernel-arcade": kernel_arcade_app,
}
MODULE_TITLES = {
    "game-forge": "Game Forge",
    "dsds": "Data Structure Design Studio",
    "swe-quiz": "SWE Quiz",
    "kernel-arcade": "Kernel Arcade",
}
MODULE_URLS = {
    "game-forge": "/game-forge/",
    "dsds": "/dsds/",
    "swe-quiz": "/swe-quiz/",
    "kernel-arcade": "/kernel-arcade/",
}

# ------------------------------------------------------------------ responses
class ModuleInfo(BaseModel):
    """One module card on the hub."""

    id: str
    title: str
    url: str


class ModulesResponse(BaseModel):
    modules: list[ModuleInfo]


class ModuleStatus(BaseModel):
    """Per-module health detail rolled up into ``/api/health``."""

    status: str
    version: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    modules: list[str]
    module_status: dict[str, ModuleStatus]


class ReadyResponse(BaseModel):
    status: str
    database: str
    modules: list[str]
    checks: dict[str, bool]
    ollama: str | None = None
    # Only present when PLATFORM_DEBUG is on.
    auth_enabled: bool | None = None
    rate_limit_enabled: bool | None = None


class StatsResponse(BaseModel):
    """Lightweight aggregate counters for a teacher dashboard or health page."""

    submissions: int
    games: int
    cases: int
    modules: int
    uptime_seconds: float


# ------------------------------------------------------------------ middleware
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# add_middleware wraps: the LAST added middleware is the OUTERMOST one.
# Innermost -> outermost: gzip, auth/rate-limit, idempotency replay, request id,
# body-size cap, security headers, then the access log below. Headers and the
# request id therefore wrap auth/rate-limit and 413 responses too.
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(SecurityMiddleware)
app.add_middleware(IdempotencyMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

# Request logging (outermost)
@app.middleware("http")
async def _access_log(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    log_request(request, response.status_code, (time.perf_counter() - start) * 1000)
    return response

install_error_handlers(app)
# Mounted subapps handle their own HTTPExceptions by default; install the same
# unified error shape on each so every module returns consistent JSON errors.
install_error_handlers(game_forge_app)
install_error_handlers(swe_quiz_app)
install_error_handlers(dsds_app)


# ------------------------------------------------------------------- routes
def _ollama_reachable() -> bool:
    """Short, best-effort reachability probe for the local Ollama daemon."""
    url = settings.ollama_url.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=settings.ollama_probe_timeout):  # noqa: S310
            return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


@app.get(
    "/api/health",
    tags=["platform"],
    summary="Aggregate platform health",
    description="Overall status plus each mounted module's status and version.",
    response_model=HealthResponse,
)
def health() -> HealthResponse:
    module_status = {
        module_id: ModuleStatus(
            status="ok" if MODULE_APPS[module_id].routes else "error",
            version=str(getattr(MODULE_APPS[module_id], "version", "unknown")),
        )
        for module_id in MODULES
    }
    healthy = all(entry.status == "ok" for entry in module_status.values())
    return HealthResponse(
        status="ok" if healthy else "degraded",
        service="learning-platform",
        version=app.version,
        modules=MODULES,
        module_status=module_status,
    )


@app.get(
    "/api/ready",
    tags=["platform"],
    summary="Readiness probe",
    description=(
        "Verifies the SQLite persistence layer. Set PLATFORM_READY_CHECK_OLLAMA=1 "
        "to also probe Ollama reachability (short timeout)."
    ),
    response_model=ReadyResponse,
    response_model_exclude_none=True,
)
def readiness() -> ReadyResponse:
    """Readiness probe: verifies the persistence layer, not just the process."""
    db_ok = store.healthy()
    body = ReadyResponse(
        status="ready" if db_ok else "degraded",
        database="ok" if db_ok else "unavailable",
        modules=MODULES,
        checks={"database": db_ok},
    )
    if settings.ready_check_ollama:
        ollama_ok = _ollama_reachable()
        body.checks["ollama"] = ollama_ok
        body.ollama = "ok" if ollama_ok else "unavailable"
    # Posture flags are only exposed to trusted operators, never publicly.
    if settings.debug:
        body.auth_enabled = settings.auth_enabled
        body.rate_limit_enabled = settings.rate_limit_enabled
    return body


@app.get(
    "/api/modules",
    tags=["platform"],
    summary="List available modules",
    description="Module id, title and mount URL for the hub level-select screen.",
    response_model=ModulesResponse,
)
def modules() -> ModulesResponse:
    return ModulesResponse(
        modules=[
            ModuleInfo(id=module_id, title=MODULE_TITLES[module_id], url=MODULE_URLS[module_id])
            for module_id in MODULES
        ]
    )


@app.get(
    "/api/stats",
    tags=["platform"],
    summary="Aggregate platform statistics",
    description=(
        "Cheap aggregate counters for a teacher dashboard: stored SWE Quiz submissions, "
        "registered Game Forge games, DSDS cases, mounted modules and process uptime. "
        "Contains no personal data and needs no authentication."
    ),
    response_model=StatsResponse,
)
def stats() -> StatsResponse:
    """Counts from SQLite and the mounted modules; no PII, no heavy queries."""
    return StatsResponse(
        submissions=store.count_submissions(),
        games=store.count_games(),
        cases=len(all_cases()),
        modules=len(MODULE_APPS),
        uptime_seconds=max(0.0, round(time.monotonic() - _STARTED_AT, 3)),
    )


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Browsers ask for /favicon.ico by default; serve the SVG the pages link to."""
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


@app.get(
    "/",
    tags=["platform"],
    summary="Super Learning World hub",
    description="Serves the hub HTML shell.",
    response_class=FileResponse,
)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


if STATIC.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="platform-static")

# One ASGI application, one browser origin, four mounted FastAPI modules.
app.mount("/game-forge", game_forge_app)
app.mount("/dsds", dsds_app)
app.mount("/swe-quiz", swe_quiz_app)
app.mount("/kernel-arcade", kernel_arcade_app)

logger.info(
    "Learning Platform started (env=%s, auth=%s, rate_limit=%s, db=%s)",
    settings.environment,
    settings.auth_enabled,
    settings.rate_limit_enabled,
    settings.database_path,
)
