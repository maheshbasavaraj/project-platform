/* ============================================================
   SWE Quiz front-end
   ============================================================ */
const root = '/swe-quiz';
const api = `${root}/api`;
const app = document.querySelector('#app');

const esc = v => String(v ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const get = path => fetch(`${api}${path}`).then(async r => {
  const d = await r.json();
  if (!r.ok) throw Error(d.detail || d.message || 'Request failed');
  return d;
});

const titleise = s => String(s || '').replace(/[-_]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());

// item 19 — shared toast for API errors and saves (no-op if toast.js is absent)
const toast = (message, type = 'info') => (window.PlatformToast ? window.PlatformToast.show(message, { type }) : null);

/* ---------------- local storage ---------------- */
const LS_PROGRESS = 'sq:progress';
const draftKey = key => `sq:draft:${key}`;

function loadJSON(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw === null ? fallback : (JSON.parse(raw) ?? fallback);
  } catch { return fallback; }
}
function saveJSON(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode */ }
}
function removeKey(key) {
  try { localStorage.removeItem(key); } catch { /* ignore */ }
}
const getDraft = key => loadJSON(draftKey(key), {}) || {};

/* best score + completed scenarios, per scenario id */
function progressFor(scenarioId) {
  const all = loadJSON(LS_PROGRESS, {}) || {};
  return all[scenarioId] || null;
}
function recordProgress(scenarioId, submission) {
  const all = loadJSON(LS_PROGRESS, {}) || {};
  const prev = all[scenarioId] || { best: 0, attempts: 0, last: null };
  const percent = Math.max(0, Math.round(Number(submission.percent) || 0));
  const alreadyCounted = prev.last === submission.id;
  all[scenarioId] = {
    best: Math.max(Number(prev.best) || 0, percent),
    attempts: (Number(prev.attempts) || 0) + (alreadyCounted ? 0 : 1),
    last: submission.id,
    updatedAt: Date.now(),
  };
  saveJSON(LS_PROGRESS, all);
  return all[scenarioId];
}
function progressBadge(scenarioId) {
  const p = progressFor(scenarioId);
  if (!p || !p.attempts) return '';
  const pct = Math.max(0, Math.min(100, p.best));
  return `<span class="badge" title="Best score on this device">
      <span class="badge-ring" style="--p:${pct}" aria-hidden="true"></span>
      Best ${pct}% · ${p.attempts} attempt${p.attempts === 1 ? '' : 's'}</span>`;
}

/* ---------------- shared bits ---------------- */
/* difficulty -> colour, so every card reads at a glance */
const LEVEL_COLOR = {
  noob: '#93B18E',
  'noob-intermediate': '#B7C7A0',
  intermediate: '#D4A359',
  'intermediate-advanced': '#EBC68C',
  advanced: '#DE8A6B',
  expert: '#CF7658',
};
const LEVEL_ORDER = ['noob', 'noob-intermediate', 'intermediate', 'intermediate-advanced', 'advanced', 'expert'];
const levelColor = d => LEVEL_COLOR[String(d || '').toLowerCase()] || '#A69B8C';
const levelRank = d => {
  const i = LEVEL_ORDER.indexOf(String(d || '').toLowerCase());
  return i < 0 ? 99 : i;
};

/* One taxonomy, derived from the data itself. */
const levelsOf = scenarios => {
  const seen = new Map();
  scenarios.forEach(s => seen.set(s.difficulty, (seen.get(s.difficulty) || 0) + 1));
  return [...seen.entries()].sort((a, b) => levelRank(a[0]) - levelRank(b[0]));
};

const SORTS = [
  ['default', 'Featured'],
  ['difficulty', 'Difficulty (easy → hard)'],
  ['title', 'Title (A → Z)'],
  ['decisions', 'Most decisions'],
];

const RATING_CLASS = { Best: 'best', Good: 'good', Acceptable: 'ok', Poor: 'poor' };
const ratingClass = r => RATING_CLASS[r] || 'poor';

function route() {
  const p = location.pathname.replace(/\/+$/, '');
  let m = p.match(/^\/swe-quiz\/scenarios\/([^/]+)(?:\/quiz)?$/);
  if (m) return p.endsWith('/quiz') ? { page: 'quiz', id: m[1] } : { page: 'detail', id: m[1] };
  m = p.match(/^\/swe-quiz\/practice\/([^/]+)$/);
  if (m) return { page: 'practice', id: m[1] };
  m = p.match(/^\/swe-quiz\/result\/([^/]+)$/);
  if (m) return { page: 'result', id: m[1] };
  return { page: 'list' };
}

