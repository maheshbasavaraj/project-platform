# Kernel Arcade integration — spec

Source repo (read-only reference): `F:/AI Projects/_refs/Kernel-Arcade-ref` (clone of github.com/ShrustiBR/Kernel-Arcade, no LICENSE file).

What we take: the **game floor** (`web/public/game/*` — vanilla JS, the 9 OS modes, engine derived from CPU Rush by Mahesh Basavaraj) and the **grading semantics** from `server.js` + `web/public/game/algos.js`. What we do **not** take: the React cabinet, Firebase auth/Firestore, the Node server, Netlify functions.

Why port instead of running Node: the platform is one FastAPI process (Python 3.11, `platform_app/app.py`) deployed with uvicorn. A Node sidecar would add a runtime to Docker/Render for nothing.

Target: a new mounted module at `/kernel-arcade/` that plays exactly like the Kernel Arcade game floor, graded server-side in Python, plus an entry on the hub.

## Files

| Path | Purpose |
|---|---|
| `platform_app/kernel_arcade_core.py` (new) | Pure-Python port of every generator, simulation and grader from `server.js` + `algos.js`. No FastAPI imports. |
| `platform_app/kernel_arcade.py` (new) | FastAPI `app` (title "Kernel Arcade — OS Arcade", version `0.1.0`): `/api/session`, `/api/submit`, `/api/leaderboard`, `/api/health`, static mount of the game floor. Mounted by the root app at `/kernel-arcade`. |
| `platform_app/kernel_arcade_static/` (new) | Copy of `web/public/game/` minus nothing: `index.html`, `app.js`, `algos.js`, `audio.js`, `style.css`, `ka-embed.css`, `ka-embed.js`. Only edit: `index.html` gets a 3-line inline `<script>` **before** `app.js` that rewrites `fetch('/api/…')` to `/kernel-arcade/api/…` (see below). Do not hand-edit the 102 KB `app.js`. |
| `scripts/ka_capture_vectors.py` (new) | Dev-only script: starts the Node reference (`node server.js`, random port, from `F:/AI Projects/_refs/Kernel-Arcade-ref`) and captures golden fixtures for all 9 modes into `tests/fixtures/kernel_arcade_vectors.json`. |
| `tests/fixtures/kernel_arcade_vectors.json` (new) | Committed golden vectors: Node session token, payload, scripted actions, Node `/api/submit` result. |
| `tests/test_kernel_arcade.py` (new) | Replays the Node vectors against the Python module, plus session-shape, validation, health, leaderboard and static checks. |

Not touched by this agent: `platform_app/app.py`, `platform_app/static/**`, existing tests, `README.md`, `docs/**` (the orchestrator mounts the module and adds the hub entry).

## Core module contract (`platform_app/kernel_arcade_core.py`)

Port these exactly from `server.js` and `web/public/game/algos.js` (same names, snake_case, same return shapes):

- `workload(algorithm="fcfs", count=6)`
- `expected_order_fcfs(processes)`, `expected_order_sjf(processes)`, `expected_order_rr(processes, quantum=3)`, `expected_order_priority(processes)`, `expected_order(processes, algorithm="fcfs")`
- `generate_reference_string(length=20, max_page=7)`
- `page_replacement_fifo(ref_string, frames)`, `page_replacement_lru(...)`, `page_replacement_optimal(...)`, `page_replacement_clock(...)`, `page_replacement(ref_string, frames, algorithm="fifo")`
- `generate_disk_requests(count=8, max=199)`, `disk_fcfs(requests, head)`, `disk_sstf(requests, head)`, `disk_scan(requests, head, max=199, direction="up")`, `disk_schedule(requests, head, algorithm)`, `total_seek(head, order)`
- `generate_alloc_puzzle(hole_count=5, req_count=5)`, `generate_deadlock_puzzle()`, `generate_vm_puzzle(level)`, `generate_fs_puzzle(strategy="indexed")`, `generate_sync_puzzle(algorithm)`, `generate_lockdown_puzzle(kind)`
- from `algos.js`: `allocate_holes(holes, req_sizes, strategy)`, `lockdown_sim(kind, puzzle)`, `bankers_safe(allocation, max_, available)`, `bankers_request(allocation, max_, available, pid, req)`, `demand_paging_sim(pages, frames, refs, opts)`, `file_alloc_sim(disk, files, strategy)`, `fs_placement_ok(disk, blocks, file, strategy)`, `sync_sim(algorithm, puzzle)`
- `MODES = (...)` the 9 valid modes; `create_session_payload(mode, algorithm, level, player) -> dict` (the JSON body Node returns from `/api/session`, minus the signed `id`; includes `id`? no — router signs) and `grade_submission(session: dict, actions: list, elapsed: float, hints: int) -> dict` (the exact JSON body Node returns from `/api/submit`, including `hintsUsed`, `hintPenalty` and the per-mode `expected*` extras).

