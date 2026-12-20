/* ============================================================
   Shared toast notifications (backlog item 19).

   Usage:  window.PlatformToast.show('Saved.', { type: 'success' })
           window.PlatformToast.show(err.message, { type: 'error' })
   type: 'info' (default) | 'success' | 'error'
   timeout: ms before auto-dismiss (defaults 4500, errors 7000, 0 = sticky)

   One polite live region (#ptToastRegion) is created on first use, so
   screen readers announce every toast without a page reload. Error
   toasts carry role="alert". Repeating the same message resets the
   existing toast instead of stacking duplicates.
   ============================================================ */
(function () {
  'use strict';
  if (window.PlatformToast) return;

  var MAX_VISIBLE = 3;
  var ICONS = { success: 'OK', error: '!', info: 'i' };
  var region = null;
  var counter = 0;

  function ensureRegion() {
    if (region && region.parentNode) return region;
    region = document.getElementById('ptToastRegion');
    if (!region) {
      region = document.createElement('div');
      region.id = 'ptToastRegion';
      region.className = 'pt-toast-region';
      region.setAttribute('role', 'status');
      region.setAttribute('aria-live', 'polite');
      region.setAttribute('aria-atomic', 'false');
      region.setAttribute('aria-label', 'Notifications');
      document.body.appendChild(region);
    }
    return region;
  }

  function dismiss(node) {
    if (node && node.parentNode) node.parentNode.removeChild(node);
  }

  function show(message, options) {
    var opts = options || {};
    var text = String(message == null ? '' : message).replace(/\s+/g, ' ').trim();
    if (!text) return null;
    var type = opts.type === 'success' || opts.type === 'error' ? opts.type : 'info';
    var timeout = typeof opts.timeout === 'number' ? opts.timeout : (type === 'error' ? 7000 : 4500);

    var host = ensureRegion();

    // Repeating the same message refreshes the toast already on screen.
    var existing = host.querySelector('[data-message="' + cssEscape(text) + '"]');
    if (existing) {
      dismiss(existing);
    }

    var node = document.createElement('div');
    node.className = 'pt-toast';
    node.dataset.type = type;
    node.dataset.message = text;
    node.setAttribute('role', type === 'error' ? 'alert' : 'status');

    var icon = document.createElement('span');
    icon.className = 'pt-toast-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = ICONS[type];

    var msg = document.createElement('span');
    msg.className = 'pt-toast-msg';
    msg.textContent = text;

    var close = document.createElement('button');
    close.className = 'pt-toast-close';
    close.type = 'button';
    close.setAttribute('aria-label', 'Dismiss notification');
    close.textContent = '\u00d7';
    close.addEventListener('click', function () { dismiss(node); });

    node.appendChild(icon);
    node.appendChild(msg);
    node.appendChild(close);

    while (host.children.length >= MAX_VISIBLE) {
      dismiss(host.firstElementChild);
    }
    host.appendChild(node);
    counter += 1;
    node.dataset.toastId = String(counter);

    if (timeout > 0) {
      var timer = window.setTimeout(function () { dismiss(node); }, timeout);
      // Hover or keyboard focus keeps the message on screen.
      node.addEventListener('mouseenter', function () { window.clearTimeout(timer); });
      node.addEventListener('focusin', function () { window.clearTimeout(timer); });
    }
    return node;
  }

  function cssEscape(value) {
    if (window.CSS && typeof window.CSS.escape === 'function') return window.CSS.escape(value);
    return value.replace(/["\\]/g, '\\$&');
  }

  window.PlatformToast = {
    show: show,
    dismissAll: function () {
      var host = document.getElementById('ptToastRegion');
      if (host) while (host.firstChild) host.removeChild(host.firstChild);
    },
  };
})();