const nav = url => { history.pushState({}, '', url); render(); };
window.addEventListener('popstate', render);

/* ---------------- a11y + loading helpers (items 14, 20, 27, 29) ---------------- */
const prefersReducedMotion = () =>
  typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/* Route change -> focus lands on the new h1 instead of being dropped on <body>. */
function focusMainHeading() {
  const move = () => {
    const h1 = app.querySelector('h1');
    if (!h1) return;
    if (!h1.hasAttribute('tabindex')) h1.setAttribute('tabindex', '-1');
    h1.focus({ preventScroll: true });
    if (typeof window.scrollTo === 'function') {
      window.scrollTo({ top: 0, behavior: prefersReducedMotion() ? 'auto' : 'smooth' });
    }
  };
  if (typeof requestAnimationFrame === 'function' && document.visibilityState !== 'hidden') requestAnimationFrame(move);
  else move();
}

const skeletonCards = (n = 6) => Array.from({ length: n }, (_, i) => `
  <div class="card sk-card" aria-hidden="true" style="animation-delay:${i * 40}ms">
    <span class="sk sk-line sk-meta"></span>
    <span class="sk sk-line sk-title"></span>
    <span class="sk sk-line"></span>
    <span class="sk sk-line sk-short"></span>
    <span class="sk sk-pill"></span>
  </div>`).join('');

/* Scenario list while it is in flight: placeholder cards, never blank space. */
function listSkeleton() {
  app.innerHTML = `
    <section class="hero">
      <p class="kicker">LEARN BY DESIGNING</p>
      <h1>Make the call. Understand the trade&#8209;off.</h1>
      <p class="muted">Choose frontend, backend, data, infrastructure, and pattern decisions for realistic software projects.</p>
    </section>
    <p class="sr-only" role="status" aria-live="polite" id="listStatus">Loading scenarios…</p>
    <div class="discover" aria-hidden="true">
      <span class="sk sk-input"></span>
      <span class="sk sk-input sk-input-sm"></span>
    </div>
    <div class="toolbar" aria-hidden="true">
      <span class="sk sk-pill sk-pill-sm"></span>
      <span class="sk sk-pill sk-pill-sm"></span>
      <span class="sk sk-pill sk-pill-sm"></span>
    </div>
    <div class="grid" id="scenario-grid" aria-busy="true" aria-hidden="true">${skeletonCards(6)}</div>`;
}

/* Detail / quiz / result while their fetch is in flight. */
function detailSkeleton(label = 'Loading scenario…') {
  app.innerHTML = `
    <a class="back" href="${root}/">← All scenarios</a>
    <p class="sr-only" role="status" aria-live="polite" id="detailStatus">${esc(label)}</p>
    <div class="detail-skeleton" aria-hidden="true">
      <section class="hero detail-head">
        <span class="sk sk-line sk-meta"></span>
        <span class="sk sk-line sk-title-lg"></span>
        <span class="sk sk-line"></span>
      </section>
      <div class="description">
        <section><span class="sk sk-line"></span><span class="sk sk-line"></span><span class="sk sk-line sk-short"></span></section>
        <section><span class="sk sk-line"></span><span class="sk sk-line"></span><span class="sk sk-line sk-short"></span></section>
        <section><span class="sk sk-line"></span><span class="sk sk-line"></span><span class="sk sk-line sk-short"></span></section>
        <section><span class="sk sk-line"></span><span class="sk sk-line"></span><span class="sk sk-line sk-short"></span></section>
      </div>
    </div>`;
}

function bindRetry(retry) {
  const btn = document.querySelector('#retryBtn');
  if (!btn) return;
  btn.onclick = () => {
    btn.disabled = true;
    btn.textContent = 'Retrying…';
    retry();
  };
}

/* Every failed fetch ends here: a sentence, an alert, and a working Retry. */
function errorState({ title, lead, message, retry }) {
  app.innerHTML = `
    <section class="hero detail-head">
      <p class="kicker">SOMETHING WENT WRONG</p>
      <h1>${esc(title)}</h1>
      <p class="muted">${esc(lead)}</p>
    </section>
    <div class="state state-error" role="alert">
      <h2>We could not load this page</h2>
      <p>${esc(message || 'The quiz service did not respond.')}</p>
      <div class="actions">
        <button class="button" type="button" id="retryBtn">Retry</button>
        <a class="button light" href="${root}/">All scenarios</a>
      </div>
    </div>`;
  bindRetry(retry);
  focusMainHeading();
}

