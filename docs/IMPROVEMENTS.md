# Learning Platform — 100 Improvements

Backlog for the improvement swarm. One row per item. `Owner` = which agent/wave owns the files.

**Priority** P0 = broken / security / blocker · P1 = high value · P2 = polish.
**Effort** S = <30 min · M = 30–90 min · L = >90 min.
**Done** `☐` open · `☑` implemented + verified + committed.

Rules for agents:
- Only edit files inside your ownership set (listed in your task). Never edit another agent's files.
- Do not run `git commit`, `git push`, or kill/restart processes. The orchestrator commits.
- Every item is done only when a test, curl, or DOM/browser check proves it. No "written but unverified".
- If an item cannot be done inside your ownership set, leave it `☐` and report why.

---

## A. Hub — Super Learning World (1–10) · owner: hub agent · files: `platform_app/static/**`

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 1 | Persist hub progress | Coins, score and visited worlds persist in `localStorage` and are restored on load; HUD shows restored values. | P1 | S | ☑ |
| 2 | Remember hero position | Last X position restored (clamped to viewport); "Continue" feel instead of restarting at x=40. | P2 | S | ☑ |
| 3 | World completion badges | A block the student has opened gets a ✓ / star badge that persists. | P1 | S | ☑ |
| 4 | Sound toggle | Mute button in HUD; preference persisted; all `beep()` calls respect it. | P1 | S | ☑ |
| 5 | Reduced motion in JS | When `prefers-reduced-motion: reduce`, skip cloud drift / walk bob / smooth-scroll; listener reacts to change. | P1 | S | ☑ |
| 6 | Gamepad support | Gamepad API: stick/d-pad moves, A = Enter; works alongside keyboard. | P2 | M | ☑ |
| 7 | Jump mechanic | Space/Up jumps with gravity + coyote time; landing dust; coins reachable mid-air. | P2 | M | ☑ |
| 8 | Live HUD stats | World/HUD stats come from `/api/modules`, `/swe-quiz/api/scenarios`, `/dsds/api/cases` instead of hard-coded numbers; graceful fallback if fetch fails. | P1 | M | ☑ |
| 9 | All-coins reward | Collecting every coin on the level triggers a one-time celebration (confetti / "COURSE CLEAR") that persists as collected. | P2 | S | ☑ |
| 10 | Skip-gameplay link | Keyboard/screen-reader path: visible "Skip to worlds" link + focusable blocks so the level can be used without walking. | P0 | S | ☑ |

## B. Shared visual system & UX (11–20) · owner: shared/wave 2

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 11 | Single design-token sheet | Shared `tokens.css` imported by all four pages; no duplicated `:root` blocks; visual diff is zero. | P1 | M | ☑ |
| 12 | Self-host fonts | Serve Press Start 2P + Outfit locally from `static/fonts/` with `font-display: swap`; no Google Fonts request; classroom works offline. | P0 | M | ☑ |
| 13 | Favicon + manifest | `favicon.svg`, `manifest.webmanifest`, `theme-color`, apple-touch-icon on all four pages; 200 on `/favicon.ico`. | P1 | S | ☑ |
| 14 | Loading skeletons | Quiz list, DSDS cases, Forge games show skeleton/placeholder cards while fetching, not blank space. | P1 | M | ☑ |
| 15 | Page transition / progress bar | Thin top progress indicator or fade between hub → module so navigation feels like a level load. | P2 | S | ☑ |
| 16 | Responsive audit | 320 / 360 / 768 / 1024 / 1440 px checked on all 4 pages; no horizontal overflow (`scrollWidth <= clientWidth`). | P0 | M | ☑ |
| 17 | Night-level theme | Opt-in dark "underground" theme, persisted; switch in HUD/nav on every page. | P2 | L | ☐ |
| 18 | Print stylesheet | `@media print` for quiz results and DSDS summary: no chrome, readable black-on-white. | P2 | S | ☑ |
| 19 | Shared toast | One toast component (success/error/info) used for API errors, saves, deletes. | P1 | M | ☑ |
| 20 | Error & empty states | Every fetch has loading / empty / error+Retry states with a helpful sentence. | P1 | M | ☑ |

