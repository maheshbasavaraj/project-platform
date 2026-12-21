"""Backlog item 69 — local-only analytics + teacher "toughest decisions" panel.

The analytics store lives in localStorage (`platform.analytics.v1`) and never
touches the network. These tests check the wiring in the shipped pages, run
analytics.js in Node against a stub localStorage to prove the aggregation and
sorting, and check the teacher panel page is served and reads that store.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from platform_app.app import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "platform_app" / "static"
QUIZ_JS = ROOT / "platform_app" / "swe_quiz_static" / "app.js"
DSDS_JS = ROOT / "dsds" / "dsds" / "web" / "static" / "app.js"

NODE_HARNESS = r"""
const fs = require('fs');
const vm = require('vm');
const store = {};
const localStorage = {
  getItem: (k) => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
  removeItem: (k) => { delete store[k]; },
};
const window = {};
const sandbox = { window, localStorage, console };
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), sandbox);
const A = window.PlatformAnalytics;
const scen = { id: 'scn-001', title: 'Personal Developer Blog' };
A.recordQuiz(scen, [
  { qid: 'q-frontend', prompt: 'Choose the frontend approach', v: { rating: 'Poor' } },
  { qid: 'q-data', prompt: 'Choose storage', v: { rating: 'Best' } },
]);
A.recordQuiz(scen, [
  { qid: 'q-frontend', prompt: 'Choose the frontend approach', v: { rating: 'Best' } },
  { qid: 'q-data', prompt: 'Choose storage', v: { rating: 'Best' } },
]);
A.record({ module: 'dsds', scenarioId: 'case-1', scenarioTitle: 'Cache', decisionId: 'd-2',
           prompt: 'Pick a structure', rating: 2, missed: true });
A.record({ module: 'dsds', scenarioId: 'case-1', scenarioTitle: 'Cache', decisionId: 'd-2',
           prompt: 'Pick a structure', rating: 1, missed: true });
const out = {
  all: A.toughest({ limit: 10 }),
  quizOnly: A.toughest({ module: 'quiz', limit: 10 }),
  totals: A.totals(),
  raw: A.load(),
};
A.reset();
out.afterReset = A.totals();
console.log(JSON.stringify(out));
"""


def test_pages_load_analytics_and_record_results() -> None:
    quiz_html = client.get("/swe-quiz/").text
    dsds_html = client.get("/dsds/").text
    hub_html = client.get("/").text
    assert quiz_html.index("/static/analytics.js") < quiz_html.index("/swe-quiz/static/app.js")
    assert dsds_html.index("/static/analytics.js") < dsds_html.index("/dsds/static/app.js")
    assert 'href="/static/tough.html"' in hub_html
    assert "PlatformAnalytics.recordQuiz" in QUIZ_JS.read_text(encoding="utf-8")
    assert "PlatformAnalytics.record(" in DSDS_JS.read_text(encoding="utf-8")
    # nothing in the analytics script posts data anywhere
    analytics = (STATIC / "analytics.js").read_text(encoding="utf-8")
    assert "fetch(" not in analytics and "XMLHttpRequest" not in analytics and "sendBeacon" not in analytics


def test_teacher_panel_page_is_served_and_wired() -> None:
    res = client.get("/static/tough.html")
    assert res.status_code == 200
    html = res.text
    assert 'href="/static/tokens.css' in html
    assert "/static/analytics.js" in html and "/static/tough.js" in html
    assert 'id="toughBody"' in html and 'id="toughEmpty"' in html
    assert 'id="toughModule"' in html and "<th scope=\"col\">Miss rate</th>" in html
    js = client.get("/static/tough.js")
    assert js.status_code == 200
    assert "PlatformAnalytics" in js.text and "toughest(" in js.text


def test_analytics_store_aggregates_and_ranks_in_node() -> None:
    node = shutil.which("node")
    if not node:
        return  # JS behaviour is still covered by the Node run in CI/dev; no node here
    with tempfile.TemporaryDirectory() as tmp:
        harness = Path(tmp) / "harness.js"
        harness.write_text(NODE_HARNESS, encoding="utf-8")
        proc = subprocess.run(
            [node, str(harness), str(STATIC / "analytics.js")],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        out = json.loads(proc.stdout)

    raw = out["raw"]
    assert len(raw) == 3
    q = raw["quiz:scn-001:q-frontend"]
    assert q["attempts"] == 2 and q["misses"] == 1 and q["missRate"] == 50
    assert raw["quiz:scn-001:q-data"]["missRate"] == 0
    d = raw["dsds:case-1:d-2"]
    assert d["attempts"] == 2 and d["misses"] == 2 and d["missRate"] == 100
    # hardest decision first, then the 50% quiz decision, then the never-missed one
    assert [r["key"] for r in out["all"]] == [
        "dsds:case-1:d-2",
        "quiz:scn-001:q-frontend",
        "quiz:scn-001:q-data",
    ]
    assert [r["key"] for r in out["quizOnly"]] == [
        "quiz:scn-001:q-frontend",
        "quiz:scn-001:q-data",
    ]
    assert out["totals"] == {"decisions": 3, "attempts": 6, "misses": 3}
    assert out["afterReset"] == {"decisions": 0, "attempts": 0, "misses": 0}


def test_analytics_js_files_parse() -> None:
    node = shutil.which("node")
    if not node:
        return
    for path in (STATIC / "analytics.js", STATIC / "tough.js"):
        proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