/* Scenario list fetched fine but the library is empty. */
function emptyList(retry) {
  app.innerHTML = `
    <section class="hero">
      <p class="kicker">LEARN BY DESIGNING</p>
      <h1>Make the call. Understand the trade&#8209;off.</h1>
      <p class="muted">Choose frontend, backend, data, infrastructure, and pattern decisions for realistic software projects.</p>
    </section>
    <div class="state state-empty" role="status">
      <h2>No scenarios yet</h2>
      <p>The quiz library is empty right now. Retry in a moment, or head back to the hub.</p>
      <div class="actions">
        <button class="button" type="button" id="retryBtn">Retry</button>
        <a class="button light" href="/">Back to hub</a>
      </div>
    </div>`;
  bindRetry(retry);
  focusMainHeading();
}

/* only the active quiz screen listens for A–D / Enter */
let keyHandler = null;
function bindKeys(handler) {
  if (keyHandler) document.removeEventListener('keydown', keyHandler);
  keyHandler = handler;
  if (handler) document.addEventListener('keydown', handler);
}

/* ---------------- list: search, sort, difficulty filter, progress ---------------- */
function list() {
  listSkeleton();
  get('/scenarios').then(({ scenarios }) => {
    const list_ = scenarios || [];
    if (!list_.length) { emptyList(list); return; }
    const levels = levelsOf(list_);
    const totalQs = list_.reduce((a, s) => a + (s.question_count || 0), 0);

    const params = new URLSearchParams(location.search);
    const state = {
      q: params.get('q') || '',
      level: params.get('level') || 'all',
      sort: SORTS.some(([v]) => v === params.get('sort')) ? params.get('sort') : 'default',
    };

    app.innerHTML = `
      <section class="hero">
        <p class="kicker">LEARN BY DESIGNING</p>
        <h1>Make the call. Understand the trade&#8209;off.</h1>
        <p class="muted">Choose frontend, backend, data, infrastructure, and pattern decisions for realistic software projects.</p>
      </section>

      <div class="discover">
        <label class="search">
          <span class="toolbar-label">Search</span>
          <input type="search" id="search" placeholder="Search ${list_.length} scenarios…" value="${esc(state.q)}"
                 autocomplete="off" aria-label="Search scenarios">
        </label>
        <label class="sort">
          <span class="toolbar-label">Sort</span>
          <select id="sort" aria-label="Sort scenarios">
            ${SORTS.map(([v, label]) => `<option value="${v}" ${v === state.sort ? 'selected' : ''}>${esc(label)}</option>`).join('')}
          </select>
        </label>
      </div>

      <div class="toolbar">
        <span class="toolbar-label" id="difficultyLabel">Difficulty</span>
        <div class="filter-scroll" role="group" aria-labelledby="difficultyLabel">
          <button class="filter" data-level="all">All <b>${list_.length}</b></button>
          ${levels.map(([lv, n]) =>
            `<button class="filter" data-level="${esc(lv)}">${esc(titleise(lv))} <b>${n}</b></button>`).join('')}
        </div>
      </div>
      <p class="resultline" id="resultLine" role="status" aria-live="polite"></p>

      <div id="scenario-grid" class="grid"></div>`;

    const grid = document.querySelector('#scenario-grid');
    const line = document.querySelector('#resultLine');
    const search = document.querySelector('#search');
    const sort = document.querySelector('#sort');

    const syncUrl = () => {
      const next = new URLSearchParams();
      if (state.q.trim()) next.set('q', state.q.trim());
      if (state.level !== 'all') next.set('level', state.level);
      if (state.sort !== 'default') next.set('sort', state.sort);
      const qs = next.toString();
      history.replaceState({}, '', `${location.pathname}${qs ? `?${qs}` : ''}`);
    };

    const draw = () => {
      document.querySelectorAll('.filter').forEach(b =>
        b.classList.toggle('active', b.dataset.level === state.level));
      let shown = list_.slice();
      if (state.level !== 'all') shown = shown.filter(s => s.difficulty === state.level);
      const query = state.q.trim().toLowerCase();
      if (query) {
        shown = shown.filter(s => [s.title, s.summary, s.difficulty, s.id].join(' ').toLowerCase().includes(query));
      }
      if (state.sort === 'title') shown.sort((a, b) => a.title.localeCompare(b.title));
      else if (state.sort === 'difficulty') shown.sort((a, b) => levelRank(a.difficulty) - levelRank(b.difficulty) || a.title.localeCompare(b.title));
      else if (state.sort === 'decisions') shown.sort((a, b) => (b.question_count || 0) - (a.question_count || 0) || a.title.localeCompare(b.title));

      const qs = shown.reduce((a, s) => a + (s.question_count || 0), 0);
      const filtered = state.level !== 'all' || query;
      line.textContent = filtered
        ? `${shown.length} of ${list_.length} scenarios · ${qs} decisions`
        : `${list_.length} scenarios · ${totalQs} design decisions to make`;

      grid.innerHTML = shown.map((s, i) => `
        <a class="card" href="${root}/scenarios/${esc(s.id)}"
           style="--dc:${levelColor(s.difficulty)};animation-delay:${i * 40}ms">
          <span class="meta">${esc(titleise(s.difficulty))} · ${s.question_count} decisions</span>
          <h2>${esc(s.title)}</h2>
          <p>${esc(s.summary)}</p>
          ${progressBadge(s.id)}
          <span class="button light">View requirements →</span>
        </a>`).join('')
        || `<div class="state state-empty" role="status">
              <h2>No scenarios match “${esc(state.q.trim() || 'these filters')}”</h2>
              <p>Try a different search or difficulty.</p>
              <button class="button light" type="button" data-clear-filters>Clear search &amp; filters</button>
            </div>`;

      const clearBtn = grid.querySelector('[data-clear-filters]');
      if (clearBtn) clearBtn.onclick = () => {
        state.q = ''; state.level = 'all'; state.sort = 'default';
        search.value = ''; sort.value = 'default';
        syncUrl(); draw(); search.focus();
      };
    };

    search.oninput = () => { state.q = search.value; syncUrl(); draw(); };
    sort.onchange = () => { state.sort = sort.value; syncUrl(); draw(); };
    document.querySelectorAll('.filter').forEach(b => b.onclick = () => {
      state.level = b.dataset.level; syncUrl(); draw();
    });

    draw();
    focusMainHeading();
  }).catch(e => errorState({
    title: 'We couldn’t load the scenarios',
    lead: 'The scenario list did not come back from the quiz service. Check your connection and try again.',
    message: e.message,
    retry: list,
  }));
}

