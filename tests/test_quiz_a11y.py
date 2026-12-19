"""SWE Quiz UX/a11y static contract (#13, #14, #20, #21–#30).

The quiz front-end is a static shell + ES module, so these tests assert the
markers that the browser relies on: landmarks and skip link, loading skeletons,
empty/error+Retry states, live regions, focus management, option semantics and
the focus/tap-target CSS.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from platform_app.swe_quiz import app as quiz_app

client = TestClient(quiz_app)


def _index() -> str:
    response = client.get("/")
    assert response.status_code == 200
    return response.text


def _asset(name: str) -> str:
    response = client.get(f"/static/{name}")
    assert response.status_code == 200
    return response.text


# ---------------- #13 favicon + theme colour ----------------


def test_head_links_favicon_and_theme_colour():
    html = _index()
    assert 'rel="icon" type="image/svg+xml" href="/static/favicon.svg"' in html
    assert '<meta name="theme-color" content="#141210">' in html


def test_stylesheet_uses_the_kernel_arcade_palette_only():
    css = _asset("styles.css").lower()
    for retired in ("#fbd000", "#ffe04a", "#fffaf0", "#5c94fc", "#0c1f47", "#d8c9a8"):
        assert retired not in css, f"leftover light-theme colour {retired}"
    assert "#141210" in css and "#1e1b18" in css and "#5c5346" in css


def test_spa_deep_links_still_serve_the_shell():
    for path in ("/scenarios/scn-001", "/scenarios/scn-001/quiz", "/result/abc", "/practice/abc"):
        response = client.get(path)
        assert response.status_code == 200
        assert 'href="/static/favicon.svg"' in response.text


# ---------------- #24 landmarks + skip link ----------------


def test_landmarks_and_skip_link_are_present():
    html = _index()
    assert 'class="skip-link" href="#app"' in html
    assert '<main id="app" tabindex="-1">' in html
    assert "<header>" in html and "</header>" in html
    assert "<nav aria-label=" in html
    assert "<footer>" in html
    # skip link is the first focusable thing in the body
    assert html.index('class="skip-link"') < html.index("<header>")


# ---------------- #30 decorative art hidden ----------------


def test_decorative_layers_are_aria_hidden():
    html = _index()
    assert '<div class="aurora" aria-hidden="true">' in html
    assert '<div class="grid-lines" aria-hidden="true">' in html
    assert '<span class="mark" aria-hidden="true">' in html
    js = _asset("app.js")
    assert 'class="sk sk-line sk-meta"' in js  # skeleton art is hidden from AT
    assert 'class="card sk-card" aria-hidden="true"' in js


# ---------------- #14 loading skeletons ----------------


def test_list_and_detail_render_skeletons_while_fetching():
    js = _asset("app.js")
    assert "function listSkeleton()" in js
    assert "function detailSkeleton(" in js
    assert "const skeletonCards =" in js
    assert "listSkeleton();" in js  # list() paints skeletons before the fetch resolves
    assert 'aria-busy="true"' in js
    assert 'id="listStatus"' in js and "Loading scenarios…" in js
    assert "Loading quiz…" in js and "Loading result…" in js


# ---------------- #20 empty + error with Retry ----------------


def test_every_fetch_has_an_error_state_with_retry():
    js = _asset("app.js")
    assert "function errorState(" in js
    assert 'id="retryBtn"' in js
    assert 'role="alert"' in js
    assert "function bindRetry(" in js
    assert "retry: list," in js
    assert "retry: () => detail(id)" in js
    assert "retry: () => quiz(id)" in js
    assert "retry: () => result(id)" in js
    assert "retry: () => practice(submissionId)" in js
    # no fetch failure falls back to a bare unstyled paragraph any more
    assert 'app.innerHTML = `<p class="poor">' not in js


def test_list_has_empty_library_and_no_match_states():
    js = _asset("app.js")
    assert "function emptyList(" in js
    assert "No scenarios yet" in js
    assert 'class="state state-empty"' in js
    assert "data-clear-filters" in js
    assert "No scenarios match" in js


# ---------------- #21 live regions ----------------


def test_result_score_and_list_counts_are_announced():
    js = _asset("app.js")
    assert 'id="resultOutcome" role="status" aria-live="polite"' in js
    assert 'id="quizStatus" role="status" aria-live="polite"' in js
    assert 'id="resultLine" role="status" aria-live="polite"' in js
    assert "Result ready. Score ${submission.score}" in js


def test_submit_reports_progress_in_the_live_region():
    js = _asset("app.js")
    assert "btn.textContent = 'Scoring…'" in js
    assert "status.textContent = `Submit failed:" in js


# ---------------- #28 option + feedback semantics ----------------


def test_option_lists_are_labelled_radiogroups_with_describedby():
    js = _asset("app.js")
    assert 'role="radiogroup" aria-labelledby="prompt-' in js
    assert 'aria-describedby="keyhint-' in js
    assert 'id="keyhint-' in js
    # review feedback is grouped and linked to its prompt + justification
    assert 'role="group" aria-labelledby="fbq-${i}" aria-describedby="fby-${i}"' in js
    assert 'id="fby-${i}"' in js


# ---------------- #29 focus management ----------------


def test_route_change_focuses_the_h1_and_respects_reduced_motion():
    js = _asset("app.js")
    assert "function focusMainHeading()" in js
    assert "h1.focus({ preventScroll: true })" in js
    assert "prefersReducedMotion()" in js
    assert "matchMedia('(prefers-reduced-motion: reduce)')" in js
    # each screen hands focus on after painting
    for call in ("focusMainHeading();",):
        assert js.count(call) >= 6
    # the skip link is an in-page anchor, not an SPA route
    assert "!a.classList.contains('skip-link')" in js


def test_skip_link_does_not_get_hijacked_by_the_router():
    js = _asset("app.js")
    assert "!a.hash" in js
    assert "nav(new URL(a.href).pathname)" in js


# ---------------- #22, #25, #26 CSS ----------------


def test_stylesheet_has_visible_focus_rings_without_outline_none_escape():
    css = _asset("styles.css")
    assert ":focus-visible{" in css
    assert "outline:3px solid #EBC68C" in css
    assert ".skip-link:focus,.skip-link:focus-visible{top:12px}" in css
    assert ".search input[type=search]:focus,.sort select:focus{border-color:#D4A359" in css


def test_minimum_type_sizes_and_contrast_fixes():
    css = _asset("styles.css")
    for bad in ("font-size:8px", "font-size:9px"):
        assert bad not in css
    assert ".rating.best{color:#93B18E;background:#1A2119" in css
    assert ".rating.good{color:#93B18E" in css
    assert ".rating.poor{color:#CF7658" in css
    assert ".search input[type=search]::placeholder{color:#8F8371" in css
    assert "footer a{color:#D4A359" in css


def _luminance(hex_colour: str) -> float:
    channels = [int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(foreground: str, background: str) -> float:
    a, b = _luminance(foreground), _luminance(background)
    high, low = max(a, b), min(a, b)
    return (high + 0.05) / (low + 0.05)


def test_key_text_colours_meet_4_5_to_1_on_their_backgrounds():
    pairs = [
        ("#E6DFD3", "#1E1B18"),  # ink on panels
        ("#E6DFD3", "#141210"),  # ink on the cabinet background
        ("#A69B8C", "#1E1B18"),  # dim copy on panels
        ("#D4A359", "#1E1B18"),  # ochre labels/meta on panels
        ("#17130D", "#D4A359"),  # CTA/filter label on the ochre block
        ("#93B18E", "#1A2119"),  # sage "best/good" rating
        ("#CF7658", "#211815"),  # terra "poor" rating
        ("#C9C1B4", "#151310"),  # option copy on the option well
        ("#8F8371", "#12100E"),  # placeholder on input wells
    ]
    for foreground, background in pairs:
        assert _contrast(foreground, background) >= 4.5, (foreground, background)


def test_skeleton_and_state_styles_exist():
    css = _asset("styles.css")
    assert "@keyframes sq-shimmer" in css
    assert ".card.sk-card{" in css
    assert ".state-error{" in css and ".state-empty{" in css


def test_mobile_tap_targets_are_44px():
    css = _asset("styles.css")
    assert "@media (max-width:700px)" in css
    assert "min-height:44px" in css
    assert ".option{min-height:52px}" in css
    assert "min-width:44px" in css
