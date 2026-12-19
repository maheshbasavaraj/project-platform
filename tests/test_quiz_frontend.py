"""SWE Quiz static assets carry the UI improvements (#41, #45, #47–#49)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from platform_app.swe_quiz import app as quiz_app

client = TestClient(quiz_app)


def _asset(name: str) -> str:
    response = client.get(f"/static/{name}")
    assert response.status_code == 200
    return response.text


def test_spa_shell_and_assets_are_served():
    index = client.get("/")
    assert index.status_code == 200
    assert "/swe-quiz/static/app.js" in index.text
    assert client.get("/scenarios/scn-001/quiz").status_code == 200


def test_quiz_drafts_are_kept_in_local_storage_under_a_per_scenario_key():
    js = _asset("app.js")
    assert "sq:draft:${key}" in js
    assert "Resumed ${restored} saved answer" in js
    assert "#clearDraft" in js


def test_list_screen_has_search_sort_and_url_state():
    js = _asset("app.js")
    assert 'id="search"' in js
    assert 'id="sort"' in js
    assert "history.replaceState" in js
    assert "next.set('q'" in js and "next.set('sort'" in js and "next.set('level'" in js


def test_progress_badges_read_the_local_progress_store():
    js = _asset("app.js")
    assert "sq:progress" in js
    assert "badge-ring" in js
    assert "class=\"badge\"" in js


def test_result_screen_offers_review_best_answer_export_print_and_practice():
    js = _asset("app.js")
    assert "Best answer: ${esc(v.best_option_label)}" in js
    assert "resultMarkdown" in js and "text/markdown" in js
    assert "window.print()" in js
    assert "/practice/${esc(submission.id)}" in js
    assert "Practice ${missed.length} missed decision" in js
    assert 'id="resultOutcome" role="status" aria-live="polite"' in js


def test_quiz_has_keyboard_play_and_live_region():
    js = _asset("app.js")
    assert "input.dataset.key" in js
    assert "form.requestSubmit()" in js
    assert 'id="quizStatus" role="status" aria-live="polite"' in js
    assert "bindKeys(onKey)" in js


def test_stylesheet_has_focus_ring_and_print_rules():
    css = _asset("styles.css")
    assert ".option:has(input:focus-visible)" in css
    assert "@media print" in css
    assert ".question.active-q" in css
    assert ".badge-ring" in css
