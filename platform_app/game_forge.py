"""Game Forge FastAPI surface backed by the repository's real MCP server.

Student flow:
    FastAPI page -> build_game_prompt MCP tool -> Ollama -> save_game MCP tool
    -> playable HTML under the same /game-forge origin.

The original ``game_MCP/app.py`` remains the source of truth for MCP tools,
resource, prompt, and generated-game storage. This module mounts that MCP app
and exposes a student-friendly FastAPI surface around it:

* ``POST /api/generate`` queues a generation job and returns a job id at once;
  ``GET /api/jobs/{id}`` reports queued/running/done/error/cancelled and
  ``POST /api/jobs/{id}/cancel`` stops it.
* Ollama endpoint/model come from ``platform_app.config.settings`` (so the
  ``OLLAMA_URL`` / ``OLLAMA_MODEL`` env overrides still win).
* ``/api/ollama/status`` reports reachability + installed models.
* Generated HTML is untrusted: > 512 KB is rejected, external ``<script src>``
  tags are stripped, and games are played inside a sandboxed iframe through
  ``/play/{filename}``.
* The SQLite registry is the single source of truth for saved games; it is
  reconciled against the files on disk before listing.
"""

from __future__ import annotations

import asyncio
import html as html_lib
import importlib.util
import json
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from platform_app.config import settings
from platform_app.store import store

ROOT = Path(__file__).resolve().parents[1]
MCP_SOURCE = ROOT / "game_MCP" / "app.py"
GAME_ORCHESTRATOR = ROOT / "game_MCP" / "game.py"
STATIC = ROOT / "platform_app" / "game_forge_static"

#: Hard ceiling for a generated game document (accepted: 34).
MAX_HTML_BYTES = 512 * 1024
#: Finished jobs are forgotten after this many seconds.
JOB_TTL_SECONDS = 3600
#: Default page size the UI asks for; ``/api/games`` without ``limit`` returns all.
DEFAULT_PAGE_SIZE = 24


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Import actual MCP definitions. No duplicate tool implementation here.
_mcp_server = _load_module("game_forge_mcp_server", MCP_SOURCE)
_mcp_orchestrator = _load_module("game_forge_mcp_orchestrator", GAME_ORCHESTRATOR)
mcp = _mcp_server.mcp
mcp_app = _mcp_server.mcp_app
GAMES = _mcp_server.GAMES_DIR
build_game_prompt = _mcp_server.build_game_prompt

# One Ollama config: platform_app.config.settings (env OLLAMA_* wins there).
_mcp_orchestrator.OLLAMA_URL = settings.ollama_url.rstrip("/")
_mcp_orchestrator.OLLAMA_MODEL = settings.ollama_model

app = FastAPI(title="Game Forge", version="1.1.0")


class GamePromptIn(BaseModel):
    topic: str = Field(..., min_length=2, max_length=120)
    audience: str = Field(default="ages 8-12", min_length=2, max_length=80)
    session_minutes: int = Field(default=7, ge=3, le=60)


class GenerateGameIn(GamePromptIn):
    name: str | None = Field(default=None, max_length=120)
    checklist: bool = False
    model: str | None = Field(default=None, max_length=120)
    prompt_override: str | None = Field(default=None, max_length=200_000)


async def _call_mcp(tool_name: str, arguments: dict[str, Any]) -> Any:
    """Call real FastMCP tool in-process through MCP protocol client."""
    from fastmcp import Client

    async with Client(mcp) as client:
        result = await client.call_tool(tool_name, arguments)
    if getattr(result, "data", None) is not None:
        return result.data
    content = getattr(result, "content", []) or []
    if not content:
        return None
    text = getattr(content[0], "text", None)
    if text is None:
        return content[0]
    try:
        return json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return text


def _normalise_game_url(value: str) -> str:
    if value.startswith("/game-forge/"):
        return value
    return "/game-forge/" + value.lstrip("/")


# ------------------------------------------------------------------ Ollama ---
def _probe_ollama(timeout: float = 2.0) -> dict[str, Any]:
    """Return reachability and installed model names for the configured Ollama."""
    base = settings.ollama_url.rstrip("/")
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=timeout) as response:
            tags = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 - any failure means "not reachable"
        return {"reachable": False, "url": base, "models": [], "error": str(exc)}
    models = sorted(
        {str(model.get("name", "")) for model in tags.get("models", []) if model.get("name")}
    )
    return {"reachable": True, "url": base, "models": models, "error": None}


