"""Backlog item 11 — single shared design-token sheet.

`platform_app/static/tokens.css` is the one place the shared Kernel Arcade
palette and type stacks are declared. The hub, Game Forge, SWE Quiz and DSDS
pages all link it, and their stylesheets reference the tokens instead of
re-declaring the same hex values. This test also resolves each page's
stylesheet cascade (in link order, following var() chains) and asserts the
final token values are the cabinet palette — the "visual diff is zero" proof.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from platform_app.app import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "platform_app" / "static"

PAGES = {
    "hub": (STATIC / "index.html", "/static/"),
    "forge": (ROOT / "platform_app" / "game_forge_static" / "index.html", "/game-forge/static/"),
    "quiz": (ROOT / "platform_app" / "swe_quiz_static" / "index.html", "/swe-quiz/static/"),
    "dsds": (ROOT / "dsds" / "dsds" / "web" / "static" / "index.html", "/dsds/static/"),
}
PREFIXES = {
    "/static/": STATIC,
    "/game-forge/static/": ROOT / "platform_app" / "game_forge_static",
    "/swe-quiz/static/": ROOT / "platform_app" / "swe_quiz_static",
    "/dsds/static/": ROOT / "dsds" / "dsds" / "web" / "static",
}
SHARED_PALETTE = (
    "--arc-bg", "--arc-panel", "--arc-panel-2", "--arc-line", "--arc-line-2",
    "--arc-ink", "--arc-dim", "--arc-ochre", "--arc-ochre-hi", "--arc-sage",
    "--arc-shadow", "--arc-display", "--arc-body",
)
EXPECTED = {
    "--arc-bg": "#141210",
    "--arc-panel": "#1E1B18",
    "--arc-ink": "#E6DFD3",
    "--arc-ochre": "#D4A359",
    "--arc-ochre-hi": "#EBC68C",
    "--arc-sage": "#93B18E",
    "--ink": "#E6DFD3",
    "--paper": "#141210",
    "--accent": "#D4A359",
}
BLOCK = re.compile(r"(?:^|\})\s*([^{}]+)\{([^{}]*)\}", re.S)


def _href_to_file(href: str) -> Path | None:
    rel = href.split("?", 1)[0]
    for prefix, folder in PREFIXES.items():
        if rel.startswith(prefix):
            return folder / rel[len(prefix):]
    return None


def _sheets(html_path: Path) -> list[Path]:
    html = html_path.read_text(encoding="utf-8")
    out = []
    for href in re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"', html):
        path = _href_to_file(href)
        if path is not None:
            out.append(path)
    return out


def _root_decls(css: str) -> list[tuple[str, str]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    decls = []
    for sel, body in BLOCK.findall(css):
        sel = sel.strip()
        if ":root" not in sel or "body" in sel or "." in sel or "#" in sel:
            continue
        for decl in body.split(";"):
            name, sep, val = decl.partition(":")
            if sep and name.strip().startswith("--"):
                decls.append((name.strip(), val.strip()))
    return decls


def _resolve(value: str, table: dict[str, str], depth: int = 0) -> str:
    if depth > 10:
        return value
    return re.sub(
        r"var\((--[A-Za-z0-9_-]+)\)",
        lambda m: _resolve(table.get(m.group(1), m.group(0)), table, depth + 1),
        value,
    )


def _page_tokens(html_path: Path) -> dict[str, str]:
    table: dict[str, str] = {}
    for sheet in _sheets(html_path):
        for name, val in _root_decls(sheet.read_text(encoding="utf-8")):
            table[name] = val
    return {name: _resolve(val, table) for name, val in table.items()}


def test_tokens_css_is_served_and_canonical() -> None:
    res = client.get("/static/tokens.css")
    assert res.status_code == 200
    css = res.text
    for token in (
        "--arc-bg: #141210;", "--arc-panel: #1E1B18;", "--arc-panel-2: #2A2520;",
        "--arc-line: #5C5346;", "--arc-line-2: #3A332B;", "--arc-ink: #E6DFD3;",
        "--arc-dim: #A69B8C;", "--arc-ochre: #D4A359;", "--arc-ochre-hi: #EBC68C;",
        "--arc-sage: #93B18E;", "--arc-shadow: #0A0908;",
        "--arc-display: \"Press Start 2P\", monospace;",
        "--arc-body: \"VT323\", \"JetBrains Mono\", monospace;",
        "--ink: var(--arc-ink);", "--paper: var(--arc-bg);",
    ):
        assert token in css, token


def test_all_four_pages_link_tokens_and_their_own_sheet_after_it() -> None:
    for name, (html_path, _prefix) in PAGES.items():
        html = html_path.read_text(encoding="utf-8")
        assert "/static/tokens.css" in html, f"{name} does not link tokens.css"
        assert html.index("fonts.css") < html.index("tokens.css"), name
    # tokens.css is the last token sheet: the theme layer / module sheet loads after it
    for name in ("forge", "quiz"):
        html = PAGES[name][0].read_text(encoding="utf-8")
        assert html.index("tokens.css") < html.index("arcade-ui.css"), name
    assert PAGES["hub"][0].read_text(encoding="utf-8").index("tokens.css") < \
        PAGES["hub"][0].read_text(encoding="utf-8").index("arcade-ui.css")
    html = PAGES["dsds"][0].read_text(encoding="utf-8")
    assert html.index("styles.css") < html.index("viz.css") < html.index("tokens.css") < html.index("arcade-theme.css")


def test_shared_palette_is_not_duplicated_in_module_sheets() -> None:
    module_sheets = [
        STATIC / "arcade-ui.css",
        STATIC / "styles.css",
        ROOT / "platform_app" / "game_forge_static" / "styles.css",
        ROOT / "platform_app" / "swe_quiz_static" / "styles.css",
        ROOT / "dsds" / "dsds" / "web" / "static" / "arcade-theme.css",
    ]
    for sheet in module_sheets:
        declared = {name for name, _val in _root_decls(sheet.read_text(encoding="utf-8"))}
        leaked = declared & set(SHARED_PALETTE)
        assert not leaked, f"{sheet.name} re-declares shared tokens: {sorted(leaked)}"
    # and the module sheets alias onto them instead
    theme = (ROOT / "dsds" / "dsds" / "web" / "static" / "arcade-theme.css").read_text(encoding="utf-8")
    assert "--bg: var(--arc-bg);" in theme and "--ink: var(--arc-ink);" in theme
    assert ":root" not in (STATIC / "arcade-ui.css").read_text(encoding="utf-8")
    # hub styles no longer carries the retired sky/cream palette literal
    hub_css = (STATIC / "styles.css").read_text(encoding="utf-8")
    assert "#5c94fc" not in hub_css and "#fffaf0" not in hub_css


def test_resolved_token_values_are_unchanged_on_every_page() -> None:
    for name, (html_path, _prefix) in PAGES.items():
        resolved = _page_tokens(html_path)
        for token, expected in EXPECTED.items():
            assert resolved.get(token) == expected, f"{name}: {token} resolved to {resolved.get(token)!r}"


def test_dsds_theme_resolves_to_the_cabinet_palette() -> None:
    resolved = _page_tokens(PAGES["dsds"][0])
    assert resolved["--bg"] == "#141210"
    assert resolved["--surface"] == "#1E1B18"
    assert resolved["--surface-2"] == "#2A2520"
    assert resolved["--line"] == "#3A332B"
    assert resolved["--line-strong"] == "#5C5346"
    assert resolved["--muted"] == "#A69B8C"
    assert resolved["--good"] == "#93B18E"
    assert resolved["--radius"] == "0px"
