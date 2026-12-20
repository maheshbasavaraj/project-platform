/* Game Forge front-end */
const $ = (s, r = document) => r.querySelector(s);
const API = '/game-forge';
const games = $('#games');
const form = $('#forge-form');
const result = $('#result');
const promptEdit = $('#promptEdit');
const previewPanel = $('#previewPanel');
const jobPanel = $('#jobPanel');

const esc = v => String(v ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// pretty size, so a 16574-byte game reads as "16.2 KB"
const kb = n => (n == null ? '' : n >= 1024 ? (n / 1024).toFixed(1) + ' KB' : n + ' B');
const pretty = n => String(n ?? '').replace(/\.html$/i, '').replace(/[-_]/g, ' ');

const JSON_HEADERS = { 'Content-Type': 'application/json' };

// item 27 — JS-driven motion (smooth scroll) respects the user's reduced-motion setting
const reducedMotion = () => typeof window.matchMedia === 'function'
  && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* Polite live-region announcement. Repeating the same sentence clears first so it is re-read;
   a newer message cancels the pending repeat so an older line can never land on top of it. */
const sayTimers = new WeakMap();
function say(sel, message) {
  const node = typeof sel === 'string' ? $(sel) : sel;
  if (!node) return;
  const pending = sayTimers.get(node);
  if (pending) { clearTimeout(pending); sayTimers.delete(node); }
  if (node.textContent === message) {
    node.textContent = '';
    sayTimers.set(node, setTimeout(() => { node.textContent = message; sayTimers.delete(node); }, 60));
  } else {
    node.textContent = message;
  }
}
const status = msg => say('#srStatus', msg);
// item 19 — shared toast for API errors, saves and deletes (the live region above stays as the SR log)
const toast = (message, type = 'info') => (window.PlatformToast ? window.PlatformToast.show(message, { type }) : null);

async function api(path, opts = {}) {
  const r = await fetch(API + path, opts);
  let d = {};
  try { d = await r.json(); } catch { /* empty body */ }
  if (!r.ok) {
    const detail = d.detail ?? d.message;
    throw Error(typeof detail === 'string' && detail ? detail : `Request failed (${r.status})`);
  }
  return d;
}

const showResult = (data, { announceError = true } = {}) => {
  result.hidden = false;
  const isError = !!data && typeof data === 'object' && !Array.isArray(data)
    && 'error' in data && Object.keys(data).length === 1;
  result.classList.toggle('is-error', isError);
  result.textContent = typeof data === 'string' ? data : JSON.stringify(data, null, 2);
  if (isError && announceError) { status(`Error: ${data.error}`); toast(data.error, 'error'); }
  result.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'nearest' });
};

const busy = (btn, on) => {
  btn.disabled = on;
  btn.classList.toggle('busy', on);
  // innerHTML so the spinner <span> survives the round-trip
  if (on) btn.dataset.label = btn.dataset.label || btn.innerHTML;
  else if (btn.dataset.label) btn.innerHTML = btn.dataset.label;
};

const payload = () => {
  const f = new FormData(form);
  const body = {
    topic: f.get('topic'),
    audience: f.get('audience'),
    session_minutes: Number(f.get('session_minutes')),
    checklist: f.get('checklist') === 'on',
  };
  const model = f.get('model');
  if (model) body.model = String(model);
  const override = promptOverride();
  if (override) body.prompt_override = override;
  return body;
};

/* keep the number input and the slider in sync */
const mins = $('[name=session_minutes]');
const slider = $('#mins');
if (mins && slider) {
  slider.addEventListener('input', () => { mins.value = slider.value; });
  mins.addEventListener('input', () => { slider.value = mins.value; });
}

/* ---------------------------------------------------------- prompt preview */
let promptOriginal = '';

const promptOverride = () => {
  const value = promptEdit.value.trim();
  if (!value || value === promptOriginal.trim()) return null;
  return value;
};

const updatePromptMeta = () => {
  const chars = promptEdit.value.length;
  $('#promptChars').textContent = `${chars.toLocaleString()} chars`;
  $('#resetPrompt').hidden = !promptEdit.value || promptEdit.value === promptOriginal;
};

