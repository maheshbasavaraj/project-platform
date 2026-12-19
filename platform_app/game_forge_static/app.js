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

const showResult = data => {
  result.hidden = false;
  result.textContent = typeof data === 'string' ? data : JSON.stringify(data, null, 2);
  result.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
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
  if (!ok && text === promptEdit.value) { promptEdit.focus(); promptEdit.select(); }
  setTimeout(() => { btn.textContent = label; }, 1400);
};

$('#copyPrompt').onclick = e => copyText(promptEdit.value, e.currentTarget);
$('#resetPrompt').onclick = () => {
  promptEdit.value = promptOriginal;
  updatePromptMeta();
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
  } catch (e) {
    showResult({ error: e.message });
  } finally {
    busy(btn, false);
  }
};

/* -------------------------------------------------------- generation jobs */
let jobTimer = null;
let activeJob = null;

const setJob = job => {
  jobPanel.hidden = false;
  $('#jobStep').textContent = job.step || job.status;
  const pct = Math.max(0, Math.min(100, Number(job.progress) || 0));
  $('#jobPct').textContent = pct + '%';
  $('#jobBar').style.width = pct + '%';
  $('#cancelJob').hidden = !job.cancellable;
  jobPanel.dataset.status = job.status;
  const play = $('#jobPlay');
  const url = job.result && job.result.game && job.result.game.play_url;
  if (job.status === 'done' && url) {
    play.href = url.startsWith('/game-forge/') ? url : API + url;
    play.hidden = false;
  } else play.hidden = true;
};

const stopPolling = () => { if (jobTimer) clearTimeout(jobTimer); jobTimer = null; };

const pollJob = async (jobId, submitBtn) => {
  stopPolling();
  try {
    const job = await api('/api/jobs/' + encodeURIComponent(jobId));
    setJob(job);
    if (job.status === 'done') {
      showResult(job.result);
      busy(submitBtn, false);
      fetchGames();
      refreshOllama();
      activeJob = null;
      return;
    }
    if (job.status === 'error' || job.status === 'cancelled') {
      showResult({ status: job.status, error: job.error, topic: job.topic });
      busy(submitBtn, false);
      refreshOllama();
      activeJob = null;
      return;
    }
    jobTimer = setTimeout(() => pollJob(jobId, submitBtn), 600);
  } catch (err) {
    stopPolling();
    busy(submitBtn, false);
    showResult({ error: err.message });
  }
};

$('#cancelJob').onclick = async () => {
  if (!activeJob) return;
  const btn = $('#cancelJob');
  btn.disabled = true;
  try {
    const job = await api(`/api/jobs/${encodeURIComponent(activeJob)}/cancel`, { method: 'POST' });
    setJob(job);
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
  setJob({ status: 'queued', step: 'Queuing generation job…', progress: 0, cancellable: false });
  try {
    const started = await api('/api/generate', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(payload()) });
    activeJob = started.job_id;
    setJob(started.job || started);
    pollJob(started.job_id, btn);
  } catch (err) {
    jobPanel.hidden = true;
    showResult({ error: err.message });
    busy(btn, false);
    refreshOllama();
  }
};

/* ------------------------------------------------------- Ollama + models */
const setText = (sel, value) => { const el = $(sel); if (el) el.textContent = value; };

function renderOllama(d) {
  const badge = $('#ollamaBadge');
  const picker = $('#modelPicker');
  const models = Array.isArray(d.models) ? d.models : [];
  const def = d.default_model || '';
  badge.dataset.state = d.reachable ? 'online' : 'offline';
  badge.textContent = d.reachable
    ? `Ollama online · ${models.length} model${models.length === 1 ? '' : 's'}`
    : 'Ollama offline — setup needed';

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
          `<a class="sample-chip" href="${API}${esc(g.play_url || g.url)}">${esc(pretty(g.name))} ↗</a>`).join('')}</div>`
      : '';
  }
}

async function refreshOllama() {
  try {
    renderOllama(await api('/api/ollama/status'));
  } catch {
    renderOllama({ reachable: false, models: [], setup: {}, samples: [] });
  }
}

document.querySelectorAll('[data-copy]').forEach(btn => {
  btn.onclick = () => {
    const src = $(btn.dataset.copy);
    if (src) copyText(src.textContent.trim(), btn);
  };
});

/* ---------------------------------------------------------- saved games */
const state = { limit: 24, items: [], total: 0, q: '', sort: 'newest' };
let loadingGames = false;

function gameCard(g, i) {
  const name = pretty(g.name || g.title);
  const href = API + (g.play_url || g.url || '#');
  return `<article class="card" style="animation-delay:${i * 45}ms">
    <div class="sprites" aria-hidden="true"><i></i><i></i><i></i></div>
    <a class="card-link" href="${esc(href)}">
      <b>Play now ↗</b>
      <h2>${esc(name)}</h2>
      <p>${g.topic ? esc('Topic: ' + g.topic) : 'Saved through the Game Forge MCP pipeline.'}</p>
      ${g.bytes != null ? `<span class="bytes">${esc(kb(g.bytes))}</span>` : ''}
    </a>
    <button type="button" class="card-del" data-id="${esc(g.id)}" data-name="${esc(name)}"
      aria-label="Delete ${esc(name)}">Delete</button>
  </article>`;
}

function renderGames() {
  const cnt = $('#gameCount');
  const shown = state.items.length;
  if (cnt) {
    cnt.textContent = state.total + (state.total === 1 ? ' game' : ' games')
      + (state.total > shown ? ` · showing ${shown}` : '');
  }
  games.innerHTML = state.items.length
    ? state.items.map(gameCard).join('')
    : `<p class="loading">${state.q ? `No games match “${esc(state.q)}”.` : 'No games are available yet — forge the first one above.'}</p>`;
  const more = $('#loadMore');
  if (more) more.hidden = state.items.length >= state.total;
}

async function fetchGames({ append = false } = {}) {
  if (loadingGames) return;
  loadingGames = true;
  const offset = append ? state.items.length : 0;
  const params = new URLSearchParams({
    limit: String(state.limit), offset: String(offset), sort: state.sort,
  });
  if (state.q) params.set('q', state.q);
  try {
    const d = await api('/api/games?' + params.toString());
    const page = d.games || [];
    state.items = append ? state.items.concat(page) : page;
    state.total = d.total ?? state.items.length;
    renderGames();
  } catch {
    if (!append) {
      state.items = []; state.total = 0;
      games.innerHTML = '<p class="loading">Games could not be loaded.</p>';
    }
  } finally {
    loadingGames = false;
  }
}

games.addEventListener('click', async e => {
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
  } catch (err) {
    btn.disabled = false;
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
fetch(API + '/api/mcp/tools')
  .then(r => r.json())
  .then(d => {
    const tools = d.tools || d;
    const list = Array.isArray(tools) ? tools : Object.keys(tools || {});
    if (!list.length) return;
    $('#toolRow').innerHTML = list.map((t, i) => {
      const name = typeof t === 'string' ? t : (t.name || '');
      return `<span class="tool-chip" style="animation-delay:${i * 60}ms">${esc(name)}()</span>`;
    }).join('');
  })
  .catch(() => {
    $('#toolRow').innerHTML =
      ['build_game_prompt', 'save_game', 'review_checklist', 'list_games']
        .map((n, i) => `<span class="tool-chip" style="animation-delay:${i * 60}ms">${n}()</span>`).join('');
  });

refreshOllama();
fetchGames();
