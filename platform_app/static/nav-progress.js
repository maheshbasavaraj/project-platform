/* ============================================================
   Level-load transition (backlog item 15).

   - Clicking a same-origin link (or submitting a GET form) lights a
     thin ochre progress bar along the top edge until the next page
     paints, where the bar completes and fades out.
   - The body fades in briefly on arrival (CSS, motion-safe).
   - Exposes window.PageProgress.start() / .done() for JS navigations.
   - Honours prefers-reduced-motion: the bar stays hidden and nothing
     is delayed. CSP-safe: external file, no inline script.
   ============================================================ */
(function () {
  'use strict';
  if (window.PageProgress) return;

  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var bar = null;
  var awayTimer = null;
  var safety = null;

  function prefersReduced() {
    return window.matchMedia
      ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
      : reduce;
  }

  function build() {
    if (bar && !bar.isConnected) bar = null;
    if (bar || prefersReduced()) return bar;
    bar = document.createElement('div');
    bar.id = 'np-bar';
    bar.setAttribute('aria-hidden', 'true');
    document.body.appendChild(bar);
    return bar;
  }

  function clearTimers() {
    if (awayTimer) { window.clearTimeout(awayTimer); awayTimer = null; }
    if (safety) { window.clearTimeout(safety); safety = null; }
  }

  function start() {
    if (prefersReduced()) return;
    var el = build();
    if (!el) return;
    clearTimers();
    el.className = 'is-on';
    // Force a style flush so the growing scale always animates from 0.
    void el.offsetWidth;
    el.className = 'is-on is-loading';
    // If the navigation never happens (a later handler cancels it, or the
    // target is slow/blocked), ease the bar away instead of leaving it stuck.
    safety = window.setTimeout(function () {
      fadeOut(el);
    }, 9000);
  }

  function fadeOut(el) {
    if (awayTimer) { window.clearTimeout(awayTimer); awayTimer = null; }
    el.className = 'is-away';
    awayTimer = window.setTimeout(function () {
      el.className = '';
      el.style.transform = '';
      awayTimer = null;
    }, 220);
  }

  function done() {
    if (prefersReduced()) return;
    var el = build();
    if (!el) return;
    clearTimers();
    el.className = 'is-on is-done';
    awayTimer = window.setTimeout(function () {
      fadeOut(el);
    }, 240);
  }

  function sameOrigin(href) {
    try {
      return new URL(href, window.location.href).origin === window.location.origin;
    } catch (e) {
      return false;
    }
  }

  document.addEventListener('click', function (event) {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    var link = event.target && event.target.closest ? event.target.closest('a[href]') : null;
    if (!link) return;
    if (link.hasAttribute('download') || link.hasAttribute('data-no-progress')) return;
    if (link.target && link.target !== '_self') return;
    var raw = link.getAttribute('href') || '';
    if (!raw || raw.charAt(0) === '#' || /^(mailto:|tel:|javascript:)/i.test(raw)) return;
    if (!sameOrigin(link.href)) return;
    var here = link.href.replace(/#.*$/, '');
    if (here === window.location.href.replace(/#.*$/, '')) return; // in-page hash/nav only
    // Wait one tick so application handlers running later in the same click
    // (even ones registered on document after this script) can cancel it, and
    // skip the bar entirely when the app already did a soft (pushState) swap.
    var before = window.location.href.replace(/#.*$/, '');
    window.setTimeout(function () {
      if (event.defaultPrevented) return;
      if (window.location.href.replace(/#.*$/, '') !== before) return;
      start();
    }, 0);
  }, false);

  document.addEventListener('submit', function (event) {
    if (event.defaultPrevented) return;
    var form = event.target;
    if (!form || form.tagName !== 'FORM') return;
    var method = (form.getAttribute('method') || 'get').toLowerCase();
    if (method !== 'get') return;
    var action = form.getAttribute('action') || window.location.href;
    if (!sameOrigin(action)) return;
    start();
  }, false);

  document.addEventListener('popstate', function () {
    if (bar && bar.className.indexOf('is-loading') !== -1) done();
  });

  // Soft navigations (pushState/replaceState routers) never fire pagehide, so
  // finish the bar as soon as the app swaps the view instead of leaving it up.
  ['pushState', 'replaceState'].forEach(function (name) {
    if (typeof history[name] !== 'function') return;
    var original = history[name];
    history[name] = function () {
      var result = original.apply(this, arguments);
      if (bar && bar.className.indexOf('is-loading') !== -1) done();
      return result;
    };
  });

  window.addEventListener('pageshow', function () {
    if (prefersReduced()) return;
    var root = document.documentElement;
    if (document.body && document.body.classList) {
      var addEnter = function () { document.body.classList.add('np-enter'); };
      if (window.requestAnimationFrame) {
        window.requestAnimationFrame(addEnter);
      } else {
        addEnter();
      }
      document.body.addEventListener('animationend', function (ev) {
        if (ev.target === document.body && ev.animationName === 'np-enter') {
          document.body.classList.remove('np-enter');
        }
      });
    }
    // A fresh load (or bfcache restore) completes the bar; on the very first
    // paint there is no bar yet, so this only creates a brief top-edge cue.
    var fresh = window.performance && window.performance.getEntriesByType
      ? window.performance.getEntriesByType('navigation')[0]
      : null;
    var isReloadOrNav = fresh && fresh.type !== 'back_forward';
    if (!isReloadOrNav || root.getAttribute('data-np-skip') === '1') return;
    if (!bar) {
      var el = build();
      if (!el) return;
      el.className = 'is-on is-done';
      el.style.transform = 'scaleX(0.6)';
      void el.offsetWidth;
      el.style.transform = '';
      awayTimer = window.setTimeout(function () {
        el.className = 'is-away';
        awayTimer = window.setTimeout(function () { el.className = ''; awayTimer = null; }, 220);
      }, 260);
    } else {
      done();
    }
  });

  window.PageProgress = { start: start, done: done };
})();
