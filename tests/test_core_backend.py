"""Core backend contract: config, store migrations, health, readiness, idempotency, errors, docs."""

from __future__ import annotations

import sqlite3
import uuid

import pytest
from fastapi.testclient import TestClient

import platform_app.app as app_module
from platform_app.app import app
from platform_app.config import Settings
from platform_app.store import SCHEMA_VERSION, Store, store


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


# ------------------------------------------------------------------ 71 / pytest
def test_pyproject_configures_dsds_pythonpath():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.pytest.ini_options]" in text
    assert 'pythonpath = ["dsds"' in text


# ------------------------------------------------------------------ 80 config
def test_settings_constructable_from_mapping_without_global_state():
    before = Settings().as_dict()
    cfg = Settings(
        env={
            "PLATFORM_DATA_DIR": "/tmp/plat-test-data",
            "PLATFORM_API_KEYS": " a, b ,",
            "PLATFORM_TRUSTED_PROXIES": "10.0.0.0/8, 127.0.0.1",
            "PLATFORM_DEBUG": "true",
            "PLATFORM_RATE_LIMIT_CAPACITY": "7",
        }
    )
    assert str(cfg.data_dir).replace("\\", "/").endswith("/tmp/plat-test-data")
    assert cfg.api_keys == {"a", "b"}
    assert cfg.auth_enabled is True
    assert cfg.trusted_proxies == ["10.0.0.0/8", "127.0.0.1"]
    assert cfg.debug is True
    assert cfg.rate_limit_capacity == 7
    # Defaults apply for keys absent from the mapping (never the process env).
    assert Settings(env={}).rate_limit_capacity == 60
    assert Settings(env={}).auth_enabled is False
    # Global settings untouched.
    assert Settings().as_dict() == before


def test_settings_as_dict_redacts_api_keys():
    cfg = Settings(env={"PLATFORM_API_KEYS": "super-secret"})
    rendered = str(cfg.as_dict())
    assert "super-secret" not in rendered


# ------------------------------------------------------------------ 78 store
def test_fresh_store_runs_all_migrations_and_creates_indexes(tmp_path):
    fresh = Store(tmp_path / "fresh.db")
    assert fresh.schema_version() == SCHEMA_VERSION
    with fresh._connect() as conn:
        indexes = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
    assert "idx_swe_quiz_submissions_scenario_created" in indexes
    assert "idx_game_forge_games_created" in indexes
    assert {"swe_quiz_submissions", "game_forge_games", "idempotency_keys"} <= tables


