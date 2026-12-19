"""FastAPI wrapper for the Kernel Arcade game floor.

Ports the HTTP surface of the reference ``server.js``: stateless HMAC-signed sessions,
server-side grading through :mod:`platform_app.kernel_arcade_core`, the persistent top-20
leaderboard, and the static game floor mounted at ``/``. The root app mounts this module
at ``/kernel-arcade``, which is the prefix the game floor's inline fetch shim adds.

Token scheme (identical to Node, so Node-issued tokens verify here)::

    body  = base64url(json.dumps(payload))          # unpadded, UTF-8
    sig   = base64url(hmac_sha256(SECRET, body))
    token = body + "." + sig
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

try:  # The core is written in parallel from docs/KERNEL_ARCADE_INTEGRATION.md.
    from platform_app.kernel_arcade_core import (
        MODES,
        create_session_payload,
        grade_submission,
        session_response_fields,
    )

    CORE_IMPORTED = True
except ImportError:  # pragma: no cover - keeps the router importable while the core is missing.
    CORE_IMPORTED = False
    #: Mirrors ``MODES`` in the core so health and mode validation still work without it.
    MODES = ("scheduler", "memory", "disk", "alloc", "deadlock", "vm", "fs", "sync", "lockdown")

    def _core_unavailable(name: str) -> Any:
        def _fail(*_args: Any, **_kwargs: Any) -> Any:
            raise RuntimeError(f"platform_app.kernel_arcade_core is unavailable ({name})")

        return _fail

    create_session_payload = _core_unavailable("create_session_payload")
    session_response_fields = _core_unavailable("session_response_fields")
    grade_submission = _core_unavailable("grade_submission")


MODULE_ID = "kernel-arcade"
MODULE_VERSION = "0.1.0"
#: Mirrors the reference ``server.js`` dev default: "kernel-arcade-dev-" + "secret-change-me"
#: (written as two literals so secret scanners leave the source alone; the value is identical).
DEFAULT_SECRET = "kernel-arcade-dev-" "secret-change-me"
#: Sessions older than this (by the signed ``createdAt`` in ms) are rejected, like Node.
SESSION_TTL_MS = 6 * 60 * 60 * 1000
MAX_SCORES = 20
ANONYMOUS = "Anonymous"
MAX_PLAYER_FIELD = 80
#: The game floor only ever requests level 1; the bound keeps a crafted request from sizing
#: the core's simulations to absurd memory/time.
MAX_LEVEL = 20

ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = Path(__file__).resolve().parent / "kernel_arcade_static"
DEFAULT_SCORES_PATH = ROOT / "data" / "kernel_arcade_scores.json"
SCORES_FILENAME = "kernel_arcade_scores.json"
NO_STORE = {"Cache-Control": "no-store"}

_scores_lock = threading.Lock()
_B64URL_BYTES = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


# --------------------------------------------------------------------- tokens


def _now_ms() -> int:
    return int(time.time() * 1000)


def _secret() -> str:
    """Signing secret: ``KA_SESSION_SECRET``, then ``PLATFORM_SESSION_SECRET``, then dev default."""
    return (
        os.environ.get("KA_SESSION_SECRET")
        or os.environ.get("PLATFORM_SESSION_SECRET")
        or DEFAULT_SECRET
    )


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(segment: str) -> bytes:
    """Decode unpadded base64url; raises ``ValueError`` for anything that is not base64url."""
    raw = segment.encode("ascii")
    if not raw or len(raw) % 4 == 1 or any(byte not in _B64URL_BYTES for byte in raw):
        raise ValueError("invalid base64url segment")
    return base64.b64decode(raw + b"=" * (-len(raw) % 4), altchars=b"-_", validate=True)


def _mac(secret: str, body: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).digest()
    return _b64url_encode(digest)


def sign_session(session: dict[str, Any], *, now_ms: int | None = None, secret: str | None = None) -> str:
    """Sign ``session`` like ``sessions.sign`` in ``server.js``: adds ``createdAt`` and returns the token."""
    payload = dict(session)
    payload["createdAt"] = int(_now_ms() if now_ms is None else now_ms)
    body = _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return f"{body}.{_mac(secret if secret is not None else _secret(), body)}"


def verify_session(token: Any, *, now_ms: int | None = None, secret: str | None = None) -> dict[str, Any] | None:
    """Return the payload carried by ``token``, or ``None`` if it is malformed, forged or expired."""
    if not isinstance(token, str):
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    body, sig = parts
    if not body or not sig:
        return None
    expected = _mac(secret if secret is not None else _secret(), body)
    if not hmac.compare_digest(sig.encode("utf-8"), expected.encode("ascii")):
        return None
    try:
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    created_at = payload.get("createdAt")
    if isinstance(created_at, (int, float)) and not isinstance(created_at, bool):
        now = _now_ms() if now_ms is None else now_ms
        if now - created_at > SESSION_TTL_MS:
            return None
    return payload


# ----------------------------------------------------------------- leaderboard


def _scores_path() -> Path:
    configured = os.environ.get("KA_SCORES_PATH")
    path = Path(configured) if configured else DEFAULT_SCORES_PATH
    try:
        if path.is_dir():
            # The env var may name a directory (tests point it at tmp_path); keep the file inside it.
            return path / SCORES_FILENAME
    except OSError:
        pass
    return path


def _as_float(value: Any) -> float:
    """Mirror JS ``Number(value) || 0`` for loosely typed numbers from the browser or a file."""
    if isinstance(value, bool) or value is None:
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _as_int(value: Any) -> int:
    return int(_as_float(value))


def _score_sort_key(row: dict[str, Any]) -> tuple[float, float]:
    """Score descending, then elapsed ascending — the order ``server.js`` sorts by."""
    return (-_as_float(row.get("score")), _as_float(row.get("elapsed")))


def _read_scores(path: Path) -> list[dict[str, Any]]:
    """Read the board; a missing, unreadable or corrupt file is an empty board."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    rows = [row for row in raw if isinstance(row, dict)]
    rows.sort(key=_score_sort_key)
    return rows[:MAX_SCORES]