promptEdit.addEventListener('input', updatePromptMeta);

const copyText = async (text, btn) => {
  const label = btn.dataset.label || btn.textContent;
  btn.dataset.label = label;
  let ok = false;
  try {
    if (navigator.clipboard) { await navigator.clipboard.writeText(text); ok = true; }
  } catch { ok = false; }
  if (!ok) {
    // fallback for browsers/contexts without clipboard permission
    const tmp = document.createElement('textarea');
    tmp.value = text;
    tmp.setAttribute('readonly', '');
    tmp.style.position = 'fixed';
    tmp.style.opacity = '0';
    document.body.appendChild(tmp);
    tmp.select();
    try { ok = document.execCommand('copy'); } catch { ok = false; }
    tmp.remove();
  }
  btn.textContent = ok ? 'Copied ✓' : 'Press Ctrl+C';
  status(ok ? 'Copied to clipboard.' : 'Copy failed — press Ctrl+C to copy the selected text.');
  toast(ok ? 'Copied to clipboard.' : 'Copy failed — press Ctrl+C to copy the selected text.', ok ? 'success' : 'error');
  if (!ok && text === promptEdit.value) { promptEdit.focus(); promptEdit.select(); }
  setTimeout(() => { btn.textContent = label; }, 1400);
};

$('#copyPrompt').onclick = e => copyText(promptEdit.value, e.currentTarget);
$('#resetPrompt').onclick = () => {
  promptEdit.value = promptOriginal;
  updatePromptMeta();
  status('Prompt edits reset to the generated prompt.');
};

$('#preview').onclick = async () => {
  const btn = $('#preview');
  busy(btn, true);
  try {
    const d = await api('/api/prompt', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(payload()) });
    promptOriginal = typeof d.prompt === 'string' ? d.prompt : JSON.stringify(d.prompt ?? '');
    promptEdit.value = promptOriginal;
    previewPanel.hidden = false;
    updatePromptMeta();
    showResult(d);
    promptEdit.focus();
    status('Prompt preview ready. Edit it before generating if you like.');
  } catch (e) {
    showResult({ error: e.message });
  } finally {
    busy(btn, false);
  }
};

/* -------------------------------------------------------- generation jobs */
let jobTimer = null;
let activeJob = null;
let activeSubmitBtn = null;
let lastJob = null;
let lastJobAnnouncement = '';

const stopPolling = () => { if (jobTimer) clearTimeout(jobTimer); jobTimer = null; };

const announceJob = (job, pct) => {
  const key = `${job.status}|${job.step || ''}`;
  if (key === lastJobAnnouncement) return;
  lastJobAnnouncement = key;
  if (job.status === 'done') say('#jobAnnounce', 'Generation complete. The play link is ready.');
  else if (job.status === 'error') say('#jobAnnounce', `Generation failed. ${job.error || 'See the details below.'}`);
  else if (job.status === 'cancelled') say('#jobAnnounce', 'Generation cancelled.');
  else if (job.status === 'poll-error') say('#jobAnnounce', 'Lost contact with the forge while checking the job. Press Retry to reconnect.');
  else if (job.step) say('#jobAnnounce', `Generation ${job.status === 'queued' ? 'queued' : 'in progress'}: ${job.step} (${pct}%)`);
};

const setJob = job => {
  if (job.status !== 'poll-error') lastJob = { ...job };
  jobPanel.hidden = false;
  const step = job.step || job.status || '';
  $('#jobStep').textContent = step;
  const pct = Math.max(0, Math.min(100, Math.round(Number(job.progress) || 0)));
  $('#jobPct').textContent = pct + '%';
  $('#jobBar').style.width = pct + '%';
  const track = $('#jobTrack');
  if (track) {
    track.setAttribute('aria-valuenow', String(pct));
    track.setAttribute('aria-valuetext', `${step} ${pct}%`.trim());
  }
  const failed = job.status === 'error' || job.status === 'poll-error';
  const errBox = $('#jobError');
  if (errBox) {
    errBox.hidden = !failed;
    errBox.textContent = failed ? (job.error || 'The generation job failed. Try again.') : '';
  }
  const retry = $('#jobRetry');
  if (retry) retry.hidden = !failed;
  const cancel = $('#cancelJob');
  cancel.hidden = !job.cancellable || job.status === 'poll-error' || failed;
  jobPanel.dataset.status = job.status === 'poll-error' ? 'error' : job.status;
  const play = $('#jobPlay');
  const url = job.result && job.result.game && job.result.game.play_url;
  if (job.status === 'done' && url) {
    play.href = url.startsWith('/game-forge/') ? url : API + url;
    play.hidden = false;
  } else play.hidden = true;
  announceJob(job, pct);
};