`grade_submission` takes the decoded session payload (whatever the token carries: `mode`, `algorithm`, `level`, `player`, `processes` / `refString` / `requests`+`head` / `allocation`+`max`+`available` / `frames`+`maxPage`+`refs`+`access`+`shared` / `diskSize`+`disk`+`files` / `puzzle` / `holes`+`reqSizes`) and returns the result. Keep JS field names inside the payload/result (the static frontend reads them: `refString`, `maxPage`, `expectedOrder`, `expectedHoles`, `hintsUsed`, `hintPenalty`, …).

Numbers: JS `Math.floor` → `math.floor`; beware `round` vs `//` for negatives; keep ints as ints. `sessions` payload keys and `createdAt` in ms.

## Session tokens (router)

Same scheme as `server.js` so Node-issued tokens verify in Python (needed for the golden-vector replay):

```
body = base64url(utf8(json.dumps(payload, separators=(",", ":"))))
sig  = base64url(hmac_sha256(SECRET, body).digest())
token = body + "." + sig
```

Verify with `hmac.compare_digest`, base64url without padding, reject tokens older than 6 h (`createdAt` ms). `SECRET = os.environ.get("KA_SESSION_SECRET") or os.environ.get("PLATFORM_SESSION_SECRET") or "kernel-arcade-dev-secret-change-me"`. Session payload adds `createdAt` (Node does `sessions.sign({...data, createdAt: Date.now()})`).

## Routes

- `POST /api/session` — body `{player: {name, usn}, algorithm, level, mode}` (defaults `algorithm="fcfs"`, `level=1`, `mode="scheduler"`). Returns `201` with `{id, ...sessionFields}` exactly like Node.
- `POST /api/submit` — body `{sessionId, actions, elapsed, hints}`. Invalid/expired token or non-list `actions` → `400 {"error": "Invalid game session."}`. Valid → `200` result, and the result is pushed into the leaderboard (top 20, sorted by `score` desc then `elapsed` asc; same fields Node stores minus nothing).
- `GET /api/leaderboard` → JSON list (top 20).
- `GET /api/health` → `{"status": "ok", "module": "kernel-arcade", "version": "0.1.0", "modes": 9}`.
- Static: `app.mount("/", StaticFiles(directory=..., html=True))` registered **after** the API routes, so `/kernel-arcade/` serves `index.html`.

Leaderboard file: `os.environ.get("KA_SCORES_PATH")` or `ROOT/data/kernel_arcade_scores.json` (`ROOT = Path(__file__).resolve().parents[1]`), create parent dirs, tolerant of a missing/corrupt file, guarded by a `threading.Lock`. Cap each stored record to the same fields Node stores (drop `expected*`? Node stores them in `scores.json` — keep the result as-is minus nothing; tests only need score/correct/total/elapsed/name/usn/mode/algorithm).

## Static wiring (`kernel_arcade_static/index.html`)

Add right before `<script src="app.js">`:

