"""Game Forge is unwired as a UI, but its MCP server is mounted at /game-forge/mcp/."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from platform_app.app import app

ROOT = Path(__file__).resolve().parents[1]


def test_mcp_endpoint_is_mounted():
    with TestClient(app) as client:
        response = client.post(
            "/game-forge/mcp/",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "probe", "version": "0"},
                },
            },
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert response.status_code == 200
        assert "jsonrpc" in response.text


def test_game_forge_page_and_http_api_stay_unmounted():
    with TestClient(app) as client:
        assert client.get("/game-forge/").status_code == 404
        assert client.post("/game-forge/api/prompt", json={"topic": "x"}).status_code == 404
        assert client.post("/game-forge/api/generate", json={"topic": "x"}).status_code == 404


def test_game_forge_source_files_stay_on_disk():
    # Kept dormant, not deleted: the module and its static UI remain in the tree.
    assert (ROOT / "platform_app" / "game_forge.py").is_file()
    static = ROOT / "platform_app" / "game_forge_static"
    assert (static / "index.html").is_file()
    assert (static / "app.js").is_file()