const pollJob = async (jobId, submitBtn) => {
  stopPolling();
  activeJob = jobId;
  activeSubmitBtn = submitBtn;
  try {
    const job = await api('/api/jobs/' + encodeURIComponent(jobId));
    setJob(job);
    if (job.status === 'done') {
      showResult(job.result);
      busy(submitBtn, false);
      fetchGames();
      refreshOllama();
      activeJob = null;
      activeSubmitBtn = null;
      return;
    }
    if (job.status === 'error' || job.status === 'cancelled') {
      showResult({ status: job.status, error: job.error, topic: job.topic }, { announceError: false });
      busy(submitBtn, false);
      refreshOllama();
      activeJob = null;
      activeSubmitBtn = null;
      return;
    }
    jobTimer = setTimeout(() => pollJob(jobId, submitBtn), 600);
  } catch (err) {
    // keep activeJob so the Retry button can resume polling the same job
    stopPolling();
    busy(submitBtn, false);
    jobPanel.hidden = false;
    setJob({
      ...(lastJob || { status: 'running', progress: 0 }),
      status: 'poll-error',
      step: 'Connection lost while checking the job',
      cancellable: false,
      error: err.message,
    });
  }
};

$('#jobRetry').onclick = () => {
  if (activeJob && activeSubmitBtn) {
    const submitBtn = activeSubmitBtn;
    busy(submitBtn, true);
    setJob({ ...(lastJob || {}), status: 'running', step: 'Reconnecting to the job…', progress: (lastJob && lastJob.progress) || 0, cancellable: true });
    lastJobAnnouncement = '';
    pollJob(activeJob, submitBtn);
    return;
  }
  // the job itself failed — start a fresh generation from the current form
  form.requestSubmit();
};