## C. Accessibility (21–30) · owner: per-module agents (each fixes its own page)

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 21 | Live regions | `aria-live="polite"` announces score, coins and grade changes (`#coinCount`, `#score`, quiz submission result). | P0 | S | ☑ |
| 22 | Visible focus | `:focus-visible` ring (≥3:1, 2px+) on every link/button/option; hub blocks no longer `outline:none` without replacement. | P0 | S | ☑ |
| 23 | Block/chip semantics | Hub bonus blocks have distinct aria-labels ("Bonus block 1 of 2") and announce when used. | P1 | S | ☑ |
| 24 | Landmarks + skip link | `header`/`main`/`nav`/`footer` landmarks + skip-to-content link on all pages. | P1 | S | ☑ |
| 25 | Contrast + min type size | Body text ≥ 12px (pixel labels ≥ 10px only for decorations), all text ≥ 4.5:1 on its real background. | P1 | M | ☑ |
| 26 | Touch target size | All tap targets ≥ 44×44 px on mobile (hub touch buttons, quiz filters, DSDS options). | P1 | S | ☑ |
| 27 | JS reduced-motion paths | Any JS-driven animation checks `matchMedia('(prefers-reduced-motion: reduce)')`. | P1 | S | ☑ |
| 28 | Option semantics | Quiz + DSDS option lists use `fieldset`/`legend` or `role="radiogroup"` + `aria-checked`; feedback linked via `aria-describedby`. | P0 | M | ☑ |
| 29 | Focus management | On route/step change focus moves to the new `h1` (or first input); no focus lost to `<body>`. | P1 | S | ☑ |
| 30 | Decorative art hidden | Purely visual layers get `aria-hidden`; every game element has text alternative. | P2 | S | ☑ |

## D. Game Forge (31–40) · owner: forge agent · files: `platform_app/game_forge.py`, `platform_app/game_forge_static/**`, `game_MCP/game.py` (only if required)

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 31 | Async generation job | `POST /api/generate` returns a job id immediately; `GET /api/jobs/{id}` reports queued/running/done/error. UI polls with progress, cancel button works. | P0 | L | ☑ |
| 32 | Single Ollama config | Forge reads `settings.ollama_url` / `settings.ollama_model` from `platform_app.config`; `OLLAMA_*` env overrides still win via settings. | P1 | S | ☑ |
| 33 | Model visibility | `/api/ollama/status` lists installed models + reachability; UI shows a badge and lets you choose the model per request. | P1 | M | ☑ |
| 34 | Generated HTML safety | Reject > 512 KB output; strip `<script src="http…">`; games served inside sandboxed iframe (`sandbox="allow-scripts"`) via `/game-forge/play/{file}` wrapper. | P0 | M | ☑ |
| 35 | Manage saved games | Search box, newest/name sort, and a Delete button wired to existing `DELETE /api/games/{id}` with confirm. | P1 | M | ☑ |
| 36 | Pagination | `/api/games` supports `limit`/`offset` and returns `total`; UI pages or lazy-loads past 24. | P2 | S | ☑ |
| 37 | One registry of truth | Saved-games list comes from the SQLite registry (not `glob`), reconciled on startup; MCP `list_games` and store agree. | P1 | M | ☑ |
| 38 | Prompt preview UX | Copy-to-clipboard button, char count, and an "edit before sending" textarea in the preview panel. | P2 | S | ☑ |
| 39 | Works without Ollama | When Ollama is down, show a setup card with the exact install/pull commands and offer the bundled sample games. | P1 | S | ☑ |
| 40 | Forge tests | Tests for generation flow (mocked), path traversal on `/games/{filename}`, delete flow, checklist flag, 503 when Ollama missing. | P0 | M | ☑ |