def test_legacy_database_is_upgraded_in_place(tmp_path):
    path = tmp_path / "legacy.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE swe_quiz_submissions (
            id TEXT PRIMARY KEY, scenario_id TEXT NOT NULL, score REAL NOT NULL,
            selections TEXT NOT NULL, feedback TEXT NOT NULL, created_at REAL NOT NULL
        );
        CREATE TABLE game_forge_games (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, topic TEXT, audience TEXT,
            html_path TEXT NOT NULL, bytes INTEGER NOT NULL, created_at REAL NOT NULL
        );
        PRAGMA user_version = 1;
        """
    )
    conn.execute(
        "INSERT INTO swe_quiz_submissions VALUES ('keep-me', 's1', 1.0, '{}', '{}', 1.0)"
    )
    conn.commit()
    conn.close()

    upgraded = Store(path)
    assert upgraded.schema_version() == SCHEMA_VERSION
    assert upgraded.get_submission("keep-me") is not None
    # New table from the latest migration is usable.
    upgraded.save_idempotent("k", "/p", 200, "application/json", b"{}")
    assert upgraded.get_idempotent("k", "/p")["status"] == 200


def test_store_list_games_supports_limit_offset(tmp_path):
    fresh = Store(tmp_path / "games.db")
    ids = [fresh.register_game(f"g{i}.html", f"/tmp/g{i}.html", 10) for i in range(3)]
    assert fresh.count_games() == 3
    assert len(fresh.list_games(limit=2)) == 2
    assert len(fresh.list_games(limit=1, offset=2)) == 1
    assert len(ids) == 3
    assert fresh.list_games(limit=0) == []


# ------------------------------------------------------------ 76 / 89 health
def test_health_reports_each_module_status_and_version(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["service"] == "learning-platform"
    assert body["modules"] == ["game-forge", "dsds", "swe-quiz", "kernel-arcade"]
    assert body["version"]
    statuses = body["module_status"]
    assert set(statuses) == {"game-forge", "dsds", "swe-quiz", "kernel-arcade"}
    for entry in statuses.values():
        assert entry["status"] in {"ok", "error"}
        assert entry["version"] and entry["version"] != "unknown"


def test_ready_does_not_leak_auth_or_rate_limit_posture(client):
    body = client.get("/api/ready").json()
    assert body["database"] in {"ok", "unavailable"}
    assert "auth_enabled" not in body
    assert "rate_limit_enabled" not in body
    assert body["checks"]["database"] is True
    assert "ollama" not in body


def test_ready_ollama_probe_is_optional_and_reported_when_enabled(client, monkeypatch):
    monkeypatch.setattr("platform_app.app.settings.ready_check_ollama", True)
    monkeypatch.setattr("platform_app.app._ollama_reachable", lambda: False)
    body = client.get("/api/ready").json()
    assert body["ollama"] == "unavailable"
    assert body["checks"]["ollama"] is False


def test_ready_exposes_posture_only_in_debug(client, monkeypatch):
    monkeypatch.setattr("platform_app.app.settings.debug", True)
    body = client.get("/api/ready").json()
    assert "auth_enabled" in body and "rate_limit_enabled" in body


# ------------------------------------------------------------------ 77 errors
def test_submission_referencing_vanished_scenario_returns_404(client):
    submission_id = store.save_submission(
        scenario_id="scenario-that-was-removed",
        score=1.0,
        selections={},
        feedback={},
    )
    response = client.get(f"/swe-quiz/api/submissions/{submission_id}")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "http_error"
    assert "message" in body
    assert response.headers.get("x-request-id")


def test_every_response_gets_a_request_id_and_honours_incoming_one(client):
    first = client.get("/api/health")
    assert first.headers.get("x-request-id")
    echoed = client.get("/api/health", headers={"X-Request-Id": "trace-abc-123"})
    assert echoed.headers.get("x-request-id") == "trace-abc-123"
    # Malformed ids are replaced, never reflected.
    weird = client.get("/api/health", headers={"X-Request-Id": "bad id <script>"})
    assert weird.headers.get("x-request-id") != "bad id <script>"
    assert weird.headers.get("x-request-id")


# -------------------------------------------------------------- 73 idempotency
def test_idempotency_key_replays_first_submission(client):
    scenario_id = client.get("/swe-quiz/api/scenarios").json()["scenarios"][0]["id"]
    scenario = client.get(f"/swe-quiz/api/scenarios/{scenario_id}").json()
    selections = {q["id"]: q["options"][0]["id"] for q in scenario["questions"]}
    before = store.count_submissions()
    key = f"idem-test-{uuid.uuid4().hex[:12]}"
    headers = {"Idempotency-Key": key}

    first = client.post(
        f"/swe-quiz/api/scenarios/{scenario_id}/submit", json={"selections": selections}, headers=headers
    )
    second = client.post(
        f"/swe-quiz/api/scenarios/{scenario_id}/submit", json={"selections": selections}, headers=headers
    )
    assert first.status_code == 200 and second.status_code == 200
    assert second.json()["submission_id"] == first.json()["submission_id"]
    assert second.headers.get("idempotent-replayed") == "true"
    assert store.count_submissions() == before + 1

    # A different key is a new submission.
    third = client.post(
        f"/swe-quiz/api/scenarios/{scenario_id}/submit",
        json={"selections": selections},
        headers={"Idempotency-Key": f"{key}-b"},
    )
    assert third.json()["submission_id"] != first.json()["submission_id"]


# --------------------------------------------------------------------- 72 docs
def test_openapi_documents_core_routes(client):
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    for path in ("/api/health", "/api/ready", "/api/modules", "/"):
        assert path in paths
        operation = paths[path]["get"]
        assert operation.get("summary")
        assert operation.get("tags")
        assert "200" in operation["responses"]
    assert schema["info"]["description"]
    assert client.get("/docs").status_code == 200
    assert app_module.app.title == "Learning Platform"


# ------------------------------------------------------------------ 86 hygiene
def test_dockerignore_excludes_secrets_and_local_state():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    text = (root / ".dockerignore").read_text(encoding="utf-8")
    for needle in [".git", ".venv", "data/", ".env", "__pycache__", "_backup_ui"]:
        assert needle in text
