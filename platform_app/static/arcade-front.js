/* ============================================================
   Super Learning Arcade — attract screen (vanilla JS, no build)
   Runs the Kernel-Arcade-style title layer in front of the hub:
   bulbs, pixel wordmark, original chase corridor, champion
   ticker, coin/start interaction and the sessionStorage skip.
   ============================================================ */
(function () {
  'use strict';

  var ATTRACT_KEY = 'slw.attract.v1';
  var LEADERBOARD_URL = '/kernel-arcade/api/leaderboard';
  var FALLBACK_MSG = 'TOP CHAMPION: BE THE FIRST — SET THE SCORE ★ CAN YOU BEAT IT?';
  var BULBS = 26;
  var BUG_COUNT = 4;

  var root = document.documentElement;

  function hasSession() {
    try { return sessionStorage.getItem(ATTRACT_KEY) === '1'; } catch (e) { return false; }
  }
  function markSession() {
    try { sessionStorage.setItem(ATTRACT_KEY, '1'); } catch (e) { /* private mode: just show it again */ }
  }

  /* Set the flag before first paint so a reload in the same tab never flashes the attract screen. */
  if (hasSession()) {
    root.classList.remove('is-attract');
    root.classList.add('attract-done');
  }

  var mq = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  var reduce = !!(mq && mq.matches);

  /* ----------------------------- original pixel sprites -----------------------------
     Two tiny original characters, drawn as character grids (same spirit as the
     reference, none of its sprites): an ochre "bit runner" and little bug followers. */
  var HERO_COLORS = { O: '#D4A359', T: '#B85D43', C: '#F7F2E7', K: '#141210' };
  var BUG_COLORS = { X: 'currentColor', C: '#F7F2E7', K: '#141210' };
  var HERO_A = [
    '......TT......',
    '......OO......',
    '...OOOOOOOO...',
    '..OOOOOOOOOO..',
    '..OCCCCCCCCO..',
    '..OCKCCCCKCO..',
    '..OCCCCCCCCO..',
    '..OOOOOOOOOO..',
    '...OOOOOOOO...',
    '..TOOOOOOOOT..',
    '...OOOOOOOO...',
    '...OOOOOOOO...',
    '...TT....TT...',
    '...TT....TT...'
  ];
  var HERO_B = [
    '......TT......',
    '......OO......',
    '...OOOOOOOO...',
    '..OOOOOOOOOO..',
    '..OCCCCCCCCO..',
    '..OCKCCCCKCO..',
    '..OCCCCCCCCO..',
    '..OOOOOOOOOO..',
    '...OOOOOOOO...',
    '..TOOOOOOOOT..',
    '...OOOOOOOO...',
    '...OOOOOOOO...',
    '..TT......TT..',
    '..TT......TT..'
  ];
  var BUG_A = [
    '.X........X.',
    '..X......X..',
    '...XXXXXX...',
    '..XXXXXXXX..',
    '.XXXXXXXXXX.',
    '.XXCCXXCCXX.',
    '.XXCKXXCKXX.',
    '.XXXXXXXXXX.',
    '..XXXXXXXX..',
    '...XXXXXX...',
    '..X.X..X.X..',
    '.X..X..X..X.'
  ];
  var BUG_B = [
    '.X........X.',
    '..X......X..',
    '...XXXXXX...',
    '..XXXXXXXX..',
    '.XXXXXXXXXX.',
    '.XXCCXXCCXX.',
    '.XXCKXXCKXX.',
    '.XXXXXXXXXX.',
    '..XXXXXXXX..',
    '...XXXXXX...',
    '.X..X..X..X.',
    '..X.X..X.X..'
  ];

  function pixelSvg(rows, colors) {
    var h = rows.length;
    var w = rows[0].length;
    var rects = '';
    for (var y = 0; y < h; y++) {
      var x = 0;
      while (x < w) {
        var ch = rows[y].charAt(x);
        if (ch === '.' || !colors[ch]) { x++; continue; }
        var n = 1;
        while (x + n < w && rows[y].charAt(x + n) === ch) { n++; }
        rects += '<rect x="' + x + '" y="' + y + '" width="' + n + '" height="1" fill="' + colors[ch] + '"/>';
        x += n;
      }
    }
    return '<svg viewBox="0 0 ' + w + ' ' + h + '" shape-rendering="crispEdges" aria-hidden="true" focusable="false">' + rects + '</svg>';
  }

  /* ------------------------------------ sound ------------------------------------ */
  function soundAllowed() {
    /* the hub keeps its mute flag in localStorage; honour it without touching its AudioContext */
    try {
      var raw = localStorage.getItem('slw.progress.v1');
      if (!raw) return true;
      var saved = JSON.parse(raw);
      return !(saved && saved.sound === false);
    } catch (e) { return true; }
  }

  var audioCtx = null;
  function coinSound() {
    if (reduce || !soundAllowed()) return;
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    try {
      audioCtx = audioCtx || new AC();
      if (audioCtx.state === 'suspended' && audioCtx.resume) audioCtx.resume();
      var now = audioCtx.currentTime;
      [[988, 0, 0.07], [1319, 0.08, 0.2]].forEach(function (note) {
        var osc = audioCtx.createOscillator();
        var gain = audioCtx.createGain();
        osc.type = 'square';
        osc.frequency.setValueAtTime(note[0], now + note[1]);
        gain.gain.setValueAtTime(0.0001, now + note[1]);
        gain.gain.exponentialRampToValueAtTime(0.045, now + note[1] + 0.01);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + note[1] + note[2]);
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start(now + note[1]);
        osc.stop(now + note[1] + note[2] + 0.02);
      });
    } catch (e) { /* audio is optional */ }
  }

  /* ------------------------------------ ticker ----------------------------------- */
  function championMessage(top) {
    if (!top || typeof top !== 'object') return FALLBACK_MSG;
    var name = typeof top.name === 'string' ? top.name.trim() : '';
    var score = Number(top.score);
    if (!name || !isFinite(score)) return FALLBACK_MSG;
    if (name.length > 48) name = name.slice(0, 47) + '…';
    return 'TOP CHAMPION: ' + name + ' — ' + Math.round(score) + ' POINTS ★ CAN YOU BEAT IT?';
  }

  function initTicker() {
    var box = document.getElementById('championMarquee');
    var ticker = document.getElementById('championTicker');
    if (!box || !ticker) return;
    var current = '';

    function setMessage(msg) {
      if (msg === current) return;
      current = msg;
      box.setAttribute('aria-label', msg);
      ticker.textContent = '';
      for (var r = 0; r < 2; r++) {
        var row = document.createElement('div');
        row.className = 'af-ticker-row';
        if (r > 0) row.setAttribute('aria-hidden', 'true');
        for (var i = 0; i < 3; i++) {
          var span = document.createElement('span');
          span.textContent = msg;
          row.appendChild(span);
        }
        ticker.appendChild(row);
      }
    }
    setMessage(FALLBACK_MSG);

    if (!window.fetch) return;
    var ctl = ('AbortController' in window) ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, 4000);
    var opts = { credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (ctl) opts.signal = ctl.signal;
    fetch(LEADERBOARD_URL, opts).then(function (response) {
      if (!response.ok) throw new Error('HTTP ' + response.status);
      return response.json();
    }).then(function (data) {
      clearTimeout(timer);
      var top = (Array.isArray(data) && data.length) ? data[0] : null;
      /* empty board or malformed row: keep the fallback message silently */
      setMessage(championMessage(top));
    }).catch(function () { clearTimeout(timer); });
  }

  /* ------------------------------------ bulbs ------------------------------------ */
  function initBulbs() {
    var boxes = document.querySelectorAll('.af-bulbs');
    for (var b = 0; b < boxes.length; b++) {
      var box = boxes[b];
      if (box.children.length) continue;
      var frag = document.createDocumentFragment();
      for (var i = 0; i < BULBS; i++) {
        var bulb = document.createElement('span');
        bulb.className = 'af-bulb';
        bulb.style.setProperty('--i', String(i));
        frag.appendChild(bulb);
      }
      box.appendChild(frag);
    }
  }

  /* ------------------------------- chase corridor -------------------------------- */
  function initChase() {
    var track = document.getElementById('chase');
    if (!track) return;
    var heroEl = document.getElementById('chaseHero');
    var powerEl = document.getElementById('chasePower');
    var pelletBox = document.getElementById('chasePellets');
    var bugEls = Array.prototype.slice.call(track.querySelectorAll('.af-bug'));
    if (!heroEl || !pelletBox || !bugEls.length) return;
    var heroSvg = heroEl.querySelector('svg');
    var bugSvgs = bugEls.map(function (el) { return el.querySelector('svg'); });
    if (!heroSvg) return;

    var HERO_W = 42;
    var W = 0;
    var gap = 54;
    var x = 0;
    var gx = [0, 0, 0, 0];
    var gone = [false, false, false, false];
    var mode = 'fwd';
    var turnLeft = 0;
    var pellets = [];
    var frame = 0;
    var frameAt = 0;
    var last = 0;
    var raf = null;

    function drawSprites() {
      heroSvg.innerHTML = pixelSvg(frame ? HERO_B : HERO_A, HERO_COLORS);
      var rows = frame ? BUG_B : BUG_A;
      for (var i = 0; i < bugSvgs.length; i++) {
        if (bugSvgs[i]) bugSvgs[i].innerHTML = pixelSvg(rows, BUG_COLORS);
      }
    }

    function maxX() { return Math.max(0, W - HERO_W - 34); }

    function fit() {
      W = track.clientWidth || 700;
      gap = W < 460 ? 36 : 54;
      var count = Math.max(4, Math.floor((W - 150) / 34));
      pelletBox.textContent = '';
      pellets = [];
      for (var i = 0; i < count; i++) {
        var px = 40 + i * 34;
        var pellet = document.createElement('span');
        pellet.className = 'af-pellet';
        pellet.style.left = (px - 3) + 'px';
        pellet.setAttribute('data-x', String(px));
        pelletBox.appendChild(pellet);
        pellets.push(pellet);
      }
    }

    function apply() {
      heroEl.style.transform = 'translateX(' + x.toFixed(1) + 'px)';
      for (var i = 0; i < bugEls.length; i++) {
        bugEls[i].style.transform = 'translateX(' + gx[i].toFixed(1) + 'px)';
        bugEls[i].style.visibility = gone[i] ? 'hidden' : 'visible';
      }
      var center = x + HERO_W / 2;
      for (var p = 0; p < pellets.length; p++) {
        var px = Number(pellets[p].getAttribute('data-x'));
        pellets[p].style.visibility = (mode === 'fwd' && px > center) ? 'visible' : 'hidden';
      }
      if (powerEl) powerEl.style.visibility = mode === 'fwd' ? 'visible' : 'hidden';
      track.classList.toggle('is-back', mode !== 'fwd');
    }

    function resetFile() {
      for (var i = 0; i < BUG_COUNT; i++) gx[i] = x - (i + 1) * gap;
    }

    function placeStatic() {
      mode = 'fwd';
      /* static scene: keep the whole single-file (4 bugs + hero) in view on every width */
      x = Math.min(maxX(), Math.max(W * 0.5, 4 * gap + 4));
      for (var i = 0; i < BUG_COUNT; i++) gone[i] = false;
      resetFile();
      drawSprites();
      apply();
    }

    function tick(now) {
      raf = null;
      if (!root.classList.contains('is-attract')) return;
      if (!last) last = now;
      var dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      var v = W / 6.5;
      var limit = maxX();
      var i;
      if (mode === 'fwd') {
        x += v * dt;
        resetFile();
        if (x >= limit) { x = limit; mode = 'turn'; turnLeft = 0.55; }
      } else if (mode === 'turn') {
        turnLeft -= dt;
        if (turnLeft <= 0) mode = 'back';
      } else {
        x -= v * dt;
        for (i = 0; i < BUG_COUNT; i++) {
          if (gone[i]) continue;
          gx[i] -= v * 0.55 * dt;
          if (x <= gx[i] + 26) gone[i] = true;
        }
        if (x <= 0) {
          x = 0;
          mode = 'fwd';
          for (i = 0; i < BUG_COUNT; i++) gone[i] = false;
          resetFile();
        }
      }
      if (now - frameAt > 130) { frameAt = now; frame ^= 1; drawSprites(); }
      apply();
      raf = requestAnimationFrame(tick);
    }

    function startLoop() {
      if (raf !== null) return;
      mode = 'fwd';
      x = 0;
      last = 0;
      frameAt = 0;
      for (var i = 0; i < BUG_COUNT; i++) gone[i] = false;
      resetFile();
      drawSprites();
      apply();
      raf = requestAnimationFrame(tick);
    }

    function stopLoop() {
      if (raf !== null) { cancelAnimationFrame(raf); raf = null; }
    }

    function sync() {
      fit();
      if (reduce) { stopLoop(); placeStatic(); } else { startLoop(); }
    }

    if (mq) {
      var onMotionChange = function () {
        reduce = !!mq.matches;
        if (reduce) { stopLoop(); placeStatic(); } else { startLoop(); }
      };
      if (mq.addEventListener) mq.addEventListener('change', onMotionChange);
      else if (mq.addListener) mq.addListener(onMotionChange);
    }
    window.addEventListener('resize', function () {
      fit();
      if (reduce) placeStatic();
    });

    sync();
    track.__afStop = stopLoop;
  }

  /* ------------------------------------- init ------------------------------------ */
  function init() {
    var attract = document.getElementById('attract');
    var hub = document.getElementById('hub');
    if (!attract) return;
    var btn = document.getElementById('startBtn');
    var credit = document.getElementById('arcadeCredit');
    var up = document.getElementById('arcadeUp');

    function active() { return root.classList.contains('is-attract'); }

    function showHub() {
      root.classList.remove('is-attract');
      root.classList.add('attract-done');
      markSession();
      if (hub) {
        hub.removeAttribute('inert');
        hub.removeAttribute('aria-hidden');
      }
      attract.setAttribute('aria-hidden', 'true');
      var chase = document.getElementById('chase');
      if (chase && chase.__afStop) chase.__afStop();
    }

    if (!active()) {
      /* resumed tab session, or the skip link already dismissed the screen */
      if (hub) {
        hub.removeAttribute('inert');
        hub.removeAttribute('aria-hidden');
      }
      attract.setAttribute('aria-hidden', 'true');
      window.__slwAttract = {
        active: active,
        start: function () {},
        skip: function () {},
        getState: function () { return { active: false, starting: false, reduceMotion: reduce }; }
      };
      return;
    }

    var busy = false;
    var timer = null;

    function revealNow() {
      if (timer) { clearTimeout(timer); timer = null; }
      if (!active()) return false;
      showHub();
      return true;
    }

    function finish() {
      if (!revealNow()) return;
      if (typeof window.__slwAnnounce === 'function') window.__slwAnnounce('Arcade started. Choose your world.');
      else {
        var status = document.getElementById('srStatus');
        if (status) status.textContent = 'Arcade started. Choose your world.';
      }
      var first = document.querySelector('.station');
      if (first && typeof first.focus === 'function') first.focus();
    }

    function begin() {
      if (busy || !active()) return;
      busy = true;
      attract.classList.add('is-starting');
      if (up) up.classList.remove('blink-slow');
      if (credit) {
        credit.classList.remove('blink');
        credit.textContent = 'CREDIT 01 — STARTING!';
      }
      if (btn) {
        btn.classList.remove('blink');
        btn.textContent = 'STARTING...';
        /* aria-disabled (not disabled) keeps keyboard focus on the button while it starts */
        btn.setAttribute('aria-disabled', 'true');
      }
      coinSound();
      if (reduce) { finish(); return; }
      timer = setTimeout(finish, 1150);
    }

    window.__slwAttract = {
      active: active,
      start: begin,
      skip: function () {
        if (!active()) return;
        busy = true;
        revealNow();
      },
      getState: function () { return { active: active(), starting: busy, reduceMotion: reduce }; }
    };

    if (btn) btn.addEventListener('click', begin);
    window.addEventListener('keydown', function (e) {
      if (!active() || e.repeat) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      var target = e.target;
      if (target && target.closest && target.closest('#skipLink')) return;
      if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar' || e.code === 'Space') {
        e.preventDefault();
        begin();
      }
    });

    /* focus the start button on load unless something else already claimed focus */
    var current = document.activeElement;
    if (btn && (!current || current === document.body || current === root)) {
      try { btn.focus({ preventScroll: true }); } catch (e) { btn.focus(); }
    }

    initBulbs();
    initChase();
    initTicker();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
