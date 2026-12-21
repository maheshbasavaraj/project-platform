/* Teacher-facing "Toughest decisions" panel (backlog item 69).
   Reads the local-only analytics store via window.PlatformAnalytics. */
(function () {
  const api = window.PlatformAnalytics;
  const body = document.getElementById('toughBody');
  const empty = document.getElementById('toughEmpty');
  const totalsEl = document.getElementById('toughTotals');
  const moduleSel = document.getElementById('toughModule');
  const resetBtn = document.getElementById('toughReset');
  if (!api || !body) return;

  const MODULE_LABEL = { quiz: 'SWE Quiz', dsds: 'DSDS' };

  function cell(text, cls) {
    const td = document.createElement('td');
    if (cls) td.className = cls;
    td.textContent = text;
    return td;
  }

  function render() {
    const module = moduleSel.value || null;
    const rows = api.toughest({ limit: 50, module, minAttempts: 1 });
    const totals = api.totals();
    totalsEl.textContent =
      `Local store: ${totals.decisions} decision${totals.decisions === 1 ? '' : 's'} tracked · ` +
      `${totals.attempts} attempt${totals.attempts === 1 ? '' : 's'} · ${totals.misses} miss${totals.misses === 1 ? '' : 'es'}`;
    body.textContent = '';
    rows.forEach((row, i) => {
      const tr = document.createElement('tr');
      tr.appendChild(cell(String(i + 1)));
      tr.appendChild(cell(MODULE_LABEL[row.module] || row.module));
      tr.appendChild(cell(row.scenarioTitle || row.scenarioId));
      tr.appendChild(cell(row.prompt || row.decisionId));
      tr.appendChild(cell(`${row.misses}/${row.attempts}`));
      const rate = document.createElement('td');
      rate.className = 'rate';
      const bar = document.createElement('span');
      bar.className = 'bar';
      bar.setAttribute('aria-hidden', 'true');
      const fill = document.createElement('i');
      fill.style.width = `${Math.max(0, Math.min(100, Number(row.missRate) || 0))}%`;
      bar.appendChild(fill);
      rate.appendChild(bar);
      rate.appendChild(document.createTextNode(`${row.missRate}%`));
      tr.appendChild(rate);
      tr.appendChild(cell(String(row.lastRating ?? '—')));
      body.appendChild(tr);
    });
    empty.hidden = rows.length > 0;
  }

  moduleSel.addEventListener('change', render);
  resetBtn.addEventListener('click', () => {
    if (!window.confirm('Clear all local analytics on this device? This cannot be undone.')) return;
    api.reset();
    render();
  });
  render();
})();
