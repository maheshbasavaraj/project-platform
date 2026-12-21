"""XP, levels and day streaks (#66).

``platform_app/static/xp.js`` is pure local logic: it reads the progress
records each module already keeps in ``localStorage`` and turns them into one
XP total, a level + rank, and a consecutive-day streak. The behaviour test runs
the real file in node against a fake ``localStorage``; the static checks pin
the hub wiring.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from platform_app.app import app

client = TestClient(app)
STATIC = Path(__file__).resolve().parents[1] / "platform_app" / "static"
_CACHE: dict[str, object] = {}


def _get(path: str):
    """One GET per asset per test session (the app rate-limits at 60 req/min)."""
    cached = _CACHE.get(path)
    if cached is None:
        cached = client.get(path)
        _CACHE[path] = cached
    return cached

HARNESS = r"""
const path = process.env.XP_JS;
const memory = {};
globalThis.localStorage = {
  getItem: (k) => (Object.prototype.hasOwnProperty.call(memory, k) ? memory[k] : null),
  setItem: (k, v) => { memory[k] = String(v); },
  removeItem: (k) => { delete memory[k]; },
};
const XP = require(path);
const out = {};
const set = (k, v) => { memory[k] = JSON.stringify(v); };

set('slw.progress.v1', { coins: [0, 1, 2], bonus: [0], visited: ['1-1', '1-2'], cleared: true });
set('sq:progress', { 'scn-001': { best: 80 }, 'scn-002': { best: 150 } });
set('dsds.progress.v1', { ds_stack: { percent: 50 } });
memory['xp'] = '1000';

out.breakdown = XP.breakdown(localStorage);
out.level = XP.levelFor(out.breakdown.total);
out.summaryEmptyStreak = XP.summary(localStorage, new Date(2026, 11, 21)).streak;

out.s1 = XP.touchStreak(localStorage, new Date(2026, 11, 20));
out.s2 = XP.touchStreak(localStorage, new Date(2026, 11, 21));
out.s2again = XP.touchStreak(localStorage, new Date(2026, 11, 21));
out.s3gap = XP.touchStreak(localStorage, new Date(2026, 11, 23));
out.summaryAfterGap = XP.summary(localStorage, new Date(2026, 11, 23)).streak;
out.summaryNextDay = XP.summary(localStorage, new Date(2026, 11, 24)).streak;
out.summaryStale = XP.summary(localStorage, new Date(2026, 11, 25)).streak;
out.streakRaw = XP.readStreak(localStorage);
out.yearRoll = [XP.dayBefore('2026-01-01'), XP.dayBefore('2025-03-01')];
out.emptyStore = [XP.totalXP({ getItem: () => null }), XP.levelFor(-5).level];

const els = {};
const doc = { getElementById: (id) => (els[id] = els[id] || { textContent: '' }) };
out.rendered = XP.render(doc, localStorage, new Date(2026, 11, 24));
out.els = els;
console.log(JSON.stringify(out));
"""


def _js() -> str:
    res = _get("/static/xp.js")
    assert res.status_code == 200
    return res.text


def test_xp_rules_add_up_across_modules():
    """hub 545 + quiz 540 + dsds 200 + arcade 1000 = 2285 → level 5 ARCHITECT."""
    out = _run_harness()
    assert out["breakdown"] == {"hub": 545, "quiz": 540, "dsds": 200, "arcade": 1000, "total": 2285}
    assert out["level"] == {"level": 5, "rank": "ARCHITECT", "xp": 2285, "into": 285, "needed": 500}
    assert out["summaryEmptyStreak"] == 0
    assert out["emptyStore"] == [0, 1]


def test_streak_counts_consecutive_local_days_and_resets_after_a_gap():
    out = _run_harness()
    assert out["s1"]["count"] == 1
    assert out["s2"]["count"] == 2
    assert out["s2again"]["count"] == 2  # same day never double-counts
    assert out["s3gap"]["count"] == 1  # missed the 22nd → back to 1
    assert out["streakRaw"]["best"] == 2
    assert out["summaryAfterGap"] == 1
    assert out["summaryNextDay"] == 1  # yesterday counts as alive
    assert out["summaryStale"] == 0  # two days later the streak is gone
    assert out["yearRoll"] == ["2025-12-31", "2025-02-28"]


def test_render_paints_hud_chips_and_banner_badge():
    out = _run_harness()
    assert out["els"]["xpLevel"]["textContent"] == "5"
    assert out["els"]["xpStreak"]["textContent"] == "1"
    badge = out["els"]["xpBadge"]["textContent"]
    assert "LVL 5 ARCHITECT" in badge and "2285 XP" in badge and "1 day streak" in badge


def test_hub_links_xp_script_and_shows_level_and_streak():
    html = _get("/").text
    hub_js = _get("/static/hub.js").text
    assert _js()  # served
    assert '<script src="/static/xp.js"></script>' in html
    assert html.index("/static/xp.js") < html.index("/static/arcade-front.js")
    assert 'LVL <b id="xpLevel">1</b>' in html
    assert 'STREAK <b id="xpStreak">0</b>d' in html
    assert 'class="xp-badge" id="xpBadge"' in html
    # hub script (hub.js since item 90) touches the streak once on load and refreshes on every coin
    assert "renderXp(true)" in hub_js
    assert "renderXp(false);" in hub_js
    assert "XP.touchStreak(localStorage)" in hub_js


def test_xp_badge_is_styled_in_the_shared_cabinet_sheet():
    res = _get("/static/arcade-ui.css")
    assert res.status_code == 200
    css = res.text
    assert ".xp-badge {" in css
    assert "color: var(--arc-ochre-hi);" in css


def test_every_static_js_file_still_parses():
    """xp.js and the hub behaviour file must be valid JavaScript."""
    node = shutil.which("node")
    if not node:
        return  # syntax gate is covered locally by `node --check`
    assert subprocess.run([node, "--check", str(STATIC / "xp.js")], capture_output=True).returncode == 0
    hub_js = _get("/static/hub.js")  # item 90: hub script is served from a file
    assert hub_js.status_code == 200
    with tempfile.TemporaryDirectory() as tmp:
        hub_file = Path(tmp) / "hub.js"
        hub_file.write_text(hub_js.text, encoding="utf-8")
        assert subprocess.run([node, "--check", str(hub_file)], capture_output=True).returncode == 0


def _run_harness() -> dict:
    node = shutil.which("node")
    if not node:
        import pytest

        pytest.skip("node is not installed")
    env = dict(os.environ)
    env["XP_JS"] = str(STATIC / "xp.js")
    with tempfile.TemporaryDirectory() as tmp:
        harness = Path(tmp) / "xp_harness.js"
        harness.write_text(HARNESS, encoding="utf-8")
        result = subprocess.run([node, str(harness)], capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])