/* ---------------- detail ---------------- */
const obj = o => Object.entries(o || {})
  .map(([k, v]) => `<b>${esc(titleise(k))}:</b> ${esc(v)}`).join('<br>');

/* item 61 — learning objectives shown before the first decision */
function objectivesHtml(list) {
  const items = (list || []).filter(Boolean);
  if (!items.length) return '';
  return `
      <section class="objectives" aria-labelledby="objectivesTitle">
        <h2 id="objectivesTitle">What you'll learn</h2>
        <ul>${items.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
      </section>`;
}

function detail(id) {
  detailSkeleton('Loading scenario…');
  get(`/scenarios/${id}`).then(s => {
    const d = s.description || {};
    const answered = Object.keys(getDraft(id)).length;
    const progress = progressFor(id);
    app.innerHTML = `
      <a class="back" href="${root}/">← All scenarios</a>
      <section class="hero detail-head">
        <p class="kicker" style="color:${levelColor(s.difficulty)}">${esc(titleise(s.difficulty))} SCENARIO</p>
        <h1>${esc(s.title)}</h1>
        <p class="muted">${esc(d.summary || s.summary || '')}</p>
        ${progress ? `<p class="muted">${progressBadge(id)}</p>` : ''}
      </section>

      ${objectivesHtml(d.objectives)}

      <div class="description">
        <section><h3>Key priorities</h3>
          <ul>${(d.key_priorities || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>Not specified</li>'}</ul></section>
        <section><h3>User stories</h3>
          <ul>${(d.user_stories || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>Not specified</li>'}</ul></section>
        <section><h3>Scale &amp; performance</h3><p>${obj(d.scale_and_performance) || '—'}</p></section>
        <section><h3>Security &amp; compliance</h3><p>${obj(d.security_and_compliance) || '—'}</p></section>
      </div>

      ${answered ? `<div class="hint">↺ You have ${answered} of ${(s.questions || []).length} answers saved on this device.
        <a class="link-btn" href="${root}/scenarios/${esc(id)}/quiz">Resume quiz →</a></div>` : ''}

      <div class="actions">
        <a class="button" href="${root}/scenarios/${esc(id)}/quiz">${answered ? 'Resume quiz' : 'Start quiz'} →</a>
        <a class="button light" href="${root}/">Back</a>
      </div>`;
    focusMainHeading();
  }).catch(e => errorState({
    title: 'We couldn’t load this scenario',
    lead: 'The scenario requirements did not come back from the quiz service. Check your connection and try again.',
    message: e.message,
    retry: () => detail(id),
  }));
}