def _ollama_setup() -> dict[str, str]:
    """Exact commands a student needs to bring local Ollama up."""
    model = settings.ollama_model
    return {
        "install": "winget install Ollama.Ollama",
        "download": "https://ollama.com/download",
        "serve": "ollama serve",
        "pull": f"ollama pull {model}",
    }


def _check_ollama(model: str | None = None) -> str:
    """Fail fast with an actionable 503 when Ollama or the model is missing."""
    info = _probe_ollama()
    if not info["reachable"]:
        raise HTTPException(
            status_code=503,
            detail=(
                "Ollama is not reachable. Start Ollama (`ollama serve`) and pull the "
                f"configured model ({settings.ollama_model}). Error: {info['error']}"
            ),
        )
    chosen = (model or settings.ollama_model).strip() or settings.ollama_model
    if info["models"] and chosen not in info["models"]:
        raise HTTPException(
            status_code=503,
            detail=f"Ollama model {chosen!r} not found. Pull it before generating: ollama pull {chosen}",
        )
    return chosen


async def _generate_html(system_prompt: str, user_prompt: str, model: str | None = None) -> str:
    chosen = await asyncio.to_thread(_check_ollama, model)
    # Keep the orchestrator pointed at the same single config source.
    _mcp_orchestrator.OLLAMA_URL = settings.ollama_url.rstrip("/")
    _mcp_orchestrator.OLLAMA_MODEL = settings.ollama_model
    try:
        return await asyncio.to_thread(
            _mcp_orchestrator.generate_with_ollama,
            system_prompt,
            user_prompt,
            chosen,
        )
    except Exception as exc:  # noqa: BLE001 - surface as an actionable 503
        raise HTTPException(
            status_code=503,
            detail=(
                "Ollama generation unavailable. Start Ollama and pull the configured "
                f"model ({chosen}). Original error: {exc}"
            ),
        ) from exc


# ------------------------------------------------------------ HTML hygiene ---
# <script src="http(s)://…"> or protocol-relative <script src="//…">, with or
# without a closing tag. Inline scripts (the game itself) are kept.
_EXTERNAL_SCRIPT_RE = re.compile(
    r"<script\b[^>]*\bsrc\s*=\s*[\"']?\s*(?:https?:)?//[^>]*?(?:/>|>\s*</script\s*>)",
    re.IGNORECASE | re.DOTALL,
)


def _sanitise_html(html: str) -> tuple[str, dict[str, Any]]:
    """Enforce the size cap and strip external script tags from generated HTML."""
    size = len(html.encode("utf-8"))
    if size > MAX_HTML_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Generated HTML is {size // 1024} KB, over the "
                f"{MAX_HTML_BYTES // 1024} KB limit. Try a shorter session or a smaller model."
            ),
        )
    cleaned, removed = _EXTERNAL_SCRIPT_RE.subn("<!-- external script removed -->", html)
    return cleaned, {"bytes": len(cleaned.encode("utf-8")), "removed_external_scripts": removed}


def _extract_html(raw: str) -> str:
    try:
        return _mcp_orchestrator.extract_html(raw)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# ---------------------------------------------------------------- registry ---
def _reconcile_games() -> dict[str, int]:
    """Make the SQLite registry match the games on disk (files win)."""
    games_dir = Path(GAMES)
    files = {p.name: p for p in sorted(games_dir.glob("*.html")) if p.is_file()}
    seen: set[str] = set()
    stale_ids: list[str] = []
    for row in store.list_games():
        filename = Path(row["html_path"]).name
        if filename not in files or filename in seen:
            stale_ids.append(row["id"])
            continue
        seen.add(filename)
    removed = sum(1 for gid in stale_ids if store.delete_game(gid))
    added = 0
    for filename, path in files.items():
        if filename in seen:
            continue
        store.register_game(
            name=path.stem, html_path=str(path), bytes_size=path.stat().st_size
        )
        added += 1
        seen.add(filename)
    return {"added": added, "removed": removed}


def _registry_rows() -> list[dict[str, Any]]:
    """Saved games straight from the SQLite registry (single source of truth)."""
    rows: list[dict[str, Any]] = []
    for g in store.list_games():
        filename = Path(g["html_path"]).name or f"{g['name']}.html"
        if not filename.endswith(".html"):
            filename += ".html"
        name = g["name"]
        if name.endswith(".html"):
            name = name[: -len(".html")]
        rows.append(
            {
                "id": g["id"],
                "name": name,
                "topic": g["topic"],
                "audience": g["audience"],
                "bytes": g["bytes"],
                "created_at": g["created_at"],
                "file": filename,
                "url": f"/games/{filename}",
                "play_url": f"/play/{filename}",
            }
        )
    return rows


