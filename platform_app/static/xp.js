/* ============================================================
   Platform XP, levels and day streaks (#66).

   Local-only: reads the progress records the modules already keep in
   localStorage and turns them into one XP number, a level + rank, and a
   consecutive-day streak. No server, no accounts; safe when storage is
   blocked (everything falls back to zero).

   Exposed as window.PlatformXP (and module.exports for node tests).
   ============================================================ */
(function (global) {
  'use strict';

  const KEYS = {
    hub: 'slw.progress.v1',
    quiz: 'sq:progress',
    dsds: 'dsds.progress.v1',
    arcade: 'xp',
    streak: 'slw.streak.v1',
  };

  /* XP rules — small, whole numbers so the maths is easy to show a class. */
  const RULES = {
    coin: 40,
    bonus: 75,
    visitedWorld: 100,
    courseClear: 150,
    quizPerPercent: 3, // best score per scenario, 0-100
    dsdsPerPercent: 4, // best percentage per case, 0-100
  };

  const PER_LEVEL = 500;
  const RANKS = ['ROOKIE', 'CADET', 'BUILDER', 'ENGINEER', 'ARCHITECT', 'MASTER', 'LEGEND'];

  function num(value) {
    const n = Number(value);
    return isFinite(n) && n > 0 ? n : 0;
  }

  function readJSON(store, key) {
    try {
      const raw = store.getItem(key);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === 'object' ? parsed : null;
    } catch (e) {
      return null;
    }
  }

  function fromHub(store) {
    const hub = readJSON(store, KEYS.hub);
    if (!hub) return 0;
    const coins = Array.isArray(hub.coins) ? hub.coins.length : 0;
    const bonus = Array.isArray(hub.bonus) ? hub.bonus.length : 0;
    const visited = Array.isArray(hub.visited) ? hub.visited.length : 0;
    return coins * RULES.coin
      + bonus * RULES.bonus
      + visited * RULES.visitedWorld
      + (hub.cleared === true ? RULES.courseClear : 0);
  }

  function fromQuiz(store) {
    const quiz = readJSON(store, KEYS.quiz);
    if (!quiz) return 0;
    let xp = 0;
    Object.keys(quiz).forEach(function (id) {
      const entry = quiz[id];
      if (!entry || typeof entry !== 'object') return;
      const best = Math.min(100, Math.max(0, num(entry.best)));
      xp += Math.round(best * RULES.quizPerPercent);
    });
    return xp;
  }

  function fromDsds(store) {
    const dsds = readJSON(store, KEYS.dsds);
    if (!dsds) return 0;
    let xp = 0;
    Object.keys(dsds).forEach(function (id) {
      const entry = dsds[id];
      if (!entry || typeof entry !== 'object') return;
      const percent = Math.min(100, Math.max(0, num(entry.percent)));
      xp += Math.round(percent * RULES.dsdsPerPercent);
    });
    return xp;
  }

  function fromArcade(store) {
    try {
      return Math.round(num(store.getItem(KEYS.arcade)));
    } catch (e) {
      return 0;
    }
  }

  function breakdown(store) {
    const hub = fromHub(store);
    const quiz = fromQuiz(store);
    const dsds = fromDsds(store);
    const arcade = fromArcade(store);
    return { hub: hub, quiz: quiz, dsds: dsds, arcade: arcade, total: hub + quiz + dsds + arcade };
  }

  function totalXP(store) {
    return breakdown(store).total;
  }

  /** Level is 1-based; every level costs PER_LEVEL XP. */
  function levelFor(xp) {
    const safe = Math.max(0, Math.round(num(xp)));
    const level = Math.floor(safe / PER_LEVEL) + 1;
    const rank = RANKS[Math.min(level - 1, RANKS.length - 1)];
    return { level: level, rank: rank, xp: safe, into: safe % PER_LEVEL, needed: PER_LEVEL };
  }

  /** Local calendar day as YYYY-MM-DD (not UTC — a class day is a local day). */
  function dayString(date) {
    const d = date instanceof Date ? date : new Date();
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return y + '-' + m + '-' + day;
  }

  function dayBefore(day) {
    const parts = String(day).split('-').map(Number);
    if (parts.length !== 3 || parts.some(isNaN)) return null;
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    d.setDate(d.getDate() - 1);
    return dayString(d);
  }

  function readStreak(store) {
    const saved = readJSON(store, KEYS.streak) || {};
    return {
      last: typeof saved.last === 'string' ? saved.last : null,
      count: Math.max(0, Math.round(num(saved.count))),
      best: Math.max(0, Math.round(num(saved.best))),
    };
  }

  /** Call once per page visit: bumps the streak once per calendar day. */
  function touchStreak(store, now) {
    const today = dayString(now);
    const streak = readStreak(store);
    if (streak.last === today) return streak;
    streak.count = streak.last && streak.last === dayBefore(today) ? streak.count + 1 : 1;
    streak.last = today;
    streak.best = Math.max(streak.best, streak.count);
    try {
      store.setItem(KEYS.streak, JSON.stringify(streak));
    } catch (e) { /* storage blocked — streak stays in-memory for this page */ }
    return streak;
  }

  /** True while the streak is still alive (played today or yesterday). */
  function streakActive(streak, now) {
    const today = dayString(now);
    return !!streak && (streak.last === today || streak.last === dayBefore(today));
  }

  function summary(store, now) {
    const xp = totalXP(store);
    const lvl = levelFor(xp);
    const streak = readStreak(store);
    return {
      xp: xp,
      level: lvl.level,
      rank: lvl.rank,
      into: lvl.into,
      needed: lvl.needed,
      streak: streakActive(streak, now) ? streak.count : 0,
      bestStreak: streak.best,
      breakdown: breakdown(store),
    };
  }

  /** Paint the hub HUD chips (#xpLevel / #xpStreak) and the combined HUD badge (#xpBadge). */
  function render(doc, store, now) {
    if (!doc) return null;
    const s = summary(store, now);
    const levelEl = doc.getElementById('xpLevel');
    if (levelEl) levelEl.textContent = String(s.level);
    const streakEl = doc.getElementById('xpStreak');
    if (streakEl) streakEl.textContent = String(s.streak);
    const badge = doc.getElementById('xpBadge');
    if (badge) {
      badge.textContent = 'LVL ' + s.level + ' ' + s.rank + ' · ' + s.xp + ' XP · '
        + (s.streak > 0 ? s.streak + ' day streak' : 'start a streak today');
    }
    return s;
  }

  global.PlatformXP = {
    KEYS: KEYS,
    RULES: RULES,
    PER_LEVEL: PER_LEVEL,
    RANKS: RANKS,
    breakdown: breakdown,
    totalXP: totalXP,
    levelFor: levelFor,
    dayString: dayString,
    dayBefore: dayBefore,
    readStreak: readStreak,
    touchStreak: touchStreak,
    streakActive: streakActive,
    summary: summary,
    render: render,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = global.PlatformXP;
  }
})(typeof window !== 'undefined' ? window : globalThis);