/* ---------------- quiz (shared by a fresh run and practice) ---------------- */
function renderQuiz(scenario, opts) {
  const { key, practiceIds = null, backHref, backLabel } = opts;
  const all = scenario.questions || [];
  const questions = practiceIds ? all.filter(q => practiceIds.has(q.id)) : all;

  app.innerHTML = `
    <a class="back" href="${esc(backHref)}">← ${esc(backLabel)}</a>
    <section class="hero detail-head">
      <p class="kicker">${practiceIds ? 'PRACTICE' : 'QUIZ'} · ${questions.length} DECISION${questions.length === 1 ? '' : 'S'}${practiceIds ? ' TO RETRY' : ''}</p>
      <h1>${esc(scenario.title)}</h1>
      <p class="muted">${practiceIds
        ? 'Only the decisions you rated Poor or Acceptable. Pick a stronger option this time and read why it wins.'
        : 'Choose one option for each decision, then submit. You get a rating and a justification for every call.'}</p>
    </section>

    ${practiceIds ? '' : objectivesHtml((scenario.description || {}).objectives)}

    <div class="hint" id="resumeHint" hidden>
      <span id="resumeText"></span>
      <button class="link-btn" type="button" id="clearDraft">Start fresh</button>
    </div>

    <p class="kbd-hints"><kbd>A</kbd>–<kbd>${String.fromCharCode(64 + Math.min(4, Math.max(1, ...questions.map(q => (q.options || []).length))))}</kbd> pick an option
      · <kbd>Enter</kbd> submit when every decision is answered</p>

    <form class="quiz-form" id="quiz" novalidate>
      ${questions.map((q, i) => `
        <section class="question" data-index="${i}" style="animation-delay:${i * 55}ms">
          <span class="qnum">DECISION ${String(i + 1).padStart(2, '0')} / ${String(questions.length).padStart(2, '0')}</span>
          <h3 id="prompt-${esc(q.id)}">${esc(q.prompt)}</h3>
          <p class="sr-only" id="keyhint-${esc(q.id)}">Pick one option with the letter keys or the arrow keys.</p>
          <div class="options" role="radiogroup" aria-labelledby="prompt-${esc(q.id)}" aria-describedby="keyhint-${esc(q.id)}">
            ${q.options.map((o, oi) => `
              <label class="option">
                <input type="radio" name="${esc(q.id)}" value="${esc(o.id)}" data-key="${String.fromCharCode(65 + oi)}">
                <span class="opt-key" aria-hidden="true">${String.fromCharCode(65 + oi)}</span>
                <span class="opt-text">${esc(o.label)}</span>
              </label>`).join('')}
          </div>
        </section>`).join('')}
      <div class="actions">
        <button class="button" type="submit" id="submitBtn">Submit answers</button>
        <a class="button light" href="${esc(backHref)}">Back</a>
      </div>
    </form>
    <p class="sr-only" id="quizStatus" role="status" aria-live="polite"></p>`;

  const form = document.querySelector('#quiz');
  const status = document.querySelector('#quizStatus');
  const btn = document.querySelector('#submitBtn');
  const hint = document.querySelector('#resumeHint');
  const sections = [...form.querySelectorAll('.question')];
  const key_ = draftKey(key);

  const collect = () => Object.fromEntries(new FormData(form));
  const answeredCount = () => questions.filter(q => collect()[q.id]).length;
  const allAnswered = () => answeredCount() === questions.length;

  /* ---- restore a saved draft (item 41) ---- */
  const saved = getDraft(key);
  let restored = 0;
  questions.forEach(q => {
    const val = saved[q.id];
    if (!val) return;
    const input = [...form.querySelectorAll(`input[name="${CSS.escape(q.id)}"]`)].find(i => i.value === val);
    if (input) { input.checked = true; restored += 1; }
  });

  const refresh = () => {
    const sel = collect();
    questions.forEach((q, i) => {
      sections[i].classList.toggle('answered', Boolean(sel[q.id]));
      sections[i].querySelectorAll('.option').forEach(label => {
        const input = label.querySelector('input');
        label.classList.toggle('picked', Boolean(input && input.checked));
      });
    });
    return sel;
  };

  const persist = () => {
    const sel = refresh();
    if (Object.keys(sel).length) saveJSON(key_, sel);
    else removeKey(key_);
  };

  if (restored) {
    hint.hidden = false;
    document.querySelector('#resumeText').textContent =
      `↺ Resumed ${restored} saved answer${restored === 1 ? '' : 's'} on this device.`;
    status.textContent = `Resumed ${restored} saved answer${restored === 1 ? '' : 's'}.`;
  }
  document.querySelector('#clearDraft').onclick = () => {
    questions.forEach(q => form.querySelectorAll(`input[name="${CSS.escape(q.id)}"]`).forEach(i => { i.checked = false; }));
    removeKey(key_);
    hint.hidden = true;
    refresh();
    status.textContent = 'Draft cleared.';
  };

  form.addEventListener('change', persist);

  /* ---- keyboard play (item 49) ---- */
  let active = Math.max(0, questions.findIndex(q => !collect()[q.id]));
  if (active < 0 || active >= sections.length) active = 0;
  const markActive = () => sections.forEach((el, i) => el.classList.toggle('active-q', i === active));
  const focusQuestion = i => {
    const input = sections[i]?.querySelector('input[type=radio]');
    if (input) { input.focus({ preventScroll: false }); input.closest('.question').scrollIntoView({ block: 'center', behavior: prefersReducedMotion() ? 'auto' : 'smooth' }); }
  };
  markActive();

  form.addEventListener('focusin', e => {
    const q = e.target.closest('.question');
    if (!q) return;
    active = Number(q.dataset.index);
    markActive();
  });

  const onKey = e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const target = e.target;
    if (target && target.closest && target.closest('button, a')) return;
    const k = e.key.toLowerCase();
    if (/^[a-z]$/.test(k)) {
      const q = questions[active];
      const oi = k.charCodeAt(0) - 97;
      if (!q || oi >= q.options.length) return;
      const section = sections[active];
      const input = [...section.querySelectorAll('input[type=radio]')][oi];
      if (!input) return;
      e.preventDefault();
      input.checked = true;
      persist();
      const label = input.closest('.option').querySelector('.opt-text').textContent;
      const remaining = questions.findIndex((qq, i) => i !== active && !collect()[qq.id]);
      const next = remaining >= 0 ? remaining : (active + 1) % sections.length;
      status.textContent = `Decision ${active + 1}: ${input.dataset.key} — ${label}. ${answeredCount()} of ${questions.length} answered.`;
      active = next; markActive();
      focusQuestion(active);
      return;
    }
    if (e.key === 'Enter') {
      e.preventDefault();
      if (allAnswered()) { form.requestSubmit(); return; }
      const next = questions.findIndex(q => !collect()[q.id]);
      if (next >= 0) { active = next; markActive(); focusQuestion(next); }
    }
  };
  bindKeys(onKey);

  form.onsubmit = async e => {
    e.preventDefault();
    const selections = collect();
    const missing = questions.findIndex(q => !selections[q.id]);
    if (missing >= 0) {
      active = missing; markActive(); focusQuestion(missing);
      status.textContent = `Decision ${missing + 1} is unanswered.`;
      return;
    }
    btn.disabled = true; btn.textContent = 'Scoring…';
    const payload = practiceIds
      ? { selections, question_ids: questions.map(q => q.id) }
      : { selections };
    try {
      const r = await fetch(`${api}/scenarios/${encodeURIComponent(scenario.id)}/submit`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const result = await r.json();
      if (!r.ok) throw Error(result.detail?.[0]?.msg || result.detail || result.message || 'Submit failed');
      removeKey(key_);
      nav(`${root}/result/${result.submission_id}`);
    } catch (err) {
      btn.disabled = false; btn.textContent = 'Submit answers';
      status.textContent = `Submit failed: ${err.message}`;
      toast(`Submit failed: ${err.message}`, 'error');
    }
  };

  refresh();
  focusMainHeading();
}