def _sample_games(limit: int = 6) -> list[dict[str, Any]]:
    return [
        {"name": r["name"], "play_url": r["play_url"], "bytes": r["bytes"]}
        for r in _registry_rows()[:limit]
    ]


async def _save_game(
    name: str, html: str, *, topic: str, audience: str
) -> dict[str, Any]:
    """Save through the real MCP ``save_game`` tool and register the result."""
    saved = await _call_mcp("save_game", {"name": name, "html": html})
    if not isinstance(saved, dict) or "url" not in saved:
        raise HTTPException(status_code=502, detail="MCP save_game returned unexpected data")
    filename = Path(saved.get("file") or Path(saved["url"]).name).name
    store.register_game(
        name=Path(filename).stem,
        html_path=str(Path(GAMES) / filename),
        bytes_size=int(saved.get("bytes", len(html))),
        topic=topic,
        audience=audience,
    )
    return {
        **saved,
        "file": filename,
        "url": _normalise_game_url(saved["url"]),
        "play_url": _normalise_game_url(f"/play/{filename}"),
    }


# -------------------------------------------------------------------- jobs ---
_JOBS: dict[str, dict[str, Any]] = {}
_JOB_TASKS: dict[str, asyncio.Task[Any]] = {}
_JOBS_LOCK = threading.Lock()


def _prune_jobs() -> None:
    cutoff = time.time() - JOB_TTL_SECONDS
    with _JOBS_LOCK:
        for job_id in [
            jid
            for jid, job in _JOBS.items()
            if job["updated_at"] < cutoff
            and job["status"] in {"done", "error", "cancelled"}
        ]:
            _JOBS.pop(job_id, None)


def _new_job(body: GenerateGameIn) -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:12]
    now = time.time()
    job: dict[str, Any] = {
        "id": job_id,
        "status": "queued",
        "progress": 0,
        "step": "Queued",
        "topic": body.topic,
        "audience": body.audience,
        "session_minutes": body.session_minutes,
        "model": body.model or settings.ollama_model,
        "checklist": body.checklist,
        "created_at": now,
        "updated_at": now,
        "result": None,
        "error": None,
    }
    with _JOBS_LOCK:
        _JOBS[job_id] = job
    return job


def _update_job(job_id: str, **fields: Any) -> dict[str, Any] | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is None:
            return None
        # A cancelled job never goes back to running/done.
        if job["status"] == "cancelled" and fields.get("status", "cancelled") != "cancelled":
            return dict(job)
        job.update(fields)
        job["updated_at"] = time.time()
        return dict(job)


def _public_job(job: dict[str, Any]) -> dict[str, Any]:
    return {
        **job,
        "job_id": job["id"],
        "url": f"/game-forge/api/jobs/{job['id']}",
        "cancellable": job["status"] in {"queued", "running"},
    }


def _user_prompt(body: GamePromptIn) -> str:
    return (
        f"Build complete single-file HTML game for: {body.topic}. "
        f"Audience: {body.audience}. Session: ~{body.session_minutes} minutes. "
        "Output ONLY raw HTML document; no prose, markdown fences, or commentary."
    )


async def _build_prompt(body: GamePromptIn | GenerateGameIn) -> dict[str, Any]:
    override = getattr(body, "prompt_override", None)
    if override and override.strip():
        return {
            "topic": body.topic,
            "audience": body.audience,
            "session_minutes": body.session_minutes,
            "prompt": override,
            "mcp_tool": "build_game_prompt",
            "edited": True,
        }
    return await _preview_prompt(body)


