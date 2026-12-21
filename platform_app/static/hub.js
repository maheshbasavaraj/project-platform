(function(){
  'use strict';
  const world = document.getElementById('world');
  const hero  = document.getElementById('hero');
  const stage = document.getElementById('stage');
  const coinCount = document.getElementById('coinCount');
  const scoreEl = document.getElementById('score');
  const stations = Array.from(document.querySelectorAll('.station'));
  const coinEls = Array.from(document.querySelectorAll('.coin'));
  const bonusEls = Array.from(document.querySelectorAll('.qblock.bonus'));
  const muteBtn = document.getElementById('muteBtn');
  const muteIcon = document.getElementById('muteIcon');
  const liveStats = document.getElementById('liveStats');
  const worldCount = document.getElementById('worldCount');
  const skipLink = document.getElementById('skipLink');
  const srStatus = document.getElementById('srStatus');

  /* ---------- screen-reader announcements (polite live region) ---------- */
  let announceTimer = null;
  function announce(msg){
    if(!srStatus || !msg) return;
    if(announceTimer) clearTimeout(announceTimer);
    /* clear first so a repeated message is announced again */
    srStatus.textContent = '';
    announceTimer = setTimeout(function(){ srStatus.textContent = msg; }, 60);
  }
  window.__slwAnnounce = announce; /* exposed for diagnostics/tests */

  /* ---------- persistence (localStorage, safe if unavailable) ---------- */
  const STORE_KEY = 'slw.progress.v1';
  const TOTAL_COINS = coinEls.length;
  const DEFAULT = { coins: [], bonus: [], visited: [], x: null, sound: true, cleared: false };

  function load(){
    try{
      const raw = localStorage.getItem(STORE_KEY);
      if(!raw) return {};
      const o = JSON.parse(raw);
      return (o && typeof o === 'object') ? o : {};
    }catch(e){ return {}; }
  }
  const saved = load();
  const validIdx = (arr, n) => Array.isArray(arr) ? arr.filter(i => Number.isInteger(i) && i >= 0 && i < n) : [];
  let state = {
    coins: validIdx(saved.coins, coinEls.length),
    bonus: validIdx(saved.bonus, bonusEls.length),
    visited: Array.isArray(saved.visited) ? saved.visited.filter(v => typeof v === 'string') : [],
    x: (typeof saved.x === 'number' && isFinite(saved.x)) ? saved.x : null,
    sound: saved.sound !== false,
    cleared: saved.cleared === true
  };

  let saveTimer = null;
  function persist(){
    if(saveTimer){ clearTimeout(saveTimer); saveTimer = null; }
    try{
      localStorage.setItem(STORE_KEY, JSON.stringify({
        coins: state.coins.slice(), bonus: state.bonus.slice(), visited: state.visited.slice(),
        x: Math.round(x), sound: state.sound, cleared: state.cleared
      }));
    }catch(e){}
  }
  function persistSoon(){
    if(saveTimer) return;
    saveTimer = setTimeout(persist, 250);
  }
  window.addEventListener('pagehide', persist);
  document.addEventListener('visibilitychange', function(){ if(document.hidden) persist(); });

  /* ---------- reduced motion ---------- */
  const motionQuery = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  let reduceMotion = !!(motionQuery && motionQuery.matches);
  function applyMotionPref(){
    reduceMotion = !!(motionQuery && motionQuery.matches);
    document.documentElement.classList.toggle('reduce-motion', reduceMotion);
    if(reduceMotion) hero.classList.remove('walk');
  }
  if(motionQuery){
    if(motionQuery.addEventListener) motionQuery.addEventListener('change', applyMotionPref);
    else if(motionQuery.addListener) motionQuery.addListener(applyMotionPref);
  }
  applyMotionPref();

  /* ---------- HUD ---------- */
  let x = 40, dir = 1, activeStation = null;
  const SPEED = 4.6;
  const scoreStr = () => String((state.coins.length + state.bonus.length) * 200).padStart(6, '0');

  function renderHud(){
    coinCount.textContent = String(state.coins.length + state.bonus.length);
    scoreEl.textContent = scoreStr();
    renderXp(false);
  }

  /* ---------- XP, level + day streak (#66) ---------- */
  function renderXp(touch){
    const XP = window.PlatformXP;
    if(!XP) return;
    try{
      if(touch) XP.touchStreak(localStorage);
      XP.render(document, localStorage);
    }catch(e){ /* private mode — the HUD keeps its defaults */ }
  }

  /* ---------- sound (mute toggle persists) ---------- */
  let ac;
  function beep(freq, dur, type){
    if(!state.sound) return;
    try{
      ac = ac || new (window.AudioContext || window.webkitAudioContext)();
      if(ac.state === 'suspended' && ac.resume) ac.resume();
      const o = ac.createOscillator(), g = ac.createGain();
      o.type = type || 'square';
      o.frequency.setValueAtTime(freq, ac.currentTime);
      o.frequency.setValueAtTime(freq * 1.5, ac.currentTime + dur / 2);
      g.gain.setValueAtTime(0.045, ac.currentTime);
      g.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + dur + 0.08);
      o.connect(g); g.connect(ac.destination);
      o.start(); o.stop(ac.currentTime + dur + 0.1);
    }catch(e){}
  }
  window.__slwBeep = beep; /* exposed for diagnostics/tests */
  function renderMute(){
    if(!muteBtn) return;
    muteBtn.setAttribute('aria-pressed', state.sound ? 'false' : 'true');
    muteBtn.setAttribute('aria-label', state.sound ? 'Mute sound' : 'Unmute sound');
    muteBtn.title = state.sound ? 'Mute sound' : 'Unmute sound';
    muteBtn.classList.toggle('muted', !state.sound);
    if(muteIcon) muteIcon.textContent = state.sound ? '🔊' : '🔇';
  }
  if(muteBtn){
    muteBtn.addEventListener('click', function(){
      state.sound = !state.sound;
      renderMute();
      persist();
      if(state.sound) beep(1046, 0.06);
    });
  }

  /* ---------- hero placement + jump ---------- */
  const GROUND = 92;
  const GRAVITY = 0.9, JUMP_V = 13.4, COYOTE_MS = 110;
  let jumpY = 0, vy = 0, onGround = true, lastGroundAt = 0, hasJumped = false;

  function maxX(){ return Math.max(0, world.clientWidth - hero.offsetWidth - 10); }
  function place(){
    hero.style.transform = 'translateX(' + x + 'px) scaleX(' + dir + ') translateY(' + (-jumpY) + 'px)';
  }
  function setX(v){
    x = Math.max(10, Math.min(maxX(), v));
    place();
    persistSoon();
  }

  function dust(){
    if(reduceMotion) return;
    const d = document.createElement('span');
    d.className = 'dust';
    d.style.left = (x + hero.offsetWidth / 2) + 'px';
    world.appendChild(d);
    setTimeout(function(){ if(d.parentNode) d.parentNode.removeChild(d); }, 520);
  }
  function startJump(){
    const now = performance.now();
    if(!onGround && now - lastGroundAt > COYOTE_MS) return;
    if(!onGround && vy > 2) return;
    onGround = false; hasJumped = true;
    vy = JUMP_V;
    lastGroundAt = -1e9;
    beep(660, 0.09, 'square');
    ensure();
  }
  function stepJump(){
    if(onGround) return;
    vy -= GRAVITY;
    jumpY += vy;
    if(jumpY <= 0){
      jumpY = 0; vy = 0; onGround = true; lastGroundAt = performance.now();
      dust();
      place();
      checkCoins();
    } else {
      place();
    }
  }

  /* ---------- coin + block feedback ---------- */
  function addCoin(el, idx){
    if(el.classList.contains('taken')) return;
    el.classList.add('taken');
    if(state.coins.indexOf(idx) === -1) state.coins.push(idx);
    renderHud();
    beep(988, 0.07);
    announce('Coin ' + state.coins.length + ' of ' + TOTAL_COINS + ' collected. Score ' + scoreEl.textContent + '.');
    setTimeout(function(){ el.style.display = 'none'; }, 520);
    if(state.coins.length >= TOTAL_COINS) courseClear();
    persist();
  }

  bonusEls.forEach(function(block){
    block.addEventListener('click', function(){
      if(block.classList.contains('used')) return;
      const idx = parseInt(block.getAttribute('data-bonus'), 10) || 0;
      block.classList.add('used');
      if(state.bonus.indexOf(idx) === -1) state.bonus.push(idx);
      renderHud();
      beep(1046, 0.06);
      block.classList.remove('bump');
      void block.offsetWidth;
      if(!reduceMotion) block.classList.add('bump');
      block.querySelector('span').textContent = '★';
      block.setAttribute('aria-label', 'Bonus block ' + (idx + 1) + ' of ' + bonusEls.length + ' used');
      announce('Bonus block ' + (idx + 1) + ' of ' + bonusEls.length + ' used. Score ' + scoreEl.textContent + '.');
      persist();
    });
  });

  /* ---------- completion badges ---------- */
  function renderVisited(){
    stations.forEach(function(s){
      const done = state.visited.indexOf(s.getAttribute('data-world')) !== -1;
      s.classList.toggle('done', done);
      const block = s.querySelector('.st-block');
      if(block) block.classList.toggle('done', done);
      const tag = s.querySelector('.st-done');
      if(tag) tag.hidden = !done;
      if(done) s.setAttribute('data-done', 'true'); else s.removeAttribute('data-done');
    });
  }
  stations.forEach(function(s){
    s.addEventListener('click', function(){
      const id = s.getAttribute('data-world');
      if(id && state.visited.indexOf(id) === -1) state.visited.push(id);
      const nameEl = s.querySelector('.st-label strong');
      announce((nameEl ? nameEl.textContent : 'World') + ' opened. Opening…');
      renderVisited();
      persist();
    });
  });

  /* ---------- all-coins reward (one-time, persisted) ---------- */
  let clearEl = null;
  function courseClear(){
    if(state.cleared) return;
    state.cleared = true;
    persist();
    if(clearEl) return;
    clearEl = document.createElement('div');
    clearEl.className = 'clear-banner';
    clearEl.setAttribute('role', 'status');
    clearEl.innerHTML = '<strong>COURSE CLEAR!</strong><span>Every coin collected</span>';
    stage.appendChild(clearEl);
    requestAnimationFrame(function(){ clearEl.classList.add('show'); });
    beep(1318, 0.12); setTimeout(function(){ beep(1568, 0.18); }, 130);
    if(!reduceMotion){
      const colors = ['#fbd000', '#e52521', '#2c5fbf', '#22a03a', '#ffffff', '#ff7a5c'];
      for(let i = 0; i < 44; i++){
        const c = document.createElement('span');
        c.className = 'confetti';
        c.style.left = (Math.random() * 100) + '%';
        c.style.background = colors[i % colors.length];
        c.style.animationDelay = (Math.random() * 0.7) + 's';
        c.style.animationDuration = (1.5 + Math.random() * 1.0) + 's';
        stage.appendChild(c);
        setTimeout(function(){ if(c.parentNode) c.parentNode.removeChild(c); }, 3200);
      }
    }
    setTimeout(function(){ if(clearEl) clearEl.classList.remove('show'); }, reduceMotion ? 4000 : 5200);
  }

  /* ---------- proximity ---------- */
  function heroCenter(){
    const r = hero.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  }
  function checkCoins(){
    const h = heroCenter();
    coinEls.forEach(function(c, i){
      if(c.classList.contains('taken')) return;
      const r = c.getBoundingClientRect();
      if(Math.abs((r.left + r.width / 2) - h.x) < 40 &&
         Math.abs((r.top + r.height / 2) - h.y) < 78){
        addCoin(c, i);
      }
    });
  }
  function checkStations(){
    const focused = stations.filter(function(s){ return s === document.activeElement; })[0] || null;
    const h = heroCenter();
    let found = null, best = 1e9;
    stations.forEach(function(s){
      const r = s.getBoundingClientRect();
      const dx = Math.abs((r.left + r.width / 2) - h.x);
      if(dx < best){ best = dx; found = s; }
      s.classList.remove('near');
    });
    if(focused){
      activeStation = focused;
      focused.classList.add('near');
    } else if(found && best < 110){
      activeStation = found;
      found.classList.add('near');
    } else {
      activeStation = null;
    }
    stage.classList.toggle('at-station', !!activeStation);
  }

  /* ---------- skip link (also dismisses the arcade attract screen) ---------- */
  if(skipLink){
    skipLink.addEventListener('click', function(e){
      if(!stations.length) return;
      e.preventDefault();
      if(window.__slwAttract) window.__slwAttract.skip();
      stations[0].focus();
      stations[0].scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center', inline: 'center' });
      checkStations();
    });
  }

  /* ---------- input ---------- */
  const keys = { left: false, right: false, padLeft: false, padRight: false };

  function isTyping(t){
    return t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable);
  }
  function isActivatable(t){
    return !!(t && t.closest && t.closest('a,button'));
  }
  function pressable(t){ return t && t.closest && t.closest('#btnLeft,#btnRight,#btnEnter,#muteBtn'); }

  window.addEventListener('keydown', function(e){
    /* the arcade attract screen owns the keyboard until it has been started */
    if(document.documentElement.classList.contains('is-attract')) return;
    if(isTyping(e.target)) return;
    const k = e.key;
    if(k === 'ArrowLeft' || k === 'a' || k === 'A'){ keys.left = true; e.preventDefault(); ensure(); }
    if(k === 'ArrowRight' || k === 'd' || k === 'D'){ keys.right = true; e.preventDefault(); ensure(); }
    if(k === ' ' || k === 'Spacebar' || k === 'ArrowUp' || k === 'w' || k === 'W'){
      if(pressable(e.target)) return;
      e.preventDefault();
      startJump();
    }
    if(k === 'Enter'){
      if(isActivatable(e.target)) return;
      if(activeStation){ e.preventDefault(); activeStation.click(); }
    }
  });
  window.addEventListener('keyup', function(e){
    const k = e.key;
    if(k === 'ArrowLeft' || k === 'a' || k === 'A') keys.left = false;
    if(k === 'ArrowRight' || k === 'd' || k === 'D') keys.right = false;
  });
  window.addEventListener('blur', function(){ keys.left = false; keys.right = false; keys.padLeft = false; keys.padRight = false; });

  // touch buttons
  function hold(id, key){
    const el = document.getElementById(id);
    if(!el) return;
    const on = function(e){ e.preventDefault(); keys[key] = true; ensure(); };
    const off = function(){ keys[key] = false; };
    el.addEventListener('pointerdown', on);
    el.addEventListener('pointerup', off);
    el.addEventListener('pointerleave', off);
    el.addEventListener('pointercancel', off);
  }
  hold('btnLeft', 'left');
  hold('btnRight', 'right');
  const go = document.getElementById('btnEnter');
  if(go){
    go.addEventListener('click', function(){
      if(activeStation) activeStation.click();
      else { keys.right = true; ensure(); setTimeout(function(){ keys.right = false; }, 350); }
    });
  }

  /* ---------- gamepad ---------- */
  function connectedPad(){
    if(!navigator.getGamepads) return null;
    try{
      const pads = navigator.getGamepads();
      for(let i = 0; i < pads.length; i++){
        if(pads[i] && pads[i].connected) return pads[i];
      }
    }catch(e){}
    return null;
  }
  let padPrevA = false, padPrevB = false, padSeen = false;
  window.addEventListener('gamepadconnected', function(){ padSeen = true; ensure(); });
  window.addEventListener('gamepaddisconnected', function(){ padSeen = !!connectedPad(); });
  function pollGamepad(){
    const pad = connectedPad();
    if(!pad){ padSeen = false; keys.padLeft = false; keys.padRight = false; return null; }
    padSeen = true;
    const ax = (pad.axes && pad.axes.length && typeof pad.axes[0] === 'number') ? pad.axes[0] : 0;
    const btn = function(n){ return !!(pad.buttons && pad.buttons[n] && (pad.buttons[n].pressed || pad.buttons[n].value > 0.5)); };
    keys.padLeft = ax < -0.35 || btn(14);
    keys.padRight = ax > 0.35 || btn(15);
    const a = btn(0), b = btn(1);
    if(a && !padPrevA){ if(activeStation) activeStation.click(); else startJump(); }
    if(b && !padPrevB){ startJump(); }
    padPrevA = a; padPrevB = b;
    return pad;
  }

  /* ---------- game loop ---------- */
  let raf = null;
  function frame(){
    raf = null;
    pollGamepad();
    const left = keys.left || keys.padLeft;
    const right = keys.right || keys.padRight;
    let moved = false;
    if(left){ dir = -1; setX(x - SPEED); moved = true; }
    if(right){ dir = 1; setX(x + SPEED); moved = true; }
    if(moved || !onGround) stepJump();
    if(moved) checkCoins();
    hero.classList.toggle('walk', moved && reduceMotion === false);
    checkStations();
    if(left || right || !onGround || padSeen){ raf = requestAnimationFrame(frame); }
    else hero.classList.remove('walk');
  }
  function ensure(){
    /* no hub walking while the arcade attract screen is up */
    if(document.documentElement.classList.contains('is-attract')) return;
    if(raf === null){ raf = requestAnimationFrame(frame); }
  }
  function start(){ checkCoins(); checkStations(); if(keys.left || keys.right) ensure(); }

  /* ---------- live stats (graceful fallback) ---------- */
  function fetchJSON(url){
    const ctl = ('AbortController' in window) ? new AbortController() : null;
    const timer = setTimeout(function(){ if(ctl) ctl.abort(); }, 4000);
    const opts = { credentials: 'same-origin' };
    if(ctl) opts.signal = ctl.signal;
    return fetch(url, opts).then(function(r){
      if(!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function(j){ clearTimeout(timer); return j; }, function(err){ clearTimeout(timer); throw err; });
  }
  function loadLiveStats(){
    if(!window.fetch || !liveStats) return;
    const pMods = fetchJSON('/api/modules');
    const pQuiz = fetchJSON('/swe-quiz/api/scenarios');
    const pDsds = fetchJSON('/dsds/api/cases');
    let ok = 0;
    Promise.allSettled([pMods, pQuiz, pDsds]).then(function(res){
      let worlds = null, scenarios = 0, cases = 0;
      if(res[0].status === 'fulfilled' && res[0].value && Array.isArray(res[0].value.modules)){
        worlds = res[0].value.modules.length; ok++;
      }
      if(res[1].status === 'fulfilled' && res[1].value && Array.isArray(res[1].value.scenarios)){
        scenarios = res[1].value.scenarios.length; ok++;
      }
      if(res[2].status === 'fulfilled' && res[2].value && Array.isArray(res[2].value.cases)){
        cases = res[2].value.cases.length; ok++;
      }
      if(ok === 0) return; /* keep static fallback text */
      liveStats.setAttribute('data-live', ok === 3 ? 'live' : 'partial');
      const parts = [];
      parts.push((worlds !== null ? worlds : stations.length) + ' worlds');
      parts.push((scenarios || 35) + ' scenarios');
      parts.push((cases || 6) + ' cases');
      liveStats.textContent = parts.join(' · ');
      if(worlds !== null && worldCount) worldCount.textContent = String(worlds);
    }).catch(function(){});
  }

  /* ---------- restore + init ---------- */
  renderHud();
  renderMute();
  renderVisited();
  renderXp(true);
  coinEls.forEach(function(c, i){
    if(state.coins.indexOf(i) !== -1){ c.classList.add('taken'); c.style.display = 'none'; }
  });
  bonusEls.forEach(function(b, i){
    if(state.bonus.indexOf(i) !== -1){
      b.classList.add('used');
      const sp = b.querySelector('span'); if(sp) sp.textContent = '★';
      b.setAttribute('aria-label', 'Bonus block ' + (i + 1) + ' of ' + bonusEls.length + ' used');
    }
  });

  const savedX = state.x;
  x = 40; place();
  if(savedX !== null){
    setX(Number(savedX)); /* clamped to current viewport */
  }
  if(state.cleared){ /* already celebrated: keep the badge, no replay */ }
  checkStations();

  window.addEventListener('resize', function(){ setX(x); checkStations(); });
  document.addEventListener('pointerdown', function(){ if(ac && ac.state === 'suspended' && ac.resume) ac.resume(); }, { once: true });
  loadLiveStats();

  /* small diagnostics surface for automated checks */
  window.__slw = {
    getState: function(){ return { x: x, jumpY: jumpY, onGround: onGround, sound: state.sound, coins: state.coins.slice(), bonus: state.bonus.slice(), visited: state.visited.slice(), cleared: state.cleared }; },
    startJump: startJump,
    ensure: ensure
  };
})();