## E. SWE Quiz (41–50) · owner: quiz agent · files: `platform_app/swe_quiz.py`, `platform_app/swe_quiz_static/**`, `SWE_QUIZ/scenarios_simpler_plus_extras.json` (additive only)

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 41 | Resume in-progress answers | Selections per scenario persist in `localStorage`; returning to a scenario restores radios and shows "resume" hint. | P1 | S | ☑ |
| 42 | Result summary screen | After submit: per-decision rating chip, score, %, and a "Review" list; persists across reload via submission id. | P1 | M | ☑ |
| 43 | Reveal the best answer | Feedback shows the top-rated option + its justification ("Best answer: …") when the user's pick wasn't Best. | P0 | S | ☑ |
| 44 | Retry wrong ones | "Practice missed decisions" mode that replays only decisions rated Poor/Acceptable. | P2 | M | ☑ |
| 45 | Search + sort | Search box over 35 scenarios, sort by difficulty/title/decisions; filter state shareable via URL query. | P1 | M | ☑ |
| 46 | Server-side validation | Reject/ignore unknown question ids, cap `selections` size (≤ 200 keys, ≤ 128 chars each), 422 on malformed body. | P0 | S | ☑ |
| 47 | Progress tracker | Completed scenarios + best score per scenario stored (local + optional server endpoint `/api/progress`), shown as a ring/badge on cards. | P1 | M | ☑ |
| 48 | Export results | Download the result as Markdown (and print via stylesheet) with scenario, answers, ratings, justifications. | P2 | S | ☑ |
| 49 | Keyboard play | A–D keys select option, Enter submits when all answered; focus ring on options; `aria-live` on outcome. | P1 | S | ☑ |
| 50 | Content audit script | `scripts/audit_quiz.py` reports missing justifications, duplicate option ids, rating/score mismatches, empty prompts; exits non-zero on failure. | P1 | S | ☑ |

## F. DSDS (51–60) · owner: dsds agent · files: `dsds/**` (code + `dsds/tests/**`)

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 51 | Server-side session save | `POST /api/cases/{id}/session` stores the graded session in SQLite; `GET` returns it; survives browser change. | P1 | M | ☑ |
| 52 | Exact resume | Reload lands on the same stage/decision with previous answers restored (local first, server as backup). | P1 | S | ☑ |
| 53 | Best-answer explanation | After each answer, show the highest-scoring option's rationale, not only the chosen one. | P0 | S | ☑ |
| 54 | Export / import progress | Download progress JSON and re-import it on another machine; validated against known case ids. | P2 | S | ☑ |
| 55 | Review-missed mode | End screen offers "Replay the N decisions you scored < 3"; only those stages run. | P2 | M | ☑ |
| 56 | Keyboard shortcuts | A–D select, Enter confirms/continues, focus moves into the option list on every stage change. | P1 | S | ☑ |
| 57 | Copy fix | Progress label must match real counts (`0/8 decisions` vs actual decisions/stages) — derive from data, never hard-code. | P1 | S | ☑ |
| 58 | Case filter / next-case link | End of a case links to the next unit; track page highlights the current unit from URL/localStorage. | P2 | S | ☑ |
| 59 | DSDS tests | Tests for answer validation (bad decision id, bad choice key), session endpoint, 404s, resume payload shape. | P0 | M | ☑ |
| 60 | API docs & schema | Module OpenAPI has summaries/tags; `dsds` health reports version + case count. | P2 | S | ☑ |

## G. Learning design & content (61–70) · owner: content/wave 2

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 61 | Objectives up front | Every scenario/case states 2–3 learning objectives before the first decision. | P1 | M | ☑ |
| 62 | Review queue | Missed decisions resurface in a "Review" list across sessions (local + optional server). | P1 | L | ☑ |
| 63 | Explain-the-wrong path | Per-option "why this is weaker" text shown on request for every quiz option. | P1 | M | ☑ |
| 64 | Deep-dive expander | "Go deeper" collapsible per decision with a short real-world example. | P2 | M | ☐ |
| 65 | Class mode (no accounts) | Teacher shows a 6-char class code; students' scores post to it; teacher view shows aggregate only (no names). | P2 | L | ☐ |
| 66 | XP, levels, streaks | Points from coins/quiz scores feed a simple level + day-streak badge, stored locally. | P1 | M | ☑ |
| 67 | PWA offline | Service worker precaches hub + static assets; modules work offline read-only; installable. | P1 | L | ☐ |
| 68 | i18n scaffolding | All UI strings move to a strings object; one alternate locale wired (e.g. `hi`), language switch in nav. | P2 | L | ☐ |
| 69 | Local-only analytics | Record which decisions are hardest (localStorage) and show a teacher-facing "toughest decisions" panel. | P2 | M | ☑ |
| 70 | Content lint in CI | CI step runs `scripts/audit_quiz.py` + a DSDS case validator; content regressions fail the build. | P1 | S | ☑ |

