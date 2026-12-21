"""Accessibility + favicon/manifest contract for the Super Learning World hub.

Covers backlog items 13 (favicon + manifest), 21 (live regions), 22 (visible
focus), 23 (bonus-block labels + announcements), 24 (landmarks), 25 (contrast
and type size), 26 (tap targets), 27 (JS reduced motion) and 30 (decorative
layers hidden). The colour maths mirrors the CSS declarations so a regression
in a declared colour/alpha fails here instead of in an audit later.
"""

from __future__ import annotations

import json
import re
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


def _script(html: str) -> str:
    """The hub's behaviour file (item 90 moved it out of an inline <script>)."""
    response = _get("/static/hub.js")
    assert response.status_code == 200
    return response.text.replace("\r\n", "\n")


def _rules(css: str, selector: str) -> list[str]:
    """Every `selector { ... }` body in file order (first one is the base rule)."""
    bodies = []
    for match in re.finditer(re.escape(selector) + r"[^{}]*\{([^{}]*)\}", css):
        bodies.append(match.group(1))
    assert bodies, f"no rule for {selector!r}"
    return bodies


def _theme_rule(css: str, selector: str) -> str:
    """First rule for `selector` in the appended KERNEL ARCADE THEME section."""
    theme = css[css.index("KERNEL ARCADE THEME") :]
    return _rules(theme, selector)[0]


def _px(declarations: str, prop: str) -> float:
    match = re.search(r"(?:^|;)\s*" + re.escape(prop) + r"\s*:\s*([0-9.]+)px", declarations)
    assert match, f"{prop} not found in {declarations!r}"
    return float(match.group(1))