$('#cancelJob').onclick = async () => {
  if (!activeJob) return;
  const btn = $('#cancelJob');
  btn.disabled = true;
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(activeJob)}/cancel`, { method: 'POST' });
    setJob(job);
    if (job.status === 'cancelled' || job.status === 'done' || job.status === 'error') {
      // terminal state — stop the timer so no stray poll can overwrite the result
      stopPolling();
      if (activeSubmitBtn) busy(activeSubmitBtn, false);
      activeJob = null;
      activeSubmitBtn = null;
    }
  } catch (err) {
    showResult({ error: err.message });
  } finally {
    btn.disabled = false;
  }
};

form.onsubmit = async e => {
  e.preventDefault();
  const btn = form.querySelector('button[type=submit]');
  busy(btn, true);
  lastJobAnnouncement = '';
  activeSubmitBtn = btn;
  setJob({ status: 'queued', step: 'Queuing generation job…', progress: 0, cancellable: false });
  try {
    const started = await api('/api/generate', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(payload()) });
    activeJob = started.job_id;
    setJob(started.job || started);
    pollJob(started.job_id, btn);
  } catch (err) {
    jobPanel.hidden = true;
    activeJob = null;
    showResult({ error: err.message });
    busy(btn, false);
    refreshOllama();
  }
};

/* ------------------------------------------------------- Ollama + models */
const setText = (sel, value) => { const el = $(sel); if (el) el.textContent = value; };

/* item 14 — the status pill shows a skeleton until the first answer arrives */
function setBadge(state, text, { loading = false } = {}) {
  const badge = $('#ollamaBadge');
  const label = $('#ollamaText');
  badge.dataset.state = state;
  if (label) {
    label.textContent = text;
    label.classList.toggle('sr-only', loading);
  }
  const skel = $('#ollamaBadge .sk-badge');
  if (skel) skel.hidden = !loading;
  const retry = $('#ollamaRetry');
  if (retry) retry.hidden = state !== 'error';
}

function renderOllama(d) {
  const picker = $('#modelPicker');
  const models = Array.isArray(d.models) ? d.models : [];
  const def = d.default_model || '';
  setBadge(
    d.reachable ? 'online' : 'offline',
    d.reachable
      ? (models.length
        ? `Ollama online · ${models.length} model${models.length === 1 ? '' : 's'}`
        : 'Ollama online · no models installed')
      : 'Ollama offline — setup needed',
  );

  const options = models.slice();
  if (def && !options.includes(def)) options.unshift(def);
  const picked = picker.dataset.picked || def;
  picker.innerHTML = options.length
    ? options.map(m => `<option value="${esc(m)}"${m === picked ? ' selected' : ''}>${esc(m)}${m === def ? ' (default)' : ''}</option>`).join('')
    : '<option value="">No models installed</option>';
  picker.disabled = !options.length;
  picker.onchange = () => { picker.dataset.picked = picker.value; };

  const card = $('#setupCard');
  card.hidden = !!d.reachable;
  if (!d.reachable) {
    const s = d.setup || {};
    setText('#setupInstall', s.install || 'winget install Ollama.Ollama');
    setText('#setupServe', s.serve || 'ollama serve');
    setText('#setupPull', s.pull || 'ollama pull gemma4:12b');
    const link = $('#setupDownload');
    if (link && s.download) link.href = s.download;
    const samples = d.samples || [];
    $('#setupSamples').innerHTML = samples.length
      ? `<h3>Or play a bundled sample now</h3><div class="sample-list">${samples.map(g =>
          `<a class="sample-chip" href="${API}${esc(g.play_url || g.url)}">${esc(pretty(g.name))} <span aria-hidden="true">↗</span></a>`).join('')}</div>`
      : '';
  }
}

function renderOllamaError(message) {
  setBadge('error', 'Ollama status unavailable');
  const picker = $('#modelPicker');
  picker.innerHTML = '<option value="">Models unavailable</option>';
  picker.disabled = true;
  $('#setupCard').hidden = true;
  say('#srStatus', `Couldn’t check the Ollama status${message ? `: ${message}` : ''}. Press Retry to try again.`);
}

async function refreshOllama() {
  setBadge('checking', 'Checking Ollama status…', { loading: true });
  try {
    renderOllama(await api('/api/ollama/status'));
  } catch (err) {
    renderOllamaError(err.message);
  }
}

$('#ollamaRetry').onclick = () => { refreshOllama(); };

document.querySelectorAll('[data-copy]').forEach(btn => {
  btn.onclick = () => {
    const src = $(btn.dataset.copy);
    if (src) copyText(src.textContent.trim(), btn);
  };
});

/* ---------------------------------------------------------- saved games */
const state = { limit: 24, items: [], total: 0, q: '', sort: 'newest' };
let loadingGames = false;

const skeletonCard = () => `<article class="card card-skeleton" aria-hidden="true">
    <span class="sk sk-tag"></span><span class="sk sk-title"></span>
    <span class="sk sk-line"></span><span class="sk sk-line short"></span>
  </article>`;

function renderSkeletons(count = 6) {
  games.setAttribute('aria-busy', 'true');
  games.innerHTML = Array.from({ length: count }, skeletonCard).join('');
  const cnt = $('#gameCount');
  if (cnt) cnt.textContent = '';
  const more = $('#loadMore');
  if (more) more.hidden = true;
  say('#gamesStatus', 'Loading saved games…');
}

function stateBox({ title, body, actions = '', error = false }) {
  return `<div class="state-box${error ? ' state-error' : ''}"${error ? ' role="alert"' : ''}>
    <p class="state-emoji" aria-hidden="true">${error ? '⚠️' : '🕹️'}</p>
    <h3>${title}</h3>
    <p>${body}</p>
    <div class="state-actions">${actions}</div>
  </div>`;
}

function renderGamesEmpty() {
  if (state.q) {
    games.innerHTML = stateBox({
      title: 'No games match your search',
      body: `Nothing matches “${esc(state.q)}”. Try a shorter word, or clear the search box.`,
      actions: '<button type="button" class="button light" id="gamesClearSearch">Clear search</button>',
    });
  } else {
    games.innerHTML = stateBox({
      title: 'No saved games yet',
      body: 'Forge the first one: pick a topic above, preview the prompt, then press Generate game. Saved games show up here.',
      actions: '<a class="button" href="#forge-form">Forge a game</a>',
    });
  }
}

function renderGamesError(message) {
  games.setAttribute('aria-busy', 'false');
  const cnt = $('#gameCount');
  if (cnt) cnt.textContent = '';
  const more = $('#loadMore');
  if (more) more.hidden = true;
  games.innerHTML = stateBox({
    title: 'Saved games couldn’t be loaded',
    body: `${esc(message || 'The forge didn’t answer.')} Check that the server is running, then try again.`,
    actions: '<button type="button" class="button" id="gamesRetry">Retry</button>',
    error: true,
  });
}

function gameCard(g, i) {
  const name = pretty(g.name || g.title);
  const href = API + (g.play_url || g.url || '#');
  return `<article class="card" style="animation-delay:${i * 45}ms">
    <div class="sprites" aria-hidden="true"><i></i><i></i><i></i></div>
    <a class="card-link" href="${esc(href)}">
      <b>Play now <span aria-hidden="true">↗</span></b>
      <h2>${esc(name)}</h2>
      <p>${g.topic ? esc('Topic: ' + g.topic) : 'Saved through the Game Forge MCP pipeline.'}</p>
      ${g.bytes != null ? `<span class="bytes">${esc(kb(g.bytes))}</span>` : ''}
    </a>
    <button type="button" class="card-del" data-id="${esc(g.id)}" data-name="${esc(name)}"
      aria-label="Delete ${esc(name)}">Delete</button>
  </article>`;
}

function renderGames() {
  games.setAttribute('aria-busy', 'false');
  const cnt = $('#gameCount');
  const shown = state.items.length;
  if (cnt) {
    cnt.textContent = state.total + (state.total === 1 ? ' game' : ' games')
      + (state.total > shown ? ` · showing ${shown}` : '');
  }
  const more = $('#loadMore');
  if (!shown) {
    renderGamesEmpty();
    if (more) more.hidden = true;
    say('#gamesStatus', state.q ? `No games match ${state.q}.` : 'No saved games yet. Forge the first one above.');
    return;
  }
  games.innerHTML = state.items.map(gameCard).join('');
  if (more) {
    more.hidden = shown >= state.total;
    more.disabled = false;
    more.textContent = 'Load more games';
  }
  say('#gamesStatus', state.total > shown ? `Showing ${shown} of ${state.total} games.` : `Showing ${state.total} game${state.total === 1 ? '' : 's'}.`);
}

async function fetchGames({ append = false } = {}) {
  if (loadingGames) return;
  loadingGames = true;
  const offset = append ? state.items.length : 0;
  const params = new URLSearchParams({
    limit: String(state.limit), offset: String(offset), sort: state.sort,
  });
  if (state.q) params.set('q', state.q);
  const more = $('#loadMore');
  if (append) {
    if (more) { more.disabled = true; more.textContent = 'Loading more…'; }
    games.setAttribute('aria-busy', 'true');
  } else {
    renderSkeletons();
  }
  try {
    const d = await api('/api/games?' + params.toString());
    const page = d.games || [];
    state.items = append ? state.items.concat(page) : page;
    state.total = d.total ?? state.items.length;
    renderGames();
  } catch (err) {
    if (append) {
      games.setAttribute('aria-busy', 'false');
      if (more) { more.hidden = false; more.disabled = false; more.textContent = 'Retry loading more'; }
      say('#gamesStatus', 'Couldn’t load more games. Use “Retry loading more” to try again.');
    } else {
      state.items = []; state.total = 0;
      renderGamesError(err.message);
    }
  } finally {
    loadingGames = false;
    games.setAttribute('aria-busy', 'false');
  }
}

const focusGamesHeading = () => { const h = $('#gamesTitle'); if (h) h.focus(); };

games.addEventListener('click', async e => {
  if (e.target.closest('#gamesRetry')) { fetchGames(); return; }
  if (e.target.closest('#gamesClearSearch')) {
    state.q = '';
    const search = $('#gameSearch');
    if (search) { search.value = ''; search.focus(); }
    fetchGames();
    return;
  }
  const btn = e.target.closest('.card-del');
  if (!btn) return;
  e.preventDefault();
  const name = btn.dataset.name || 'this game';
  if (!window.confirm(`Delete “${name}”? This removes the saved game file from the forge.`)) return;
  btn.disabled = true;
  try {
    await api('/api/games/' + encodeURIComponent(btn.dataset.id), { method: 'DELETE' });
    state.items = state.items.filter(g => g.id !== btn.dataset.id);
    state.total = Math.max(0, state.total - 1);
    await fetchGames();
    say('#gamesStatus', `Deleted “${name}”. ${state.total} saved game${state.total === 1 ? '' : 's'} left.`);
    toast(`Deleted “${name}”.`, 'success');
    focusGamesHeading();
  } catch (err) {
    btn.disabled = false;
    toast(err.message, 'error');
    showResult({ error: err.message });
  }
});

$('#loadMore').onclick = () => fetchGames({ append: true });

let searchTimer = null;
$('#gameSearch').addEventListener('input', e => {
  const value = e.target.value.trim();
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.q = value; fetchGames(); }, 220);
});
$('#gameSort').addEventListener('change', e => { state.sort = e.target.value; fetchGames(); });

/* ----------------------------------------------------------- MCP tool chips */
const toolRow = $('#toolRow');
const TOOL_FALLBACK = ['build_game_prompt', 'save_game', 'review_checklist', 'list_games'];
const toolChip = (name, i) => `<span class="tool-chip" style="animation-delay:${i * 60}ms">${esc(name)}()</span>`;

function renderToolFallback() {
  toolRow.innerHTML = TOOL_FALLBACK.map(toolChip).join('')
    + '<button type="button" class="tool-chip tool-retry" id="toolsRetry">Retry</button>';
  toolRow.setAttribute('aria-busy', 'false');
  say('#toolStatus', 'MCP tool list unavailable — showing the documented tools. Press Retry to try again.');
}

function loadTools() {
  toolRow.setAttribute('aria-busy', 'true');
  fetch(API + '/api/mcp/tools')
    .then(r => r.json())
    .then(d => {
      const tools = d.tools || d;
      const list = Array.isArray(tools) ? tools : Object.keys(tools || {});
      if (!list.length) {
        toolRow.innerHTML = '';
        toolRow.setAttribute('aria-busy', 'false');
        say('#toolStatus', 'The MCP endpoint reported no tools.');
        return;
      }
      const names = list.map(t => (typeof t === 'string' ? t : (t.name || ''))).filter(Boolean);
      toolRow.innerHTML = names.map(toolChip).join('');
      toolRow.setAttribute('aria-busy', 'false');
      say('#toolStatus', `MCP tools loaded: ${names.join(', ')}.`);
    })
    .catch(() => renderToolFallback());
}

toolRow.addEventListener('click', e => {
  if (e.target.closest('#toolsRetry')) loadTools();
});

/* ------------------------------------------------------- focus management */
/* item 29 — an in-page navigation or deep link moves focus to its target (or the h1). */
function focusRouteTarget() {
  const id = decodeURIComponent((window.location.hash || '').slice(1));
  const target = (id && document.getElementById(id)) || document.getElementById('pageTitle');
  if (!target) return;
  if (!target.matches('a,button,input,select,textarea,[tabindex]')) target.setAttribute('tabindex', '-1');
  target.focus();
}

window.addEventListener('hashchange', focusRouteTarget);
window.addEventListener('popstate', focusRouteTarget);
if (window.location.hash) focusRouteTarget();

loadTools();
refreshOllama();
fetchGames();