function quiz(id) {
  detailSkeleton('Loading quiz…');
  get(`/scenarios/${id}`).then(s => {
    renderQuiz(s, {
      key: id,
      backHref: `${root}/scenarios/${id}`,
      backLabel: s.title,
    });
  }).catch(e => errorState({
    title: 'We couldn’t load this quiz',
    lead: 'The quiz questions did not come back from the quiz service. Check your connection and try again.',
    message: e.message,
    retry: () => quiz(id),
  }));
}

/* ---------------- practice missed decisions (item 44) ---------------- */
function practice(submissionId) {
  detailSkeleton('Loading practice set…');
  get(`/submissions/${submissionId}`).then(({ submission, scenario }) => {
    const fb = submission.feedback || {};
    const missed = new Set(
      Object.entries(fb)
        .filter(([, v]) => v.rating === 'Poor' || v.rating === 'Acceptable')
        .map(([qid]) => qid),
    );
    if (!missed.size) {
      app.innerHTML = `
        <a class="back" href="${root}/result/${esc(submissionId)}">← Back to result</a>
        <section class="hero detail-head">
          <p class="kicker">PRACTICE</p>
          <h1>Nothing to retry</h1>
          <p class="muted">Every decision in this run was rated Good or Best. Try another scenario.</p>
        </section>`;
      focusMainHeading();
      return;
    }
    renderQuiz(scenario, {
      key: `practice:${submissionId}`,
      practiceIds: missed,
      backHref: `${root}/result/${submissionId}`,
      backLabel: 'Back to result',
    });
  }).catch(e => errorState({
    title: 'We couldn’t load this practice set',
    lead: 'The submission did not come back from the quiz service. Check your connection and try again.',
    message: e.message,
    retry: () => practice(submissionId),
  }));
}

