# DSDS wave 1 — visible structure + cost + short feedback

Repo: `F:/AI Projects/project-platform` (Windows, git-bash). DSDS lives in the nested repo `dsds/` (git remote `maheshbasavaraj/dsds`) and is gitignored by the root repo.

Rules for every agent:
- Edit only your ownership set. Do not edit `docs/DSDS_WAVE1.md`, `docs/IMPROVEMENTS.md`, or `docs/DSDS_ENGAGEMENT_100.md`.
- Do not run any git command; the orchestrator commits.
- Do not kill or restart processes. A dev server runs on `http://127.0.0.1:8080` (no `--reload`). For browser checks start your own on a free port, e.g. `PORT=8102 DSDS_DB_PATH="$TMPDIR/dsds_wave1.sqlite3" .venv/Scripts/python.exe -m uvicorn platform_app.app:app --host 127.0.0.1 --port 8102`, and stop it before reporting.
- Test command: `.venv/Scripts/python.exe -m pytest -q dsds/tests` (must stay green; 39 passed at wave start).
- Keep the look: Mario pixel theme (sky `#5c94fc`, cream `#fffaf0`, yellow `#fbd000` buttons, Press Start 2P headings, `#0c1f47` body ink). No frameworks, no build step, no new Python deps. Plain JS/CSS.
- Verify for real: pytest, curl/TestClient, or a headless-Chrome DOM check. No "should work".

## Items in this wave (docs/DSDS_ENGAGEMENT_100.md numbers)

| # | Item | Owner |
|---|---|---|
| 11 | Visualizer panel in every decision showing the current structure | viz + play-ui |
| 12 | State comes from the stage (current items + indexes) | data |
| 13 | Highlight the touched part (index / top / front / head / bucket) | viz + data |
| 15 | Animate the chosen option after answering | viz + play-ui |
| 31 | Live operation counter beside each option after answering | data + play-ui |
| 32 | Cost badge on each option (O(1) / O(n) / O(log n)) | data + play-ui |
| 41 | Inline result under the clicked option (✓/✗ + one sentence), no modal | play-ui |
| 47 | Answer lock + idempotent grade (options lock while animating, one grade per decision) | play-ui |
| 1 | Single screen per decision: story left, options right, no scrolling at 1280×800 | play-ui |
| 2 | Drop the briefing click: first decision visible immediately | play-ui |
| 91 | Case model gains `structure` + `stage → visualizer state` | data |
| 92 | Every decision declares operation, n, expected cost, touched indices | data |
| 62 | Spaced review: missed decisions return after 1/3/7 days (SM-2-lite) | review |
| 63 | Review list across cases with a count badge | review + play-ui (badge read-only) |

## Interface contract (must match exactly)

### A. Backend payload — `GET /dsds/api/cases/{id}` → `steps[]` decisions

`serialize._decision_public(dp)` gains an optional `viz` object. Also add the flat fields used for badges, so the UI can work even if `viz` is absent:

```json
{
  "id": "...", "prompt": "...", "options": [{"key": "A", "text": "..."}],
  "operation": "insert at index 1",
  "n": 7,
  "cost": {"label": "O(n)", "ops": 5, "unit": "shifts"},
  "touched": [1, 2, 3, 4, 5],
  "structure": "array",
  "option_costs": {"A": {"label": "O(1)", "ops": 1}, "B": {"label": "O(n)", "ops": 5}},
  "code": ["arr.insert(1, x)", "for i in range(len-1, 1, -1):", "    arr[i] = arr[i-1]"],
  "viz": {
    "structure": "array",
    "op": "insert at index 1",
    "n": 7,
    "items": ["72", "65", "88", "91", "80", "70"],
    "pointers": {"size": 6},
    "touched": [1, 2, 3, 4, 5],
    "cost": {"label": "O(n)", "ops": 5, "unit": "shifts"},
    "code": ["arr.insert(1, x)", "..."],
    "outcomes": {
      "A": {"after": {"items": ["72", "65", "88", "91", "80", "70"], "pointers": {"size": 6}}, "ops": 5, "cost": "O(n)"},
      "B": {"after": {"items": ["72", "65", "88", "91", "80", "70"], "pointers": {"size": 6}}, "ops": 1, "cost": "O(1)"}
    }
  }
}
```

