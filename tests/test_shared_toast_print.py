"""Items 19 and 18 — shared toast component and DSDS print stylesheet.

19: one self-hosted toast component (/static/toast.js + toast.css) is linked by
    every module page, exposes window.PlatformToast.show(message, {type}),
    announces through a polite live region (errors as role=alert), and replaces
    the native alert() calls in the module front-ends.
18: DSDS score reports print without chrome, black on white; the quiz result
    already had @media print (item 48).
"""

from __future__ import annotations

import re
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

DSDS_CSS = ROOT / "dsds" / "dsds" / "web" / "static" / "arcade-theme.css"
DSDS_JS = ROOT / "dsds" / "dsds" / "web" / "static" / "app.js"
QUIZ_CSS = ROOT / "platform_app" / "swe_quiz_static" / "styles.css"


# ---------------------------------------------------------------- item 19

def test_toast_assets_are_served():
    css = client.get("/static/toast.css")
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    js = client.get("/static/toast.js")
    assert js.status_code == 200
    assert "javascript" in js.headers["content-type"]


def test_toast_component_contract():
    js = client.get("/static/toast.js").text
    assert "window.PlatformToast" in js
    assert "show: show" in js
    assert "aria-live', 'polite'" in js or 'aria-live", "polite"' in js or "aria-live" in js
    assert "ptToastRegion" in js
    assert "role', type === 'error' ? 'alert' : 'status'" in js
    assert "Dismiss notification" in js
    assert "MAX_VISIBLE = 3" in js
    assert "textContent = text" in js  # messages are inserted as text, never HTML


def test_toast_css_styles_types_and_respects_motion_and_print():
    css = client.get("/static/toast.css").text
    assert ".pt-toast-region" in css and "position: fixed" in css
    for kind in ("success", "error", "info"):
        assert f'[data-type="{kind}"]' in css
    assert "prefers-reduced-motion" in css
    assert "@media print" in css
    assert "min-width: 44px" in css and "min-height: 44px" in css


@pytest.mark.parametrize("url,path", PAGES)
def test_every_page_links_the_shared_toast(url: str, path: Path):
    html = path.read_text(encoding="utf-8")
    assert '<link rel="stylesheet" href="/static/toast.css"' in html, url
    assert '<script src="/static/toast.js" defer></script>' in html, url
    assert "/static/toast.css" in client.get(url).text


def test_module_frontends_use_the_shared_toast_instead_of_alert():
    forge = (ROOT / "platform_app" / "game_forge_static" / "app.js").read_text(encoding="utf-8")
    quiz = (ROOT / "platform_app" / "swe_quiz_static" / "app.js").read_text(encoding="utf-8")
    dsds = DSDS_JS.read_text(encoding="utf-8")
    ka = (ROOT / "platform_app" / "kernel_arcade_static" / "app.js").read_text(encoding="utf-8")

    assert "PlatformToast" in forge and "toast(`Deleted" in forge and "toast(data.error, 'error')" in forge
    assert "PlatformToast" in quiz and "alert(err.message)" not in quiz
    assert "toast(`Submit failed" in quiz
    assert "window.PlatformToast" in dsds
    assert "window.alert(" not in dsds
    assert "toast(`Your answer was not saved." in dsds
    assert "PlatformToast" in ka
    # the only remaining alert( in the arcade is the guarded fallback inside kaToast
    assert len(re.findall(r"\balert\(", ka)) == 1
    assert "kaToast" in ka


# ---------------------------------------------------------------- item 18

def test_dsds_print_styles_strip_chrome_and_force_black_on_white():
    css = DSDS_CSS.read_text(encoding="utf-8")
    block = css[css.index("@media print"):]
    assert "background: #fff !important" in block
    assert "color: #000 !important" in block
    assert ".topbar" in block and "display: none !important" in block
    assert ".bg-grid" in block and ".ambient" in block
    assert ".report-hero" in block and ".report-list" in block
    assert "box-shadow: none !important" in block
    assert "break-inside: avoid" in block


def test_dsds_opens_the_debrief_before_printing():
    js = DSDS_JS.read_text(encoding="utf-8")
    assert 'addEventListener("beforeprint"' in js
    assert 'addEventListener("afterprint"' in js
    assert "details.debrief-fold:not([open])" in js


def test_quiz_result_print_styles_still_present():
    css = QUIZ_CSS.read_text(encoding="utf-8")
    block = css[css.index("@media print"):]
    assert "background:#fff!important" in block
    assert ".score-card" in block and ".feedback" in block
    assert "display:none!important" in block
