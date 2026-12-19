#!/usr/bin/env bash
# Portable equivalent of `make check` for machines without GNU make (item 98).
# Runs: pytest -> ruff -> verify_platform.py
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-.venv/Scripts/python.exe}"
if [ ! -x "$PY" ]; then
  PY="${PYTHON:-python3}"
fi

echo "== pytest =="
PYTHONPATH=dsds "$PY" -m pytest -q tests dsds/tests

echo "== ruff =="
if "$PY" -m ruff --version >/dev/null 2>&1; then
  "$PY" -m ruff check .
else
  echo "ruff not installed in this environment; skipping (CI installs ruff)."
fi

echo "== verify_platform =="
PYTHONPATH=dsds "$PY" scripts/verify_platform.py

echo "ALL CHECKS PASSED"