```html
<script>/* platform mount: game floor lives under /kernel-arcade/ */(function(){var f=window.fetch.bind(window);window.fetch=function(u,o){if(typeof u==="string"&&u.indexOf("/api/")===0)u="/kernel-arcade"+u;return f(u,o);};})();</script>
```

The game calls `fetch('/api/session' | '/api/submit' | '/api/leaderboard')` — all three get prefixed. Everything else (CSS, audio.js, algos.js) is relative and resolves under `/kernel-arcade/`. Do not copy `web/src/**`, `package.json`, `server.js` into `platform_app`.

## Golden vectors + tests

`scripts/ka_capture_vectors.py` (run once, committed output):

1. Spawn `node server.js` from `F:/AI Projects/_refs/Kernel-Arcade-ref` with env `PORT=<free>` and `SESSION_SECRET` set to the dev secret above (so tokens verify in Python).
2. For each of the 9 modes (and a couple of algorithms per mode, e.g. scheduler fcfs/sjf/rr/priority, memory fifo/lru/optimal/clock, disk fcfs/sstf/scan, alloc first/best/worst, fs contiguous/linked/indexed, sync critical/peterson/hardware/mutex/semaphore, lockdown mutex/binary/counting, vm fifo, deadlock avoidance): POST `/api/session`, then build `actions`: use the scenario's own `expected*` values when the submit response reveals them, so first do a probe submit with empty/placeholder actions, read `expected`/`expectedOrder`/`expectedHoles`/`expectedBlocks` from the response, then submit a *mix*: correct answers for ~70% of positions and wrong values for the rest. Record `{mode, algorithm, token, session_payload, actions, elapsed, hints, node_result}`.
3. Kill the Node process before exiting.
4. Commit the JSON to `tests/fixtures/kernel_arcade_vectors.json`.

`tests/test_kernel_arcade.py`:

- For every vector: `TestClient(kernel_arcade.app)` `POST /api/submit` with the Node token + actions → 200, and `score`, `correct`, `total`, `elapsed`, `mode`, `algorithm`, and the per-mode expected field compare equal to `node_result`. (If Node's token does not verify, fix the token scheme — the vector test is the ground truth.)
- For each mode: `POST /api/session` returns 201 with the same key set as the Node `session_payload` plus `id`; mode/algorithm echoed.
- Bad token → 400; non-list actions → 400; unknown mode → 422 or 400 (pick one and assert); `/api/health`, `/api/leaderboard` (empty → `[]`), `/` (200, contains `KERNEL` and the fetch rewrite), `/static` assets 200.
- Leaderboard: submit twice, list is sorted by score desc then elapsed asc, capped at 20; survives reload (new app instance / re-read file).
- `KA_SCORES_PATH` env points to `tmp_path` in tests (no writes into the repo `data/`).

## Acceptance

- `node --check` not needed for the static floor (unchanged except index.html inline script); verify `GET /kernel-arcade/` via TestClient and check the HTML references `app.js`, `algos.js`, `audio.js`.
- `.venv/Scripts/python.exe -m pytest -q tests/test_kernel_arcade.py` green (and full `pytest -q` still green apart from files other agents are editing — report if a pre-existing test fails).
- `uvx ruff check platform_app/kernel_arcade.py platform_app/kernel_arcade_core.py scripts/ka_capture_vectors.py tests/test_kernel_arcade.py` clean (line length 120, select E,F,I,B).
- Browser check: serve the module in-process on a free port with a tiny uvicorn wrapper (e.g. `python -c "import uvicorn; from platform_app.kernel_arcade import app; uvicorn.run(app, host='127.0.0.1', port=8103)"`, then open `http://127.0.0.1:8103/` — static + API share the module's prefix in that wrapper, so the fetch rewrite `/kernel-arcade/api/...` would 404 there; instead verify the full-page path via the root app on a free port, e.g. `PORT`-style uvicorn `platform_app.app:app --port 8104` after the orchestrator mounts it — or simply check `/` HTML + API via TestClient now and report that the full-mount browser check is the orchestrator's). Optional: headless Chrome `--dump-dom` on the mounted server.
