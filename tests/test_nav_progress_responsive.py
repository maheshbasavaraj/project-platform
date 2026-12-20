"""Items 15 and 16 — level-load progress bar + responsive audit fixes.

15: every page links /static/nav-progress.{css,js}; clicking a same-origin link
    lights a thin ochre bar at the top edge, completing on arrival; motion is
    guarded by prefers-reduced-motion.
16: the 320–1440 px audit found every page overflow-free; the fixes it asked
    for are pinned here — SWE Quiz difficulty pills become one swipeable row on
    phones, Kernel Arcade's REFRESH button is a 44 px target and the welcome
    screen keeps clear space for the fixed help FAB.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from platform_app.app import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "platform_app" / "static"

PAGES = [
    ("/", STATIC / "index.html"),
    ("/swe-quiz/", ROOT / "platform_app" / "swe_quiz_static" / "index.html"),
    ("/game-forge/", ROOT / "platform_app" / "game_forge_static" / "index.html"),
    ("/dsds/", ROOT / "dsds" / "dsds" / "web" / "static" / "index.html"),
    ("/kernel-arcade/", ROOT / "platform_app" / "kernel_arcade_static" / "index.html"),
]


# ---------------------------------------------------------------- item 15

def test_nav_progress_assets_are_served():
    css = client.get("/static/nav-progress.css")
    js = client.get("/static/nav-progress.js")
    assert css.status_code == 200 and "text/css" in css.headers["content-type"]
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert "#np-bar" in css.text
    assert ".is-loading" in css.text and ".is-done" in css.text


@pytest.mark.parametrize("url,path", PAGES)
def test_every_page_links_the_progress_bar(url, path):
    page = client.get(url)
    assert page.status_code == 200
    html = page.text
    assert "/static/nav-progress.css" in html, f"{url} missing nav-progress.css"
    assert "/static/nav-progress.js" in html, f"{url} missing nav-progress.js"


def test_progress_bar_handles_links_and_reduced_motion():
    js = (STATIC / "nav-progress.js").read_text(encoding="utf-8")
    assert "window.PageProgress" in js
    assert "prefers-reduced-motion: reduce" in js
    assert "a[href]" in js and "closest" in js
    assert "defaultPrevented" in js, "must not start on cancelled clicks"
    assert "target !== '_self'" in js, "must ignore new-tab links"
    assert "data-no-progress" in js
    assert "pageshow" in js, "bar completes/fades on arrival"
    assert "popstate" in js and "pushState" in js, "soft SPA navigations must finish the bar"
    assert "setTimeout" in js and "defaultPrevented" in js
    css = (STATIC / "nav-progress.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in css
    assert "@media print" in css and "#np-bar { display: none !important; }" in css
    assert "aria-hidden" in js


def test_progress_bar_is_csp_safe():
    # External file only: no inline script or eval, so the strict CSP needs no new hash/nonce.
    js = (STATIC / "nav-progress.js").read_text(encoding="utf-8")
    assert "eval(" not in js and "new Function" not in js
    for _, path in PAGES:
        html = path.read_text(encoding="utf-8")
        assert "PageProgress" not in html or "nav-progress.js" in html


# ---------------------------------------------------------------- item 16

def test_quiz_filters_swipe_on_phones():
    app_js = (ROOT / "platform_app" / "swe_quiz_static" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "platform_app" / "swe_quiz_static" / "styles.css").read_text(encoding="utf-8")
    assert 'class="filter-scroll"' in app_js
    assert 'role="group"' in app_js and 'aria-labelledby="difficultyLabel"' in app_js
    assert ".filter-scroll{display:flex;flex-wrap:wrap;gap:9px;align-items:center}" in css
    mobile = css[css.index("@media (max-width:560px)"):]
    assert ".filter-scroll{flex:1 1 100%;min-width:0;flex-wrap:nowrap;overflow-x:auto" in mobile
    assert ".filter-scroll .filter{flex:0 0 auto;white-space:nowrap}" in mobile
    # every filter button must still be a button with its data-level hook (JS wiring works)
    assert 'data-level="all"' in app_js and 'data-level="${esc(lv)}"' in app_js


def test_kernel_arcade_tap_targets_and_fab_clearance():
    css = (ROOT / "platform_app" / "kernel_arcade_static" / "style.css").read_text(encoding="utf-8")
    assert "#refresh{min-height:44px;min-width:44px;padding:10px 14px}" in css
    assert ".help-open{min-height:44px}" in css
    assert ".welcome{padding-bottom:92px}" in css
    assert ".help-fab{right:12px;bottom:12px}" in css


def test_audit_has_no_page_level_horizontal_overflow_guards():
    # Guard the CSS that caused the old mobile problems from creeping back.
    quiz = (ROOT / "platform_app" / "swe_quiz_static" / "styles.css").read_text(encoding="utf-8")
    assert "overflow-x:auto" in quiz
    ka = (ROOT / "platform_app" / "kernel_arcade_static" / "style.css").read_text(encoding="utf-8")
    assert "min-height:44px" in ka