/* ---------------- result (items 42, 43, 48) ---------------- */
function resultMarkdown({ scenario, submission, entries, percent }) {
  const lines = [];
  lines.push(`# SWE Quiz result — ${scenario.title}`, '');
  lines.push(`- **Scenario:** ${scenario.title} (\`${scenario.id}\`)`);
  lines.push(`- **Difficulty:** ${titleise(scenario.difficulty)}`);
  lines.push(`- **Score:** ${submission.score} / ${submission.max_score ?? '—'} (${percent}%)`);
  lines.push(`- **Decisions:** ${entries.length}`);
  lines.push(`- **Submission id:** \`${submission.id}\``);
  if (submission.created_at) lines.push(`- **Submitted:** ${new Date(submission.created_at * 1000).toISOString()}`);
  lines.push('', '## Review', '');
  entries.forEach(({ v, prompt }, i) => {
    lines.push(`### ${i + 1}. ${prompt} — ${v.rating}`, '');
    lines.push(`- **Your answer:** ${v.selected_option_label}`);
    lines.push(`- **Rating:** ${v.rating}${v.score !== undefined ? ` (${v.score} pts)` : ''}`);
    lines.push(`- **Why:** ${v.justification}`);
    if (v.best_option_label && v.rating !== 'Best') {
      lines.push(`- **Best answer:** ${v.best_option_label}`);
      lines.push(`- **Best answer justification:** ${v.best_justification || '—'}`);
    }
    lines.push('');
  });
  return lines.join('\n');
}

