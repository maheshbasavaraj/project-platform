"""Integration contract for the single-origin FastAPI learning platform."""

from __future__ import annotations

from fastapi.testclient import TestClient

from platform_app.app import app

client = TestClient(app)


def test_platform_health_lists_fastapi_modules():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "learning-platform"
    assert body["modules"] == ["game-forge", "dsds", "swe-quiz", "kernel-arcade"]


def test_homepage_is_single_platform_shell():
    response = client.get("/")
    assert response.status_code == 200
    assert "Learning Platform" in response.text
    assert "/game-forge/" in response.text
    assert "/dsds/" in response.text
    assert "/swe-quiz/" in response.text


def test_dsds_is_mounted_under_same_origin():
    response = client.get("/dsds/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "dsds"


def test_game_forge_is_mounted_under_same_origin():
    response = client.get("/game-forge/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_swe_quiz_fastapi_api_is_mounted_under_same_origin():
    response = client.get("/swe-quiz/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "swe-quiz"


def test_swe_quiz_scenarios_and_submission_flow():
    scenarios = client.get("/swe-quiz/api/scenarios")
    assert scenarios.status_code == 200
    data = scenarios.json()
    assert data["scenarios"]
    scenario = data["scenarios"][0]
    assert scenario["id"]
    detail = client.get(f"/swe-quiz/api/scenarios/{scenario['id']}")
    assert detail.status_code == 200
    playable = detail.json()
    assert playable["questions"]
    assert "score" not in playable["questions"][0]["options"][0]

    question = playable["questions"][0]
    option = question["options"][0]["id"]
    submitted = client.post(
        f"/swe-quiz/api/scenarios/{scenario['id']}/submit",
        json={"selections": {question["id"]: option}},
    )
    assert submitted.status_code == 200
    result = submitted.json()
    assert 0 <= result["score"]
    assert result["submission_id"]
    assert question["id"] in result["feedback"]


def test_swe_quiz_frontend_is_served_by_fastapi():
    response = client.get("/swe-quiz/")
    assert response.status_code == 200
    assert "SWE Quiz" in response.text
    assert "/swe-quiz/static/app.js" in response.text


def test_kernel_arcade_is_mounted_under_same_origin():
    response = client.get("/kernel-arcade/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["module"] == "kernel-arcade"
    assert body["modes"] == 9


def test_kernel_arcade_frontend_and_round_trip_are_served_by_fastapi(monkeypatch, tmp_path):
    monkeypatch.setenv("KA_SCORES_PATH", str(tmp_path / "ka_scores.json"))
    page = client.get("/kernel-arcade/")
    assert page.status_code == 200
    assert "app.js" in page.text
    mount = client.get("/kernel-arcade/mount.js")
    assert mount.status_code == 200
    assert '"/kernel-arcade"+u' in mount.text  # fetch-prefix shim, now an external file (item 90)
    assert "mount.js" in page.text

    created = client.post(
        "/kernel-arcade/api/session",
        json={"player": {"name": "Mount", "usn": "MNT01"}, "mode": "scheduler", "algorithm": "fcfs", "level": 1},
    )
    assert created.status_code == 201
    session = created.json()
    assert session["id"]
    assert session["mode"] == "scheduler"
    assert session["processes"]

    submitted = client.post(
        "/kernel-arcade/api/submit",
        json={"sessionId": session["id"], "actions": [], "elapsed": 1000, "hints": 0},
    )
    assert submitted.status_code == 200
    result = submitted.json()
    assert result["mode"] == "scheduler"
    assert isinstance(result["score"], int)
    assert result["total"] == len(session["processes"])

    leaderboard = client.get("/kernel-arcade/api/leaderboard")
    assert leaderboard.status_code == 200
    assert isinstance(leaderboard.json(), list)
