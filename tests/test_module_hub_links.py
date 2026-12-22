"""Every learning module must offer a working link back to the platform hub.

The hub is served at ``/`` and each module is a sub-app (/dsds/, /swe-quiz/,
/kernel-arcade/). Clicking "Hub" inside a module has to leave the sub-app; two
regressions this guards against:
  * Kernel Arcade had no hub link at all (its HOME button only went to its own
    welcome screen, href="#").
  * DSDS's SPA router intercepted every root-relative anchor, so its "/" link
    was rewritten to "/dsds/" and the hub was unreachable.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _has_anchor(page: str, href: str) -> bool:
    return f'href="{href}"' in page


def test_game_forge_is_not_linked_anywhere_live() -> None:
    hub = _read("platform_app/static/index.html")
    quiz = _read("platform_app/swe_quiz_static/index.html")
    assert "game-forge" not in hub
    assert "game-forge" not in quiz


def test_swe_quiz_links_home() -> None:
    html = _read("platform_app/swe_quiz_static/index.html")
    assert html.count('href="/"') >= 2  # header nav + footer
    assert ">Hub</a>" in html


def test_dsds_header_links_home_and_track() -> None:
    html = _read("dsds/dsds/web/static/index.html")
    assert _has_anchor(html, "/")  # brand + Hub link
    assert ">Hub</a>" in html
    assert _has_anchor(html, "/dsds/")  # in-app Home stays on the DSDS track
    assert 'data-nav="home"' in html


def test_dsds_router_lets_external_links_navigate() -> None:
    js = _read("dsds/dsds/web/static/app.js")
    # The click interceptor must bail out for links outside DSDS_BASE so the
    # browser performs a real navigation to "/" (the hub) and sibling modules.
    assert "if (\n    DSDS_BASE &&\n    href !== DSDS_BASE &&" in js
    assert "href.startsWith(`${DSDS_BASE}/`)" in js


def test_kernel_arcade_has_a_real_hub_link() -> None:
    html = _read("platform_app/kernel_arcade_static/index.html")
    assert _has_anchor(html, "/")
    assert "BACK TO HUB" in html
    # The in-game HOME control is an internal link to the game welcome screen.
    assert 'id="home-btn"' in html


def test_kernel_arcade_hub_link_is_styled() -> None:
    css = _read("platform_app/kernel_arcade_static/style.css")
    assert ".hub-open{" in css
    assert ".hub-open:hover{" in css
