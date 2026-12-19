# Deploying the Learning Platform

One FastAPI process, one origin, four modules. The same artifact runs on a teacher's
laptop (Docker Desktop) or on any Python/Docker host.

## Local or classroom deployment

```bash
docker compose up --build
```

Open `http://localhost:8080` on the teacher PC or `http://TEACHER-PC-LAN-IP:8080`
(example `http://192.168.1.42:8080`) from student devices on the same Wi-Fi.

- The compose file publishes port `8080`, sets a `healthcheck` against `/api/health`, and
  keeps `/app/data` on the named `platform_data` volume so the SQLite database and saved
  Game Forge games survive `docker compose up --build`.
- Windows Firewall must allow port `8080` on a **Private** network.
- The teacher PC must stay awake while students are connected.

### Container image notes

The root `Dockerfile` (item 94):

- pins `python:3.12-slim` by index digest (`@sha256:…`), so rebuilds are reproducible;
- installs `requirements.txt` with `--no-cache-dir` before copying application code, so
  code edits reuse the dependency layer;
- runs as the unprivileged `app` user (uid 1001) with `PLATFORM_DATA_DIR=/app/data`
  owned by that user and declared as a `VOLUME`;
- declares a `HEALTHCHECK` that polls `/api/health` with the standard library (no curl in
  slim images);
- sets `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1` and `PLATFORM_ENV=production`.

> A root `.dockerignore` is **required** to keep `.git`, `.venv`, `data/`, `.env*`,
> `__pycache__` and `*_backup_ui` out of the build context and the image (backlog item 86,
> owned by the core agent). Without it `COPY . .` copies whatever is in the working tree.

## Public deployment

Deploy **one** Python web service from the repository root.

Build command:

```bash
pip install -r requirements.txt
```

Start command:

```bash
PYTHONPATH=dsds uvicorn platform_app.app:app --host 0.0.0.0 --port $PORT
```

If the host supports Docker, use the root `Dockerfile` / `docker-compose.yml` instead; it
runs the same command with `PORT` defaulting to `8080`.

Health and readiness probes:

```text
GET /api/health   -> {"status":"ok","service":"learning-platform","modules":[...]}
GET /api/ready    -> {"status":"ready|degraded","database":"ok|unavailable",...}
```

Public routes:

```text
/            hub (Super Learning World)
/game-forge/ Game Forge UI + API
/dsds/       Data Structure Design Studio
/swe-quiz/   SWE Quiz
/kernel-arcade/ Kernel Arcade (OS arcade)
/api/health  /api/ready  /api/modules  /api/stats  /docs  /openapi.json
```

Before exposing the platform to an untrusted network:

1. Set `PLATFORM_API_KEYS` (comma-separated) so `/game-forge/mcp*` and
   `/game-forge/api/generate` require `X-API-Key` or `Authorization: Bearer <key>`.
2. Keep `PLATFORM_RATE_LIMIT_ENABLED=true`; tune `PLATFORM_RATE_LIMIT_*` and
   `PLATFORM_GENERATE_RATE_*` if you have many students behind one NAT IP.
3. Terminate TLS at a reverse proxy. Run **one** uvicorn worker: the rate limiter and the
   MCP session manager are in-process.
4. Mount `/app/data` (or `PLATFORM_DATA_DIR`) on persistent storage and back up
   `platform.db` and the saved games directory.

## Environment variables

Every knob is read once in `platform_app/config.py`.

