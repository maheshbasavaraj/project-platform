"""Game Forge page UX / accessibility contract (items 13, 14, 20, 21-30).

Static contract checks over the forge HTML/CSS/JS plus a live TestClient hit on
the unified app so the page is proven to be served with the new markup.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "platform_app" / "game_forge_static"
HTML_PATH = STATIC / "index.html"
JS_PATH = STATIC / "app.js"
CSS_PATH = STATIC / "styles.css"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _luminance(hex_colour: str) -> float:
    channels = [int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground: str, background: str) -> float:
    a, b = _luminance(foreground), _luminance(background)
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


# --------------------------------------------------------------- item 13
def test_head_declares_favicon_and_theme_colour():
    html = read(HTML_PATH)
    assert '<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">' in html
    assert '<meta name="theme-color" content="#141210">' in html


def test_stylesheet_uses_the_kernel_arcade_palette_only():
    css = read(CSS_PATH).lower()
    for retired in ("#fbd000", "#ffe04a", "#fffaf0", "#5c94fc", "#0c1f47", "#d8c9a8"):
        assert retired not in css, f"leftover light-theme colour {retired}"
    assert "#141210" in css and "#1e1b18" in css and "#5c5346" in css


def test_favicon_reference_stays_valid_when_hub_ships_the_asset():
    html = read(HTML_PATH)
    assert 'href="/static/favicon.svg"' in html  # referenced even if the hub asset lands later
    favicon = ROOT / "platform_app" / "static" / "favicon.svg"
    if favicon.is_file():
        assert favicon.read_text(encoding="utf-8").lstrip().startswith("<svg")


# --------------------------------------------------------------- item 14
def test_saved_games_render_skeleton_cards_while_loading():
    html, js, css = read(HTML_PATH), read(JS_PATH), read(CSS_PATH)
    assert 'id="games" class="grid" aria-label="Saved games" aria-busy="true"' in html
    assert html.count('class="card card-skeleton"') >= 4
    assert '<article class="card card-skeleton" aria-hidden="true">' in html
    assert "function renderSkeletons" in js and "renderSkeletons();" in js
    assert "card-skeleton" in js
    assert "@keyframes gf-shimmer" in css
    assert "@media (prefers-reduced-motion:reduce){.skeleton,.sk{animation:none}}" in css


def test_ollama_status_shows_a_skeleton_then_fills_in():
    html, js = read(HTML_PATH), read(JS_PATH)
    assert 'id="ollamaBadge" class="ollama-badge" data-state="checking"' in html
    assert 'class="skeleton sk-badge"' in html
    assert "setBadge('checking'" in js
    assert "skel.hidden = !loading" in js
    assert "loading: true" in js


def test_tool_chips_show_placeholders_not_blank_space():
    html, js = read(HTML_PATH), read(JS_PATH)
    assert 'id="toolRow" aria-busy="true"' in html
    assert html.count('tool-chip skeleton sk-chip') >= 3
    assert "setAttribute('aria-busy', 'false')" in js


# --------------------------------------------------------------- item 20
def test_games_list_has_empty_states_with_helpful_copy():
    js = read(JS_PATH)
    assert "No saved games yet" in js
    assert "Forge the first one" in js
    assert "No games match your search" in js
    assert "Clear search" in js
    assert 'href="#forge-form"' in js


def test_games_list_error_state_offers_retry():
    js, css = read(JS_PATH), read(CSS_PATH)
    assert "function renderGamesError" in js
    assert "couldn’t be loaded" in js
    assert 'id="gamesRetry"' in js
    assert "e.target.closest('#gamesRetry')" in js
    assert "Retry loading more" in js
    assert ".state-box" in css and ".state-box.state-error" in css


def test_ollama_status_error_state_offers_retry():
    html, js, css = read(HTML_PATH), read(JS_PATH), read(CSS_PATH)
    assert 'id="ollamaRetry"' in html
    assert "function renderOllamaError" in js
    assert "Ollama status unavailable" in js
    assert "$('#ollamaRetry').onclick" in js
    assert '.ollama-badge[data-state="error"]' in css


def test_job_polling_error_state_offers_retry_and_keeps_job_id():
    html, js = read(HTML_PATH), read(JS_PATH)
    assert 'id="jobRetry"' in html
    assert 'id="jobError"' in html
    assert "status: 'poll-error'" in js
    assert "Connection lost while checking the job" in js
    assert "$('#jobRetry').onclick" in js
    assert "pollJob(activeJob, submitBtn)" in js
    assert "form.requestSubmit()" in js


def test_job_progress_bar_exposes_progressbar_semantics():
    html, js = read(HTML_PATH), read(JS_PATH)
    assert 'role="progressbar"' in html
    assert 'aria-valuemin="0"' in html and 'aria-valuemax="100"' in html and 'aria-valuenow="0"' in html
    assert "track.setAttribute('aria-valuenow'" in js
    assert "track.setAttribute('aria-valuetext'" in js
    assert 'id="jobPlay"' in html and 'id="cancelJob"' in html


# --------------------------------------------------------------- item 21
def test_live_regions_announce_job_status_save_and_delete():
    html, js = read(HTML_PATH), read(JS_PATH)
    for region_id in ("srStatus", "jobAnnounce", "gamesStatus", "toolStatus"):
        tag = re.search(r"<[^>]*id=\"" + region_id + r"\"[^>]*>", html)
        assert tag, f"missing live region #{region_id}"
        assert 'aria-live="polite"' in tag.group(0), region_id
        assert 'role="status"' in tag.group(0), region_id
    assert "function say(" in js
    assert "say('#jobAnnounce'" in js
    assert "say('#srStatus', `Deleted" in js or 'focusGamesHeading' in js
    assert "Generation complete" in js and "Generation cancelled" in js
    assert "Copied to clipboard" in js


def test_game_count_is_announced_through_games_status():
    js = read(JS_PATH)
    assert "Showing ${shown} of ${state.total} games." in js
    assert "No saved games yet. Forge the first one above." in js


# --------------------------------------------------------------- item 22
def test_focus_visible_ring_is_thick_offset_and_high_contrast():
    css = read(CSS_PATH)
    match = re.search(
        r"a:focus-visible,button:focus-visible[^{]*\{outline:(\d+)px solid (#[0-9a-fA-F]{6});outline-offset:(\d+)px\}",
        css,
    )
    assert match, "missing :focus-visible ring rule"
    width, colour, offset = int(match.group(1)), match.group(2).lower(), int(match.group(3))
    assert width >= 2 and offset >= 2
    for background in ("#1E1B18", "#2A2520", "#12100E"):
        assert contrast(colour, background) >= 3.0, (colour, background)
    assert ".card-link:focus-visible" in css
    # #promptEdit declares outline:none with an id, so the ring needs matching specificity
    assert "#promptEdit:focus-visible{outline:3px solid #EBC68C;outline-offset:2px}" in css


def test_hero_heading_is_cream_on_dark_without_legacy_shadow():
    css = read(CSS_PATH)
    rules = re.findall(r"(?m)^h1\{([^}]*)\}", css)
    assert rules, "missing h1 rule"
    pixel = [body for body in rules if "Press Start 2P" in body]
    assert pixel, "missing pixel-theme h1 rule"
    assert "color:#E6DFD3" in pixel[0]
    assert "text-shadow:none" in pixel[0]
    assert "#fff;" not in pixel[0]


# --------------------------------------------------------------- item 24
def test_skip_link_and_landmarks_exist():
    html = read(HTML_PATH)
    assert '<a class="skip-link" href="#main">Skip to content</a>' in html
    assert '<main id="main" tabindex="-1">' in html
    for landmark in ("<header", "<nav", "<main", "<footer"):
        assert landmark in html
    assert 'aria-label="Learning modules"' in html
    assert ".skip-link:focus,.skip-link:focus-visible{top:14px}" in read(CSS_PATH)


# --------------------------------------------------------------- item 25
def test_no_text_is_declared_below_12px():
    css = read(CSS_PATH)
    sizes = [float(value) for value in re.findall(r"font-size:\s*(\d+(?:\.\d+)?)px", css)]
    assert sizes
    assert min(sizes) >= 12, f"smallest declared font-size is {min(sizes)}px"


def test_key_text_colours_meet_4_5_to_1_on_their_backgrounds():
    pairs = [
        ("#E6DFD3", "#1E1B18"),  # ink on panels
        ("#E6DFD3", "#141210"),  # ink on the cabinet background
        ("#A69B8C", "#1E1B18"),  # dim body copy on panels
        ("#D4A359", "#1E1B18"),  # ochre headings on panels
        ("#CFC7B8", "#1E1B18"),  # form labels on panels
        ("#17130D", "#D4A359"),  # CTA label on the ochre button
        ("#CF7658", "#211815"),  # error heading on the tinted state box
        ("#8F8371", "#12100E"),  # placeholders on input wells
    ]
    for foreground, background in pairs:
        assert contrast(foreground, background) >= 4.5, (foreground, background)


# --------------------------------------------------------------- item 26
def test_tap_targets_are_at_least_44px():
    css = read(CSS_PATH)
    block = css[css.index("/* 26 — tap targets"):css.index("/* 25 — placeholders")]
    assert "min-height:44px" in block
    for selector in (".button", ".card-del", "select", "header nav a", "label.check"):
        assert selector in block, selector
    assert ".skip-link" in css and "min-height:44px" in css[css.index(".skip-link{"):css.index(".skip-link:focus")]


# --------------------------------------------------------------- item 27
def test_js_animation_paths_respect_reduced_motion():
    js = read(JS_PATH)
    assert "matchMedia('(prefers-reduced-motion: reduce)')" in js
    assert "reducedMotion() ? 'auto' : 'smooth'" in js


# --------------------------------------------------------------- item 29
def test_hash_navigation_moves_focus_to_target_or_h1():
    html, js = read(HTML_PATH), read(JS_PATH)
    assert '<h1 id="pageTitle" tabindex="-1">' in html
    assert "function focusRouteTarget" in js
    assert "addEventListener('hashchange', focusRouteTarget)" in js
    assert "addEventListener('popstate', focusRouteTarget)" in js
    assert "getElementById('pageTitle')" in js
    assert "target.focus()" in js


def test_delete_moves_focus_to_games_heading_not_body():
    html, js = read(HTML_PATH), read(JS_PATH)
    assert 'id="gamesTitle" tabindex="-1"' in html
    assert "const focusGamesHeading" in js and "focusGamesHeading();" in js


# --------------------------------------------------------------- item 30
def test_decorative_art_is_aria_hidden():
    html, js = read(HTML_PATH), read(JS_PATH)
    assert '<div class="aurora" aria-hidden="true">' in html
    assert '<div class="grid-lines" aria-hidden="true">' in html
    assert '<span class="mark" aria-hidden="true">' in html
    assert '<i class="live" aria-hidden="true"></i>' in html
    assert '<span class="btn-spin" aria-hidden="true">' in html
    assert '<div class="sprites" aria-hidden="true">' in js
    assert '<span aria-hidden="true">↗</span>' in js


# --------------------------------------------------------------- JS / served page
def test_app_js_passes_node_syntax_check():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    result = subprocess.run([node, "--check", str(JS_PATH)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


def test_unified_app_serves_the_accessible_forge_page():
    from fastapi.testclient import TestClient

    from platform_app.app import app

    client = TestClient(app)
    page = client.get("/game-forge/")
    assert page.status_code == 200
    assert 'class="skip-link" href="#main"' in page.text
    assert 'id="main" tabindex="-1"' in page.text
    assert 'id="ollamaRetry"' in page.text
    assert 'id="gamesStatus"' in page.text
    assert 'href="/static/favicon.svg"' in page.text
    css = client.get("/game-forge/static/styles.css")
    assert css.status_code == 200 and ":focus-visible" in css.text
    js = client.get("/game-forge/static/app.js")
    assert js.status_code == 200 and "renderSkeletons" in js.text
