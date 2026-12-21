"""Learning objectives shown before the first decision (#61).

Covers both sides of the platform:

* SWE Quiz — every one of the 35 scenarios carries 2–3 objectives in the JSON,
  the API sends them in ``description.objectives``, the audit script rejects a
  scenario with too few, and the SPA renders them on the detail screen and at
  the top of the quiz before the first decision.
* DSDS — every case declares 2–3 objectives, they survive into the playable
  payload (answers still hidden), the validator rejects a case without them,
  and the intro screen renders them before the first decision.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from dsds.cases import all_cases
from dsds.web.app import app as dsds_app
from dsds.web.serialize import case_playable
from fastapi.testclient import TestClient

from platform_app.swe_quiz import DATA_PATH
from platform_app.swe_quiz import app as quiz_app

ROOT = Path(__file__).resolve().parents[1]
quiz_client = TestClient(quiz_app)
dsds_client = TestClient(dsds_app)

RAW = json.loads(DATA_PATH.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- SWE Quiz


def test_every_quiz_scenario_has_two_or_three_objectives():
    assert len(RAW) == 35
    for scenario in RAW:
        objectives = scenario.get("objectives")
        assert isinstance(objectives, list), f"{scenario['id']} has no objectives list"
        clean = [o for o in objectives if isinstance(o, str) and o.strip()]
        assert 2 <= len(clean) <= 3, f"{scenario['id']} has {len(clean)} objectives"
        for line in clean:
            assert len(line) <= 110, f"{scenario['id']} objective is too long: {line!r}"


def test_quiz_api_sends_objectives_with_the_description():
    res = quiz_client.get("/api/scenarios/scn-001")
    assert res.status_code == 200
    description = res.json()["description"]
    assert isinstance(description["objectives"], list)
    assert len(description["objectives"]) == 3
    assert all(isinstance(x, str) and x.strip() for x in description["objectives"])
    # grading data still never leaks with the objectives
    assert "score" not in json.dumps(description)
    assert "justification" not in json.dumps(description)


def test_quiz_audit_flags_a_scenario_without_objectives():
    from scripts.audit_quiz import audit

    assert audit(RAW) == []

    broken = copy.deepcopy(RAW[:2])
    broken[0]["objectives"] = ["only one"]
    broken[1].pop("objectives")
    problems = audit(broken)
    assert any("scenario 'scn-001'" in p and "objective" in p for p in problems)
    assert any("scn-002" in p and "objectives is not a list" in p for p in problems)


def test_quiz_frontend_renders_objectives_before_the_first_decision():
    res = quiz_client.get("/static/app.js")
    assert res.status_code == 200
    js = res.text
    assert "function objectivesHtml(list)" in js
    assert "What you'll learn" in js
    # detail screen: right after the hero, before the description grid
    assert re.search(r"\$\{objectivesHtml\(d\.objectives\)\}\s*\n\s*<div class=\"description\">", js)
    # quiz screen: between the hero and the resume hint / question list
    detail_idx = js.index("function renderQuiz(scenario, opts)")
    quiz_body = js[detail_idx:]
    assert "objectivesHtml((scenario.description || {}).objectives)" in quiz_body
    assert quiz_body.index("objectivesHtml((scenario.description") < quiz_body.index("class=\"quiz-form\"")


def test_quiz_objectives_have_styles():
    res = quiz_client.get("/static/styles.css")
    assert res.status_code == 200
    css = res.text
    assert ".objectives{" in css
    assert ".objectives h2{" in css


# ---------------------------------------------------------------- DSDS


def test_every_dsds_case_declares_two_or_three_objectives():
    cases = all_cases()
    assert len(cases) == 6
    for case in cases:
        assert 2 <= len(case.objectives) <= 3, f"{case.id} has {len(case.objectives)} objectives"
        for line in case.objectives:
            assert isinstance(line, str) and line.strip()
            assert len(line) <= 110, f"{case.id} objective is too long: {line!r}"


def test_dsds_case_validation_requires_objectives():
    case = all_cases()[0]
    assert case.validate_structure() == []

    stripped = copy.deepcopy(case)
    stripped.objectives = []
    assert any("objectives" in e for e in stripped.validate_structure())

    too_many = copy.deepcopy(case)
    too_many.objectives = ["a", "b", "c", "d"]
    assert any("objectives" in e for e in too_many.validate_structure())


def test_dsds_playable_payload_carries_objectives_without_answers():
    case = all_cases()[0]
    playable = case_playable(case)
    assert playable["objectives"] == case.objectives
    assert playable["learning_objective_hidden"] is True
    # no grading data rides along with the objectives
    blob = json.dumps(playable)
    assert '"score"' not in blob and '"justification"' not in blob


def test_dsds_api_case_payload_includes_objectives():
    res = dsds_client.get("/api/cases/ds_stack")
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body.get("objectives"), list), list(body)[:12]
    assert 2 <= len(body["objectives"]) <= 3


def test_dsds_intro_renders_objectives_screen_before_the_first_decision():
    res = dsds_client.get("/static/app.js")
    assert res.status_code == 200
    js = res.text
    intro = js[js.index("function renderIntro(c") : js.index("function renderOps(c")]
    assert "objectives-box" in intro
    assert "By the end you will be able to" in intro
    assert "c.objectives" in intro
    # the objectives also sit above the first decision inside the play screen
    play = js[js.index("function renderPlay()") : js.index("function renderStory")]
    assert '${decNo === 1 ? renderObjectives() : ""}' in play
    assert play.index("renderObjectives()") < play.index("renderDecisionBody(")
    helper = js[js.index("function renderObjectives()") : js.index("function renderDemo(")]
    assert "state.caseData" in helper and "objectives-box" in helper


def test_dsds_theme_styles_the_objectives_box():
    res = dsds_client.get("/static/arcade-theme.css")
    assert res.status_code == 200
    css = res.text
    assert ".objectives-box {" in css
    assert ".objectives-box ul {" in css