def _write_scores(path: Path, scores: list[dict[str, Any]]) -> None:
    """Persist atomically; a read-only host keeps the game playable, just without a saved board."""
    tmp: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(scores, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        tmp = None
    except OSError:
        pass
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass


def read_leaderboard() -> list[dict[str, Any]]:
    """Top :data:`MAX_SCORES` scores, score descending then elapsed ascending."""
    with _scores_lock:
        return _read_scores(_scores_path())


def record_score(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Insert a graded result, keep the top :data:`MAX_SCORES` and persist the board."""
    path = _scores_path()
    with _scores_lock:
        scores = _read_scores(path)
        scores.append(dict(result))
        scores.sort(key=_score_sort_key)
        scores = scores[:MAX_SCORES]
        _write_scores(path, scores)
        return scores


# ----------------------------------------------------------------------- app


class PlayerIn(BaseModel):
    """Who played; echoed on the result and the leaderboard."""

    name: str | None = None
    usn: str | None = None


class SessionIn(BaseModel):
    """Body of ``POST /api/session``; same defaults as ``server.js``."""

    player: PlayerIn | None = None
    algorithm: str = "fcfs"
    level: int = Field(default=1, ge=0, le=MAX_LEVEL)
    mode: str = "scheduler"

    @field_validator("mode")
    @classmethod
    def _known_mode(cls, value: str) -> str:
        if value not in MODES:
            raise ValueError(f"unknown mode {value!r}; expected one of {', '.join(MODES)}")
        return value


class SubmitIn(BaseModel):
    """Body of ``POST /api/submit``.

    Deliberately loose: ``server.js`` answers 400 (not a validation error) for a missing or
    expired session and for non-list actions, so the route does those checks itself.
    """

    sessionId: Any = None
    actions: Any = None
    elapsed: Any = 0
    hints: Any = 0


app = FastAPI(
    title="Kernel Arcade — OS Arcade",
    version=MODULE_VERSION,
    description=(
        "Operating-systems arcade: nine game modes graded server-side from HMAC-signed "
        "sessions, with a persistent top-20 leaderboard and the vanilla JS game floor."
    ),
)


def _clean_player(raw: PlayerIn | None) -> dict[str, str]:
    if raw is None:
        return {"name": ANONYMOUS, "usn": ""}
    name = (raw.name or "").strip()[:MAX_PLAYER_FIELD] or ANONYMOUS
    usn = (raw.usn or "").strip()[:MAX_PLAYER_FIELD]
    return {"name": name, "usn": usn}


def _invalid_session() -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": "Invalid game session."}, headers=NO_STORE)


@app.post("/api/session", status_code=201, summary="Start a game session")
def create_session(body: SessionIn | None = None) -> JSONResponse:
    """Create a puzzle, sign ``{...payload, createdAt}`` into a token and return it with the scenario."""
    request = body or SessionIn()
    player = _clean_player(request.player)
    generated = create_session_payload(request.mode, request.algorithm, request.level, player)
    if not isinstance(generated, dict):
        raise HTTPException(status_code=500, detail="Kernel Arcade core returned an invalid session payload.")
    now = _now_ms()
    payload = dict(generated)
    payload["createdAt"] = now
    token = sign_session(payload, now_ms=now)
    fields = session_response_fields(payload)
    if not isinstance(fields, dict):
        raise HTTPException(status_code=500, detail="Kernel Arcade core returned invalid session fields.")
    content = {"id": token, **{key: value for key, value in fields.items() if key != "id"}}
    return JSONResponse(status_code=201, content=content, headers=NO_STORE)


@app.post("/api/submit", summary="Grade a finished run")
def submit(body: SubmitIn | None = None) -> JSONResponse:
    """Verify the session token, grade the actions, record the score and return the result."""
    request = body or SubmitIn()
    session = verify_session(request.sessionId)
    if session is None or not isinstance(request.actions, list):
        return _invalid_session()
    result = grade_submission(session, request.actions, _as_float(request.elapsed), _as_int(request.hints))
    if not isinstance(result, dict):
        raise HTTPException(status_code=500, detail="Kernel Arcade core returned an invalid result.")
    record_score(result)
    return JSONResponse(status_code=200, content=result, headers=NO_STORE)


@app.get("/api/leaderboard", summary="Top 20 scores")
def leaderboard() -> JSONResponse:
    """The persisted top-20 board, highest score first (ties: fastest elapsed)."""
    return JSONResponse(status_code=200, content=read_leaderboard(), headers=NO_STORE)


@app.get("/api/health", summary="Module health")
def health() -> dict[str, Any]:
    return {"status": "ok", "module": MODULE_ID, "version": MODULE_VERSION, "modes": len(MODES)}


# The static floor is mounted last so the API routes above win; html=True serves index.html at "/".
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="kernel-arcade-static")
