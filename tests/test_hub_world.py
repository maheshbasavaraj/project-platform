"""Static + syntax contract for the Super Learning World hub (improvements 1-10).

The hub is a single static page with an inline script; these checks pin the
behaviour hooks that the browser-level checks exercised. The JS syntax test
runs `node --check` when node is available.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from platform_app.app import app

client = TestClient(app)
STATIC = Path(__file__).resolve().parents[1] / "platform_app" / "static"


def _html() -> str:
    response = client.get("/")
    assert response.status_code == 200
    return response.text


def _css() -> str:
    response = client.get("/static/styles.css")
    assert response.status_code == 200
    return response.text


def _script(html: str) -> str:
    match = re.search(r"<script>(.*?)</script>", html, re.S)
    assert match, "inline hub script not found"
    return match.group(1)


def test_persistence_and_hud_restore_hooks():
    script = _script(_html())
    assert "localStorage" in script
    assert "slw.progress.v1" in script
    assert "localStorage.setItem(STORE_KEY" in script
    assert "localStorage.getItem(STORE_KEY)" in script
    # restored values are written back into the HUD
    assert "function renderHud()" in script
    assert "coinCount.textContent" in script
    assert "scoreEl.textContent" in script


def test_hero_position_is_saved_and_clamped_on_restore():
    script = _script(_html())
    assert "x: Math.round(x)" in script
    assert "state.x" in script and "setX(Number(savedX))" in script
    assert "function setX(v)" in script and "Math.min(maxX(), v)" in script


def test_visited_world_badges_persist():
    html = _html()
    css = _css()
    assert html.count('class="st-badge"') == 4
    assert html.count("st-block") >= 4
    assert ".st-block.done .st-badge" in css
    script = _script(html)
    assert "function renderVisited()" in script
    assert "state.visited.push(id)" in script


def test_sound_toggle_is_persisted_and_beep_respects_it():
    html = _html()
    css = _css()
    assert 'id="muteBtn"' in html
    assert 'aria-pressed="false"' in html
    script = _script(html)
    assert "function beep(freq, dur, type){" in script
    assert "if(!state.sound) return;" in script
    assert "state.sound = !state.sound;" in script
    assert "renderMute()" in script
    assert ".hud-btn" in css


def test_reduced_motion_paths_and_listener():
    script = _script(_html())
    css = _css()
    assert "prefers-reduced-motion: reduce" in script
    assert "motionQuery.addEventListener('change', applyMotionPref)" in script
    assert "reduceMotion" in script
    assert "html.reduce-motion" in css


def test_gamepad_support():
    script = _script(_html())
    assert "navigator.getGamepads" in script
    assert "gamepadconnected" in script
    assert "function pollGamepad()" in script
    assert "keys.padLeft" in script and "keys.padRight" in script
    # pad A enters the station, B jumps
    assert "if(a && !padPrevA)" in script
    assert "if(b && !padPrevB)" in script


def test_jump_physics_and_landing_dust():
    script = _script(_html())
    css = _css()
    assert "const GRAVITY" in script and "JUMP_V" in script and "COYOTE_MS" in script
    assert "function startJump()" in script and "function stepJump()" in script
    assert "function dust()" in script
    assert ".dust{" in css and "@keyframes dustpuff" in css


def test_live_hud_stats_with_graceful_fallback():
    html = _html()
    script = _script(html)
    assert 'id="liveStats"' in html
    assert 'data-live="fallback"' in html
    assert ">4 worlds · 35 scenarios · 6 cases<" in html
    assert 'WORLDS <b id="worldCount">4</b>' in html
    for url in ("/api/modules", "/swe-quiz/api/scenarios", "/dsds/api/cases"):
        assert url in script
    assert "Promise.allSettled" in script
    assert "keep static fallback text" in script


def test_all_coins_reward_is_one_time_and_persisted():
    html = _html()
    css = _css()
    script = _script(html)
    assert "function courseClear()" in script
    assert "if(state.cleared) return;" in script
    assert "COURSE CLEAR!" in script
    assert "state.cleared = true" in script
    assert ".clear-banner" in css and ".confetti" in css


def test_skip_link_and_focusable_blocks():
    html = _html()
    css = _css()
    script = _script(html)
    # first element in the body is the skip link, and it targets the worlds nav
    body_start = html.split("<body>", 1)[1].lstrip()
    assert body_start.startswith('<a class="skip-link" id="skipLink" href="#worlds">')
    assert 'nav class="worlds" id="worlds"' in html
    assert ".skip-link{" in css and ".worlds{display:contents}" in css
    assert "stations[0].focus()" in script
    # stations remain plain anchors, so they are keyboard-focusable
    assert html.count('<a class="station" href=') == 4
    assert html.count('<a class="station" href="/kernel-arcade/" data-world="1-4">') == 1


def test_inline_script_is_valid_javascript():
    node = shutil.which("node")
    if not node:
        return  # syntax gate is covered by node --check locally; skip when absent
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "hub.js"
        target.write_text(_script(_html()), encoding="utf-8")
        result = subprocess.run([node, "--check", str(target)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
