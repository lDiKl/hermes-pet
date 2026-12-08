/* hermes-pet window controller: character injection, state classes, bubble,
   context menu, drag. State arrives from the host via petUpdate/petState. */
(function () {
  var KIND_ICONS = { clarify: '\u2753', approval: '\ud83d\udd10', sudo: '\ud83d\udd11' };
  var stage = document.getElementById('stage');
  var badgeLabel = document.getElementById('badge-label');
  var bubble = document.getElementById('bubble');
  var bubbleIcon = document.getElementById('bubble-icon');
  var bubbleText = document.getElementById('bubble-text');
  var menu = document.getElementById('menu');
  var current = { state: 'idle', kind: '', question: '' };
  var currentTint = null;

  window.petUpdate = function (init, state) {
    stage.innerHTML = init.svg || '';
    badgeLabel.textContent = init.label || '';
    currentTint = init.tint || null;
    applyState(state);
  };
  window.petState = function (state) { applyState(state); };

  var PREVIEW_MAX = 150;
  function applyState(state) {
    current = state || current;
    document.body.className = 'state-' + (current.state || 'idle')
      + (currentTint ? ' tint-' + currentTint : '');
    var question = (current.question || '').trim();
    var preview = (current.preview || '').trim();
    if (current.state === 'asking' && question) {
      bubble.classList.remove('preview');
      bubbleIcon.textContent = KIND_ICONS[current.kind] || '\u2753';
      bubbleText.textContent = question;
      bubble.classList.remove('hidden');
    } else if (preview && current.state !== 'offline') {
      // idle/working: show what the agent last said or did (question wins)
      bubble.classList.add('preview');
      bubbleIcon.textContent = current.state === 'working' ? '\u2699' : '\uD83D\uDCAC';
      bubbleText.textContent = preview.length > PREVIEW_MAX
        ? preview.slice(0, PREVIEW_MAX - 1).trimEnd() + '\u2026' : preview;
      bubble.classList.remove('hidden');
    } else {
      bubble.classList.add('hidden');
    }
  }

  // --- context menu -------------------------------------------------------
  function api() { return (window.pywebview && window.pywebview.api) || null; }
  function hideMenu() { menu.classList.add('hidden'); }
  function showMenu(x, y) {
    menu.classList.remove('hidden');
    menu.style.left = Math.min(x, window.innerWidth - menu.offsetWidth - 4) + 'px';
    menu.style.top = Math.min(y, window.innerHeight - menu.offsetHeight - 4) + 'px';
  }
  document.addEventListener('contextmenu', function (e) {
    e.preventDefault();
    showMenu(e.clientX, e.clientY);
  });
  document.addEventListener('click', function (e) {
    var li = e.target.closest ? e.target.closest('li[data-action]') : null;
    if (!li) { hideMenu(); return; }
    var action = li.getAttribute('data-action');
    hideMenu();
    var a = api();
    if (!a) return;
    if (action === 'resume') a.resume_chat();
    else if (action === 'browse') a.browse_sessions();
    else if (action === 'new') a.new_chat();
    else if (action === 'dismiss') a.dismiss_question();
    else if (action === 'hide') a.hide_pets && a.hide_pets();
    else if (action === 'quit') a.quit_app();
  });

  // --- drag (left button anywhere moves the window) ------------------------
  var drag = null;
  document.addEventListener('mousedown', function (e) {
    if (e.button !== 0 || e.target.closest('#menu')) return;
    drag = { x: e.screenX, y: e.screenY };
  });
  document.addEventListener('mousemove', function (e) {
    if (!drag) return;
    var dx = e.screenX - drag.x, dy = e.screenY - drag.y;
    if (dx === 0 && dy === 0) return;
    drag.x = e.screenX; drag.y = e.screenY;
    var a = api();
    if (a && a.drag_move) a.drag_move(dx, dy);
  });
  document.addEventListener('mouseup', function () { drag = null; });
})();