"""Contract for GET /api/stats (item 100): cheap aggregate counters, no PII."""

from __future__ import annotations

from fastapi.testclient import TestClient

import platform_app.app as app_module
from platform_app.app import MODULES, StatsResponse, app
from platform_app.store import store

client = TestClient(app)

EXPECTED_KEYS = {"submissions", "games", "cases", "modules", "uptime_seconds"}


def test_stats_shape_and_types():
    response = client.get("/api/stats")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == EXPECTED_KEYS
    assert isinstance(body["submissions"], int)
    assert isinstance(body["games"], int)
    assert isinstance(body["cases"], int)
    assert isinstance(body["modules"], int)
    assert isinstance(body["uptime_seconds"], (int, float))
    assert body["uptime_seconds"] >= 0
    assert body["modules"] == len(MODULES) == 4
    assert body["cases"] > 0


def test_stats_matches_store_and_mounted_modules():
    body = client.get("/api/stats").json()
    assert body["submissions"] == store.count_submissions()
    assert body["games"] == store.count_games()
    assert body["cases"] == len(app_module.all_cases())
    assert body["modules"] == len(app_module.MODULE_APPS)
    # Uptime is process-relative, so it can never exceed a generous bound.
    assert 0 <= body["uptime_seconds"] < 60 * 60 * 24 * 365


def test_stats_values_come_from_store(monkeypatch):
    monkeypatch.setattr(store, "count_submissions", lambda: 7)
    monkeypatch.setattr(store, "count_games", lambda: 2)
    body = client.get("/api/stats").json()
    assert body["submissions"] == 7
    assert body["games"] == 2


def test_stats_reflects_new_submission():
    before = client.get("/api/stats").json()["submissions"]
    scenario = client.get("/swe-quiz/api/scenarios").json()["scenarios"][0]
    detail = client.get(f"/swe-quiz/api/scenarios/{scenario['id']}").json()
    question = detail["questions"][0]
    submitted = client.post(
        f"/swe-quiz/api/scenarios/{scenario['id']}/submit",
        json={"selections": {question["id"]: question["options"][0]["id"]}},
    )
    assert submitted.status_code == 200
    after = client.get("/api/stats").json()["submissions"]
    assert after == before + 1


def test_stats_has_no_personal_data_or_auth_requirement():
    response = client.get("/api/stats")
    assert response.status_code == 200
    body = response.json()
    # Only numeric counters are exposed.
    assert all(isinstance(value, (int, float)) for value in body.values())
    rendered = response.text.lower()
    for forbidden in ("email", "name", "selections", "feedback", "api_key", "token"):
        assert forbidden not in rendered


def test_stats_openapi_documentation():
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/api/stats"]["get"]
    assert operation["tags"] == ["platform"]
    assert operation["summary"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/StatsResponse"
    }
    component = schema["components"]["schemas"]["StatsResponse"]
    assert set(component["properties"]) == EXPECTED_KEYS
    assert set(component["required"]) == EXPECTED_KEYS
    assert StatsResponse.model_json_schema()["title"] == "StatsResponse"
