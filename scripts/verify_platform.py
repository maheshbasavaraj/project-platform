"""Contract verification for the single-origin FastAPI learning platform (item 98).

Checks, in order:
  1. required files (app, static UIs, ops files)
  2. docker-compose shape (one service, one port, healthcheck, data volume)
  3. Python compilation of the app entry points and scripts
  4. routes, page markers, module health and JSON API shapes through TestClient
  5. response headers (security headers are owned by the core agent)
  6. accessibility basics (aria-live hooks, focus-visible styles) as warnings
  7. ops assets: CI workflow, ruff config, README, Makefile, Playwright smoke script

Usage:
    PYTHONPATH=dsds python scripts/verify_platform.py [--strict]

Exit code 0 when every required check passes. ``--strict`` turns warnings
(security headers / a11y hooks not yet merged from other owners) into failures.
"""

from __future__ import annotations

import argparse
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DSDS_ROOT = ROOT / "dsds"
if str(DSDS_ROOT) not in sys.path:
    sys.path.insert(0, str(DSDS_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from platform_app.app import app  # noqa: E402

STRICT = False
WARNINGS: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    """Hard check: print PASS/FAIL and stop on failure."""
    status = "PASS" if condition else "FAIL"
    print(f"{status} {name}{': ' + detail if detail else ''}")
    if not condition:
        raise SystemExit(1)


def warn(name: str, condition: bool, detail: str = "") -> None:
    """Soft check: prints PASS/WARN; only fatal under --strict."""
    if condition:
        print(f"PASS {name}{': ' + detail if detail else ''}")
        return
    message = f"{name}{': ' + detail if detail else ''}"
    WARNINGS.append(message)
    print(f"WARN {message}")


def check_files() -> None:
    required = [
        "platform_app/app.py",
        "platform_app/swe_quiz.py",
        "platform_app/static/index.html",
        "platform_app/swe_quiz_static/index.html",
        "dsds/dsds/web/static/index.html",
        "docker-compose.yml",
        "Dockerfile",
        "requirements.txt",
        "ruff.toml",
        "Makefile",
        ".github/workflows/ci.yml",
        "scripts/e2e_smoke.py",
        "scripts/verify_platform.py",
    ]
    for rel in required:
        check("required file", (ROOT / rel).is_file(), rel)


def check_compose() -> None:
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    check("single compose service", compose.count("    build:") == 1)
    check("single published port", '"8080:8080"' in compose)
    check(
        "no old service ports",
        all(port not in compose for port in ["8000:8000", "8001:8000", "3000:3000", "3001:3001"]),
    )
    check("compose healthcheck", "healthcheck:" in compose and "/api/health" in compose)
    check("compose data volume", "platform_data:/app/data" in compose)
    check("compose documents env", "PLATFORM_ENV" in compose and "PLATFORM_DATA_DIR" in compose)


def check_dockerfile() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    check("dockerfile non-root user", "USER app" in dockerfile)
    check("dockerfile healthcheck", "HEALTHCHECK" in dockerfile and "/api/health" in dockerfile)
    check("dockerfile no pip cache", "--no-cache-dir" in dockerfile)
    check("dockerfile pinned base digest", "@sha256:" in dockerfile)


def check_ops_assets() -> None:
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    check("ci runs pytest", "pytest" in ci)
    check("ci runs ruff", "ruff check" in ci)
    check("ci checks js syntax", "node --check" in ci)
    check("ci sets dsds pythonpath", "PYTHONPATH: dsds" in ci)

    ruff_cfg = (ROOT / "ruff.toml").read_text(encoding="utf-8")
    check("ruff line length 120", "line-length = 120" in ruff_cfg)
    check("ruff selects E/F/I/B", all(token in ruff_cfg for token in ['"E"', '"F"', '"I"', '"B"']))

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check("README documents quickstart", "## Quickstart" in readme and "PYTHONPATH=dsds" in readme)
    check("README documents troubleshooting", "## Troubleshooting" in readme)
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    check("Makefile check target", "check:" in makefile and "verify_platform.py" in makefile)


def check_compilation() -> None:
    for rel in [
        "platform_app/app.py",
        "platform_app/swe_quiz.py",
        "scripts/verify_platform.py",
        "scripts/verify_persistence.py",
        "scripts/e2e_smoke.py",
    ]:
        py_compile.compile(str(ROOT / rel), doraise=True)
    print("PASS python compilation")


def check_routes(client: TestClient) -> None:
    health = client.get("/api/health")
    check("platform health", health.status_code == 200)
    check("three modules", health.json()["modules"] == ["dsds", "swe-quiz", "kernel-arcade"])

    for path, marker in [
        ("/", "Learning Platform"),
        ("/dsds/", "Data Structure Design Studio"),
        ("/swe-quiz/", "SWE Quiz"),
        ("/kernel-arcade/", "KERNEL"),
    ]:
        response = client.get(path)
        check(f"page {path}", response.status_code == 200)
        check(f"page marker {path}", marker in response.text)

    check("Game Forge UI unwired", client.get("/game-forge/").status_code == 404)
    mcp_probe = client.post(
        "/game-forge/mcp/",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "verify", "version": "0"},
            },
        },
        headers={"Accept": "application/json, text/event-stream"},
    )
    check("Game Forge MCP mounted", mcp_probe.status_code == 200 and "jsonrpc" in mcp_probe.text)
    check("DSDS health", client.get("/dsds/api/health").json()["service"] == "dsds")
    check("DSDS static mount", client.get("/dsds/static/app.js").status_code == 200)
    check("SWE Quiz health", client.get("/swe-quiz/api/health").json()["service"] == "swe-quiz")
    check("SWE Quiz static mount", client.get("/swe-quiz/static/app.js").status_code == 200)
    check("Kernel Arcade health", client.get("/kernel-arcade/api/health").json()["status"] == "ok")
    check("Kernel Arcade static mount", client.get("/kernel-arcade/app.js").status_code == 200)


