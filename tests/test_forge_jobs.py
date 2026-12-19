"""Game Forge: async generation jobs, model selection, cancel, Ollama status."""

from __future__ import annotations

import time

from test_forge_helpers import SAMPLE_HTML, ForgeEnv, forge, wait_job  # noqa: F401

import platform_app.game_forge as gf


def _payload(**overrides):
    body = {
        "topic": "photosynthesis",
        "audience": "ages 9-11",
        "session_minutes": 6,
        "checklist": False,
    }
    body.update(overrides)
    return body


def test_generate_returns_job_id_and_job_reaches_done(forge: ForgeEnv):
    with forge.client() as client:
        response = client.post("/api/generate", json=_payload())
        assert response.status_code == 200, response.text
        started = response.json()
        assert started["status"] == "queued"
        job_id = started["job_id"]
        assert started["job_url"] == f"/game-forge/api/jobs/{job_id}"

        job = wait_job(client, job_id, {"done", "error"})
        assert job["status"] == "done", job
        assert job["progress"] == 100
        assert job["result"]["game"]["url"] == "/game-forge/games/photosynthesis.html"
        assert job["result"]["game"]["play_url"] == "/game-forge/play/photosynthesis.html"

        # registered in SQLite and listed from the registry
        games = client.get("/api/games").json()
        assert games["total"] == 3
        assert any(g["file"] == "photosynthesis.html" for g in games["games"])

        # the saved file is playable through the sandbox wrapper
        play = client.get("/play/photosynthesis.html")
        assert play.status_code == 200
        assert 'sandbox="allow-scripts"' in play.text


def test_selected_model_is_passed_to_generation(forge: ForgeEnv):
    with forge.client() as client:
        response = client.post("/api/generate", json=_payload(model="llama3:8b"))
        assert response.status_code == 200, response.text
        job = wait_job(client, response.json()["job_id"], {"done", "error"})
    assert job["status"] == "done", job
    assert job["model"] == "llama3:8b"
    assert forge.generated[-1]["model"] == "llama3:8b"


def test_checklist_flag_runs_review_checklist(forge: ForgeEnv):
    with forge.client() as client:
        response = client.post("/api/generate", json=_payload(checklist=True))
        job = wait_job(client, response.json()["job_id"], {"done", "error"})
    assert job["status"] == "done", job
    assert job["result"]["checklist_tool"] == "review_checklist"
    assert "SELF-VERIFICATION CHECKLIST" in str(job["result"]["checklist"])
    assert "review_checklist" in [tool for tool, _ in forge.calls]

    with forge.client() as client:
        response = client.post("/api/generate", json=_payload(checklist=False, topic="gravity"))
        job = wait_job(client, response.json()["job_id"], {"done", "error"})
    assert job["status"] == "done", job
    assert "checklist" not in job["result"]


def test_prompt_override_is_sent_as_the_system_prompt(forge: ForgeEnv):
    with forge.client() as client:
        response = client.post(
            "/api/generate",
            json=_payload(prompt_override="MY EDITED PROMPT"),
        )
        job = wait_job(client, response.json()["job_id"], {"done", "error"})
    assert job["status"] == "done", job
    assert forge.generated[-1]["system"] == "MY EDITED PROMPT"


def test_job_can_be_cancelled_while_running(forge: ForgeEnv, monkeypatch):
    import asyncio
    import threading

    release = threading.Event()

    async def hanging_generate(system_prompt: str, user_prompt: str, model: str | None = None) -> str:
        while not release.is_set():
            await asyncio.sleep(0.01)
        return SAMPLE_HTML

    monkeypatch.setattr(gf, "_generate_html", hanging_generate)

    with forge.client() as client:
        response = client.post("/api/generate", json=_payload(topic="cancel me"))
        job_id = response.json()["job_id"]
        wait_job(client, job_id, {"running"})

        cancelled = client.post(f"/api/jobs/{job_id}/cancel")
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "cancelled"

        job = wait_job(client, job_id, {"cancelled"})
        assert job["cancellable"] is False
        # cancelling twice is idempotent
        assert client.post(f"/api/jobs/{job_id}/cancel").json()["status"] == "cancelled"

        # the raw file was never written
        games = client.get("/api/games").json()
        assert not any(g["file"] == "cancel-me.html" for g in games["games"])
    release.set()


def test_unknown_job_is_404(forge: ForgeEnv):
    with forge.client() as client:
        assert client.get("/api/jobs/nope").status_code == 404
        assert client.post("/api/jobs/nope/cancel").status_code == 404


def test_generate_returns_503_when_ollama_is_down(forge: ForgeEnv, monkeypatch):
    monkeypatch.setattr(
        gf,
        "_probe_ollama",
        lambda timeout=2.0: {
            "reachable": False,
            "url": "http://127.0.0.1:11434",
            "models": [],
            "error": "connection refused",
        },
    )
    with forge.client() as client:
        response = client.post("/api/generate", json=_payload())
    assert response.status_code == 503
    assert "Ollama" in response.json()["detail"]


def test_generate_returns_503_when_model_is_not_installed(forge: ForgeEnv):
    with forge.client() as client:
        response = client.post("/api/generate", json=_payload(model="ghost:1b"))
    assert response.status_code == 503
    assert "ghost:1b" in response.json()["detail"]


def test_ollama_status_lists_models_and_setup(forge: ForgeEnv):
    with forge.client() as client:
        body = client.get("/api/ollama/status").json()
    assert body["reachable"] is True
    assert body["models"] == ["gemma4:12b", "llama3:8b"]
    assert body["default_model"] == gf.settings.ollama_model
    assert body["setup"]["pull"].startswith("ollama pull ")
    assert body["samples"]  # bundled games are offered


def test_ollama_status_serves_setup_when_down(forge: ForgeEnv, monkeypatch):
    monkeypatch.setattr(
        gf,
        "_probe_ollama",
        lambda timeout=2.0: {"reachable": False, "url": "http://127.0.0.1:11434", "models": [], "error": "boom"},
    )
    with forge.client() as client:
        body = client.get("/api/ollama/status").json()
    assert body["reachable"] is False
    assert body["models"] == []
    assert body["setup"]["serve"] == "ollama serve"
    assert body["setup"]["download"].startswith("https://ollama.com")


def test_generate_html_threads_model_to_orchestrator(forge: ForgeEnv):
    import asyncio

    html = asyncio.run(gf._generate_html("SYS", "USER", "llama3:8b"))
    assert html == SAMPLE_HTML
    seen = forge.generated[-1]
    assert seen["system"] == "SYS"
    assert seen["model"] == "llama3:8b"
    assert seen["url"] == gf.settings.ollama_url.rstrip("/")


def test_config_single_source_of_truth():
    assert gf._mcp_orchestrator.OLLAMA_MODEL == gf.settings.ollama_model
    assert gf._mcp_orchestrator.OLLAMA_URL == gf.settings.ollama_url.rstrip("/")


def test_job_ttl_prune(forge: ForgeEnv):
    job = gf._new_job(gf.GenerateGameIn(topic="stale", audience="ages 8-12", session_minutes=5))
    gf._JOBS[job["id"]].update(status="done", updated_at=time.time() - gf.JOB_TTL_SECONDS - 10)
    gf._prune_jobs()
    assert job["id"] not in gf._JOBS
