/* ============================================================
   Learning Platform — local-only analytics (backlog item 69).

   Records, per decision, how often it was missed, in localStorage
   (`platform.analytics.v1`, shared across modules on this origin).
   Nothing leaves the browser; the teacher-facing "Toughest decisions"
   panel (/static/tough.html) reads the same store.

   Usage:
     PlatformAnalytics.record({module:'dsds', scenarioId, scenarioTitle,
                               decisionId, prompt, rating, missed})
     PlatformAnalytics.recordQuiz(scenario, entries)   // result screen
     PlatformAnalytics.toughest({limit, module, minAttempts})
     PlatformAnalytics.totals()
     PlatformAnalytics.reset()
   ============================================================ */
(function () {
  const KEY = 'platform.analytics.v1';
  const MAX_ENTRIES = 500;

  function load() {
    try {
      const raw = localStorage.getItem(KEY);
      const data = raw ? JSON.parse(raw) : null;
      return data && typeof data === 'object' && !Array.isArray(data) ? data : {};
    } catch {
      return {};
    }
  }

  function save(all) {
    try {
      localStorage.setItem(KEY, JSON.stringify(all));
    } catch {
      /* storage blocked / private mode — analytics is best-effort */
    }
  }

  function record(evt) {
    if (!evt || !evt.module || !evt.scenarioId || !evt.decisionId) return null;
    const all = load();
    const key = `${evt.module}:${evt.scenarioId}:${evt.decisionId}`;
    const prev = all[key] || {
      key,
      module: evt.module,
      scenarioId: String(evt.scenarioId),
      scenarioTitle: evt.scenarioTitle || String(evt.scenarioId),
      decisionId: String(evt.decisionId),
      prompt: evt.prompt || String(evt.decisionId),
      attempts: 0,
      misses: 0,
    };
    prev.attempts = (Number(prev.attempts) || 0) + 1;
    if (evt.missed) prev.misses = (Number(prev.misses) || 0) + 1;
    prev.missRate = Math.round((prev.misses / prev.attempts) * 100);
    if (evt.rating !== undefined) prev.lastRating = evt.rating;
    if (evt.scenarioTitle) prev.scenarioTitle = evt.scenarioTitle;
    if (evt.prompt) prev.prompt = evt.prompt;
    prev.updatedAt = Date.now();
    all[key] = prev;

    const keys = Object.keys(all);
    if (keys.length > MAX_ENTRIES) {
      keys.sort((a, b) => (all[a].updatedAt || 0) - (all[b].updatedAt || 0));
      for (const stale of keys.slice(0, keys.length - MAX_ENTRIES)) delete all[stale];
    }
    save(all);
    return prev;
  }

  /* One submission's feedback entries (SWE Quiz) in a single call. */
  function recordQuiz(scenario, entries) {
    if (!scenario || !scenario.id || !Array.isArray(entries)) return 0;
    let count = 0;
    for (const entry of entries) {
      if (!entry) continue;
      const qid = entry.qid || entry.id;
      const v = entry.v || entry;
      if (!qid || !v) continue;
      record({
        module: 'quiz',
        scenarioId: scenario.id,
        scenarioTitle: scenario.title || scenario.id,
        decisionId: qid,
        prompt: entry.prompt || v.prompt || qid,
        rating: v.rating,
        missed: v.rating === 'Poor' || v.rating === 'Acceptable',
      });
      count += 1;
    }
    return count;
  }

  /* Decisions sorted hardest-first: highest miss rate, then most misses. */
  function toughest(opts) {
    const options = opts || {};
    const min = Number(options.minAttempts) || 1;
    const moduleFilter = options.module || null;
    const limit = Number(options.limit) || 15;
    const list = Object.values(load()).filter(
      (e) => e && Number(e.attempts) >= min && (!moduleFilter || e.module === moduleFilter),
    );
    list.sort(
      (a, b) =>
        (Number(b.missRate) || 0) - (Number(a.missRate) || 0) ||
        (Number(b.misses) || 0) - (Number(a.misses) || 0) ||
        (Number(b.attempts) || 0) - (Number(a.attempts) || 0) ||
        String(a.prompt).localeCompare(String(b.prompt)),
    );
    return list.slice(0, limit);
  }

  function totals() {
    const list = Object.values(load());
    return {
      decisions: list.length,
      attempts: list.reduce((sum, e) => sum + (Number(e.attempts) || 0), 0),
      misses: list.reduce((sum, e) => sum + (Number(e.misses) || 0), 0),
    };
  }

  function reset() {
    try {
      localStorage.removeItem(KEY);
    } catch {
      /* ignore */
    }
  }

  if (typeof window !== 'undefined') {
    window.PlatformAnalytics = { KEY, record, recordQuiz, toughest, totals, reset, load };
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { KEY, record, recordQuiz, toughest, totals, reset, load };
  }
})();