def check_api_shapes(client: TestClient) -> None:
    modules = client.get("/api/modules").json()
    check(
        "modules API shape",
        [m["id"] for m in modules["modules"]] == ["dsds", "swe-quiz", "kernel-arcade"],
    )
    check("modules API urls", all(m["url"].startswith("/") for m in modules["modules"]))

    ready = client.get("/api/ready")
    check("readiness status", ready.status_code == 200 and ready.json()["status"] in {"ready", "degraded"})
    check("readiness database field", ready.json().get("database") in {"ok", "unavailable"})

    missing = client.get("/api/does-not-exist")
    check("404 status", missing.status_code == 404)
    body = missing.json()
    check("error JSON shape", {"status", "code", "message"} <= set(body), str(sorted(body)))

    scenarios = client.get("/swe-quiz/api/scenarios").json()["scenarios"]
    check("SWE Quiz scenarios", len(scenarios) > 0)
    scenario = client.get(f"/swe-quiz/api/scenarios/{scenarios[0]['id']}").json()
    check("SWE Quiz playable scenario", len(scenario["questions"]) > 0)
    option = scenario["questions"][0]["options"][0]
    check("SWE Quiz hides answer score", "score" not in option)
    selections = {q["id"]: q["options"][0]["id"] for q in scenario["questions"]}
    submitted = client.post(
        f"/swe-quiz/api/scenarios/{scenario['id']}/submit",
        json={"selections": selections},
    )
    check("SWE Quiz submission", submitted.status_code == 200)
    submission_id = submitted.json()["submission_id"]
    check("SWE Quiz result", client.get(f"/swe-quiz/api/submissions/{submission_id}").status_code == 200)

    cases = client.get("/dsds/api/cases").json()["cases"]
    check("DSDS cases", len(cases) > 0)
    check("DSDS case shape", all({"id", "title"} <= set(case) for case in cases))
    detail = client.get(f"/dsds/api/cases/{cases[0]['id']}")
    check("DSDS case detail", detail.status_code == 200)


def check_headers(client: TestClient) -> None:
    """Security headers come from the core agent's middleware (item 81)."""
    expected = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "SAMEORIGIN",
        "referrer-policy": None,
        "permissions-policy": None,
        "content-security-policy": None,
    }
    for path in ["/", "/api/health"]:
        headers = {key.lower(): value for key, value in client.get(path).headers.items()}
        for header, required_value in expected.items():
            present = header in headers and (required_value is None or required_value in headers[header])
            warn(f"header {header} on {path}", present, "owned by core agent (item 81)")


def check_accessibility_basics() -> None:
    """A11y hooks are owned per module; report them without blocking this agent's items."""
    pages = {
        "platform_app/static/index.html": "platform_app/static/styles.css",
        "platform_app/swe_quiz_static/index.html": "platform_app/swe_quiz_static/styles.css",
        "dsds/dsds/web/static/index.html": "dsds/dsds/web/static/styles.css",
    }
    for page, stylesheet in pages.items():
        html_path = ROOT / page
        css_path = ROOT / stylesheet
        if not html_path.is_file():
            continue
        html = html_path.read_text(encoding="utf-8", errors="ignore")
        css = css_path.read_text(encoding="utf-8", errors="ignore") if css_path.is_file() else ""
        warn(f"aria-live in {page}", "aria-live" in html)
        warn(f"focus-visible in {stylesheet}", "focus-visible" in css)
        warn(f"skip link in {page}", "skip" in html.lower())
        warn(f"lang attribute in {page}", 'lang="' in html)


def main() -> None:
    global STRICT
    parser = argparse.ArgumentParser(description="Verify the learning platform contract.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures.")
    args = parser.parse_args()
    STRICT = args.strict

    check_files()
    check_compose()
    check_dockerfile()
    check_ops_assets()
    check_compilation()

    with TestClient(app) as client:
        check_routes(client)
        check_api_shapes(client)
        check_headers(client)
    check_accessibility_basics()

    if WARNINGS:
        print(f"\n{len(WARNINGS)} warning(s):")
        for item in WARNINGS:
            print(f"  - {item}")
        if STRICT:
            raise SystemExit(1)

    print("RESULT unified FastAPI platform verification passed")


if __name__ == "__main__":
    main()