async def _run_job(job_id: str, body: GenerateGameIn) -> None:
    """Background worker driving one generation job through its states."""
    with _JOBS_LOCK:
        current = _JOBS.get(job_id)
    if current is None or current["status"] == "cancelled":
        return
    model = current.get("model") or settings.ollama_model
    try:
        _update_job(job_id, status="running", progress=10, step="Building the MCP prompt")
        prompt_data = await _build_prompt(body)
        _update_job(job_id, progress=25, step=f"Asking Ollama ({model}) for the game HTML")

        raw = await _generate_html(str(prompt_data["prompt"]), _user_prompt(body), model)
        _update_job(job_id, progress=80, step="Extracting and checking the generated HTML")
        html = _extract_html(raw)
        html, report = _sanitise_html(html)

        _update_job(job_id, progress=90, step="Saving through the Game Forge MCP")
        game = await _save_game(
            body.name or body.topic, html, topic=body.topic, audience=body.audience
        )

        result: dict[str, Any] = {
            "topic": body.topic,
            "model": model,
            "mcp_tools": ["build_game_prompt", "save_game"],
            "game": game,
            "sanitised": report,
        }
        if body.checklist:
            checklist = await _call_mcp("review_checklist", {})
            result["checklist"] = checklist
            result["checklist_tool"] = "review_checklist"

        _update_job(job_id, status="done", progress=100, step="Done", result=result)
    except asyncio.CancelledError:
        _update_job(job_id, status="cancelled", step="Cancelled", error="Cancelled by user")
        raise
    except HTTPException as exc:
        _update_job(job_id, status="error", step="Failed", error=str(exc.detail))
    except Exception as exc:  # noqa: BLE001 - report any failure on the job
        _update_job(job_id, status="error", step="Failed", error=str(exc))


# ------------------------------------------------------------------ routes ---
@app.get("/health")
def health() -> dict[str, Any]:
    with _JOBS_LOCK:
        active_jobs = sum(1 for j in _JOBS.values() if j["status"] in {"queued", "running"})
    return {
        "status": "ok",
        "service": "game-forge",
        "mcp": "mounted",
        "games": len(list(Path(GAMES).glob("*.html"))),
        "registry": len(store.list_games()),
        "jobs_active": active_jobs,
    }


@app.get("/api/mcp/tools")
async def mcp_tools() -> dict[str, Any]:
    from fastmcp import Client

    async with Client(mcp) as client:
        tools = await client.list_tools()
    return {"tools": [tool.name for tool in tools]}


@app.get("/api/ollama/status")
async def ollama_status() -> dict[str, Any]:
    """Reachability, installed models and (when down) setup commands + samples."""
    info = await asyncio.to_thread(_probe_ollama)
    _reconcile_games()
    return {
        "reachable": info["reachable"],
        "url": info["url"],
        "default_model": settings.ollama_model,
        "models": info["models"],
        "error": info["error"],
        "setup": _ollama_setup(),
        "samples": _sample_games(),
    }


@app.get("/api/games")
async def list_games(
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    q: str = Query(default="", max_length=120),
    sort: str = Query(default="newest", pattern="^(newest|oldest|name)$"),
) -> dict[str, Any]:
    """Saved games from the SQLite registry, with search/sort/pagination."""
    _reconcile_games()
    rows = _registry_rows()
    needle = q.strip().lower()
    if needle:
        rows = [
            r
            for r in rows
            if needle in (r["name"] or "").lower() or needle in (r.get("topic") or "").lower()
        ]
    if sort == "name":
        rows.sort(key=lambda r: (r["name"] or "").lower())
    elif sort == "oldest":
        rows.sort(key=lambda r: r["created_at"])
    else:
        rows.sort(key=lambda r: r["created_at"], reverse=True)
    total = len(rows)
    page = rows if limit is None else rows[offset : offset + limit]
    return {
        "games": page,
        "total": total,
        "limit": limit if limit is not None else DEFAULT_PAGE_SIZE,
        "offset": offset,
        "sort": sort,
        "query": q,
    }


@app.get("/api/prompt")
async def preview_prompt_get(
    topic: str = "equivalent fractions",
    audience: str = "ages 8-12",
    session_minutes: int = 7,
) -> dict[str, Any]:
    return await _preview_prompt(
        GamePromptIn(topic=topic, audience=audience, session_minutes=session_minutes)
    )


@app.post("/api/prompt")
async def preview_prompt(body: GamePromptIn) -> dict[str, Any]:
    return await _preview_prompt(body)


async def _preview_prompt(body: GamePromptIn) -> dict[str, Any]:
    prompt = await _call_mcp(
        "build_game_prompt",
        {
            "topic": body.topic,
            "audience": body.audience,
            "session_minutes": body.session_minutes,
        },
    )
    return {
        "topic": body.topic,
        "audience": body.audience,
        "session_minutes": body.session_minutes,
        "prompt": prompt,
        "mcp_tool": "build_game_prompt",
    }


@app.post("/api/generate")
async def generate_game(body: GenerateGameIn) -> dict[str, Any]:
    """Queue a generation job and return its id immediately (poll /api/jobs/{id})."""
    _prune_jobs()
    model = await asyncio.to_thread(_check_ollama, body.model)
    job = _new_job(body)
    _update_job(job["id"], model=model)
    task = asyncio.create_task(_run_job(job["id"], body))
    _JOB_TASKS[job["id"]] = task
    task.add_done_callback(lambda _t, jid=job["id"]: _JOB_TASKS.pop(jid, None))
    return {
        "job_id": job["id"],
        "status": "queued",
        "job_url": f"/game-forge/api/jobs/{job['id']}",
        "job": _public_job(_JOBS[job["id"]]),
    }


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str) -> dict[str, Any]:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        snapshot = dict(job) if job else None
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return _public_job(snapshot)


