# Learning Platform

One FastAPI application, one browser origin, four learn-by-doing modules — opened by a
Kernel-Arcade-style attract screen (**Super Learning Arcade**) that hands off to a
Mario-style level select called **Super Learning World**.

| World | Module | What the student does | URL |
|---|---|---|---|
| 1-1 | **Game Forge** | Writes a prompt, local Ollama generates a small browser game, saves it through MCP | `/game-forge/` |
| 1-2 | **Data Structure Design Studio (DSDS)** | Works through 6 cases, choosing data structures under real constraints and getting scored | `/dsds/` |
| 1-3 | **SWE Quiz** | Answers 151 architecture decisions across 35 scenarios and gets rated + explained | `/swe-quiz/` |
| 1-4 | **Kernel Arcade** | Plays 9 server-graded OS games — CPU scheduling, page replacement, disk scheduling, allocation, Banker's deadlock, demand paging, file systems, sync, mutex lockdown | `/kernel-arcade/` |

Kernel Arcade is a Python port of the [Kernel-Arcade](https://github.com/ShrustiBR/Kernel-Arcade)
game floor (game engine derived from **CPU Rush** by Mahesh Basavaraj): the vanilla 8-bit game
page is served as static files and every puzzle is generated, timed and graded server-side in
`platform_app/kernel_arcade_core.py` (no Node, no Firebase). Grading parity with the original
Node server is pinned by golden vectors captured from it (`scripts/ka_capture_vectors.py` →
`tests/fixtures/kernel_arcade_vectors.json`, 27 mode/algorithm vectors). Scores persist to
`data/kernel_arcade_scores.json` (top 20 leaderboard); override with `KA_SCORES_PATH`, and set
`KA_SESSION_SECRET` in production (falls back to the platform secret, then a dev default).

Everything is served from the same process and origin: no build step, no npm, no separate
frontends. See [DEPLOY.md](DEPLOY.md) for hosting and every environment variable, and the
[Project layout](#project-layout) plus [Verification](#verification) sections below for
repository conventions.

## Screenshots

The front page is an arcade attract screen: press `Enter`, `Space` or INSERT COIN to start
(four original pixel sprites chase dots along the corridor; the ticker reads the Kernel Arcade
leaderboard's top score). Once per tab session it reveals the hub directly.

![Super Learning Arcade — attract screen](docs/screenshots/arcade-front.png)

The hub is a playable level: walk with `←`/`→`, jump with `Space`, press `Enter` on a block
(or tap it) to enter a world.

![Super Learning World hub — Mario-style level select](docs/screenshots/hub.png)

| Game Forge | Data Structure Design Studio |
|---|---|
| ![Game Forge](docs/screenshots/game-forge.png) | ![DSDS](docs/screenshots/dsds.png) |

![SWE Quiz](docs/screenshots/swe-quiz.png)

Regenerate them any time with the Playwright smoke script:

```bash
python scripts/e2e_smoke.py --screenshots-dir docs/screenshots
```

## Quickstart

### Docker (recommended for classrooms)

Prerequisite: Docker Desktop.

```bash
docker compose up --build
```

Open <http://localhost:8080>. State (SQLite database + saved games) lives in the
`platform_data` volume, so rebuilds keep your data. Stop with `docker compose down`.

### Local Python

Python 3.11 or 3.12.

```bash
python -m venv .venv
.venv/Scripts/activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=dsds uvicorn platform_app.app:app --host 127.0.0.1 --port 8080
```

Open <http://127.0.0.1:8080>. `PYTHONPATH=dsds` is required: the DSDS module is a nested
package under `dsds/`.

### Classroom LAN

Bind to `0.0.0.0` (the compose file already does) and let students open
`http://<teacher-pc-lan-ip>:8080` on the same Wi-Fi. Allow port 8080 through the firewall
on a **Private** network.

## Architecture

```text
                     student browser (one origin)
                                 │
                                 ▼
        ┌────────────────────────────────────────────────┐
        │  FastAPI: platform_app/app.py  (:8080)         │
        │  SecurityMiddleware (API keys, rate limits)    │
        │  request logging + unified JSON error handlers │
        ├────────────────────────────────────────────────┤
        │  /              hub UI        platform_app/static/
        │  /game-forge    module API    platform_app/game_forge.py
        │  /dsds          module API    dsds/dsds/web/app.py
        │  /swe-quiz      module API    platform_app/swe_quiz.py
        ├────────────────────────────────────────────────┤
        │  /api/health  /api/ready  /api/modules  /docs  │
        └────────────────────────────────────────────────┘
                  │                        │
                  ▼                        ▼
        SQLite (platform_app/store.py)   Ollama (Game Forge only)
        data/platform.db                 OLLAMA_URL / OLLAMA_MODEL
```

- **Shared core** — `platform_app/config.py` (all env vars), `security.py` (auth + rate
  limiting), `store.py` (SQLite, parameterised SQL), `observability.py` (logging + error
  shape).
- **Frontends** — plain HTML/CSS/JS with no build step; pixel theme (sky `#5c94fc`, cream
  panels, `Press Start 2P` headings, yellow Q-block buttons).
- **Persistence** — SWE Quiz submissions and the Game Forge game registry live in SQLite;
  the MCP server is mounted at `/game-forge/mcp/` inside the same app.

## Project layout

```text
platform_app/         unified app, shared core, hub + forge + quiz static assets
dsds/                 DSDS package (web app + static UI + tests)
tests/                platform-level pytest suite
scripts/              verify_platform.py, verify_persistence.py, e2e_smoke.py, check.sh
docs/                 IMPROVEMENTS.md, SWARM_PROMPT.md, screenshots/
.github/workflows/    CI: pytest, ruff, node --check, optional Playwright smoke
Dockerfile            hardened image (non-root, healthcheck, pinned digest)
docker-compose.yml    one service, healthcheck, named data volume
ruff.toml             lint config (line length 120, E/F/I/B)
Makefile              make test | lint | verify | check | e2e | serve
```

## Verification

```bash
# 1. Unit + integration tests
PYTHONPATH=dsds .venv/Scripts/python.exe -m pytest -q tests dsds/tests

# 2. Extended contract check: files, compose, routes, API shapes, headers, a11y basics
PYTHONPATH=dsds .venv/Scripts/python.exe scripts/verify_platform.py

# 3. Lint
ruff check .

# 4. All of the above (bash scripts/check.sh works without GNU make)
make check
bash scripts/check.sh

# 5. Headless browser smoke (needs: pip install playwright && python -m playwright install chromium)
python scripts/e2e_smoke.py --base-url http://127.0.0.1:8080
```

`verify_platform.py` exits non-zero on any required failure. Security headers (item 81)
and per-module accessibility hooks are reported as warnings until their owning agents land
them; add `--strict` to make warnings fatal, which is what a release gate should run.

CI (`.github/workflows/ci.yml`) runs pytest with `PYTHONPATH=dsds`, the verification
script, `ruff check .`, `node --check` on every shipped `app.js`, and an optional Playwright
smoke job on pull requests.

## Configuration

All configuration is environment-driven with safe local defaults (`platform_app/config.py`).
The frequently used ones:

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8080` | Listen port (Docker / compose) |
| `PLATFORM_ENV` | `development` | Environment label in logs |
| `PLATFORM_DATA_DIR` | `./data` | Directory for SQLite DB and saved games (`/app/data` in Docker) |
| `PLATFORM_DB_PATH` | `<data_dir>/platform.db` | Override the SQLite file |
| `PLATFORM_RATE_LIMIT_ENABLED` | `true` | Per-IP token bucket |
| `PLATFORM_API_KEYS` | empty | Comma-separated keys; non-empty turns auth on |
| `OLLAMA_URL` / `OLLAMA_MODEL` | `http://127.0.0.1:11434` / `gemma4:12b` | Game Forge generation |

Full table, including auth, CORS, rate limits and public-deployment hardening, is in
[DEPLOY.md](DEPLOY.md#environment-variables).

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `ModuleNotFoundError: dsds` | `PYTHONPATH` not set | Run with `PYTHONPATH=dsds` (or use `make serve`) |
| `/dsds/` or `/swe-quiz/` blank page | A JS error from a partial edit | `node --check` on the module's `app.js`; check browser console |
| Game Forge "Generate" fails / 503 | Ollama not running or model not pulled | `ollama pull gemma4:12b`; check `OLLAMA_URL` from inside Docker (`http://host.docker.internal:11434`) |
| Port 8080 already in use | A dev server is already running | Use it, or start with `--port 8081`; do not kill someone else's server |
| `429 Too many requests` | Rate limiter (60 req burst, 1/s refill) | Wait a few seconds, or set `PLATFORM_RATE_LIMIT_ENABLED=false` locally |
| `401 Missing or invalid API key` | Auth enabled but no key sent | Send `X-API-Key` / `Authorization: Bearer`; see DEPLOY.md |
| Healthcheck failing in Docker | App slow to boot or crash-looping | `docker compose logs learning-platform`; the check allows 15s start period |
| Edits not visible on a running server | Uvicorn started without `--reload` | Restart your own server |

## Related documentation

- [DEPLOY.md](DEPLOY.md) — Docker, environment variables, volumes, public hosting.
- [docs/IMPROVEMENTS.md](docs/IMPROVEMENTS.md) — the 100-item backlog.
- [docs/SWARM_PROMPT.md](docs/SWARM_PROMPT.md) — the operating prompt for the agent swarm.
