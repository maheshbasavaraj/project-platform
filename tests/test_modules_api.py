"""Module API polish: OpenAPI docs (tags/summaries/response models) and list caps.

Covers IMPROVEMENTS #72 (OpenAPI polish on SWE Quiz and Game Forge) and #75
(limit/offset caps + pagination shape on their list endpoints).
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import platform_app.game_forge as gf
from platform_app.store import Store
from platform_app.swe_quiz import MAX_OFFSET, MAX_PAGE_SIZE
from platform_app.swe_quiz import app as quiz_app

quiz = TestClient(quiz_app)

SAMPLE_HTML = (
    "<!doctype html><html><head><title>Sample</title></head>"
    "<body><h1>Sample game</h1><script>window.ok = true;</script></body></html>"
)
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture()
def forge(tmp_path, monkeypatch):
    """Isolated games dir + SQLite store + fake Ollama + fake MCP tools."""
    games = tmp_path / "games"
    games.mkdir()
    for name in ("alpha", "beta", "gamma"):
        (games / f"{name}.html").write_text(SAMPLE_HTML, encoding="utf-8")

    test_store = Store(tmp_path / "forge.db")
    monkeypatch.setattr(gf, "GAMES", games)
    monkeypatch.setattr(gf, "store", test_store)
    monkeypatch.setattr(
        gf,
        "_probe_ollama",
        lambda timeout=2.0: {
            "reachable": True,
            "url": "http://127.0.0.1:11434",
            "models": ["llama3:8b"],
            "error": None,
        },
    )
    monkeypatch.setattr(
        gf,
        "_call_mcp",
        lambda tool, arguments: _fake_mcp(tool, arguments),
    )
    return games


async def _fake_mcp(tool: str, arguments: dict[str, Any]) -> Any:
    if tool == "build_game_prompt":
        return f"PROMPT for {arguments['topic']}"
    raise AssertionError(f"unexpected MCP tool {tool}")


def _operations(schema: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """Every (method, path, operation) pair in an OpenAPI document."""
    found = []
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if method in HTTP_METHODS:
                found.append((method, path, operation))
    return found


def _operation(schema: dict[str, Any], path: str, method: str) -> dict[str, Any]:
    return schema["paths"][path][method]


def _param(schema: dict[str, Any], path: str, method: str, name: str) -> dict[str, Any]:
    params = _operation(schema, path, method).get("parameters", [])
    return next(p for p in params if p["name"] == name)


def _response_ref(schema: dict[str, Any], path: str, method: str) -> str:
    content = _operation(schema, path, method)["responses"]["200"]["content"]
    return content["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]


# ------------------------------------------------------------------ OpenAPI #72
def test_swe_quiz_openapi_tags_and_summaries_cover_every_route():
    schema = quiz.get("/openapi.json").json()
    assert schema["info"]["title"] == "SWE Quiz"
    assert schema["info"]["description"]

    declared = {tag["name"] for tag in schema["tags"]}
    assert declared == {"meta", "scenarios", "submissions", "frontend"}
    assert all(tag["description"] for tag in schema["tags"])

    operations = _operations(schema)
    assert operations
    for method, path, operation in operations:
        assert operation.get("tags"), f"{method.upper()} {path} has no tags"
        assert operation.get("summary"), f"{method.upper()} {path} has no summary"
        assert set(operation["tags"]) <= declared, f"{method.upper()} {path} uses an undeclared tag"


def test_swe_quiz_openapi_uses_typed_json_response_models():
    schema = quiz.get("/openapi.json").json()
    assert _response_ref(schema, "/api/health", "get") == "HealthOut"
    assert _response_ref(schema, "/api/scenarios", "get") == "ScenarioListOut"
    assert _response_ref(schema, "/api/scenarios/{scenario_id}", "get") == "ScenarioOut"
    assert _response_ref(schema, "/api/scenarios/{scenario_id}/submit", "post") == "SubmissionResultOut"
    assert _response_ref(schema, "/api/submissions/{submission_id}", "get") == "SubmissionDetailOut"

    schemas = schema["components"]["schemas"]
    assert {"scenarios", "total", "limit", "offset"} <= set(schemas["ScenarioListOut"]["required"])
    assert {"id", "title", "difficulty", "summary", "question_count"} <= set(
        schemas["ScenarioSummaryOut"]["properties"]
    )
    # HTML routes are documented as text/html, not application/json
    for path in ("/", "/{full_path}"):
        content = _operation(schema, path, "get")["responses"]["200"]["content"]
        assert "text/html" in content

    # both 404 error paths are documented where they can happen
    for path, method in (
        ("/api/scenarios/{scenario_id}", "get"),
        ("/api/scenarios/{scenario_id}/submit", "post"),
        ("/api/submissions/{submission_id}", "get"),
    ):
        assert "404" in _operation(schema, path, method)["responses"]


def test_game_forge_openapi_tags_and_summaries_cover_every_route():
    forge_client = TestClient(gf.app)
    schema = forge_client.get("/openapi.json").json()
    assert schema["info"]["title"] == "Game Forge"
    assert schema["info"]["description"]

    declared = {tag["name"] for tag in schema["tags"]}
    assert declared == {"meta", "games", "prompt", "jobs", "play", "frontend"}
    assert all(tag["description"] for tag in schema["tags"])

    operations = _operations(schema)
    assert operations
    for method, path, operation in operations:
        assert operation.get("tags"), f"{method.upper()} {path} has no tags"
        assert operation.get("summary"), f"{method.upper()} {path} has no summary"
        assert set(operation["tags"]) <= declared, f"{method.upper()} {path} uses an undeclared tag"


def test_game_forge_openapi_uses_typed_json_response_models():
    schema = TestClient(gf.app).get("/openapi.json").json()
    expected = {
        ("/health", "get"): "HealthOut",
        ("/api/mcp/tools", "get"): "McpToolsOut",
        ("/api/ollama/status", "get"): "OllamaStatusOut",
        ("/api/games", "get"): "GameListOut",
        ("/api/prompt", "get"): "PromptOut",
        ("/api/prompt", "post"): "PromptOut",
        ("/api/generate", "post"): "GenerateOut",
        ("/api/jobs/{job_id}", "get"): "JobOut",
        ("/api/jobs/{job_id}", "delete"): "JobOut",
        ("/api/jobs/{job_id}/cancel", "post"): "JobOut",
        ("/api/games/{game_id}", "delete"): "DeleteGameOut",
    }
    for (path, method), model in expected.items():
        assert _response_ref(schema, path, method) == model, f"{method.upper()} {path}"

    schemas = schema["components"]["schemas"]
    assert {"games", "total", "limit", "offset", "sort", "query"} <= set(
        schemas["GameListOut"]["required"]
    )
    for path in ("/", "/games/{filename}", "/play/{filename}"):
        content = _operation(schema, path, "get")["responses"]["200"]["content"]
        assert "text/html" in content

    assert "404" in _operation(schema, "/api/jobs/{job_id}", "get")["responses"]
    assert "404" in _operation(schema, "/api/games/{game_id}", "delete")["responses"]
    assert "503" in _operation(schema, "/api/generate", "post")["responses"]


# ------------------------------------------------------- SWE Quiz caps #75
def test_swe_quiz_scenarios_default_keeps_consumer_shape_and_adds_pagination():
    response = quiz.get("/api/scenarios")
    assert response.status_code == 200
    body = response.json()

    # existing frontend reads `{ scenarios: [...] }`; that key is unchanged
    assert isinstance(body["scenarios"], list) and body["scenarios"]
    assert {"total", "limit", "offset"} <= set(body)
    assert body["total"] == len(body["scenarios"])
    assert body["limit"] == MAX_PAGE_SIZE == 100
    assert body["offset"] == 0
    assert set(body["scenarios"][0]) == {"id", "title", "difficulty", "summary", "question_count"}


def test_swe_quiz_scenarios_paginate_without_gaps_or_overlap():
    full = quiz.get("/api/scenarios").json()
    total = full["total"]
    assert total > 5, "seed data should have several scenarios"

    collected: list[str] = []
    offset = 0
    while offset < total:
        page = quiz.get("/api/scenarios", params={"limit": 5, "offset": offset}).json()
        assert page["total"] == total
        assert page["limit"] == 5
        assert page["offset"] == offset
        assert len(page["scenarios"]) <= 5
        collected.extend(s["id"] for s in page["scenarios"])
        offset += 5
    assert collected == [s["id"] for s in full["scenarios"]]

    tail = quiz.get("/api/scenarios", params={"limit": 5, "offset": total}).json()
    assert tail["scenarios"] == [] and tail["total"] == total

    capped = quiz.get("/api/scenarios", params={"limit": MAX_PAGE_SIZE}).json()
    assert len(capped["scenarios"]) == min(total, MAX_PAGE_SIZE)


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": MAX_PAGE_SIZE + 1},
        {"limit": 10_000},
        {"offset": -1},
        {"offset": MAX_OFFSET + 1},
        {"limit": "many"},
    ],
)
def test_swe_quiz_scenarios_rejects_out_of_range_pagination(params):
    assert quiz.get("/api/scenarios", params=params).status_code == 422


def test_swe_quiz_scenarios_documents_limits_in_openapi():
    schema = quiz.get("/openapi.json").json()
    limit = _param(schema, "/api/scenarios", "get", "limit")["schema"]
    offset = _param(schema, "/api/scenarios", "get", "offset")["schema"]
    assert limit["maximum"] == MAX_PAGE_SIZE and limit["minimum"] == 1
    assert limit["default"] == MAX_PAGE_SIZE
    assert offset["maximum"] == MAX_OFFSET and offset["minimum"] == 0
    assert offset["default"] == 0


def test_swe_quiz_graded_responses_keep_every_field_with_response_models():
    scenario_id = quiz.get("/api/scenarios").json()["scenarios"][0]["id"]
    playable = quiz.get(f"/api/scenarios/{scenario_id}").json()
    question = playable["questions"][0]

    submitted = quiz.post(
        f"/api/scenarios/{scenario_id}/submit",
        json={"selections": {question["id"]: question["options"][0]["id"]}},
    )
    assert submitted.status_code == 200, submitted.text
    result = submitted.json()
    assert set(result) == {"submission_id", "score", "max_score", "percent", "feedback"}
    entry = result["feedback"][question["id"]]
    assert set(entry) >= {
        "question_id",
        "selected_option_id",
        "selected_option_label",
        "rating",
        "score",
        "is_best",
        "justification",
        "best_option_id",
        "best_option_label",
        "best_rating",
        "best_score",
        "best_justification",
    }

    detail = quiz.get(f"/api/submissions/{result['submission_id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert set(body) == {"submission", "scenario"}
    assert set(body["submission"]) == {
        "id",
        "scenario_id",
        "score",
        "selections",
        "feedback",
        "created_at",
        "max_score",
        "percent",
        "decisions",
    }
    assert body["submission"]["decisions"] == len(body["submission"]["feedback"])
    assert body["scenario"]["id"] == scenario_id
    assert "score" not in body["scenario"]["questions"][0]["options"][0]


# ------------------------------------------------------ Game Forge caps #75
def test_game_forge_games_default_is_capped_and_documented(forge):
    client = TestClient(gf.app)
    body = client.get("/api/games").json()
    assert body["total"] == 3
    assert body["limit"] == MAX_PAGE_SIZE == 100
    assert body["offset"] == 0
    assert set(body) == {"games", "total", "limit", "offset", "sort", "query"}
    assert set(body["games"][0]) == {
        "id",
        "name",
        "topic",
        "audience",
        "bytes",
        "created_at",
        "file",
        "url",
        "play_url",
    }

    schema = client.get("/openapi.json").json()
    limit = _param(schema, "/api/games", "get", "limit")["schema"]
    offset = _param(schema, "/api/games", "get", "offset")["schema"]
    assert limit["maximum"] == MAX_PAGE_SIZE and limit["minimum"] == 1
    assert limit["default"] == MAX_PAGE_SIZE
    assert offset["maximum"] == MAX_OFFSET and offset["minimum"] == 0


def test_game_forge_games_returns_at_most_100_even_when_more_exist(forge):
    for index in range(105):
        (forge / f"bulk-{index:03d}.html").write_text(SAMPLE_HTML, encoding="utf-8")
    client = TestClient(gf.app)

    default = client.get("/api/games").json()
    assert default["total"] == 108
    assert default["limit"] == 100
    assert len(default["games"]) == 100

    top = client.get("/api/games", params={"limit": MAX_PAGE_SIZE}).json()
    assert len(top["games"]) == 100

    beyond = client.get("/api/games", params={"limit": 100, "offset": 100}).json()
    assert len(beyond["games"]) == 8
    assert beyond["total"] == 108

    seen = {g["id"] for g in top["games"]} | {g["id"] for g in beyond["games"]}
    assert len(seen) == 108, "pages must not overlap or drop rows"


def test_game_forge_games_paginates_with_limit_and_offset(forge):
    client = TestClient(gf.app)
    first = client.get("/api/games", params={"limit": 2, "offset": 0, "sort": "name"}).json()
    second = client.get("/api/games", params={"limit": 2, "offset": 2, "sort": "name"}).json()
    assert first["total"] == second["total"] == 3
    assert [g["name"] for g in first["games"]] == ["alpha", "beta"]
    assert [g["name"] for g in second["games"]] == ["gamma"]
    assert first["limit"] == 2 and second["offset"] == 2


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": MAX_PAGE_SIZE + 1},
        {"offset": -1},
        {"offset": MAX_OFFSET + 1},
        {"limit": "many"},
        {"sort": "bogus"},
    ],
)
def test_game_forge_games_rejects_out_of_range_pagination(forge, params):
    client = TestClient(gf.app)
    assert client.get("/api/games", params=params).status_code == 422


def test_game_forge_payload_shapes_survive_response_models(forge):
    client = TestClient(gf.app)

    health = client.get("/health").json()
    assert set(health) == {"status", "service", "mcp", "games", "registry", "jobs_active"}

    status_response = client.get("/api/ollama/status")
    assert status_response.status_code == 200
    status = status_response.json()
    assert set(status) == {
        "reachable",
        "url",
        "default_model",
        "models",
        "error",
        "setup",
        "samples",
    }
    assert status["samples"]
    assert set(status["samples"][0]) == {"name", "play_url", "bytes"}

    preview = client.get("/api/prompt", params={"topic": "fractions"})
    assert preview.status_code == 200
    assert set(preview.json()) == {"topic", "audience", "session_minutes", "prompt", "mcp_tool"}

    preview_post = client.post("/api/prompt", json={"topic": "fractions", "session_minutes": 5})
    assert preview_post.status_code == 200
    assert set(preview_post.json()) == {"topic", "audience", "session_minutes", "prompt", "mcp_tool"}
    assert client.get("/api/prompt", params={"topic": "x"}).status_code == 422
    assert client.get("/api/prompt", params={"session_minutes": 99}).status_code == 422

    game = client.get("/api/games").json()["games"][0]
    deleted = client.delete(f"/api/games/{game['id']}")
    assert deleted.status_code == 200
    assert set(deleted.json()) == {"deleted", "name", "removed_file"}


def test_game_forge_html_routes_unchanged_after_openapi_metadata(forge):
    client = TestClient(gf.app)
    raw = client.get("/games/alpha.html")
    assert raw.status_code == 200
    assert raw.headers["content-type"].startswith("text/html")
    assert raw.headers["content-security-policy"] == "sandbox allow-scripts"

    wrapper = client.get("/play/alpha.html")
    assert wrapper.status_code == 200
    assert wrapper.headers["content-type"].startswith("text/html")
    assert "<iframe" in wrapper.text

    assert client.get("/games/missing.html").status_code == 404
    assert client.get("/play/missing.html").status_code == 404
    assert client.get("/").status_code == 200
