"""Game Forge test helpers: an isolated forge ``forge`` fixture.

Imported by tests/test_forge_*.py (``from test_forge_helpers import forge``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import platform_app.game_forge as gf
from platform_app.store import Store

SAMPLE_HTML = (
    "<!doctype html><html><head><title>Sample</title></head>"
    "<body><h1>Sample game</h1><script>window.ok = true;</script></body></html>"
)


def wait_job(client: TestClient, job_id: str, want: set[str], timeout: float = 5.0) -> dict[str, Any]:
    """Poll /api/jobs/{id} until it reaches one of ``want`` (or time out)."""
    import time

    deadline = time.time() + timeout
    body: dict[str, Any] = {}
    while time.time() < deadline:
        response = client.get(f"/api/jobs/{job_id}")
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] in want:
            return body
        time.sleep(0.03)
    raise AssertionError(f"job {job_id} never reached {want}; last={body}")


@dataclass
class ForgeEnv:
    games: Path
    store: Store
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    generated: list[dict[str, Any]] = field(default_factory=list)

    def client(self) -> TestClient:
        return TestClient(gf.app)


@pytest.fixture()
def forge(tmp_path, monkeypatch):
    """Isolated GAMES dir + SQLite store + reachable fake Ollama + fake MCP."""
    games = tmp_path / "games"
    games.mkdir()
    (games / "alpha.html").write_text(SAMPLE_HTML, encoding="utf-8")
    (games / "beta.html").write_text(SAMPLE_HTML, encoding="utf-8")

    test_store = Store(tmp_path / "forge.db")
    env = ForgeEnv(games=games, store=test_store)

    monkeypatch.setattr(gf, "GAMES", games)
    monkeypatch.setattr(gf, "store", test_store)
    monkeypatch.setattr(
        gf,
        "_probe_ollama",
        lambda timeout=2.0: {
            "reachable": True,
            "url": "http://127.0.0.1:11434",
            "models": ["gemma4:12b", "llama3:8b"],
            "error": None,
        },
    )

    async def fake_call_mcp(tool: str, arguments: dict[str, Any]) -> Any:
        env.calls.append((tool, arguments))
        if tool == "build_game_prompt":
            return f"PROMPT for {arguments['topic']} / {arguments['audience']} / {arguments['session_minutes']}"
        if tool == "save_game":
            slug = "".join(c if c.isalnum() else "-" for c in arguments["name"].lower()).strip("-")
            path = games / f"{slug or 'game'}.html"
            path.write_text(arguments["html"], encoding="utf-8")
            return {"file": path.name, "url": f"/games/{path.name}", "bytes": path.stat().st_size}
        if tool == "review_checklist":
            return "SELF-VERIFICATION CHECKLIST"
        if tool == "list_games":
            return [
                {"name": p.stem, "url": f"/games/{p.name}", "bytes": p.stat().st_size}
                for p in games.glob("*.html")
            ]
        raise AssertionError(f"unexpected MCP tool {tool}")

    monkeypatch.setattr(gf, "_call_mcp", fake_call_mcp)

    def fake_orchestrator(system_prompt: str, user_prompt: str, model: str | None = None) -> str:
        env.generated.append(
            {
                "system": system_prompt,
                "user": user_prompt,
                "model": model,
                "url": gf._mcp_orchestrator.OLLAMA_URL,
            }
        )
        return SAMPLE_HTML

    monkeypatch.setattr(gf._mcp_orchestrator, "generate_with_ollama", fake_orchestrator)
    return env
