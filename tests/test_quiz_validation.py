"""SWE Quiz API: server-side validation (#46), best-answer reveal (#43),
result payload (#42) and practice scope (#44)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from platform_app.swe_quiz import SCENARIOS
from platform_app.swe_quiz import app as quiz_app

client = TestClient(quiz_app)

SCENARIO_ID = next(iter(SCENARIOS))
SCENARIO = SCENARIOS[SCENARIO_ID]
QUESTION = SCENARIO["questions"][0]
BEST = max(QUESTION["options"], key=lambda o: o["score"])
WORST = min(QUESTION["options"], key=lambda o: o["score"])


def _submit(selections, **extra):
    return client.post(
        f"/api/scenarios/{SCENARIO_ID}/submit",
        json={"selections": selections, **extra},
    )


def test_unknown_question_ids_are_ignored():
    payload = {
        "selections": {QUESTION["id"]: BEST["id"], "not-a-question": "x", "q-nope": "y"},
        "unexpected_extra_key": True,
    }
    response = client.post(f"/api/scenarios/{SCENARIO_ID}/submit", json=payload)
    assert response.status_code == 200
    feedback = response.json()["feedback"]
    assert set(feedback) == {q["id"] for q in SCENARIO["questions"]}
    assert feedback[QUESTION["id"]]["rating"] == BEST["rating"]


def test_unknown_option_id_is_scored_as_no_answer():
    response = _submit({QUESTION["id"]: "option-that-does-not-exist"})
    assert response.status_code == 200
    entry = response.json()["feedback"][QUESTION["id"]]
    assert entry["selected_option_label"] == "No answer"
    assert entry["rating"] == "Poor"
    assert entry["is_best"] is False
    assert entry["best_option_label"] == BEST["label"]


def test_best_answer_and_justification_are_revealed_for_a_non_best_pick():
    response = _submit({QUESTION["id"]: WORST["id"]})
    assert response.status_code == 200
    entry = response.json()["feedback"][QUESTION["id"]]
    assert entry["rating"] != "Best"
    assert entry["selected_option_label"] == WORST["label"]
    assert entry["best_option_label"] == BEST["label"]
    assert entry["best_justification"] == BEST["justification"]
    assert entry["best_option_id"] == BEST["id"]
    assert entry["is_best"] is False


def test_best_pick_keeps_all_best_fields_and_marks_is_best():
    entry = _submit({QUESTION["id"]: BEST["id"]}).json()["feedback"][QUESTION["id"]]
    assert entry["is_best"] is True
    assert entry["best_option_label"] == BEST["label"]


def test_all_best_answers_score_full_marks():
    selections = {
        q["id"]: max(q["options"], key=lambda o: o["score"])["id"]
        for q in SCENARIO["questions"]
    }
    body = _submit(selections).json()
    assert body["percent"] == 100
    assert body["score"] == body["max_score"] == 3 * len(SCENARIO["questions"])


def test_submission_round_trip_exposes_summary_and_review_data():
    created = _submit({QUESTION["id"]: WORST["id"]}).json()
    fetched = client.get(f"/api/submissions/{created['submission_id']}")
    assert fetched.status_code == 200
    submission = fetched.json()["submission"]
    assert submission["percent"] == created["percent"]
    assert submission["max_score"] == created["max_score"]
    assert submission["decisions"] == len(SCENARIO["questions"])
    entry = submission["feedback"][QUESTION["id"]]
    assert entry["best_option_label"] == BEST["label"]
    assert entry["selected_option_label"] == WORST["label"]
    assert fetched.json()["scenario"]["id"] == SCENARIO_ID
    # scenario served to the client never leaks ratings/scores
    option = fetched.json()["scenario"]["questions"][0]["options"][0]
    assert set(option) == {"id", "label"}


def test_practice_scope_grades_only_requested_questions():
    subset = [SCENARIO["questions"][0]["id"]]
    body = _submit({QUESTION["id"]: WORST["id"]}, question_ids=subset + ["bogus"]).json()
    assert list(body["feedback"]) == subset
    assert body["max_score"] == BEST["score"]
    assert body["percent"] == round(100 * WORST["score"] / BEST["score"])


def test_selection_caps_reject_oversized_payloads():
    too_many = {f"q-{i}": "a" for i in range(201)}
    assert _submit(too_many).status_code == 422

    long_key = {("k" * 129): "a"}
    assert _submit(long_key).status_code == 422

    long_value = {QUESTION["id"]: "v" * 129}
    assert _submit(long_value).status_code == 422

    # right at the boundary is accepted
    at_limit = {QUESTION["id"]: BEST["id"], **{f"x-{i}": "y" for i in range(199)}}
    assert len(at_limit) == 200
    assert _submit(at_limit).status_code == 200
    assert _submit({QUESTION["id"]: "v" * 128}).status_code == 200


def test_malformed_bodies_return_422():
    url = f"/api/scenarios/{SCENARIO_ID}/submit"
    assert client.post(url, json={"selections": ["a", "b"]}).status_code == 422
    assert client.post(url, json={"selections": {QUESTION["id"]: 7}}).status_code == 422
    assert client.post(url, json={"selections": "nope"}).status_code == 422
    assert client.post(url, content=b"not json", headers={"Content-Type": "application/json"}).status_code == 422
    assert client.post(url, json={"question_ids": "not-a-list"}).status_code == 422


def test_unknown_scenario_and_submission_are_404():
    assert client.get("/api/scenarios/does-not-exist").status_code == 404
    assert client.post("/api/scenarios/does-not-exist/submit", json={"selections": {}}).status_code == 404
    assert client.get("/api/submissions/does-not-exist").status_code == 404