- `structure` ∈ `array | linked_list | stack | queue | hashmap | heap`.
- `items` are strings (short labels, ≤ 6 chars).
- `pointers` is a free dict of int indices or strings (`top`, `front`, `rear`, `head`, `size`, `bucket`).
- `touched` = list of item indices the decision is about (may be empty).
- `outcomes` is keyed by option letter; `after.items` / `after.pointers` are optional — include at least one option, ideally every option.
- Everything is optional at the UI layer: the play screen must still render if `viz` is missing.

### B. Frontend visualizer — `dsds/dsds/web/static/viz.js`

Global API (no modules, plain script):

```js
const inst = window.DSDSViz.create(hostEl);
inst.render(vizSpec);            // draw spec.items per spec.structure; highlight spec.touched; draw spec.pointers
inst.play(vizSpec, "B");         // animate from spec state to spec.outcomes["B"].after; resolves when done (Promise)
inst.destroy();                  // clear hostEl
```

- `viz.js` must be self-contained for all 6 structures using DOM/SVG only.
- If you can vendor JSAV (MIT) offline into `dsds/dsds/web/static/vendor/`, you may wrap it — but the page must work with no network. If JSAV does not come together quickly, write the renderers yourself; the API above is what matters.
- `dsds/dsds/web/static/viz-demo.html` shows every structure with sample specs and buttons calling `play()` — used for verification.

## Ownership sets

| Agent | Owns (create/edit) |
|---|---|
| **viz** | `dsds/dsds/web/static/viz.js`, `dsds/dsds/web/static/viz.css`, `dsds/dsds/web/static/viz-demo.html`, `dsds/dsds/web/static/vendor/**`, `dsds/tests/test_dsds_viz.py` |
| **data** | `dsds/dsds/models/case.py`, `dsds/dsds/cases/*.py`, `dsds/dsds/web/serialize.py`, `dsds/dsds/web/vizspec.py` (new), `dsds/scripts/audit_dsds_cases.py` (new), `dsds/tests/test_case_viz_fields.py` |
| **play-ui** | `dsds/dsds/web/static/app.js`, `dsds/dsds/web/static/index.html`, `dsds/dsds/web/static/styles.css`, `dsds/tests/test_play_frontend_v2.py` |
| **review** | `dsds/dsds/web/store.py`, `dsds/dsds/web/app.py`, `dsds/tests/test_review_queue.py` |

Browser-check hints: headless Chrome at `C:/Program Files/Google/Chrome/Application/chrome.exe --headless=new --disable-gpu --no-sandbox --screenshot=<png> --window-size=1280,800 <url>`; or CDP via playwright if present (it is not installed — use Chrome + `--dump-dom` or a tiny Node/Python CDP script on a free port).

## Acceptance per agent

- **viz**: `viz-demo.html` renders all 6 structures; `render()` highlights `touched`; `play(spec, key)` changes items to `outcomes[key].after.items` and resolves; `node --check` clean; `dsds/tests/test_dsds_viz.py` proves the API contract textually (functions exist, demo references all structures) — and you visually verified at least one structure in headless Chrome (`--dump-dom` shows the rendered nodes).
- **data**: every one of the 6 cases has, for every decision: `structure`, `operation`, `n`, `cost`, `touched`, `option_costs`, `code`, `viz` (state + outcomes). `GET /dsds/api/cases/{id}` includes them (TestClient). `dsds/scripts/audit_dsds_cases.py` exits 0 on the real cases, 1 on a broken fixture. Existing 39 DSDS tests still pass.
- **play-ui**: at 1280×800 the play screen shows the decision, options and (when `viz` exists) the panel without vertical scroll; no intro click gate; clicking an option locks it immediately and shows ✓/✗ + one sentence inline; cost badges visible from `option_costs`; `window.DSDSViz` is used if present and absence degrades gracefully. Keyboard A–D, Enter, server session, resume, replay-missed keep working.
- **review**: SQLite table for review items with `ease`, `interval_days`, `due_at`, `last_grade`; failed decisions (< 3) get due in 1 day → 3 → 7; `GET /dsds/api/review` returns due items for a session/client id and a count; `POST /dsds/api/review/grade` (or reuse the answer path) updates the schedule; tests cover the interval ladder and the empty state. Additive routes only.
