"""Headless browser smoke test for the unified learning platform (item 93).

Requires Playwright (not a runtime dependency):

    pip install playwright
    python -m playwright install chromium

Then, with the platform running on http://127.0.0.1:8080:

    python scripts/e2e_smoke.py --base-url http://127.0.0.1:8080

The script walks the hub with the keyboard, enters a world with Enter, plays
one SWE Quiz scenario to submission, and starts a DSDS case. It exits non-zero
on the first failed assertion and prints one PASS line per step.

Optional: ``--screenshots-dir docs/screenshots`` saves full-page screenshots
of the hub and each module (used by the README).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEPS: list[str] = []


def step(name: str) -> None:
    STEPS.append(name)
    print(f"PASS {name}")


def fail(message: str) -> None:
    print(f"FAIL {message}")
    raise SystemExit(1)


def shot(page, directory: Path | None, name: str) -> None:
    if directory is None:
        return
    directory.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(directory / f"{name}.png"), full_page=True)


def run(base_url: str, *, headed: bool, screenshots_dir: Path | None, timeout_ms: int) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        fail(
            "playwright is not installed. Run: pip install playwright && "
            "python -m playwright install chromium"
        )

    base = base_url.rstrip("/")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(timeout_ms)

        # 1) Hub: Mario-style level select loads and is keyboard-operable.
        page.goto(f"{base}/", wait_until="networkidle")
        if page.locator(".station").count() < 3:
            fail("hub does not render three world stations")
        step("hub renders three stations")

        if page.locator("h1").count() > 0:
            step("hub has a heading")
        shot(page, screenshots_dir, "hub")

        # Arrow keys move the hero selection; Enter opens the focused station.
        for _ in range(3):
            page.keyboard.press("ArrowRight")
            page.wait_for_timeout(150)
        page.keyboard.press("Enter")
        try:
            page.wait_for_url(lambda url: not url.rstrip("/").endswith(":8080"), timeout=5000)
        except Exception:
            # Fallback: some layouts need focus before the key handler fires.
            page.locator(".station").first.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(500)
        if page.url.rstrip("/") == base:
            fail("Enter on the hub did not navigate to a module")
        if not any(part in page.url for part in ("/game-forge", "/dsds", "/swe-quiz")):
            fail(f"hub navigated to unexpected URL: {page.url}")
        step(f"hub keyboard walk + Enter -> {page.url.replace(base, '')}")

        # 2) SWE Quiz: pick a scenario, answer every decision, submit.
        page.goto(f"{base}/swe-quiz/", wait_until="networkidle")
        page.wait_for_selector(".card", timeout=timeout_ms)
        step("quiz lists scenarios")
        shot(page, screenshots_dir, "swe-quiz")

        page.locator(".card").first.click()
        page.wait_for_selector("a.button", timeout=timeout_ms)
        quiz_link = page.locator("a.button", has_text="Start quiz").first
        quiz_link.click()
        page.wait_for_selector("form#quiz", timeout=timeout_ms)

        questions = page.locator("form#quiz section.question")
        question_count = questions.count()
        if question_count == 0:
            fail("quiz has no questions")
        for index in range(question_count):
            option = questions.nth(index).locator("input[type=radio]").first
            option.check(force=True)
        page.locator("form#quiz button[type=submit]").click()
        page.wait_for_url("**/result/**", timeout=timeout_ms)
        page.wait_for_selector(".score-card", timeout=timeout_ms)
        step(f"quiz answered {question_count} decisions and submitted")
        shot(page, screenshots_dir, "swe-quiz-result")

        # 3) DSDS: open the first case and reach its first decision.
        page.goto(f"{base}/dsds/", wait_until="networkidle")
        page.wait_for_selector("a[data-nav='play']", timeout=timeout_ms)
        step("dsds lists cases")
        shot(page, screenshots_dir, "dsds")

        page.locator("a[data-nav='play']").first.click()
        page.wait_for_selector("[data-action='next']", timeout=timeout_ms)
        # Intro screens advance with "Begin"/"Continue" until choices appear.
        for _ in range(6):
            if page.locator("[data-choice]").count() > 0:
                break
            next_button = page.locator("[data-action='next']").first
            if next_button.count() == 0:
                break
            next_button.click()
            page.wait_for_timeout(400)
        if page.locator("[data-choice]").count() == 0:
            fail("dsds case did not reach a decision")
        step("dsds case reached its first decision")
        shot(page, screenshots_dir, "dsds-play")

        browser.close()
    print(f"RESULT e2e smoke passed ({len(STEPS)} steps) against {base}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Playwright e2e smoke test.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--headed", action="store_true", help="Show the browser window.")
    parser.add_argument("--timeout-ms", type=int, default=15000)
    parser.add_argument(
        "--screenshots-dir",
        default=None,
        help="Save full-page screenshots (e.g. docs/screenshots).",
    )
    args = parser.parse_args()
    directory = Path(args.screenshots_dir) if args.screenshots_dir else None
    if directory is not None and not directory.is_absolute():
        directory = ROOT / directory
    run(args.base_url, headed=args.headed, screenshots_dir=directory, timeout_ms=args.timeout_ms)


if __name__ == "__main__":
    sys.exit(main())