| Variable | Default | Notes |
|---|---|---|
| `PORT` | `8080` | Container listen port (used by the Dockerfile CMD). |
| `PLATFORM_ENV` | `development` | Free-text label logged at startup; set `production` in deployments. |
| `PLATFORM_DEBUG` | `false` | Debug log level and verbose 500 details. Never enable publicly. |
| `PLATFORM_DATA_DIR` | `<repo>/data` | Root for SQLite DB and saved games. Docker default `/app/data`. |
| `PLATFORM_DB_PATH` | `<data_dir>/platform.db` | Full path override for the SQLite database. |
| `PLATFORM_API_KEYS` | empty | Comma-separated API keys. A non-empty list enables auth by default. |
| `PLATFORM_AUTH_ENABLED` | `true` when keys set | Force auth on/off for protected endpoints. |
| `PLATFORM_AUTH_FAILURE_CAPACITY` | `10` | Failed-auth attempts allowed per client per minute (HTTP 429 when exceeded). |
| `PLATFORM_AUTH_FAILURE_REFILL` | `0.1667` | Failed-auth tokens refilled per second. |
| `PLATFORM_TRUSTED_PROXIES` | empty | Comma-separated proxy IPs/CIDRs whose `X-Forwarded-For` is trusted for client identity. |
| `PLATFORM_RATE_LIMIT_ENABLED` | `true` | Per-IP token bucket for all requests. |
| `PLATFORM_RATE_LIMIT_CAPACITY` | `60` | Burst size per IP. |
| `PLATFORM_RATE_LIMIT_REFILL` | `1.0` | Tokens per second per IP. |
| `PLATFORM_RATE_LIMIT_IDLE` | `600` | Seconds idle before an unused bucket is evicted from memory. |
| `PLATFORM_RATE_LIMIT_MAX_BUCKETS` | `10000` | Upper bound on buckets kept in memory. |
| `PLATFORM_GENERATE_RATE_CAPACITY` | `5` | Burst for `POST /game-forge/api/generate`. |
| `PLATFORM_GENERATE_RATE_REFILL` | `0.1` | Tokens/s for generation (one request per ~10 s). |
| `PLATFORM_MAX_BODY_BYTES` | `1048576` | Request body cap in bytes (1 MiB); larger bodies get a 413 JSON error. |
| `PLATFORM_MAX_GENERATE_BODY_BYTES` | `2097152` | Body cap for `POST /game-forge/api/generate` (2 MiB). |
| `PLATFORM_IDEMPOTENCY_ENABLED` | `true` | Honour `Idempotency-Key` on quiz submission (replays return the first submission id). |
| `PLATFORM_IDEMPOTENCY_TTL` | `86400` | Seconds an idempotency record is kept. |
| `PLATFORM_CORS_ORIGINS` | empty | Comma-separated origins; empty = same-origin only. |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama endpoint used by Game Forge. |
| `OLLAMA_MODEL` | `gemma4:12b` | Model requested for game generation. |
| `PLATFORM_READY_CHECK_OLLAMA` | `false` | When true, `/api/ready` also probes Ollama reachability. |
| `PLATFORM_OLLAMA_PROBE_TIMEOUT` | `0.5` | Seconds allowed for the readiness Ollama probe. |

Docker note: inside the container `127.0.0.1` is the container itself. Point
`OLLAMA_URL` at `http://host.docker.internal:11434` (compose maps that hostname via
`extra_hosts`) to use Ollama on the host, or run Ollama in a shared network.

## Persistence

- SQLite database at `PLATFORM_DATA_DIR/platform.db` (`platform_app/store.py`): SWE Quiz
  submissions, the Game Forge game registry and idempotency keys. Writes are serialised
  behind a lock and use parameterised SQL.
- Saved game HTML lives under the same data directory.
- Back up by copying the data directory while the service is stopped (or use
  `sqlite3 platform.db ".backup backup.db"`).
- `/api/ready` reports `degraded` when the database cannot be opened.

## Game Forge and Ollama

Game generation is local-only: start Ollama and pull the configured model before pressing
**Generate game** (`ollama pull gemma4:12b`). Without Ollama the rest of the platform
(quiz, DSDS, saved games) keeps working. `/game-forge/mcp/` is mounted inside the app;
protect it with `PLATFORM_API_KEYS` before any public deployment.

## Verification after deploy

```bash
curl -fsS http://HOST:8080/api/health
curl -fsS http://HOST:8080/api/ready
curl -s -o /dev/null -w '%{http_code}\n' http://HOST:8080/
PYTHONPATH=dsds python scripts/verify_platform.py --strict
docker compose ps          # healthcheck status should become "healthy"
```

## Logs

```bash
docker compose logs -f learning-platform
```

Request logs are one line per request (`METHOD /path -> status (Nms)`). Logs must never
contain API keys or request bodies.
