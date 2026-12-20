"""Item 12 — self-hosted fonts.

Every page points at one shared `/static/fonts.css`, the woff2 files are served
from the platform origin (offline-safe, no Google Fonts request), and the CSP
no longer whitelists the Google font hosts.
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
FONTS = STATIC / "fonts"

# url path -> file on disk that the page's own mount serves
PAGES = [
    ("/", STATIC / "index.html"),
    ("/swe-quiz/", ROOT / "platform_app" / "swe_quiz_static" / "index.html"),
    ("/game-forge/", ROOT / "platform_app" / "game_forge_static" / "index.html"),
    ("/dsds/", ROOT / "dsds" / "dsds" / "web" / "static" / "index.html"),
    ("/kernel-arcade/", ROOT / "platform_app" / "kernel_arcade_static" / "index.html"),
]

FAMILIES = [
    ("Press Start 2P", "press-start-2p"),
    ("Outfit", "outfit"),
    ("Fredoka", "fredoka"),
    ("VT323", "vt323"),
    ("JetBrains Mono", "jetbrains-mono"),
    ("DM Sans", "dm-sans"),
]


def test_fonts_css_is_served_and_declares_every_face() -> None:
    response = client.get("/static/fonts.css")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")
    css = response.text
    for family, slug in FAMILIES:
        assert f"font-family: '{family}'" in css, family
        assert f"src: url('/static/fonts/{slug}.woff2') format('woff2');" in css, slug
    assert css.count("font-display: swap;") == len(FAMILIES)
    assert "https://fonts.googleapis.com" not in css and "https://fonts.gstatic.com" not in css


@pytest.mark.parametrize("family,slug", FAMILIES)
def test_every_woff2_is_served_from_the_platform(family: str, slug: str) -> None:
    path = FONTS / f"{slug}.woff2"
    assert path.is_file(), path
    raw = path.read_bytes()
    assert raw[:4] == b"wOF2", "not a woff2 binary"
    assert len(raw) < 80_000, "latin subset should stay small"
    response = client.get(f"/static/fonts/{slug}.woff2")
    assert response.status_code == 200
    assert response.headers["content-type"] == "font/woff2"
    assert response.content == raw


@pytest.mark.parametrize("url,path", PAGES)
def test_every_page_links_the_shared_stylesheet_and_no_google_fonts(url: str, path: Path) -> None:
    html = path.read_text(encoding="utf-8")
    assert '<link rel="stylesheet" href="/static/fonts.css"' in html
    assert "fonts.googleapis.com" not in html
    assert "fonts.gstatic.com" not in html
    assert "preconnect" not in html
    # the stylesheet link comes before the page's own stylesheet so faces are known early
    fonts_at = html.index("/static/fonts.css")
    own = re.search(r'<link rel="stylesheet" href="(?!.*fonts\.css)[^"]*styles?\.css"', html)
    if own:
        assert fonts_at < own.start()


def test_served_pages_do_not_reference_google_fonts() -> None:
    for url in ("/", "/swe-quiz/", "/game-forge/", "/dsds/", "/kernel-arcade/"):
        response = client.get(url)
        assert response.status_code == 200, url
        assert "fonts.googleapis.com" not in response.text, url
        assert "/static/fonts.css" in response.text, url


def test_csp_no_longer_whitelists_google_font_hosts() -> None:
    csp = client.get("/").headers["content-security-policy"]
    assert "fonts.googleapis.com" not in csp
    assert "fonts.gstatic.com" not in csp
    assert "font-src 'self' data:" in csp


def test_module_stylesheets_do_not_import_google_fonts() -> None:
    """The HTML check alone missed an @import inside a module stylesheet."""
    css_files = [
        STATIC / "styles.css",
        STATIC / "arcade-ui.css",
        STATIC / "arcade-front.css",
        ROOT / "platform_app" / "game_forge_static" / "styles.css",
        ROOT / "platform_app" / "swe_quiz_static" / "styles.css",
        ROOT / "platform_app" / "kernel_arcade_static" / "style.css",
        ROOT / "dsds" / "dsds" / "web" / "static" / "styles.css",
        ROOT / "dsds" / "dsds" / "web" / "static" / "arcade-theme.css",
    ]
    for path in css_files:
        css = path.read_text(encoding="utf-8")
        assert "fonts.googleapis.com" not in css, path
        assert "fonts.gstatic.com" not in css, path