@app.post("/api/jobs/{job_id}/cancel")
@app.delete("/api/jobs/{job_id}")
async def cancel_job(job_id: str) -> dict[str, Any]:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        status = job["status"] if job else None
    if status is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if status in {"done", "error", "cancelled"}:
        return _public_job(dict(_JOBS[job_id]))
    task = _JOB_TASKS.get(job_id)
    _update_job(job_id, status="cancelled", step="Cancelled", error="Cancelled by user")
    if task is not None and not task.done():
        task.cancel()
    return _public_job(dict(_JOBS[job_id]))


def _safe_game_path(filename: str) -> Path:
    """Resolve a game filename inside GAMES_DIR or raise 404 (path traversal)."""
    name = Path(filename).name
    if not name or not name.endswith(".html") or name.startswith(".") or name == ".html":
        raise HTTPException(status_code=404, detail="Game not found")
    base = Path(GAMES).resolve()
    path = (base / name).resolve()
    if path.parent != base or not path.is_file():
        raise HTTPException(status_code=404, detail="Game not found")
    return path


@app.get("/games/{filename}")
def play_game(filename: str) -> FileResponse:
    """Serve raw game HTML. Direct opens are sandboxed too (opaque origin)."""
    path = _safe_game_path(filename)
    return FileResponse(
        path,
        media_type="text/html",
        headers={
            "Content-Security-Policy": "sandbox allow-scripts",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


_PLAY_WRAPPER = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Game Forge</title>
<style>
  html,body{{margin:0;height:100%;background:#5c94fc;font-family:system-ui,sans-serif}}
  .bar{{display:flex;align-items:center;gap:12px;padding:10px 16px;background:#fffaf0;
    border-bottom:3px solid #d8c9a8;font-size:14px;color:#1a1208}}
  .bar a{{color:#7a1200;font-weight:700;text-decoration:none}}
  .bar b{{font-family:monospace;letter-spacing:.04em;text-transform:capitalize}}
  .bar span{{margin-left:auto;font-size:12px;color:#5a4a33}}
  .stage{{display:block;width:100%;height:calc(100% - 48px);border:0;background:#000}}
</style>
</head>
<body>
<div class="bar">
  <a href="/game-forge/">← Game Forge</a>
  <b>{title}</b>
  <span>Sandboxed: this game cannot read the platform or your data.</span>
</div>
<iframe class="stage" src="/game-forge/games/{src}" title="{title} play area"
  sandbox="allow-scripts" referrerpolicy="no-referrer" allow="autoplay"></iframe>
</body>
</html>
"""


@app.get("/play/{filename}", response_class=HTMLResponse)
def play_game_wrapper(filename: str) -> HTMLResponse:
    """Play a generated game inside a sandboxed iframe (no same-origin access)."""
    path = _safe_game_path(filename)
    title = html_lib.escape(path.stem.replace("-", " ").replace("_", " "))
    src = urllib.parse.quote(path.name)
    return HTMLResponse(
        _PLAY_WRAPPER.format(title=title, src=src),
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@app.delete("/api/games/{game_id}")
def delete_game(game_id: str) -> dict[str, Any]:
    """Remove a generated game from the registry and its file from disk."""
    target = next((g for g in store.list_games() if g["id"] == game_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Game not found")
    path = Path(target["html_path"])
    removed_file = False
    base = Path(GAMES).resolve()
    try:
        inside = path.suffix == ".html" and path.resolve().parent == base
    except OSError:
        inside = False
    if inside and path.is_file():
        path.unlink()
        removed_file = True
    store.delete_game(game_id)
    return {"deleted": game_id, "name": target["name"], "removed_file": removed_file}


if STATIC.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC)), name="game-forge-static")


# Reconcile once at startup (import = app startup; mounted sub-app startup
# events don't fire under the hub). /api/games also reconciles on every call.
try:
    _reconcile_games()
except Exception:  # noqa: BLE001 - never let a stale registry block startup
    pass


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC / "index.html")


# Actual FastMCP Streamable HTTP endpoint: /game-forge/mcp/ after parent mount.
app.mount("/mcp", mcp_app)
