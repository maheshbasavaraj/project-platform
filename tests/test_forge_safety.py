"""Game Forge: generated-HTML safety (size cap, external scripts, sandbox, traversal)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from test_forge_helpers import SAMPLE_HTML, ForgeEnv, forge, wait_job  # noqa: F401

import platform_app.game_forge as gf


def _payload(**overrides):
    body = {"topic": "safety", "audience": "ages 8-12", "session_minutes": 5}
    body.update(overrides)
    return body


def test_sanitise_strips_external_scripts_and_keeps_inline():
    html = (
        "<!doctype html><html><head>"
        '<script src="https://cdn.evil.example/game.js"></script>'
        "<script src='//cdn.example/x.js'></script>"
        '<script src="http://example.com/y.js" defer></script>'
        '<script src="local.js"></script>'
        "</head><body><script>let score = 0;</script></body></html>"
    )
    cleaned, report = gf._sanitise_html(html)
    assert "cdn.evil.example" not in cleaned
    assert "cdn.example" not in cleaned
    assert "http://example.com/y.js" not in cleaned
    assert '<script src="local.js"></script>' in cleaned
    assert "let score = 0;" in cleaned
    assert report["removed_external_scripts"] == 3
    assert report["bytes"] == len(cleaned.encode("utf-8"))


def test_sanitise_rejects_oversized_html():
    too_big = "<html><body>" + ("x" * (gf.MAX_HTML_BYTES + 10)) + "</body></html>"
    with pytest.raises(HTTPException) as excinfo:
        gf._sanitise_html(too_big)
    assert excinfo.value.status_code == 413
    assert "KB limit" in excinfo.value.detail

    at_limit = "x" * gf.MAX_HTML_BYTES
    cleaned, _ = gf._sanitise_html(at_limit)
    assert len(cleaned) == gf.MAX_HTML_BYTES


def test_job_fails_on_oversized_generation(forge: ForgeEnv, monkeypatch):
    async def huge_generate(system_prompt, user_prompt, model=None):
        return "<html><body>" + ("y" * (gf.MAX_HTML_BYTES + 1)) + "</body></html>"

    monkeypatch.setattr(gf, "_generate_html", huge_generate)
    with forge.client() as client:
        response = client.post("/api/generate", json=_payload(topic="huge"))
        job = wait_job(client, response.json()["job_id"], {"done", "error"})
    assert job["status"] == "error"
    assert "limit" in job["error"]
    assert not (forge.games / "huge.html").exists()


def test_play_wrapper_embeds_sandboxed_iframe(forge: ForgeEnv):
    with forge.client() as client:
        response = client.get("/play/alpha.html")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'sandbox="allow-scripts"' in response.text
    assert "allow-same-origin" not in response.text
    assert 'src="/game-forge/games/alpha.html"' in response.text


def test_raw_game_route_is_sandboxed_too(forge: ForgeEnv):
    with forge.client() as client:
        response = client.get("/games/alpha.html")
    assert response.status_code == 200
    assert response.text == SAMPLE_HTML
    assert response.headers["content-security-policy"] == "sandbox allow-scripts"
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "path",
    [
        "/games/..%2f..%2fplatform_app%2fconfig.py",
        "/games/%2e%2e%2fsecret.html",
        "/games/..%5c..%5csecret.html",
        "/games/secret.HTML",
        "/games/not-html.txt",
        "/play/..%2f..%2fplatform_app%2fgame_forge.py",
        "/play/%2e%2e%2fsecret.html",
        "/play/missing.html",
    ],
)
def test_path_traversal_and_bad_names_are_404(forge: ForgeEnv, tmp_path, path):
    # a file just outside the games dir that traversal would try to reach
    (forge.games.parent / "secret.html").write_text("<html>secret</html>", encoding="utf-8")
    with forge.client() as client:
        response = client.get(path)
    assert response.status_code == 404, response.text


def test_delete_rejects_bad_id(forge: ForgeEnv):
    with forge.client() as client:
        assert client.delete("/api/games/../../etc/passwd").status_code == 404
        assert client.delete("/api/games/does-not-exist").status_code == 404