## H. Backend & API (71–80) · owner: core agent · files: `platform_app/{app,config,store,observability,security}.py`, `tests/test_core_*.py`

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 71 | `pytest` works out of the box | `pyproject.toml` sets `pythonpath = ["dsds"]`; bare `pytest` collects 0 errors (currently 5 collection errors). | P0 | S | ☑ |
| 72 | API docs polish | OpenAPI tags, summaries, response models for every route; `/docs` readable per module. | P1 | M | ☑ |
| 73 | Idempotent submit option | `POST …/submit` accepts `Idempotency-Key`; retry returns the first submission id, no duplicate rows. | P2 | M | ☑ |
| 74 | Compression + cache headers | GZip middleware for text/*; `Cache-Control: public, max-age=3600` for static, `no-cache` for HTML. | P1 | S | ☑ |
| 75 | Pagination + caps | List endpoints accept `limit`/`offset` with sane max; oversized payloads → 413. | P2 | S | ☑ |
| 76 | Aggregate health | `/api/health` includes each module's status + version; `/api/ready` checks DB and (optionally) Ollama reachability with short timeout. | P1 | S | ☑ |
| 77 | Error-shape hardening | Fix `get_submission` KeyError when a scenario id vanished (404 instead of 500); add `X-Request-Id` to every response and log it. | P0 | S | ☑ |
| 78 | Store migrations + indexes | `PRAGMA user_version` migration runner; indexes on `swe_quiz_submissions(scenario_id, created_at)` and `game_forge_games(created_at)`. | P1 | S | ☑ |
| 79 | Rate-limiter memory | Buckets expire after 10 min idle and are swept; dict capped; `Retry-After` derived from bucket state. | P1 | S | ☑ |
| 80 | Config testability | `Settings` can be constructed from a dict/env mapping for tests without touching global state; document every env var in `DEPLOY.md`. | P2 | S | ☑ |

## I. Security & privacy (81–90) · owner: core agent

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 81 | Security headers | Middleware sets `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `X-Frame-Options: SAMEORIGIN`, `Permissions-Policy`, and a CSP that allows self + inline styles only where needed. | P0 | M | ☑ |
| 82 | Sandbox generated games | Generated games are untrusted same-origin code: serve `/game-forge/play/{file}` wrapper page embedding `<iframe sandbox="allow-scripts allow-same-origin?">` (no same-origin → no platform API access). | P0 | M | ☑ |
| 83 | Constant-time key check | Use `hmac.compare_digest`; hash stored keys; never log key material. | P1 | S | ☑ |
| 84 | Real client IP | Honour `X-Forwarded-For` only from trusted proxy config; fall back to socket IP. | P1 | S | ☑ |
| 85 | Auth-failure throttling | Failed auth attempts rate-limited separately (e.g. 10/min) and counted. | P1 | S | ☑ |
| 86 | Image hygiene | `.dockerignore` excludes `.git`, `.venv`, `data/`, `.env*`, `__pycache__`, `_backup_ui`; verify no secrets in image. | P0 | S | ☑ |
| 87 | Request size limits | Body-size cap middleware (e.g. 1 MB default, 2 MB generate); 413 JSON error. | P1 | S | ☑ |
| 88 | Dependency audit | Pin versions in `requirements.txt`; add `pip-audit` job in CI. | P1 | S | ☑ |
| 89 | Trim readiness leak | `/api/ready` stops advertising `auth_enabled`/`rate_limit_enabled` publicly (move behind debug or drop). | P1 | S | ☑ |
| 90 | CSP for inline script | Hub inline script gets a nonce or is moved to `hub.js` so CSP can drop `unsafe-inline` for scripts. | P1 | M | ☑ |

## J. Ops, testing, CI, docs (91–100) · owner: ops agent · files: `.github/**`, `Dockerfile`, `requirements.txt`, `scripts/**`, `README.md`, `DEPLOY.md`, `docs/**` (not IIMPROVEMENTS.md), `tests/test_ops_*.py`

| # | Improvement | What / acceptance | P | Effort | Done |
|---|---|---|---|---|---|
| 91 | GitHub Actions CI | `.github/workflows/ci.yml`: pytest (with dsds path) + `ruff check` + JS syntax check on push/PR. | P0 | M | ☑ |
| 92 | Ruff config + fixes | `pyproject.toml` `[tool.ruff]` (line length 120, E/F/I/B); clean the reported issues. | P1 | S | ☑ |
| 93 | E2E smoke | Playwright script: hub keyboard walk + Enter → module loads; quiz selects and submits; DSDS starts a case. Runs in CI (headless). | P1 | L | ☐ |
| 94 | Hardened Dockerfile | Non-root user, `--no-cache-dir`, healthcheck on `/api/health`, pinned base digest, small layer order. | P1 | S | ☑ |
| 95 | Compose healthcheck | `docker-compose.yml` healthcheck + documented env vars + volume for `data/`. | P1 | S | ☑ |
| 96 | README refresh | Quickstart, architecture diagram, screenshots of the Mario hub, module table, troubleshooting. | P1 | M | ☑ |
| 97 | AGENTS.md | Repo conventions, file map, how to run tests/server, ownership rules for the swarm. | P1 | S | ☐ |
| 98 | Extended verify script | `scripts/verify_platform.py` checks routes, headers, a11y basics (aria-live, focus styles present), API shapes; `make check` target. | P1 | M | ☑ |
| 99 | Structured logs | Optional JSON log format + request id correlation; no PII. | P2 | S | ☑ |
| 100 | Stats endpoint | `/api/stats` (submissions count, games count, cases count, errors) for a lightweight teacher dashboard/health page. | P2 | S | ☑ |

---

## Status after wave 3 (platform + DSDS a11y + Kernel Arcade landed)

- **Done & verified (wave 1–3):** 1–10, 13–14, 20–60, 62, 70–76, 77–89, 91–92, 94–96, 98–100.
  Suite: **520 passed** (root `tests` + `dsds/tests`), ruff clean, `verify_platform.py` passed.
- **Details worth knowing:**
  - `13` — `favicon.svg` + `manifest.webmanifest` + `theme-color` + `apple-touch-icon` on all four pages; `/favicon.ico` 200.
  - `14` / `20` / `21`–`30` — hub, SWE Quiz, Game Forge and DSDS each have skeletons, error+Retry states, live regions, 3px focus rings, landmarks + skip link, ≥12px text, 44px tap targets, reduced-motion paths, radiogroup option semantics, focus management and aria-hidden decorative layers.
  - `62` — SM-2-lite review API + DSDS home Review badge and due list (client id in `localStorage['dsds.client.v1']`).
  - `70` — CI runs `scripts/audit_quiz.py` and `dsds/scripts/audit_dsds_cases.py`.
  - `88` — pinned `requirements.txt` + non-blocking pip-audit job.
  - `99` / `100` — `PLATFORM_LOG_JSON=1` JSON logs, `GET /api/stats`.
- **Kernel Arcade (new, not a backlog number):** `docs/KERNEL_ARCADE_INTEGRATION.md`; 9 OS modes graded server-side in Python; mounted at `/kernel-arcade/`; 27 Node-captured golden vectors + 186 module tests.
- **Partial / open:**
  - `12` self-host fonts — done in Wave 5 (`static/fonts/*.woff2` + `fonts.css` with `font-display: swap`, linked by all five pages; no Google Fonts request outside a demo/backup file).
  - `11` design tokens — **finished in Wave 9**: Wave 5 had only agreed the `--arc-*` names while each sheet still re-declared the same hex values; the palette now lives in `platform_app/static/tokens.css` linked by all four pages, and the module sheets alias onto it. `17` night theme — not started (the palette is cabinet-dark by default; an opt-in switch is open).
  - `15` transitions, `16` full responsive audit, `18` print CSS, `19` shared toast — landed in Wave 6 (progress bar, quiz pill row + Kernel Arcade tap targets, DSDS/quiz print sheets, `window.PlatformToast`).
  - `61` learning objectives, `63` explain-the-wrong path, `66` XP/levels/streaks — landed in Wave 7 (objectives before the first decision on every scenario/case; per-option rating + reason in quiz feedback behind a "Why the other options are weaker" disclosure; a local-only XP/level/streak badge driven by coins, visited worlds, quiz and DSDS percentages).
  - `64` deep-dive expander, `65` class mode, `67` PWA offline, `68` i18n — not started. `69` local analytics — done in Wave 9.
  - `90` CSP — done in Wave 8: hub script moved to `platform_app/static/hub.js`, Kernel Arcade inline boot/theme code to `theme.js` + `mount.js` (the fetch shim), DSDS demo script to `dsds/web/static/viz-demo.js`; `script-src` no longer allows `'unsafe-inline'` (style attributes still use it).
  - `93` E2E smoke — script written, Playwright browsers not installed, never executed.
  - `97` `AGENTS.md` — protected-file block; conventions live in README.
- **Wave 3 (done):** hub 4th station (Kernel Arcade, world 1-4) with its CRT-cabinet block; four stations share one baseline (two-line title slot + visited slot reserved) with no overlap or overflow at 320–1280; tap and walk/Enter navigation to `/kernel-arcade/` verified live.

## Wave plan

- **Wave 1 (landed)** — hub (1–10), forge (31–40 + 82), quiz (41–50), dsds (51–60), core-backend (71–90), ops (91–100).
- **Wave 2** — shared visual/UX (11–20), accessibility cross-cut (21–30), learning content (61–70), leftovers 72/75/88/90/93/99/100.
- **Wave 3** — P2 polish + DSDS engagement ideas in `docs/DSDS_ENGAGEMENT_100.md`.
- **Wave 4 (landed)** — user-requested UX pass:
  - `/` now opens with a Kernel-Arcade-style **attract screen** (`platform_app/static/arcade-front.{js,css}`): cabinet bezel, bulb marquee "SUPER LEARNING / ARCADE", original sprite chase corridor, champion ticker fed by `/kernel-arcade/api/leaderboard`, INSERT COIN / Enter / Space → reveals the 4-station hub (once per tab session, `sessionStorage['slw.attract.v1']`). Skip link dismisses instantly; reduced motion stops all loops.
  - **DSDS demo-after-choice**: answering a question switches `body.is-demo` and renders only the structure visualizer (large, centred, auto-playing `inst.play(spec, key)` for the chosen option) plus a compact caption (score dots, verdict, why, best answer when wrong) and Continue.
  - **DSDS uncluttered** to a calm, Brilliant-like layout: warm off-white canvas, one accent, options first (`.42fr/.58fr` desktop, single column ≤940px with story folded into `<details>`), slim play header, redesigned report; a11y contracts kept (contrast computed in tests, focus rings, 44px targets, radiogroup, live regions, reduced motion).
  - **DSDS copy** rewritten in plain English across all 6 cases (48 decisions): jargon removed or glossed, prompts ≤ 25 words, options ≤ 22 words; ids/keys/scores/viz metadata unchanged.
- **Wave 5 (landed)** — one Kernel Arcade cabinet UI across the whole app, and a faster clutter-free DSDS demo:
  - **Shared theme layer** `platform_app/static/arcade-ui.css` (`--arc-*` tokens, Press Start 2P + VT323, 0 radius) linked last by the hub, Game Forge and SWE Quiz; hub stage becomes a dark night world (stars, re-lit clouds/hills, brick plinth, dark HUD), GF/SQ stylesheets rewritten from the sky/cream Mario palette, manifest `theme_color`/`background_color` `#141210`.
  - **DSDS theme layer** `dsds/dsds/web/static/arcade-theme.css` loaded after the original sheet; `viz.css` re-tuned from the light-blue palette to cabinet/ochre tokens; `theme-color #141210`; all shipped text ≥ 12px; contrast pairs checked in tests.
  - **DSDS demo speed + clarity**: visualizer timings shortened and demo runs at `speed 0.62` (inline 0.85); demo shows "You chose: …", a large live narration line synced to the visualizer, a plain-English closing sentence ("Done — the stack now holds 6 items."), "Key idea:" label, and a ↻ Watch again button.
  - **Tests**: suite at **557 passed**; a11y tests assert the new palettes (and a11y `_css()` now also scans the DSDS theme layer); `ruff` clean; `node --check` clean; live browser checks at 1280 and 360 show no horizontal overflow on any page.

- **Wave 6 (landed)** — navigation feel, phone layout fixes, and shared feedback:
  - **Level-load bar (15)** — `platform_app/static/nav-progress.{js,css}`: a 3px ochre scan bar on the top edge during hard module loads, a body fade-in on arrival, `prefers-reduced-motion` hides both, and print hides the bar. Soft SPA navigations (`pushState`/`popstate` in SWE Quiz) and cancelled clicks are skipped so the bar never sticks; an idle timer fades it if a load never lands.
  - **Responsive audit fixes (16)** — every page re-checked at 320/360/768/1024/1440 with zero horizontal overflow; SWE Quiz difficulty filters now sit in one horizontally swipeable row on phones (`role="group"` + `aria-labelledby`), so cards are visible on the first screen; Kernel Arcade's `#refresh` and help buttons are 44px targets and the welcome screen reserves bottom spacing so the `?` FAB no longer sits over HOW TO PLAY / ABOUT.
  - **Shared toast (19)** — `window.PlatformToast.show(message, {type})` in `/static/toast.{js,css}`, wired into Game Forge, SWE Quiz, Kernel Arcade mission errors (replacing `alert()`), and DSDS; region themes (`pt-toast-region`, `toast`) are hidden in print.
  - **Print sheets (18)** — `@media print` in DSDS `arcade-theme.css` (chrome stripped, black-on-white; report auto-opens the debrief before printing) and the existing SWE Quiz result print rules kept.
  - **Tests**: suite at **581 passed**, ruff clean; new `tests/test_shared_toast_print.py` and `tests/test_nav_progress_responsive.py`; Kernel Arcade digests refreshed with the deliberate edits documented.

- **Wave 7 (landed)** — learning design (61/63/66) plus HUD fixes found in the browser:
  - **Objectives up front (61)** — every SWE Quiz scenario and DSDS case states 2–3 learning objectives before the first decision (`tests/test_learning_objectives.py`).
  - **Explain-the-wrong (63)** — quiz feedback now returns every option with rating, score and a plain-language justification (`platform_app/swe_quiz.py`, `OptionReasonOut`); the result page puts them behind a 44px `<details class="why-others">` "Why the other options are weaker" disclosure, marks the best and the chosen option, and prints open. 604 option justifications asserted in `tests/test_quiz_explain_wrong.py`.
  - **XP, levels, streaks (66)** — `platform_app/static/xp.js` (`window.PlatformXP`) scores coins (40), bonus blocks (75), visited worlds (100), course clears (150), quiz best % (3/%) and DSDS % (4/%), 500 XP per level across 7 ranks, with a local day streak (`slw.streak.v1`). The hub HUD shows one combined badge `LVL 2 CADET · 895 XP · 1 day streak` on wide screens (≥1181px) and falls back to the compact LVL / STREAK chips below that, hiding with the other HUD stats on phones — the badge sits in the HUD, not under the banner, so it never covers the bonus blocks on short screens.
  - **Browser-found fixes** — hub `arcade-ui.css`/`styles.css`/quiz `styles.css`/`app.js` links now carry `?v=` cache-busters (the static layer is `max-age=3600`, which had been serving the old stylesheet); between 761–820px the extended HUD stats are hidden so the mute button stays on screen (it was 49px off the edge at 768).
  - **Verification** — full suite **603 passed**, `node --check xp.js` OK, ruff clean; live browser checks at 360/768/820/821/1024/1180/1181/1200/1280/1440: zero overflow, HUD never scrolls, quiz `why-others` disclosure opens with 4 rated options per question at 1280 and 360, hub badge reads correctly from seeded `sq:progress` + `dsds.progress.v1` + `slw.progress.v1`.

- **Wave 8 (landed)** — CSP tightening (90) and a navigation repair found in the browser:
  - **CSP (90)** — hub script moved to `platform_app/static/hub.js`, Kernel Arcade inline boot/theme code to `theme.js` + `mount.js` (the fetch shim), DSDS demo script to `dsds/web/static/viz-demo.js`; `script-src 'self' https://cdn.jsdelivr.net` no longer allows `'unsafe-inline'` (style attributes still use it).
  - **Hub links everywhere** — DSDS's SPA click interceptor was rewriting every root-relative href onto `/dsds/`, so its "Home"/brand links never left the module; it now only intercepts routes under `DSDS_BASE` (`Home` → `/dsds/`, new `Hub` → `/`, brand → `/`). Kernel Arcade had no hub link at all (its `#home-btn` "HOME" only returns to the game's own welcome screen), so the welcome panel now carries a full-width **⬅ BACK TO HUB — all learning modules** link (`.hub-open`, 44px+ target); Game Forge and SWE Quiz already had header `Hub` + footer links and were re-verified (including from SWE Quiz scenario detail and the DSDS play screen, where the topnav hides but the brand still reaches the hub).
  - **Verification** — new `tests/test_module_hub_links.py` (6 tests, includes the DSDS router guard and the Kernel Arcade link/style); live browser pass: all four modules' hub links land on `/` with no attract screen replay once started in the tab, all four hub stations navigate to their modules, DSDS in-app play routing still works, zero console errors. Full suite **609 passed**, ruff clean.

- **Wave 9 (landed)** — design-token dedupe (11) and local-only analytics (69):
  - **Single token sheet (11)** — `platform_app/static/tokens.css` now holds the one canonical `:root` (the `--arc-*` palette/type tokens plus the legacy `--paper/--ink/--panel/...` aliases). Hub, Game Forge, SWE Quiz and DSDS link it; `arcade-ui.css` has no `:root`, the hub's second `:root` keeps only its hub-specific dark-cabinet aliases, Forge/Quiz keep only module-specific tokens (`--r/--ease/--shadow/--good/--bad/--green`), and DSDS `arcade-theme.css` aliases `--bg/--surface/--ink/--accent/...` onto `var(--arc-*)`. Kernel Arcade keeps its own themeable light/dark game palette. `tests/test_design_tokens.py` resolves each page's stylesheet cascade in link order (following `var()` chains) and asserts the final values are the cabinet palette, and that no module sheet re-declares a shared `--arc-*` token.
  - **Local-only analytics (69)** — `platform_app/static/analytics.js` (`window.PlatformAnalytics`) records per-decision attempts/misses in `localStorage['platform.analytics.v1']` (capped at 500 entries, no network calls). SWE Quiz records each graded decision on the result screen (`recordQuiz`), DSDS records each answer in `submitAnswer` (missed = score < 3). The teacher-facing panel `/static/tough.html` (+ `tough.js`) lists the toughest decisions hardest-first with missed/tries, miss-rate bar, module filter, totals, an empty state and a reset button; the hub footer links it. `tests/test_local_analytics.py` runs the store in Node against a stub `localStorage` to prove aggregation/sorting/reset, and checks the page wiring.
  - **Verification** — full suite **618 passed**; live browser: played `scn-001` (5 choices) → result wrote 5 quiz entries and `/static/tough.html` rendered 5 rows; answered one DSDS decision (`ds_arrays`) → a `dsds:` entry with 100% miss rate appeared in the same store; computed CSS tokens on hub and DSDS resolve to the cabinet palette with `tokens.css` in the link order.

## Verification commands

```bash
cd "F:/AI Projects/project-platform"
PYTHONPATH=dsds .venv/Scripts/python.exe -m pytest -q tests dsds/tests
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/
```
