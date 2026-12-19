"""Ops assets: CI workflow, hardened image, compose, docs and helper scripts (items 91-98)."""

from __future__ import annotations

import os
import py_compile
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_ci_workflow_runs_pytest_ruff_and_js_syntax_check():
    workflow = read(".github/workflows/ci.yml")
    assert "on:" in workflow and "pull_request" in workflow and "push" in workflow
    assert "PYTHONPATH: dsds" in workflow
    assert "python -m pytest -q tests dsds/tests" in workflow
    assert "ruff check ." in workflow
    assert "node --check" in workflow
    for js in [
        "dsds/dsds/web/static/app.js",
        "platform_app/game_forge_static/app.js",
        "platform_app/swe_quiz_static/app.js",
    ]:
        assert js in workflow


def test_ruff_config_declares_line_length_and_ruleset():
    config = read("ruff.toml")
    assert "line-length = 120" in config
    assert re.search(r'select\s*=\s*\["E",\s*"F",\s*"I",\s*"B"\]', config)
    assert '"*_backup_ui*"' in config


def test_dockerfile_is_hardened():
    dockerfile = read("Dockerfile")
    assert re.search(r"FROM python:3\.12-slim@sha256:[0-9a-f]{64}", dockerfile)
    assert "--no-cache-dir" in dockerfile
    assert "USER app" in dockerfile
    assert "HEALTHCHECK" in dockerfile and "/api/health" in dockerfile
    assert "VOLUME [\"/app/data\"]" in dockerfile
    # Dependencies must be installed before the application code is copied.
    assert dockerfile.index("COPY requirements.txt") < dockerfile.index("COPY --chown=app:app . .")


def test_compose_has_healthcheck_documented_env_and_data_volume():
    compose = read("docker-compose.yml")
    assert "healthcheck:" in compose and "/api/health" in compose
    assert 'start_period:' in compose
    assert "platform_data:/app/data" in compose
    assert "platform_data:" in compose.split("\nvolumes:")[-1]
    for name in ["PORT", "PLATFORM_ENV", "PLATFORM_DATA_DIR", "PLATFORM_RATE_LIMIT_ENABLED", "OLLAMA_URL"]:
        assert name in compose


def test_readme_covers_quickstart_modules_screenshots_and_troubleshooting():
    readme = read("README.md")
    for heading in ["## Quickstart", "## Architecture", "## Screenshots", "## Troubleshooting"]:
        assert heading in readme
    for module in ["Game Forge", "Data Structure Design Studio", "SWE Quiz"]:
        assert module in readme
    for rel in [
        "docs/screenshots/hub.png",
        "docs/screenshots/game-forge.png",
        "docs/screenshots/dsds.png",
        "docs/screenshots/swe-quiz.png",
    ]:
        assert rel in readme
        path = ROOT / rel
        assert path.is_file() and path.stat().st_size > 10_000, f"missing/empty screenshot {rel}"
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_deploy_documents_every_config_environment_variable():
    deploy = read("DEPLOY.md")
    config = read("platform_app/config.py")
    names = set(re.findall(r'"(PLATFORM_[A-Z_]+|OLLAMA_[A-Z_]+)"', config))
    for name in sorted(names):
        assert name in deploy, f"{name} missing from DEPLOY.md"
    assert "PORT" in deploy


def test_makefile_exposes_check_target():
    makefile = read("Makefile")
    assert re.search(r"^check:.*$", makefile, re.MULTILINE)
    assert "verify_platform.py" in makefile
    assert "pytest" in makefile
    assert "ruff check" in makefile


def test_scripts_compile_and_e2e_script_help_works_without_playwright():
    for rel in ["scripts/verify_platform.py", "scripts/verify_persistence.py", "scripts/e2e_smoke.py"]:
        py_compile.compile(str(ROOT / rel), doraise=True)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "e2e_smoke.py"), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "--base-url" in result.stdout
    assert "--screenshots-dir" in result.stdout


def test_verify_platform_script_passes_and_checks_contract():
    source = read("scripts/verify_platform.py")
    for needle in [
        "check_routes",
        "check_api_shapes",
        "check_headers",
        "check_accessibility_basics",
        "x-content-type-options",
        "aria-live",
        "focus-visible",
    ]:
        assert needle in source
    env = dict(os.environ, PYTHONPATH="dsds")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify_platform.py")],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    assert "RESULT unified FastAPI platform verification passed" in result.stdout
    assert "PASS header" in result.stdout or "WARN header" in result.stdout
