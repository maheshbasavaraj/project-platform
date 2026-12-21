"""Static + syntax contract for the Super Learning World hub (improvements 1-10).

The hub is a single static page with an inline script; these checks pin the
behaviour hooks that the browser-level checks exercised. The JS syntax test
runs `node --check` when node is available.
"""

from __future__ import annotations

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


def _html() -> str:
    response = _get("/")
    assert response.status_code == 200
    return response.text


def _css() -> str:
    response = _get("/static/styles.css")
    assert response.status_code == 200
    return response.text


def _arcade_css() -> str:
    response = _get("/static/arcade-front.css")
    assert response.status_code == 200
    return response.text


def _arcade_js() -> str:
    response = _get("/static/arcade-front.js")
    assert response.status_code == 200
    return response.text


def _script(html: str) -> str:
    """The hub's behaviour file (item 90 moved it out of an inline <script>)."""
    response = _get("/static/hub.js")
    assert response.status_code == 200
    return response.text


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


# ============================================================================
# Arcade attract screen (Kernel-Arcade-style front page that plays before the hub)
# ============================================================================
TITLE = "Super Learning Arcade"
FALLBACK = "TOP CHAMPION: BE THE FIRST — SET THE SCORE ★ CAN YOU BEAT IT?"


def test_arcade_attract_layer_is_markup_before_the_hub():
    html = _html()
    assert '<html lang="en" class="is-attract">' in html
    assert '<section class="attract" id="attract" aria-label="Super Learning Arcade">' in html
    # the attract layer comes before the hub wrapper, and the hub is inert + hidden until started
    assert html.index('id="attract"') < html.index('id="hub"')
    assert '<div class="hub" id="hub" inert aria-hidden="true">' in html
    # skip link is still the very first thing in the body
    body_start = html.split("<body>", 1)[1].lstrip()
    assert body_start.startswith('<a class="skip-link" id="skipLink" href="#worlds">')


def test_arcade_marquee_title_has_grouped_words_and_accessible_name():
    html = _html()
    assert '<h1 class="af-wordmark" aria-label="Super Learning Arcade">' in html
    assert html.count('<span class="af-word" aria-hidden="true">') == 3
    assert html.count('class="af-letter"') == 19  # 5 + 8 + 6 letters, one span each
    index = 0
    for word in ("SUPER", "LEARNING", "ARCADE"):
        letters = "".join(f'<span class="af-letter" style="--i:{index + i}">{ch}</span>' for i, ch in enumerate(word))
        index += len(word)
        assert f'<span class="af-word" aria-hidden="true">{letters}</span>' in html
    css = _arcade_css()
    assert "font-size: clamp(12px, 6cqw, 56px);" in css  # clamp() sizing, 12px floor
    assert "flex-wrap: wrap;" in css  # words wrap instead of overflowing
    assert "text-shadow: 4px 4px 0 var(--af-terra);" in css


def test_arcade_start_button_and_hint_copy():
    html = _html()
    assert (
        '<button class="af-start-btn blink" id="startBtn" type="button">INSERT COIN • PRESS START</button>' in html
    )
    assert '<p class="af-hint">press ENTER or SPACE</p>' in html
    js = _arcade_js()
    assert "CREDIT 01 — STARTING!" in js
    assert "btn.textContent = 'STARTING...';" in js
    assert "timer = setTimeout(finish, 1150);" in js  # ~1.0-1.25s before reveal
    assert "if (reduce) { finish(); return; }" in js  # 0ms under reduced motion


def test_arcade_champion_ticker_markup_fallback_and_leaderboard_fetch():
    html = _html()
    assert f'role="marquee" aria-label="{FALLBACK}">' in html
    assert html.count('<div class="af-ticker-row">') == 1
    assert html.count('<div class="af-ticker-row" aria-hidden="true">') == 1
    assert html.count(f"<span>{FALLBACK}</span>") == 6  # 3 copies per row, 2 rows
    js = _arcade_js()
    assert "var LEADERBOARD_URL = '/kernel-arcade/api/leaderboard';" in js
    assert f"var FALLBACK_MSG = '{FALLBACK}';" in js
    assert "TOP CHAMPION: ' + name + ' — ' + Math.round(score) + ' POINTS ★ CAN YOU BEAT IT?'" in js
    assert "fetch(LEADERBOARD_URL, opts)" in js
    assert "catch(function () { clearTimeout(timer); });" in js  # fails silently to the fallback
    assert "var top = (Array.isArray(data) && data.length) ? data[0] : null;" in js  # sorted board -> first row
    css = _arcade_css()
    assert "animation: afTicker 22s linear infinite;" in css
    assert "width: max-content;" in css


def test_arcade_chase_uses_original_sprites_and_pellets():
    html = _html()
    js = _arcade_js()
    # original pixel characters, not the reference's third-party sprites
    assert "HERO_A = [" in js and "HERO_B = [" in js and "BUG_A = [" in js and "BUG_B = [" in js
    assert "shape-rendering=\"crispEdges\"" in js
    for banned in ("pac-man", "pacman", "ghost", "blinky", "inky", "clyde", "pinky"):
        assert banned not in html.lower(), banned
        assert banned not in js.lower(), banned
    assert html.count('class="af-bug" data-bug=') == 4
    assert 'id="chaseHero"' in html and 'id="chasePellets"' in html and 'id="chasePower"' in html
    assert 'class="af-chase" id="chase" aria-hidden="true"' in html
    # motion states: forward -> turn (0.55s pause) -> back -> lap reset
    assert "turnLeft = 0.55;" in js
    assert "mode = 'turn';" in js and "mode = 'back';" in js and "mode = 'fwd';" in js
    assert "powerEl.style.visibility = mode === 'fwd' ? 'visible' : 'hidden';" in js


