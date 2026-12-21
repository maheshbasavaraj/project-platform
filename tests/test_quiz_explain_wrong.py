"""Explain-the-wrong path (#63).

After grading, every quiz option carries its rating and justification so the
result screen can answer "why are the other options weaker?" on request. The
pre-submission payload must keep hiding those scores.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from platform_app.swe_quiz import DATA_PATH, SCENARIOS, app

client = TestClient(app)
RAW = json.loads(DATA_PATH.read_text(encoding="utf-8"))


def _submit_one() -> dict:
    scenario = client.get("/api/scenarios/scn-001").json()
    question = scenario["questions"][0]
    selected = question["options"][-1]["id"]
    res = client.post("/api/scenarios/scn-001/submit", json={"selections": {question["id"]: selected}})
    assert res.status_code == 200
    return res.json()


def test_every_content_option_has_a_weaker_reason_text():
    total = 0
    for scenario in RAW:
        for question in scenario["questions"]:
            for option in question["options"]:
                total += 1
                msg = f"{scenario['id']}/{question['id']} option missing text"
                assert str(option.get("justification") or "").strip(), msg
    assert total == 604


def test_feedback_lists_every_option_with_rating_and_reason():
    result = _submit_one()
    scenario = SCENARIOS["scn-001"]
    feedback = result["feedback"]
    assert len(feedback) == len(scenario["questions"])
    for question in scenario["questions"]:
        entry = feedback[question["id"]]
        opts = entry["options"]
        assert len(opts) == len(question["options"])
        assert [o["id"] for o in opts] == [o["id"] for o in question["options"]]
        top = max(x["score"] for x in question["options"])
        for o, src in zip(opts, question["options"], strict=True):
            assert o["label"] == src["label"]
            assert o["rating"] == src["rating"]
            assert o["justification"] == src["justification"]
            assert o["is_best"] == (src["score"] == top)
        assert sum(1 for o in opts if o["is_best"]) >= 1
    # the one answered question marks the pick, the unanswered ones mark none
    answered_id = scenario["questions"][0]["id"]
    assert sum(1 for o in feedback[answered_id]["options"] if o["is_selected"]) == 1
    other = scenario["questions"][1]["id"]
    assert sum(1 for o in feedback[other]["options"] if o["is_selected"]) == 0


def test_options_survive_a_saved_submission_round_trip():
    result = _submit_one()
    saved = client.get(f"/api/submissions/{result['submission_id']}")
    assert saved.status_code == 200
    feedback = saved.json()["submission"]["feedback"]
    for entry in feedback.values():
        assert len(entry["options"]) >= 2
        assert all(o["justification"].strip() for o in entry["options"])


def test_pre_submission_payload_still_hides_scores_and_reasons():
    body = client.get("/api/scenarios/scn-001").text
    assert "justification" not in body
    assert '"score"' not in body
    assert '"rating"' not in body


def test_result_screen_has_the_on_request_disclosure():
    js = client.get("/static/app.js").text
    assert "function whyOthersHtml(v)" in js
    assert "<details class=\"why-others\">" in js
    assert "<summary>Why the other options are weaker</summary>" in js
    assert "whyOthersHtml(v)" in js[js.index("function result(id)"):]
    css = client.get("/static/styles.css").text
    assert ".why-others{" in css
    assert ".why-others summary{" in css
    assert "min-height:44px" in css