function downloadText(filename, text) {
  const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename; a.rel = 'noopener';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

/* item 63 — on-request "why the other options are weaker" for a graded decision */
function whyOthersHtml(v) {
  const opts = Array.isArray(v.options) ? v.options : [];
  if (!opts.length) return '';
  return `
    <details class="why-others">
      <summary>Why the other options are weaker</summary>
      <ul>
        ${opts.map(o => `
          <li class="${o.is_best ? 'is-best' : ''}${o.is_selected ? ' is-selected' : ''}">
            <b>${esc(o.label)}</b>
            <span class="rating ${ratingClass(o.rating)}">${esc(o.rating)}</span>
            ${o.is_selected ? '<span class="muted">(your pick)</span>' : ''}
            <span class="why-text">${esc(o.justification)}</span>
          </li>`).join('')}
      </ul>
    </details>`;
}

function result(id) {
  detailSkeleton('Loading result…');
  get(`/submissions/${id}`).then(({ submission, scenario }) => {
    const fb = submission.feedback || {};
    const qById = new Map((scenario.questions || []).map(q => [q.id, q]));
    const entries = Object.entries(fb).map(([qid, v]) => ({
      qid, v,
      prompt: qById.get(qid)?.prompt || titleise(qid),
    }));
    const total = entries.length;
    const percent = Math.max(0, Math.round(Number(submission.percent) || 0));
    const good = entries.filter(({ v }) => v.rating === 'Best' || v.rating === 'Good').length;
    const missed = entries.filter(({ v }) => v.rating === 'Poor' || v.rating === 'Acceptable');
    const progress = recordProgress(submission.scenario_id || scenario.id, { id: submission.id, percent });
    // item 69 — local-only analytics: remember which decisions were missed.
    if (window.PlatformAnalytics) window.PlatformAnalytics.recordQuiz(scenario, entries);
    const summary = { scenario, submission, entries, percent };

    app.innerHTML = `
      <a class="back" href="${root}/">← All scenarios</a>
      <section class="hero detail-head">
        <p class="kicker">RESULT · ${esc(titleise(scenario.difficulty))} SCENARIO</p>
        <h1>${esc(scenario.title)}</h1>
      </section>

      <div class="result-wrap">
        <div class="score-card">
          <div class="score">${submission.score}</div>
          <div class="score-ring" style="--p:${percent}" role="img" aria-label="${percent} percent">
            <b>${percent}%</b>
          </div>
          <p>Your architecture decision score<br>
            <b>${good} of ${total}</b> decisions rated Good or Best&nbsp;· max&nbsp;${submission.max_score ?? '—'}&nbsp;pts<br>
            <span class="muted">Best on this device: ${progress.best}% · ${progress.attempts} attempt${progress.attempts === 1 ? '' : 's'}</span></p>
        </div>
        <p class="sr-only" id="resultOutcome" role="status" aria-live="polite"></p>

        <div class="actions">
          ${missed.length ? `<a class="button" href="${root}/practice/${esc(submission.id)}">Practice ${missed.length} missed decision${missed.length === 1 ? '' : 's'} ↻</a>` : ''}
          <button class="button light" type="button" id="exportMd">Download Markdown ⬇</button>
          <button class="button light" type="button" id="printBtn">Print</button>
          <a class="button light" href="${root}/scenarios/${esc(scenario.id)}/quiz">Try again</a>
          <a class="button light" href="${root}/">All scenarios</a>
        </div>

        <div class="review-head"><h2>Review</h2><span class="muted">${total} decisions</span></div>
        <div id="review-list" class="result-wrap">
          ${entries.map(({ v, prompt }, i) => `
            <div class="feedback" id="fb-${i}" role="group" aria-labelledby="fbq-${i}" aria-describedby="fby-${i}" style="animation-delay:${i * 60}ms">
              <strong>
                <span class="muted" aria-hidden="true">${String(i + 1).padStart(2, '0')}</span>
                <span id="fbq-${i}">${esc(prompt)}</span>
                <span class="rating ${ratingClass(v.rating)}">${esc(v.rating)}</span>
                ${v.score !== undefined && v.best_score !== undefined ? `<span class="muted">${v.score}/${v.best_score} pts</span>` : ''}
              </strong>
              <p><b>You chose:</b> ${esc(v.selected_option_label)}</p>
              <p id="fby-${i}"><b>Why:</b> ${esc(v.justification)}</p>
              ${v.best_option_label && v.rating !== 'Best' ? `
                <p class="best-answer"><b>Best answer: ${esc(v.best_option_label)}</b><br>${esc(v.best_justification || '')}</p>` : ''}
              ${whyOthersHtml(v)}
            </div>`).join('')}
        </div>
      </div>`;

    setTimeout(() => {
      const live = document.querySelector('#resultOutcome');
      if (live) live.textContent =
        `Result ready. Score ${submission.score} of ${submission.max_score ?? total * 3}, ${percent} percent. ${good} of ${total} decisions rated Good or Best.`;
    }, 40);

    document.querySelector('#exportMd').onclick = () => {
      downloadText(`swe-quiz-${scenario.id}-${submission.id.slice(0, 8)}.md`, resultMarkdown(summary));
      toast('Result downloaded as Markdown.', 'success');
    };
    document.querySelector('#printBtn').onclick = () => window.print();
    focusMainHeading();
  }).catch(e => errorState({
    title: 'We couldn’t load this result',
    lead: 'The submission did not come back from the quiz service. Check your connection and try again.',
    message: e.message,
    retry: () => result(id),
  }));
}

/* ---------------- router ---------------- */
function render() {
  bindKeys(null);
  const r = route();
  if (r.page === 'detail') detail(r.id);
  else if (r.page === 'quiz') quiz(r.id);
  else if (r.page === 'practice') practice(r.id);
  else if (r.page === 'result') result(r.id);
  else list();
}

document.addEventListener('click', e => {
  const a = e.target.closest('a');
  // in-page anchors (the skip link) must scroll/focus, not re-route
  if (a && !a.hash && !a.classList.contains('skip-link') && a.href.startsWith(location.origin + root) && !a.target) {
    e.preventDefault();
    nav(new URL(a.href).pathname);
  }
});

render();