def test_arcade_session_skip_start_flow_and_hub_guards():
    html = _html()
    js = _arcade_js()
    script = _script(html)
    # sessionStorage skip key + both directions
    assert "var ATTRACT_KEY = 'slw.attract.v1';" in js
    assert "sessionStorage.getItem(ATTRACT_KEY) === '1'" in js
    assert "sessionStorage.setItem(ATTRACT_KEY, '1')" in js
    assert "root.classList.remove('is-attract');" in js and "root.classList.add('attract-done');" in js
    assert "hub.removeAttribute('inert');" in js and "hub.removeAttribute('aria-hidden');" in js
    assert "if (typeof window.__slwAnnounce === 'function') " in js
    assert "window.__slwAnnounce('Arcade started. Choose your world.');" in js
    assert "var first = document.querySelector('.station');" in js
    # auto focus the start button on load, and Enter/Space start the screen
    assert "btn.focus({ preventScroll: true });" in js
    assert "e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar' || e.code === 'Space'" in js
    # the hub's own keyboard walking is gated while the attract screen is up
    assert script.count("if(document.documentElement.classList.contains('is-attract')) return;") >= 2
    # skip link dismisses the attract screen as well as focusing the worlds nav
    assert "if(window.__slwAttract) window.__slwAttract.skip();" in script
    assert "window.__slwAttract = {" in js


def test_arcade_sound_honours_hub_mute_and_reduced_motion():
    js = _arcade_js()
    assert "localStorage.getItem('slw.progress.v1')" in js
    assert "return !(saved && saved.sound === false);" in js
    assert "if (reduce || !soundAllowed()) return;" in js
    assert "window.__slwBeep" not in js  # never re-implements the hub beep


def test_arcade_assets_are_linked_and_served():
    html = _html()
    assert '<link rel="stylesheet" href="/static/arcade-front.css">' in html
    assert '<script src="/static/arcade-front.js"></script>' in html
    css = _get("/static/arcade-front.css")
    js = _get("/static/arcade-front.js")
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert (STATIC / "arcade-front.css").is_file()
    assert (STATIC / "arcade-front.js").is_file()


def test_arcade_js_is_valid_javascript():
    node = shutil.which("node")
    if not node:
        return
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "arcade-front.js"
        target.write_text(_arcade_js(), encoding="utf-8")
        result = subprocess.run([node, "--check", str(target)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_arcade_css_overlay_ticker_and_reduced_motion():
    css = _arcade_css()
    assert "html.is-attract,\nhtml.is-attract body { overflow: hidden; }" in css
    assert "html.attract-done .attract { display: none; }" in css
    attract = css[css.index(".attract {") : css.index("html.attract-done")]
    assert "position: fixed;" in attract and "inset: 0;" in attract and "overflow-x: hidden;" in attract
    reduced = css[css.index("@media (prefers-reduced-motion: reduce)") :]
    for animated in (
        ".attract .af-bulb,",
        ".attract .af-marquee.glow-pulse,",
        ".attract .af-letter,",
        ".attract .af-sheen,",
        ".attract .af-ticker,",
        ".attract .af-start-btn,",
        ".attract .af-up,",
        ".attract .af-credit,",
        ".attract .af-power,",
    ):
        assert animated in reduced, animated
    assert "animation: none !important;" in reduced
    assert ".attract .af-sheen { display: none; }" in reduced
    assert ".attract .af-ticker-row[aria-hidden=\"true\"] { display: none; }" in reduced
    assert "html.reduce-motion .attract .af-letter," in css
    assert "@keyframes afTicker" in css and "@keyframes afBulb" in css and "@keyframes afLetterBounce" in css


def test_arcade_title_meta_fonts_and_theme_color():
    html = _html()
    assert f"<title>{TITLE}</title>" in html
    assert html.count("<title>") == 1
    assert '<meta name="description" content="The Learning Platform presents ' in html
    assert 'Super Learning Arcade: pick one of four worlds and play' in html
    for world in ("Game Forge", "DSDS", "SWE Quiz", "Kernel Arcade"):
        assert world in html.split('<meta name="description"', 1)[1].split(">", 1)[0]
    assert '<meta name="theme-color" content="#141210">' in html
    # fonts are self-hosted (item 12): one shared stylesheet, no Google Fonts request
    assert "fonts.googleapis.com" not in html and "fonts.gstatic.com" not in html
    assert '<link rel="stylesheet" href="/static/fonts.css">' in html
    css = client.get("/static/fonts.css").text
    for family in ("Press Start 2P", "VT323", "Fredoka", "Outfit", "JetBrains Mono"):
        assert f"font-family: '{family}'" in css, family
    for slug in ("press-start-2p", "vt323", "fredoka", "outfit", "jetbrains-mono"):
        assert f"url('/static/fonts/{slug}.woff2')" in css, slug
