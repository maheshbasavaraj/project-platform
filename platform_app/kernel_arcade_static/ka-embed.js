/* KERNEL ARCADE — bridge between the game floor (this page) and the React cabinet (parent window).
   - applies the cabinet's theme
   - when embedded (?embed=1) auto-starts the requested mission, reports the graded result upward,
     and sends "exit" instead of showing the old home screen. */
(function () {
  const q = new URLSearchParams(location.search);
  const root = document.documentElement;
  const safe = f => { try { return f(); } catch (e) { return null; } };
  root.dataset.theme = q.get('theme') || safe(() => localStorage.getItem('ka-theme')) || 'dark';
  window.addEventListener('message', e => {
    if (e.origin !== location.origin) return;
    const d = e.data || {};
    if (d.type === 'ka:theme') root.dataset.theme = d.theme;
  });
  if (!q.get('embed')) return;

  document.body.classList.add('embed');
  const up = msg => parent.postMessage(msg, location.origin);

  // report every graded round (the server's /api/submit response is the single source of truth)
  const realFetch = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const res = await realFetch(...args);
    try {
      if (String(args[0]).includes('/api/submit') && res.ok) {
        res.clone().json().then(r => up({ type: 'ka:result', result: {
          mode: r.mode, algorithm: r.algorithm, level: r.level || 1,
          score: r.score, correct: r.correct, total: r.total, elapsed: r.elapsed,
          hints: typeof hintsUsedThisRun !== 'undefined' ? hintsUsedThisRun : 0
        } }));
      }
    } catch (e) { /* ignore */ }
    return res;
  };

  window.goHome = () => up({ type: 'ka:exit' });

  // auto-start the mission chosen in the cabinet
  const mode = q.get('mode');
  if (mode) {
    const form = document.getElementById('player-form');
    form.querySelector('[name=name]').value = q.get('name') || 'Explorer';
    form.querySelector('[name=usn]').value = q.get('usn') || 'KA';
    const ms = document.getElementById('mode-select');
    ms.value = mode; ms.dispatchEvent(new Event('change', { bubbles: true }));
    const sel = document.getElementById(mode === 'scheduler' ? 'algo-select' : mode + '-algo-select');
    if (sel && q.get('algo')) sel.value = q.get('algo');
    form.requestSubmit();
  }
})();
