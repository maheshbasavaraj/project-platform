# Developer targets for the Learning Platform (item 98).
# Windows note: run these from git-bash, or call the underlying commands directly.
PYTHON ?= .venv/Scripts/python.exe
ifeq ($(wildcard $(PYTHON)),)
PYTHON := python3
endif
PYTHONPATH := dsds

.PHONY: help test lint check verify e2e serve

help:
	@echo "make test    - pytest (tests + dsds/tests) with PYTHONPATH=dsds"
	@echo "make lint    - ruff check ."
	@echo "make verify  - extended contract verification script"
	@echo "make check   - all of the above (tests + lint + verify)"
	@echo "make e2e     - Playwright smoke test (needs a running server + playwright)"
	@echo "make serve   - run uvicorn on :8080"

test:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m pytest -q tests dsds/tests

lint:
	$(PYTHON) -m ruff check .

verify:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) scripts/verify_platform.py

check: test lint verify

e2e:
	$(PYTHON) scripts/e2e_smoke.py --base-url $${BASE_URL:-http://127.0.0.1:8080}

serve:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m uvicorn platform_app.app:app --host 0.0.0.0 --port 8080