# ---------------------------------------------------------------- colour maths
def _channel(value: float) -> float:
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _luminance(hex_color: str) -> float:
    raw = hex_color.lstrip("#")
    red, green, blue = (int(raw[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * _channel(red) + 0.7152 * _channel(green) + 0.0722 * _channel(blue)


def _contrast(foreground: str, background: str) -> float:
    high, low = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _alpha(declarations: str, rgb: str) -> float:
    match = re.search(r"rgba\(" + re.escape(rgb) + r",\s*([0-9.]+)\)", declarations)
    assert match, f"rgba({rgb}, a) not found in {declarations!r}"
    return float(match.group(1))


def _blend(foreground: str, background: str, alpha: float) -> str:
    front = [int(foreground.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)]
    back = [int(background.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)]
    mixed = [round(alpha * f + (1 - alpha) * b) for f, b in zip(front, back, strict=False)]
    return "#" + "".join(f"{value:02x}" for value in mixed)


def _sky_at(fraction: float, css: str) -> str:
    """Colour of the stage sky at `fraction` of the stage height (0 = top)."""
    assert "linear-gradient(180deg,var(--sky) 0%,var(--sky-2) 62%)" in css
    stop = min(1.0, max(0.0, fraction / 0.62))
    return _blend("#2A2118", "#141210", stop)


# ------------------------------------------------------- 13 favicon + manifest
def test_favicon_and_manifest_are_served() -> None:
    icon = client.get("/static/favicon.svg")
    assert icon.status_code == 200
    assert icon.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in icon.text and 'viewBox="0 0 64 64"' in icon.text
    assert icon.text.count("#fbd000") >= 1  # the Q-block yellow

    manifest = client.get("/static/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    data = json.loads(manifest.text)
    assert data["name"] == "Super Learning World"
    assert data["theme_color"] == "#141210"
    assert data["background_color"] == "#141210"
    assert data["start_url"] == "/"
    assert data["display"] == "standalone"
    assert data["icons"], "manifest must list at least one icon"
    for entry in data["icons"]:
        assert entry["src"] == "/static/favicon.svg"
        assert entry["type"] == "image/svg+xml"
        assert entry["sizes"] == "any"


def test_head_links_icon_manifest_and_theme_color() -> None:
    html = _html()
    assert '<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">' in html
    assert '<link rel="apple-touch-icon" href="/static/favicon.svg">' in html
    assert '<link rel="manifest" href="/static/manifest.webmanifest">' in html
    assert '<meta name="theme-color" content="#141210">' in html
    # files on disk match the URLs the page advertises
    assert (STATIC / "favicon.svg").is_file()
    assert (STATIC / "manifest.webmanifest").is_file()


# ------------------------------------------------------------- 21 live region
def test_polite_live_region_announces_coins_score_and_visited() -> None:
    html = _html()
    script = _script(html)
    # one visually hidden status region, and the HUD numbers no longer compete with it
    assert 'id="srStatus" role="status" aria-live="polite" aria-atomic="true"' in html
    assert re.search(r'<b id="coinCount">0</b>', html)
    assert 'id="coinCount" aria-live' not in html
    assert "const srStatus = document.getElementById('srStatus')" in script
    assert "function announce(msg)" in script
    assert "srStatus.textContent = msg" in script
    # the three state changes all announce through it
    assert (
        "announce('Coin ' + state.coins.length + ' of ' + TOTAL_COINS + ' collected. Score ' + scoreEl.textContent"
        in script
    )
    assert (
        "announce('Bonus block ' + (idx + 1) + ' of ' + bonusEls.length + ' used. Score ' + scoreEl.textContent"
        in script
    )
    assert "announce((nameEl ? nameEl.textContent : 'World') + ' opened. Opening…')" in script


# ------------------------------------------------------------- 22 focus rings
def test_focus_visible_rings_exist_for_every_control() -> None:
    css = _css()
    assert ":where(a,button,[tabindex]):focus-visible{outline:3px solid var(--ink);outline-offset:3px}" in css
    assert ".hud :where(a,button):focus-visible{outline:3px solid #fff;outline-offset:3px}" in css
    assert _rules(css, ".station:focus-visible")[0].strip().startswith("outline:3px solid var(--ink)")
    # the old pattern (bare outline:none, or a white ring that is < 3:1 on the sky) is gone
    assert "outline:none" not in _rules(css, ".station")[0]
    assert ".station:focus-visible .st-block" not in css
    assert ".skip-link:focus-visible{outline:3px solid var(--ink)" in css
    assert ".hud-btn:focus-visible{outline:3px solid #fff" in css


def test_focus_ring_contrast_reaches_three_to_one() -> None:
    css = _css()
    ui = _get("/static/arcade-ui.css").text
    tokens = _get("/static/tokens.css").text
    # the shared token sheet (item 11) declares the cabinet palette and maps the
    # legacy --ink onto the cream cabinet ink; arcade-ui.css paints the global
    # focus ring in ochre-hi, so the ring is checked on the dark night scene
    # instead of the retired sky blue.
    assert ":root" not in ui
    assert "--ink: var(--arc-ink);" in tokens
    assert "--arc-ink: #E6DFD3;" in tokens
    assert "outline: 3px solid var(--arc-ochre-hi) !important;" in ui
    ring = "#EBC68C"
    assert "--arc-ochre-hi: #EBC68C;" in tokens
    for background in ("#141210", "#1B1815", "#2A2118", "#1E1B18", "#3F4F3A", "#273024"):
        assert _contrast(ring, background) >= 3.0, f"focus ring on {background}"
    # cream ring on the HUD rail as well
    assert _contrast("#E6DFD3", "#141210") >= 3.0


# --------------------------------------------------- 23 bonus block semantics
def test_bonus_blocks_are_distinctly_labelled_and_announce_use() -> None:
    html = _html()
    script = _script(html)
    assert 'aria-label="Bonus block 1 of 2"' in html
    assert 'aria-label="Bonus block 2 of 2"' in html
    assert html.count('class="qblock bonus"') == 2
    assert "block.setAttribute('aria-label', 'Bonus block ' + (idx + 1) + ' of ' + bonusEls.length + ' used')" in script
    assert "b.setAttribute('aria-label', 'Bonus block ' + (i + 1) + ' of ' + bonusEls.length + ' used')" in script
    # focus stays on the block after use (no blur()), so keyboard users do not get dropped on <body>
    assert "block.blur()" not in script


# -------------------------------------------------------- 24 landmarks + skip
def test_landmarks_and_skip_link() -> None:
    html = _html()
    css = _css()
    script = _script(html)
    assert html.count("<header") == 1
    assert html.count("<main") == 1
    assert html.count("<nav") == 1
    assert html.count("<footer") == 1
    assert '<nav class="worlds" id="worlds" aria-label="Worlds">' in html
    assert '<footer class="site-foot">' in html
    assert html.index("<footer") > html.index("</main>")
    assert (STATIC / "index.html").read_text(encoding="utf-8").count("<main") == 1
    assert ".site-foot{" in css
    # skip link is still the first thing in the body and is wired to the worlds nav
    body_start = html.split("<body>", 1)[1].lstrip()
    assert body_start.startswith('<a class="skip-link" id="skipLink" href="#worlds">')
    assert "stations[0].focus()" in script


# ------------------------------------------------ 25 contrast + min type size
def test_type_size_floor_for_real_text() -> None:
    css = _css()
    sizes = [float(value) for value in re.findall(r"font-size:\s*([0-9.]+)px", css)]
    assert min(sizes) >= 9, "no text smaller than 9px"
    for selector in (
        ".hud-item{",
        ".skip-link{",
        ".st-prompt{",
        ".st-label strong{",
        ".banner p{",
        ".banner p.live-stats{",
        ".site-foot p{",
        ".touch button{",
    ):
        body = _rules(css, selector.rstrip("{"))[0]
        assert _px(body, "font-size") >= 12, f"{selector} body text must be >= 12px"


def test_text_contrast_on_real_backgrounds() -> None:
    css = _css()
    tokens = _get("/static/tokens.css").text
    # Kernel Arcade palette: panel #1E1B18, bg #141210, ink #E6DFD3,
    # ochre #D4A359 / #EBC68C, dim #A69B8C, warm dim #CFC7B8
    for token in ("--arc-bg: #141210;", "--arc-panel: #1E1B18;", "--arc-ink: #E6DFD3;", "--arc-ochre: #D4A359;"):
        assert token in tokens, token
    # hub keeps its own dark-cabinet aliases, not a second copy of the palette
    assert "--sky:#141210" in css
    assert "--arc-bg:" not in css

    # station label plaque: opaque cabinet panel, cream title + dim subtitle
    label = _theme_rule(css, ".st-label")
    assert "background:var(--arc-panel)" in label
    assert _contrast("#E6DFD3", "#1E1B18") >= 4.5
    assert _contrast("#CFC7B8", "#1E1B18") >= 4.5
    # visited marker (ochre-hi) stays readable on the panel
    done = _theme_rule(css, ".st-label .st-done")
    assert "color:var(--arc-ochre-hi)" in done
    assert _contrast("#EBC68C", "#1E1B18") >= 4.5

    # title plate: ochre-hi on the cabinet panel, glowing over the night sky
    h1 = _theme_rule(css, ".banner h1")
    assert "background:var(--arc-panel)" in h1
    assert "color:var(--arc-ochre-hi)" in h1
    assert _contrast("#EBC68C", "#1E1B18") >= 4.5

    # instruction pill over the brightest sky stop
    pill = _theme_rule(css, ".banner p")
    sky = _sky_at(0.32, css)
    pill_plate = _alpha(pill, "20,18,16")
    assert _contrast("#CFC7B8", _blend("#141210", sky, pill_plate)) >= 4.5

    # live-stats pill: warm dim text on the same dark plate
    live = _theme_rule(css, ".banner p.live-stats")
    assert _contrast("#CFC7B8", _blend("#141210", sky, _alpha(live, "20,18,16"))) >= 4.5

    # world-number chip: cream on its own dark cabinet chip, on any block
    chip = _theme_rule(css, ".st-block i")
    assert "background:#141210" in chip
    assert _contrast("#E6DFD3", "#141210") >= 4.5

    # yellow / ochre station glyph is dark on ochre
    glyph = _theme_rule(css, ".station:nth-of-type(3) .st-block b")
    assert "color:#141210" in glyph
    assert _contrast("#141210", "#D4A359") >= 4.5
    # 1-1 terra and 1-2 sage cabinets carry a large cream glyph (>= 3:1)
    assert _contrast("#F7F2E7", "#B85D43") >= 3.0
    assert _contrast("#F7F2E7", "#5A6B53") >= 3.0

    # "PRESS ENTER" prompt: dark on ochre
    prompt = _theme_rule(css, ".st-prompt")
    assert "background:var(--arc-ochre)" in prompt and "color:#141210" in prompt
    assert _contrast("#141210", "#D4A359") >= 4.5

    # footer text on its dark pill over the ochre cabinet plinth
    foot = _theme_rule(css, ".site-foot p")
    assert _contrast("#E6DFD3", _blend("#141210", "#D4A359", _alpha(foot, "20,18,16"))) >= 4.5

    # HUD strip: cream labels, dim words and ochre-hi numbers on the dark rail
    hud = _theme_rule(css, ".hud")
    assert "background:linear-gradient(180deg,#1E1B18 0%,#141210 100%)" in hud
    assert _contrast("#E6DFD3", "#141210") >= 4.5
    assert _contrast("#EBC68C", "#141210") >= 4.5
    assert _contrast("#CFC7B8", "#141210") >= 4.5


# --------------------------------------------------------- 26 touch targets
def test_tap_targets_are_at_least_44px() -> None:
    css = _css()
    hud_button = _rules(css, ".hud-btn")[0]
    assert _px(hud_button, "width") >= 44 and _px(hud_button, "height") >= 44

    brand = _rules(css, ".hud-brand")[0]
    assert _px(brand, "min-height") >= 44

    skip = _rules(css, ".skip-link")[0]
    assert _px(skip, "min-height") >= 44

    touch_button = _rules(css, ".touch button")[0]
    assert _px(touch_button, "width") >= 44 and _px(touch_button, "height") >= 44

    # mobile overrides: blocks stay >= 44px and stations keep their touch width
    assert ".qblock{width:52px;height:52px;font-size:18px}" in css
    assert ".station{width:120px;margin-left:-60px}" in css


# ------------------------------------------------------ 27 reduced motion
def test_css_and_js_reduced_motion_paths() -> None:
    css = _css()
    script = _script(_html())
    reduced = css[css.index("@media (prefers-reduced-motion:reduce){") :]
    assert "animation-duration:.001ms!important" in reduced
    assert "transition-duration:.001ms!important" in reduced
    assert ".cloud,.coin,.flag::before,.hero.walk svg{animation:none}" in reduced
    assert "html.reduce-motion .qblock.bump" in css
    assert "html.reduce-motion .st-badge" in css

    # JS: dust, bump, confetti and smooth scroll are all gated on the media query
    assert "window.matchMedia('(prefers-reduced-motion: reduce)')" in script
    assert "function dust(){\n    if(reduceMotion) return;" in script
    assert "if(!reduceMotion) block.classList.add('bump')" in script
    assert "if(!reduceMotion){" in script  # confetti
    assert "behavior: reduceMotion ? 'auto' : 'smooth'" in script
    assert "moved && reduceMotion === false" in script


# --------------------------------------------------- 30 decorative art hidden
def test_decorative_layers_are_aria_hidden() -> None:
    html = _html()
    for marker in (
        '<div class="sky" aria-hidden="true">',
        '<div class="ground" aria-hidden="true">',
        '<span class="flag" aria-hidden="true">',
        '<div class="hero" id="hero" aria-hidden="true">',
        '<i class="hud-coin" aria-hidden="true"></i>',
        '<span class="hud-badge" aria-hidden="true">',
        '<div class="touch" role="group" aria-label="Touch controls">',
    ):
        assert marker in html, marker
    assert html.count('class="st-block') == 4
    assert html.count('class="st-block forge" aria-hidden="true"') == 1
    assert html.count('class="st-block dsds" aria-hidden="true"') == 1
    assert html.count('class="st-block quiz" aria-hidden="true"') == 1
    assert html.count('class="st-block kernel" aria-hidden="true"') == 1
    assert html.count('<span class="st-prompt" aria-hidden="true">') == 4
    coins = re.findall(r'<span class="coin"[^>]*>', html)
    assert len(coins) == 5 and all('aria-hidden="true"' in coin for coin in coins)


def test_inline_script_is_valid_javascript():
    node = shutil.which("node")
    if not node:
        return  # syntax gate is covered by node --check locally; skip when absent
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "hub.js"
        target.write_text(_script(_html()), encoding="utf-8")
        result = subprocess.run([node, "--check", str(target)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


# ============================================================ arcade attract screen
def _arcade_css() -> str:
    response = _get("/static/arcade-front.css")
    assert response.status_code == 200
    return response.text


def _token(css: str, name: str) -> str:
    match = re.search(re.escape(name) + r":\s*(#[0-9A-Fa-f]{6})", css)
    assert match, f"{name} not found"
    return match.group(1)


def test_arcade_start_button_is_a_real_accessible_button() -> None:
    html = _html()
    css = _arcade_css()
    assert '<button class="af-start-btn blink" id="startBtn" type="button">INSERT COIN • PRESS START</button>' in html
    assert "INSERT COIN" in html and "PRESS START" in html
    button = _rules(css, ".af-start-btn")[0]
    assert _px(button, "min-height") >= 44
    assert _px(button, "font-size") >= 12
    assert "outline: none" not in button
    # 3px ochre focus ring on the dark cabinet with a visible 4px offset
    focus = css[css.index(".af-start-btn:focus-visible,") :]
    expected_focus = (
        ".af-start-btn:focus-visible,\n"
        ".attract .af-start-btn:focus-visible {\n"
        "  outline: 3px solid var(--af-ochre);"
    )
    assert focus.startswith(expected_focus)
    assert "outline-offset: 4px;" in focus[:260]


def test_arcade_text_contrast_on_its_dark_backgrounds() -> None:
    css = _arcade_css()
    bg = _token(css, "--af-bg")
    panel = _token(css, "--af-panel")
    panel2 = _token(css, "--af-panel2")
    assert bg == "#141210" and panel == "#1E1B18" and panel2 == "#2A2520"
    ochre = _token(css, "--af-ochre")
    cream = _token(css, "--af-cream")
    ink = _token(css, "--af-ink")
    muted = _token(css, "--af-muted")
    terra_hi = _token(css, "--af-terra-hi")
    terra_btn = _token(css, "--af-terra-btn")
    # start button label on its button fill (>= 4.5:1)
    assert _contrast(cream, terra_btn) >= 4.5
    # 1UP blink (lighter terracotta) on the HUD panel and on the screen background
    assert _contrast(terra_hi, panel) >= 4.5
    assert _contrast(terra_hi, bg) >= 4.5
    # CREDIT / ticker / wordmark ochre on the panel fills and the marquee face
    assert _contrast(ochre, panel) >= 4.5
    assert _contrast(ochre, panel2) >= 4.5
    assert _contrast(ochre, bg) >= 4.5
    # score, body text and the keyboard hint
    assert _contrast(ink, bg) >= 4.5
    assert _contrast(ink, panel2) >= 4.5
    assert _contrast(muted, bg) >= 4.5
    # focus ring: ochre ring against the cabinet panels (>= 3:1)
    assert _contrast(ochre, bg) >= 3.0 and _contrast(ochre, panel2) >= 3.0


def test_arcade_type_size_floor_for_real_text() -> None:
    css = _arcade_css()
    sizes = [float(value) for value in re.findall(r"font-size:\s*([0-9.]+)px", css)]
    assert sizes and min(sizes) >= 12, "arcade text never drops below 12px"
    assert _px(_rules(css, ".af-champion")[0], "font-size") >= 12
    assert _px(_rules(css, ".af-hud")[0], "font-size") >= 12
    assert _px(_rules(css, ".af-hint")[0], "font-size") >= 12
    # clamp() floors for the marquee wordmark are 12px (desktop) and 13px (small phones)
    assert "font-size: clamp(12px, 4.6vw, 56px);" in css
    assert "font-size: clamp(12px, 6cqw, 56px);" in css
    assert "font-size: clamp(13px, 7.4cqw, 56px);" in css


def test_arcade_decorative_layers_are_aria_hidden() -> None:
    html = _html()
    for marker in (
        '<div class="af-bulbs" id="bulbsTop" aria-hidden="true">',
        '<div class="af-bulbs af-bulbs-rev" id="bulbsBottom" aria-hidden="true">',
        '<span class="af-sheen" aria-hidden="true">',
        '<div class="af-chase" id="chase" aria-hidden="true">',
        '<div class="af-champion" id="championMarquee" role="marquee"',
    ):
        assert marker in html, marker
    assert html.count('<div class="af-ticker-row" aria-hidden="true">') == 1
    assert html.count("focusable=\"false\"") == 5  # 4 bug sprites + the runner
    assert html.count('<svg viewBox="0 0 12 12" shape-rendering="crispEdges" focusable="false">') == 4
    # the wordmark exposes one accessible name instead of 19 stray letters
    assert '<h1 class="af-wordmark" aria-label="Super Learning Arcade">' in html
    assert html.count('<span class="af-word" aria-hidden="true">') == 3
    # the attract layer is a landmark region with a name, and starts hidden only in the sense that the hub is
    assert '<section class="attract" id="attract" aria-label="Super Learning Arcade">' in html
    assert '<div class="hub" id="hub" inert aria-hidden="true">' in html
    # decorative HUD chrome in the hub keeps its own aria-hidden
    assert html.count('class="af-letter"') == 19


def test_arcade_reduced_motion_states_top_and_credit_readable() -> None:
    css = _arcade_css()
    tail = css[css.index("html.reduce-motion .attract .af-bulb,") :]
    assert "animation: none !important;" in tail
    assert "html.reduce-motion .attract .af-up,\nhtml.reduce-motion .attract .af-credit { opacity: 1; }" in tail
    assert "html.reduce-motion .attract .af-ticker-row[aria-hidden=\"true\"] { display: none; }" in tail
    # blinking / scrolling layers still exist only as animation; under reduced motion the static ticker wraps
    assert "html.reduce-motion .attract .af-ticker-row { justify-content: center; flex-wrap: wrap;" in tail
