// SR Drawing Editor page. The server owns the drawing and every rule; this page draws the scene it gets,
// turns mouse actions into commands, and sends them one at a time (a queue, so fast clicks cannot race).
// It repeats one rule for the drag preview only: a linked child slides on one axis.
'use strict';

var scene = null;
var drag = null;
var zoom = 'fit';
var queue = Promise.resolve();
var sd = null;        // Smart dimension tool while on: {picks: [hits], hover: hit, asking, want}
var selDim = null;    // the selected dimension or hole callout id
var NS = 'http://www.w3.org/2000/svg';

function $(id) { return document.getElementById(id); }

function post(command, args) {
  return fetch('/api/command', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({command: command, args: args || {}})
  }).then(function (res) {
    return res.json().then(function (body) {
      if (!res.ok) {
        var err = new Error(body.error || 'request failed');
        if (body.access) err.scene = body;   // ADR-128: not allowed or signed out: show the card or banner
        throw err;
      }
      return body;
    });
  });
}

function run(command, args, after, failed) {
  if (['explode_plan', 'replan_exploded', 'bom_offer'].indexOf(command) < 0) rb.keep = null;    // not the engineer's doing
  queue = queue.then(function () {
    return post(command, args).then(function (next) {
      load(next);
      if (after) after(next.result);
    }).catch(function (err) {
      if (err.scene) load(err.scene);
      showError(err);
      if (failed) failed(err);
    });
  });
  return queue;
}

function showError(err) {
  if (scene && scene.locked) {
    $('signin-msg').textContent = err.message || String(err);
    $('signin-msg').className = 'muted bad';
    return;
  }
  var el = $('status'), text = err.message || String(err);
  el.textContent = text.charAt(0).toUpperCase() + text.slice(1);
  el.className = 'bad';
}

var movedOn = false;     // the drawing goes on in another page (ADR-259)

function say(html) {
  var el = $('status');
  el.className = '';
  if (html) el.innerHTML = html; else status();     // a tool ended: back to the standing line
}

// One thing is selected at a time (ADR-190): picking a dimension, note, symbol, marker, flag or balloon lets go of
// everything else, a view too, so the panel and the Delete key are always about the same thing.
function pickOnly(kind, id) {
  selDim = kind === 'dim' ? id : null;
  selNote = kind === 'note' ? id : null;
  selWeld = kind === 'weld' ? id : null;
  selRev = kind === 'rev' ? id : null;
  selFlag = kind === 'flag' ? id : null;
  balSel = kind === 'balloon' ? id : null;
  if (kind !== 'view' && scene.selected_view) {
    scene.selected_view = null;
    run('select_view', {id: null});
  }
}

function icon(name) { return '<svg class="ic"><use href="#i-' + name + '"/></svg>'; }

function esc(text) {
  return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function load(next, quiet) {      // quiet: views came in by themselves, so a refusal on the status line stays
  if (scene && next.selected_view && next.selected_view !== scene.selected_view) pickOnly('view');
  var moved = scene && scene.sheet && next.sheet && scene.sheet.id !== next.sheet.id;
  scene = next;
  if (signin()) return;
  toolsLetGo(moved);
  quietly = !!quiet;
  draw();
  quietly = false;
  rebuildState();
  if (vw.report) { var report = vw.report; vw.report = null; viewsUpdated(report); }
  ovStart();
}

// A tool ends when the sheet its clicks were made on is no longer shown, or its view is gone (undo, delete).
function toolsLetGo(moved) {
  var was = [sec, det, sd, bc, noteTool, exDraw].some(Boolean);
  if (sec && (moved || !frameById(sec.parent))) secStop();
  if (det && (moved || !frameById(det.parent))) detStop();
  if (moved) {
    if (sd && sd.picks.length) sdStop();
    if (bc && bc.picks.length) bcStop();
    if (noteTool && noteTool.tip) noteStop();
    if (exDraw) exStopDraw();
  }
  if (was && ![sec, det, sd, bc, noteTool, exDraw].some(Boolean)) say('');
}

// ---- sign-in (ADR-128, ADR-130): only sparkCAD Engineers get past the card; the server decides who is one.
// Anyone else sees only the message and a link to sparkCAD, where Read-only users view and download drawings.
function signin() {
  var a = scene.access;
  $('signin').hidden = !scene.locked;
  var inside = a && a.email && !scene.locked;
  $('who').innerHTML = inside ? icon('user') + '<span>' + esc(a.email) + '</span>' : '';
  $('who').title = inside ? 'Signed in: ' + a.email + ', ' + a.label : '';
  $('signout').hidden = !inside;
  if (!scene.locked) return false;
  $('signin-msg').textContent = a.message;
  $('signin-msg').className = 'muted';
  sparkcadLink(a);
  $('signin-fields').hidden = !a.can_sign_in;
  $('signin-hours').textContent = a.remembers ? 'This PC remembers you, so you type the password once.'
    : 'This PC cannot remember the sign-in, so it lasts until the editor closes.';
  ($('signin-email').value ? $('signin-password') : $('signin-email')).focus();
  return true;
}

function sparkcadLink(a) {
  var url = a && a.sparkcad_url;
  $('signin-link').hidden = !url;
  if (url) $('signin-sparkcad').href = url;
}

// Sign out (ADR-212): on this PC only, for Fusion and every editor window; sparkCAD in the browser stays signed in.
$('signout').addEventListener('click', function () {
  if (window.confirm('Sign out of sparkCAD on this PC? Fusion and every drawing editor window will ask for the '
                     + 'password again. Your changes are kept.')) run('sign_out', {});
});

$('signin-form').addEventListener('submit', function (e) {
  e.preventDefault();
  var email = $('signin-email').value, password = $('signin-password').value;
  $('signin-password').value = '';
  $('signin-msg').textContent = 'Signing in\u2026';
  $('signin-msg').className = 'muted';
  run('sign_in', {email: email, password: password}, function (r) {
    if (r && r.signed_in && !r.signed_in.can_view) {
      $('signin-msg').textContent = r.signed_in.message;
      $('signin-msg').className = 'muted bad';
      sparkcadLink(r.signed_in);
    } else {
      say('Signed in as ' + esc(r.signed_in.email) + ' (' + esc(r.signed_in.label) + ').');
    }
  });
});

function frameById(id) {
  return (scene.frames || []).filter(function (f) { return f.id === id; })[0] || null;
}

// ---- the sheet ----
function draw() {
  var host = $('sheet'), left = host.scrollLeft, top = host.scrollTop;
  host.innerHTML = scene.svg;
  var svg = host.querySelector('svg');
  sizeSheet();
  host.scrollLeft = left;
  host.scrollTop = top;
  overlay(svg);
  dimOverlay(svg);
  svg.addEventListener('pointerdown', onDown);
  if (exDraw) svg.classList.add('ex-drawing');
  if (balMode) svg.classList.add('balloon-mode');
  if (sd) { svg.classList.add('sd-on'); sdDraw(); }
  if (sec) { svg.classList.add('sec-on'); secDraw(); }
  if (det) { svg.classList.add('sec-on'); detDraw(); }
  noteOverlay(svg);
  weldOverlay(svg);
  if (noteTool) { svg.classList.add('note-on'); noteDraw(); }
  revOverlay(svg);
  if (revTool) svg.classList.add('revmark-on');
  svg.addEventListener('dblclick', function (e) {
    if (sec) { e.preventDefault(); secFinish(); }
    else if (bc) { e.preventDefault(); bcFinish(); }
  });
  if (bc) { svg.classList.add('sd-on'); bcDraw(); }
  notesOverlay(svg);
  picksOverlay();
  svg.addEventListener('pointermove', onMove);
  svg.addEventListener('pointermove', balHover);
  svg.addEventListener('pointerup', onUp);
  svg.addEventListener('contextmenu', function (e) {
    if (sd) { sdLock(svg, e); e.preventDefault(); return; }
    if (bc) { e.preventDefault(); bcFinish(); return; }
    if (e.target.closest('[data-key]')) { onRowMenu(e); return; }
    e.preventDefault();
    sheetMenu(svg, e);
  });
  header();
  tabs();
  modelViews();
  explodedViews();
  viewPanel();
  picksPanel();
  newViewPanel();
  scales();
  dimPanel();
  notePanel();
  weldmentPanel();
  revPanel();
  rtFill();
  part();
  list();
  processRows();
  numberedNotes();
  sheetMetal();
  status();
  sidebar();
}

var scaleClickAt = 0;     // the last click on the title block's SCALE box

function inBox(at, b) {
  return !!b && at.x >= b[0] && at.x <= b[0] + b[2] && at.y >= b[1] && at.y <= b[1] + b[3];
}

// Double-click SCALE in the title block: this sheet's scale, ready to pick (ADR-209).
function sheetScaleEdit() {
  showTab('sheet');
  $('s-scale').open = true;
  var sel = document.querySelector('#scales select');
  sel.scrollIntoView({block: 'nearest'});
  sel.focus();
}

function sizeSheet() {
  var host = $('sheet');
  var svg = host.querySelector('svg');
  if (!svg) return;
  host.className = zoom === 'fit' ? 'fit' : '';
  if (zoom === 'fit') {
    svg.style.width = '';
    svg.style.height = '';
  } else {
    // CSS millimetres: at 100% the sheet is drawn at its paper size.
    svg.style.width = (scene.sheet.width * parseFloat(zoom)) + 'mm';
    svg.style.height = (scene.sheet.height * parseFloat(zoom)) + 'mm';
  }
}

function overlay(svg) {
  var H = scene.sheet.height;
  var g = document.createElementNS(NS, 'g');
  g.setAttribute('id', 'overlay');
  (scene.frames || []).forEach(function (f) {
    var r = document.createElementNS(NS, 'rect');
    r.setAttribute('class', 'vframe' + (f.id === scene.selected_view ? ' sel' : ''));
    var gap = 1.5;                                  // sheet mm: the frame never covers the view's outermost lines
    r.setAttribute('x', f.x - gap);
    r.setAttribute('y', H - (f.y + f.h) - gap);
    r.setAttribute('width', f.w + 2 * gap);
    r.setAttribute('height', f.h + 2 * gap);
    r.setAttribute('data-view', f.id);
    var t = document.createElementNS(NS, 'title');
    t.textContent = f.label;
    r.appendChild(t);
    g.appendChild(r);
    drawingBadge(g, f, H);
  });
  if (scene.drawing && scene.drawing.waiting.length) {      // the badge says it; the warning would print under it
    svg.querySelectorAll('text').forEach(function (t) { if (/^Out of date:/.test(t.textContent)) t.style.display = 'none'; });
  }
  viewsWaiting();
  // BOM rows, table bands and balloons stay on top so they can still be clicked.
  var first = svg.querySelector('[data-balloon], [data-drag], [data-key]');
  if (first) svg.insertBefore(g, first); else svg.appendChild(g);
}

// ---- views drawn in the background (ADR-176): a badge on the view until its lines land; the page stays free ----
var vw = {timer: null, version: -1};

function drawingBadge(g, f, H) {
  var d = scene.drawing || {waiting: [], failed: {}};
  var waiting = d.updating || d.waiting.indexOf(f.id) >= 0;
  var failed = d.failed[f.id];
  if (!waiting && !failed) return;
  var cx = f.x + f.w / 2, cy = H - (f.y + f.h / 2);
  if (f.h <= 1) cy -= 8;      // a new view has no size yet: stay clear of its caption
  var box = document.createElementNS(NS, 'g');
  box.setAttribute('class', 'vbadge' + (failed ? ' bad' : ''));
  box.setAttribute('data-view', f.id);
  var r = document.createElementNS(NS, 'rect');
  var w = failed ? 44 : 34;
  [['x', cx - w / 2], ['y', cy - 5], ['width', w], ['height', 10], ['rx', 2]].forEach(function (a) { r.setAttribute(a[0], a[1]); });
  var t = document.createElementNS(NS, 'text');
  t.setAttribute('x', cx + (failed ? 0 : 3));
  t.setAttribute('y', cy + 1.4);
  t.textContent = failed ? 'Could not be drawn' : d.updating || d.now === f.id ? 'Drawing…' : 'Waiting…';
  box.appendChild(r);
  box.appendChild(t);
  if (failed) {
    var tip = document.createElementNS(NS, 'title');
    tip.textContent = failed;
    box.appendChild(tip);
  } else {
    var c = document.createElementNS(NS, 'circle');
    [['cx', cx - 11], ['cy', cy], ['r', 2]].forEach(function (a) { c.setAttribute(a[0], a[1]); });
    box.appendChild(c);
  }
  g.appendChild(box);
}

function viewsWaiting() {
  clearTimeout(vw.timer);
  var d = scene.drawing;
  if (vw.updating && d && !d.updating) vw.report = d.report || {};
  vw.updating = !!(d && d.updating);
  if (!d || !(d.waiting.length || d.now || d.updating)) return;
  vw.version = d.version;
  vw.timer = setTimeout(vwAsk, 700);
}

function nowDrawing(id) {         // the badge of the view being drawn says so, without loading the sheet again
  scene.drawing.now = id;
  document.querySelectorAll('.vbadge:not(.bad)').forEach(function (b) {
    b.querySelector('text').textContent = b.getAttribute('data-view') === id ? 'Drawing\u2026' : 'Waiting\u2026';
  });
}

function vwAsk() {
  fetch('/api/drawing').then(function (r) { return r.json(); }).then(function (got) {
    if (got.version === vw.version && scene.drawing && !scene.drawing.updating && got.now !== scene.drawing.now) nowDrawing(got.now);
    if (got.version === vw.version || drag || exDraw) { vw.timer = setTimeout(vwAsk, 700); return; }
    queue = queue.then(function () {
      return fetch('/api/scene').then(function (r) { return r.json(); }).then(function (next) { load(next, true); });
    }).catch(function () { vw.timer = setTimeout(vwAsk, 2000); });
  }).catch(function () { vw.timer = setTimeout(vwAsk, 2000); });
}

function point(svg, e) {
  var pt = svg.createSVGPoint();
  pt.x = e.clientX;
  pt.y = e.clientY;
  return pt.matrixTransform(svg.getScreenCTM().inverse());
}

function followers(id) {
  // The view and every linked descendant: what moves with it.
  var out = [id];
  for (var i = 0; i < out.length; i++) {
    (scene.frames || []).forEach(function (f) {
      if (f.link.linked && f.link.parent === out[i] && out.indexOf(f.id) < 0) out.push(f.id);
    });
  }
  return out;
}

function onDown(e) {
  var svg = e.currentTarget;
  if (e.button) return;  // right-click opens the BOM row menu (contextmenu)
  if (exDraw) { exClick(svg, e); e.preventDefault(); return; }
  if (sec) { secClick(svg, e); e.preventDefault(); return; }
  if (det) { detClick(svg, e); e.preventDefault(); return; }
  if (noteTool) { noteClick(svg, e); e.preventDefault(); return; }
  var revHit = e.target.closest('[data-revmark]');
  if (revTool && !revHit) { revClick(svg, e); e.preventDefault(); return; }
  if (balMode && !e.target.closest('[data-balloon]')) { balClick(svg, e); e.preventDefault(); return; }
  if (sd) { sdClick(svg, e); e.preventDefault(); return; }
  if (bc) { bcClick(svg, e); e.preventDefault(); return; }
  if (!revTool && arrangeDown(svg, e)) { e.preventDefault(); return; }
  if (!revTool && notesDown(svg, e)) { e.preventDefault(); return; }
  var ordHit = e.target.closest('[data-ord]');
  if (ordHit && !revTool) { drag = {mode: 'ord', i: +ordHit.getAttribute('data-ord'), start: point(svg, e)}; e.preventDefault(); return; }
  var sizeHit = e.target.closest('[data-size]');
  if (sizeHit && !revTool) { sizeOpen(sizeHit.getAttribute('data-size')); e.preventDefault(); return; }
  var dimHit = e.target.closest('[data-dim]');
  var noteHit = e.target.closest('[data-note]');
  var weldHit = e.target.closest('[data-weld-id]');
  var view = e.target.closest('[data-view]');
  var head = e.target.closest('[data-drag]');
  var balloon = e.target.closest('[data-balloon]');
  if (!balloon) balSel = null;
  var row = e.target.closest('[data-key]');
  var start = point(svg, e);
  if (revHit) {
    var m0 = revMarkById(revHit.getAttribute('data-revmark'));
    drag = {mode: 'rev', id: m0.id, x: m0.x, y: m0.y, start: start, last: start, moved: false};
  } else if (head) {
    drag = {mode: 'bom', id: head.getAttribute('data-drag'), x1: parseFloat(head.getAttribute('data-x1')),
            ytop: parseFloat(head.getAttribute('data-ytop')), start: start, last: start, moved: false};
  } else if (balloon) {
    drag = {mode: 'balloon', id: balloon.getAttribute('data-balloon'),
            x: parseFloat(balloon.getAttribute('data-x')), y: parseFloat(balloon.getAttribute('data-y')),
            ax: parseFloat(balloon.getAttribute('data-ax')), ay: parseFloat(balloon.getAttribute('data-ay')),
            start: start, last: start, moved: false};
  } else if (row) {
    drag = {mode: 'row', key: row.getAttribute('data-key'), start: start};
    return;
  } else if (weldHit) {
    drag = {mode: 'weld', id: weldHit.getAttribute('data-weld-id'), el: weldHit, start: start, last: start, moved: false};
  } else if (noteHit) {
    drag = {mode: 'note', id: noteHit.getAttribute('data-note'), el: noteHit, start: start, last: start, moved: false};
  } else if (dimHit) {
    drag = {mode: 'dim', id: dimHit.getAttribute('data-dim'), el: dimHit, start: start, last: start, moved: false};
  } else if (view) {
    var f = frameById(view.getAttribute('data-view'));
    drag = {mode: 'view', frame: f, ids: followers(f.id), start: start, last: start, moved: false};
  } else {
    drag = {mode: 'blank', start: start, last: start, moved: false};
  }
  svg.setPointerCapture(e.pointerId);
  e.preventDefault();
}

function viewDelta(svg, d, e) {
  var dx = d.last.x - d.start.x;
  var dy = -(d.last.y - d.start.y);
  var link = d.frame.link;
  if (link.linked) {
    if (link.side === 'left' || link.side === 'right') dy = 0; else dx = 0;
  }
  if (e.altKey) { clearGuides(); return {dx: dx, dy: dy}; }   // Alt: no snapping
  var across = !link.linked || link.side === 'left' || link.side === 'right';
  return snapDrag(svg, d.frame, dx, dy, d.ids, {x: across, y: !link.linked || !across});
}

function onMove(e) {
  if (sd) { sdHover(e.currentTarget, e); return; }
  if (bc) { bcHover(e.currentTarget, e); return; }
  if (sec) { secMove(e.currentTarget, e); return; }
  if (det) { detMove(e.currentTarget, e); return; }
  if (noteTool) { noteMove(e.currentTarget, e); return; }
  if (!drag || !drag.last) return;
  var p = point(e.currentTarget, e);
  if (Math.hypot(p.x - drag.start.x, p.y - drag.start.y) > 0.5) drag.moved = true;
  drag.last = p;
  arrangeMove(e.currentTarget, e);
  notesMove(e.currentTarget, e);
  if ((drag.mode === 'note' || drag.mode === 'weld') && drag.moved) {
    drag.el.setAttribute('transform', 'translate(' + (p.x - drag.start.x) + ' ' + (p.y - drag.start.y) + ')');
    drag.el.classList.add('sel');
  }
  if (drag.mode === 'dim' && drag.moved) {
    drag.el.setAttribute('transform', 'translate(' + (p.x - drag.start.x) + ' ' + (p.y - drag.start.y) + ')');
    drag.el.classList.add('sel');
  }
  if (drag.mode === 'view' && drag.moved) {
    var d = viewDelta(e.currentTarget, drag, e);
    overTab(e);
    drag.ids.forEach(function (id) {
      var r = document.querySelector('[data-view="' + id + '"]');
      if (r) {
        r.setAttribute('transform', 'translate(' + d.dx + ' ' + (-d.dy) + ')');
        r.classList.add('ghost');
      }
    });
  }
}

function onUp(e) {
  if (!drag) return;
  var done = drag;
  drag = null;
  var p = point(e.currentTarget, e);
  if (arrangeUp(e.currentTarget, e, done) || notesUp(e.currentTarget, e, done)) return;
  if (done.mode === 'ord') {
    ordMenu(scene.ordinates[done.i], e.clientX, e.clientY);
    return;
  }
  if (done.mode === 'row') {
    if (Math.hypot(p.x - done.start.x, p.y - done.start.y) < 3) { showTab('bom', true); run('select_bom_row', {key: done.key}); }
    return;
  }
  if (done.mode === 'blank') {
    // a second click within 450 ms is a double-click (the sheet is redrawn between clicks)
    var t1 = Date.now(), onScale = !done.moved && inBox({x: p.x, y: scene.sheet.height - p.y}, scene.scale_box);
    if (onScale && t1 - scaleClickAt < 450) { sheetScaleEdit(); return; }
    scaleClickAt = onScale ? t1 : 0;
    if (clearPicks()) return;
    pickOnly();
    draw();
    tabBack();
    return;
  }
  if (done.mode === 'rev') {
    pickOnly('rev', done.id);
    if (!done.moved) { draw(); showTab('props', true); return; }
    run('move_rev_mark', {id: done.id, x: round4(done.x + (p.x - done.start.x)), y: round4(done.y - (p.y - done.start.y))});
    return;
  }
  if (done.mode === 'weld') { weldUp(done, p); return; }
  if (done.mode === 'note') {
    pickOnly('note', done.id);
    if (!done.moved) {
      // a second click within 450 ms is a double-click: edit the text (the sheet is redrawn between clicks)
      var now = Date.now(), again = noteClickAt && noteClickAt.id === done.id && now - noteClickAt.t < 450;
      noteClickAt = {id: done.id, t: now};
      draw();
      showTab('props', true);
      if (again) rtOpen(done.id);
      return;
    }
    var n0 = noteById(done.id);
    run('move_text_note', {id: done.id, x: round4(n0.x + (p.x - done.start.x)), y: round4(n0.y - (p.y - done.start.y))});
    return;
  }
  if (done.mode === 'dim') {
    pickOnly('dim', done.id);
    if (!done.moved) { draw(); showTab('props', true); return; }
    // the text's own spot moves by the drag: the engine puts a length dimension's line through the new spot
    var d0 = (scene.dimensions || []).concat(scene.callouts || []).filter(function (x) { return x.id === done.id; })[0];
    if (!d0 || !d0.spot) return;
    var at = {x: d0.spot[0] + (p.x - done.start.x), y: d0.spot[1] - (p.y - done.start.y)};
    run('move_annotation', {id: done.id, x: at.x, y: at.y});
    return;
  }
  if (done.mode === 'view') {
    if (!done.moved) { showTab('props', true); run('select_view', {id: done.frame.id}); return; }
    var d = viewDelta(e.currentTarget, done, e);
    clearGuides();
    run('drag_view', {id: done.frame.id, dx: d.dx, dy: d.dy});
    return;
  }
  if (!done.moved) {
    if (done.mode === 'balloon') {
      pickOnly('balloon', done.id);
      draw();
      say('Drag the blue dot to put it on another part.');
    }
    return;
  }
  var dx = done.last.x - done.start.x;
  var dy = -(done.last.y - done.start.y);
  if (done.mode === 'balloon') {
    run('move_balloon', {id: done.id, x: done.x + dx, y: done.y + dy, ax: done.ax, ay: done.ay});
  } else {
    run('move_bom', {id: done.id, x1: done.x1 + dx, ytop: done.ytop + dy});
  }
}

// ---- sidebar tabs (ADR-163): five fixed tabs. Clicking something on the sheet opens its tab, as SOLIDWORKS opens the
// PropertyManager, and letting go of it goes back to the tab that was open. ----
var side = {tab: 'views', back: null, model: false, picked: false};

function remember(key, value) {
  try {
    if (value === undefined) return window.localStorage.getItem('srdp.' + key);
    window.localStorage.setItem('srdp.' + key, value);
  } catch (err) { /* no storage: the page starts with its defaults */ }
  return null;
}

function showTab(name, auto) {
  if (auto && side.tab !== name && side.back === null) side.back = side.tab;
  if (!auto) { side.back = null; remember('tab', name); }
  side.tab = name;
  Array.prototype.forEach.call(document.querySelectorAll('[data-tab]'), function (b) {
    b.setAttribute('aria-selected', String(b.getAttribute('data-tab') === name));
  });
  Array.prototype.forEach.call(document.querySelectorAll('[data-pane]'), function (p) {
    p.hidden = p.getAttribute('data-pane') !== name;
  });
}

function tabBack() {
  if (side.back !== null) { var to = side.back; showTab(to); }
}

function badge(name, n) {
  var b = document.querySelector('[data-tab="' + name + '"] .badge');
  b.hidden = !n;
  b.textContent = n > 99 ? '99+' : n;
}

// Rebuild is due: the model changed, or an older version drew the views (ADR-264, ADR-298).
function toUpdate() { return !!(scene.model_changed || scene.views_old); }

function sidebar() {
  $('delete-view').disabled = !(picks.length || singlePick());
  var picked = ['view-tools', 'dim-tools', 'note-tools', 'weld-tools', 'rev-mark-tools', 'many-tools'].some(function (id) { return !$(id).hidden; });
  $('props-none').hidden = picked;
  if (side.picked && !picked && side.tab === 'props') tabBack();
  side.picked = picked;
  var sugs = (scene.suggestions || []).length;
  $('sugs-box').hidden = !sugs;
  var n = ['checks', 'rev-missing', 'layout-problems'].reduce(function (sum, id) { return sum + $(id).children.length; }, sugs) +
    (toUpdate() ? 1 : 0);
  $('checks-none').hidden = n > 0;
  badge('checks', n);
  badge('bom', (scene.bom_review || []).length);
  if (toUpdate() && !side.model) showTab('checks', true);
  side.model = toUpdate();
}

Array.prototype.forEach.call(document.querySelectorAll('[data-tab]'), function (b) {
  b.addEventListener('click', function () { showTab(b.getAttribute('data-tab')); });
});
Array.prototype.forEach.call(document.querySelectorAll('details.sec'), function (d) {
  var kept = remember('open.' + d.id);
  if (kept !== null) d.open = kept === '1';
  d.addEventListener('toggle', function () { remember('open.' + d.id, d.open ? '1' : '0'); });
});
showTab(document.querySelector('[data-tab="' + remember('tab') + '"]') ? remember('tab') : 'views');

// ---- header and sheet tabs ----
function header() {
  var f = $('file');
  f.textContent = scene.file.name || 'Not saved yet';
  f.title = scene.file.path || '';
  f.className = scene.file.dirty && scene.file.name ? 'dirty' : '';
  $('undo').disabled = !scene.can_undo;
  $('redo').disabled = !scene.can_redo;
  $('look-only').hidden = !scene.view_only;
  $('look-only-text').textContent = scene.view_only ? scene.view_only.text : '';
  document.title = (scene.view_only ? 'VIEW ONLY ' : '') + (scene.file.dirty ? '* ' : '') + (scene.file.name || 'Drawing') + ' - SR Drawing Editor';
}

function tabs() {
  var box = $('tabs');
  box.innerHTML = '';
  scene.sheets.forEach(function (sh) {
    var b = document.createElement('button');
    b.type = 'button';
    b.textContent = sh.name || sh.id;
    b.setAttribute('role', 'tab');
    b.setAttribute('data-sheet', sh.id);
    b.setAttribute('aria-selected', String(sh.id === scene.sheet.id));
    if (sh.id === scene.sheet.id) b.className = 'on';
    b.addEventListener('click', function () { run('set_sheet', {sheet: sh.id}); });
    box.appendChild(b);
  });
  $('remove-sheet').disabled = scene.sheet.id === scene.first_sheet;
  $('remove-sheet').title = scene.sheet.id === scene.first_sheet ?
    'Sheet 1 carries the full title block and stays' : 'Remove this sheet and everything on it';
}

// ---- Model views panel (ADR-120): every view the model offers, drawn in the background; drag one onto the sheet ----
var mv = {version: -1, state: null, pictures: {}, timer: null, asking: false, shown: ''};
var MV_DRAG = 'application/x-srdp-model-view';

function mvAsk() {
  if (mv.asking) return;
  mv.asking = true;
  fetch('/api/model-views').then(function (r) { return r.json(); }).then(function (got) {
    mv.asking = false;
    mv.version = got.version;
    mv.state = got.state;
    mv.pictures = got.pictures || {};
    modelViews();
  }).catch(function () { mv.asking = false; });
}

function mvPicture(pic) {
  var svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 ' + pic.w + ' ' + pic.h);
  [['thin', pic.thin], ['dash', pic.dash], ['vis', pic.d]].forEach(function (p) {
    if (!p[1]) return;
    var path = document.createElementNS(NS, 'path');
    path.setAttribute('class', p[0]);
    path.setAttribute('d', p[1]);
    svg.appendChild(path);
  });
  return svg;
}

function modelViews() {
  var box = scene && scene.model_views;
  var grid = $('mv-grid');
  var info = $('mv-info');
  if (!box) return;
  if (box.version > mv.version) mvAsk();  // versions only grow; the pictures answer may be newer than the scene
  var state = mv.state || box.state;
  clearTimeout(mv.timer);
  if (state === 'building') mv.timer = setTimeout(mvAsk, 1500);
  if (!box.model) {
    info.textContent = 'No model open';
    info.title = 'Open the drawing with SR Drawing in Fusion, or From vault, to add views';
  } else if (state === 'failed') {
    info.textContent = 'The views could not be drawn: ' + (box.error || 'engine error');
  } else if (state === 'building') {
    info.textContent = 'Drawing views…';
  } else {
    info.textContent = '';
  }
  // Rebuild the cards only when something they show changed, so a card is never swapped out under the mouse.
  var shown = JSON.stringify([state, box.model, mv.version, box.views]);
  if (shown === mv.shown) return;
  mv.shown = shown;
  grid.innerHTML = '';
  box.views.forEach(function (v) {
    var card = document.createElement('div');
    var pic = mv.pictures[v.view];
    card.className = 'mv-card' + (pic ? '' : ' wait') + (v.on_sheet ? ' placed' : '');
    card.setAttribute('data-model-view', v.view);
    card.title = v.label + (v.custom ? ' (custom view saved in the model)' : '') +
      (v.on_sheet ? ' - already on the drawing' : '');
    if (pic) {
      card.appendChild(mvPicture(pic));
    } else {
      var w = document.createElement('div');
      w.className = 'mv-wait';
      w.textContent = box.model ? 'drawing…' : '';
      card.appendChild(w);
    }
    var name = document.createElement('div');
    name.className = 'mv-name';
    name.textContent = v.label;
    card.appendChild(name);
    if (v.custom) {
      var c = document.createElement('span');
      c.className = 'mv-custom';
      c.textContent = 'custom';
      card.appendChild(c);
    }
    card.draggable = !!(box.model && pic);
    card.addEventListener('dragstart', function (e) {
      e.dataTransfer.setData(MV_DRAG, v.view);
      e.dataTransfer.effectAllowed = 'copy';
    });
    card.addEventListener('dblclick', function () {
      if (!box.model || !pic) return;
      run('place_model_view', {view: v.view});
    });
    grid.appendChild(card);
  });
}

(function () {
  var host = $('sheet');
  host.addEventListener('dragover', function (e) {
    if (Array.prototype.indexOf.call(e.dataTransfer.types, MV_DRAG) < 0) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
    host.classList.add('drop-on');
  });
  host.addEventListener('dragleave', function () { host.classList.remove('drop-on'); });
  host.addEventListener('drop', function (e) {
    host.classList.remove('drop-on');
    var view = e.dataTransfer.getData(MV_DRAG);
    var svg = host.querySelector('svg');
    if (!view || !svg) return;
    e.preventDefault();
    var p = point(svg, e);
    run('place_model_view', {view: view, x: p.x, y: scene.sheet.height - p.y});
  });
})();

// ---- Exploded views (ADR-123): sparkCAD's explode planner runs here, in a worker, on the engine's model copy ----
var ex = {planning: false, version: -1, error: null, shown: '', timer: null, replanned: false};
var EX_DRAG = 'application/x-srdp-exploded-view';
var exDraw = null;  // {id, a} while "Draw explode line" waits for the clicks

var EX_WORKER = [
  'self.onmessage = function (e) {',
  '  try {',
  '    importScripts(e.data.planner);',
  '    fetch(e.data.copy).then(function (r) {',
  '      if (!r.ok) throw new Error("the model copy is not ready");',
  '      return r.arrayBuffer();',
  '    }).then(function (buf) {',
  '      var plan = SRExplode.planDrawing(buf, "model.glb", e.data.hardware, e.data.whole);',
  '      delete plan.file;',
  '      plan.whole = e.data.whole;',
  '      self.postMessage({plan: plan});',
  '    }).catch(function (err) { self.postMessage({error: String(err && err.message || err)}); });',
  '  } catch (err) { self.postMessage({error: String(err && err.message || err)}); }',
  '};'].join('\n');

function exPlan(box) {
  if (ex.planning) return;
  ex.planning = true;
  ex.version = box.version;
  ex.error = null;
  var url = URL.createObjectURL(new Blob([EX_WORKER], {type: 'application/javascript'}));
  var worker = new Worker(url);
  worker.onmessage = function (m) {
    worker.terminate();
    URL.revokeObjectURL(url);
    planned(m);
  };
  function planned(m) {
    if (scene.drawing && scene.drawing.updating) { setTimeout(function () { planned(m); }, 700); return; }     // a Rebuild draws the views
    ex.planning = false;
    ex.replanned = false;
    if (m.data.error) { ex.error = m.data.error; run('explode_plan', {error: m.data.error}); return; }
    run('explode_plan', {plan: m.data.plan}, function (made) {
      if (made && made.added) say('Exploded view added on ' + made.added + '.');
      // Views planned for another version of the model, by another planner version or for the old parts list take the new plan
      // (their hand lines stay).
      if (scene.explode && scene.explode.stale.length && !ex.replanned) {
        ex.replanned = true;
        run('replan_exploded', {}, function (r) {
          var gone = [];
          Object.keys((r && r.gone) || {}).forEach(function (vid) { gone = gone.concat(r.gone[vid]); });
          if (gone.length) showError(new Error('The model changed: hand-edited explode steps were kept, but these parts are gone from it: ' + gone.join(', ') + '. Check the exploded view.'));
        });
      }
    });
  }
  worker.postMessage({planner: location.origin + '/explode-planner.js', copy: location.origin + '/api/explode/copy.glb',
                      hardware: box.hardware || [], whole: box.whole || []});
  explodedViews();
}

function explodedViews() {
  var box = scene && scene.explode;
  var grid = $('ex-grid');
  var info = $('ex-info');
  if (!box) return;
  // one part cannot be exploded: nothing to offer
  $('s-exploded').hidden = $('s-states').hidden = !!box.planned && (box.parts || 0) < 2 && !(box.states || []).length;
  clearTimeout(ex.timer);
  if (box.state === 'building') {
    ex.timer = setTimeout(function () {
      fetch('/api/scene').then(function (r) { return r.json(); }).then(function (next) {
        if (!drag && !exDraw) load(next, true);
      }).catch(function () {});
    }, 2000);
  }
  if (box.state === 'ready' && !box.planned && !ex.planning && !ex.error && ex.version !== box.version) exPlan(box);
  if (box.state === 'ready' && box.relines && box.relines.length) exRelines(box.relines);
  if (!box.model) {
    info.textContent = 'No model open';
  } else if (box.state === 'no_planner') {
    info.textContent = 'The explode planner is missing from this install. Update SR Tools to repair it.';
  } else if (box.state === 'failed' || ex.error) {
    info.textContent = 'Exploded views could not be planned: ' + (ex.error || box.error || 'engine error');
  } else if (box.state === 'building') {
    info.textContent = 'Reading the model…';
  } else if (ex.planning || !box.planned) {
    info.textContent = 'Planning the explode (' + (box.parts || 0) + ' parts)…';
  } else {
    info.textContent = box.stale.length ? box.stale.length + ' placed view(s) were planned for another version of the model.' : '';
  }
  var shown = JSON.stringify([box.state, box.views, box.states]);
  if (shown === ex.shown) return;
  ex.shown = shown;
  grid.innerHTML = '';
  (box.views || []).forEach(function (v) {
    var card = document.createElement('div');
    card.className = 'ex-card' + (v.on_sheet ? ' placed' : '');
    card.textContent = v.label;
    var n = document.createElement('span');
    n.className = 'ex-parts';
    n.textContent = v.parts + (v.parts === 1 ? ' part' : ' parts');
    card.appendChild(n);
    card.title = v.label + (v.on_sheet ? ' - already on the drawing' : '');
    card.draggable = true;
    card.addEventListener('dragstart', function (e) {
      e.dataTransfer.setData(EX_DRAG, v.id);
      e.dataTransfer.effectAllowed = 'copy';
    });
    card.addEventListener('dblclick', function () {
      run('place_exploded_view', {variant: v.id});
    });
    grid.appendChild(card);
  });
  explodeStates(box);
}

// ---- saved explode states (X4a, ADR-131): drag one onto the sheet to make a view ----
function explodeStates(box) {
  var grid = $('st-grid');
  var states = box.states || [];
  $('st-info').textContent = states.length ? '' : 'None';
  grid.innerHTML = '';
  states.forEach(function (s) {
    var card = document.createElement('div');
    card.className = 'st-card' + (s.on_sheet ? ' placed' : '');
    card.title = s.name + (s.hidden ? ' - ' + s.hidden + ' part(s) hidden' : '') + (s.on_sheet ? ' - on the drawing' : '') +
      (s.behind ? ' - planned for another version of the model' : '');
    var name = document.createElement('span');
    name.className = 'st-name';
    name.textContent = s.name + (s.on_sheet ? ' \u2713' : '');
    card.appendChild(name);
    [['3D', 'Edit this state in the 3D explode window', function () { x3dOpen(null, s.id); }],
     ['Rename', 'Rename this state', function () { stRename(card, s); }],
     ['\u2715', 'Delete this state (its views stay, as plain exploded views)', function () {
       run('delete_explode_state', {state: s.id}, function () { say('Explode state deleted. Undo puts it back.'); });
     }]].forEach(function (b) {
      var btn = document.createElement('button');
      btn.type = 'button'; btn.textContent = b[0]; btn.title = b[1];
      btn.addEventListener('click', function (e) { e.stopPropagation(); b[2](); });
      card.appendChild(btn);
    });
    card.draggable = true;
    card.addEventListener('dragstart', function (e) {
      e.dataTransfer.setData(EX_DRAG, 'state:' + s.id);
      e.dataTransfer.effectAllowed = 'copy';
    });
    card.addEventListener('dblclick', function () {
      run('place_exploded_view', {state: s.id});
    });
    grid.appendChild(card);
  });
}

function stRename(card, s) {
  var input = document.createElement('input');
  input.value = s.name;
  card.innerHTML = '';
  card.appendChild(input);
  input.focus();
  input.select();
  var done = false;
  var finish = function (save) {
    if (done) return;
    done = true;
    var name = input.value.trim();
    if (save && name && name !== s.name) run('rename_explode_state', {state: s.id, name: name});
    else { ex.shown = null; explodedViews(); }
  };
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') finish(true);
    if (e.key === 'Escape') finish(false);
    e.stopPropagation();
  });
  input.addEventListener('blur', function () { finish(true); });
}

(function () {
  var host = $('sheet');
  host.addEventListener('dragover', function (e) {
    if (Array.prototype.indexOf.call(e.dataTransfer.types, EX_DRAG) < 0) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
    host.classList.add('drop-on');
  });
  host.addEventListener('drop', function (e) {
    var id = e.dataTransfer.getData(EX_DRAG);
    var svg = host.querySelector('svg');
    if (!id || !svg) return;
    host.classList.remove('drop-on');
    e.preventDefault();
    var p = point(svg, e);
    say('Drawing the exploded view from the model…');
    var where = {x: p.x, y: scene.sheet.height - p.y};
    if (id.indexOf('state:') === 0) where.state = id.slice(6); else where.variant = id;
    run('place_exploded_view', where);
  });
})();

function exClick(svg, e) {
  var p = point(svg, e);
  var at = [p.x, scene.sheet.height - p.y];
  if (!exDraw.a) {
    exDraw.a = at;
    say('Click where the explode line ends. It runs along the nearest model axis. Esc cancels.');
    return;
  }
  var a = exDraw.a;
  var id = exDraw.id;
  exStopDraw();
  run('add_explode_line', {id: id, a: a, b: at});
}

// ---- balloons on parts (ADR-131, ADR-100): click a part on any view, its BOM item fills the balloon ----
var balMode = false;   // "Add balloons" is on
var balSel = null;     // the balloon last clicked, for Delete
var balAsk = null;     // the hover question in flight
var balNext = null;

function balView(e) {
  var v = e.target.closest('[data-view]');
  return v ? v.getAttribute('data-view') : null;
}

function balClick(svg, e) {
  var id = balView(e);
  if (!id) { say('Click on a part inside a view.'); return; }
  var p = point(svg, e);
  var at = {x: p.x, y: scene.sheet.height - p.y};
  // The server puts the bubble out past the drawing, clear of the parts and the other balloons.
  run('balloon_part', {view: id, x: at.x, y: at.y},
      function (r) { say('Balloon ' + esc(r.item) + ' on ' + esc(r.name) + '. Click another part, or Esc to stop.'); });
}

function balHover(e) {
  if (!balMode || drag) return;
  var id = balView(e);
  if (!id) return;
  var p = point(e.currentTarget, e);
  balNext = {view: id, x: p.x, y: scene.sheet.height - p.y};
  if (balAsk) return;
  var ask = function () {
    var q = balNext;
    balNext = null;
    balAsk = post('part_at', q).then(function (r) {
      var got = r.result || {};
      if (balMode) {
        say(got.solid == null ? 'No part here.' : got.bom_key ? esc(got.name) + ': item ' + esc(got.item)
            : esc(got.name) + ': no BOM row, so it cannot take a balloon');
      }
    }).catch(function () {}).then(function () {
      balAsk = null;
      if (balNext && balMode) ask();
    });
  };
  ask();
}

function balStop() {
  balMode = false;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.remove('balloon-mode');
  $('view-balloon').classList.remove('on');
}

function exStopDraw() {
  exDraw = null;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.remove('ex-drawing');
  $('ex-draw').classList.remove('on');
}

function exTools(f) {
  var tools = $('ex-tools');
  tools.hidden = !(f && f.kind === 'exploded');
  if (tools.hidden) return;
  $('ex-lines').value = f.explode_lines || 'simple';
  $('ex-direction').value = f.direction || 'trimetric';
  $('ex-direction').disabled = f.hand_lines > 0;
  $('ex-direction').title = f.hand_lines > 0 ? 'Delete the hand-drawn lines before turning the view' : '';
  $('ex-hand').disabled = (f.explode_lines || 'simple') === 'off';
  $('ex-undo-line').disabled = !f.hand_lines;
  $('ex-undo-line').lastElementChild.textContent = 'Last line' + (f.hand_lines ? ' (' + f.hand_lines + ')' : '');
}

// ---- 3D explode window (ADR-129, ADR-108 Phase 2): sparkCAD's own 3D scene, opened on one exploded view ----
var x3d = null;          // {id, ed (SRExplode3D editor), parts, filter} while the window is open
var x3dScript = null;    // promise: /explode-editor.js loaded
var AXIS = ['X', 'Y', 'Z'];

function x3dLoad() {
  if (!x3dScript) {
    x3dScript = new Promise(function (ok, fail) {
      var tag = document.createElement('script');
      tag.src = '/explode-editor.js';
      tag.onload = function () { ok(window.SRExplode3D); };
      tag.onerror = function () { x3dScript = null; fail(new Error('the 3D explode window script is missing from this install')); };
      document.head.appendChild(tag);
    });
  }
  return x3dScript;
}

function x3dCopy() {
  return fetch('/api/explode/copy.glb').then(function (r) {
    if (!r.ok) throw new Error('the model copy is not ready yet');
    return r.arrayBuffer();
  });
}

function x3dOpen(id, sid) {
  say('Opening the 3D explode window…');
  var ask = sid ? {state: sid} : {id: id};
  Promise.all([post('explode_editor_data', ask), x3dLoad(), x3dCopy()]).then(function (got) {
    var data = got[0].result;
    var lib = got[1];
    $('x3d').hidden = false;
    $('x3d-title').textContent = data.label || '';
    $('x3d-state').textContent = data.state ? 'State: ' + data.state.name + (id ? ' (changes show on all its views)' : '') :
      'Not a saved state';
    $('x3d-state-name').value = '';
    $('x3d-state-name').hidden = $('x3d-save-state').hidden = !id;
    $('x3d-lines').value = data.line_mode;
    $('x3d-filter').value = '';
    x3d = {id: id, sid: data.state ? data.state.id : null, ed: null, parts: [], version: data.version, angle: null};
    $('x3d-angle').setAttribute('aria-pressed', 'false');
    $('x3d-angle').lastElementChild.textContent = 'Use this angle';
    $('x3d-angle').disabled = !id;
    x3d.ed = lib.open($('x3d-host'), {copy: got[2], fileName: 'model.glb', paths: data.paths, planned: data.planned,
                                      shown: data.shown, holds: data.holds, blocks: data.blocks, picks: data.picks,
                                      edited: data.edited, hidden: data.hidden, lineMode: $('x3d-lines').value}, x3dState);
    x3dParts();
    x3dState(x3d.ed.state());
    say('');
  }).catch(function (err) { x3dClose(); showError(err); });
}

function x3dClose() {
  if (x3d && x3d.ed) x3d.ed.dispose();
  x3d = null;
  $('x3d').hidden = true;
}

function x3dParts() {
  if (!x3d || !x3d.ed) return;
  var want = $('x3d-filter').value.trim().toLowerCase();
  var sel = {};
  x3d.ed.state().selected.forEach(function (p) { sel[p.solid] = true; });
  var ul = $('x3d-parts');
  ul.innerHTML = '';
  var shown = 0;
  x3d.ed.parts().forEach(function (p) {
    if (!p.shown || (want && p.name.toLowerCase().indexOf(want) < 0) || shown >= 2000) return;
    shown++;
    var li = document.createElement('li');
    var eye = document.createElement('span');
    eye.className = 'x3d-eye';
    eye.textContent = p.hidden ? '\u25CB' : '\u25C9';
    eye.title = p.hidden ? 'Hidden: click to show it' : 'Shown: click to hide it';
    eye.addEventListener('click', function (e) { e.stopPropagation(); x3d.ed.setHidden([p.solid], !p.hidden); });
    li.appendChild(eye);
    li.appendChild(document.createTextNode(p.name));
    if (p.hidden) li.classList.add('hid');
    li.title = p.name + (p.edited ? ' - steps edited by hand' : '') + (p.pick === true ? ' - line always drawn' : p.pick === false ? ' - line never drawn' : '');
    if (p.edited || p.pick !== null) {
      var m = document.createElement('span');
      m.className = 'x3d-mark';
      m.textContent = (p.edited ? '✎' : '') + (p.pick === false ? ' —' : p.pick === true ? ' ―' : '');
      li.appendChild(m);
    }
    if (sel[p.solid]) li.classList.add('sel');
    li.addEventListener('click', function (e) {
      x3d.ed.select([p.solid], (e.ctrlKey || e.metaKey || e.shiftKey) ? 'toggle' : 'set');
    });
    li.addEventListener('dblclick', function () { x3d.ed.select([p.solid], 'set'); x3d.ed.scene.focusParts(['p' + p.solid]); });
    ul.appendChild(li);
  });
}

function x3dState(st) {
  if (!x3d) return;
  $('x3d-undo').disabled = !st.canUndo;
  $('x3d-redo').disabled = !st.canRedo;
  var dragBox = $('x3d-drag');
  dragBox.hidden = !st.drag;
  if (st.drag) dragBox.textContent = st.drag.axis < 0 ? 'Drag along an axis…' : AXIS[st.drag.axis] + ' ' + (st.drag.mm > 0 ? '+' : '') + st.drag.mm + ' mm';
  var n = st.selected.length;
  $('x3d-sel').textContent = n ? (n === 1 ? st.selected[0].name : n + ' parts: ' + st.selected.slice(0, 4).map(function (p) { return p.name; }).join(', ') + (n > 4 ? '…' : '')) :
    'Click a part';
  $('x3d-reset').disabled = !n;
  $('x3d-pick').disabled = !n;
  $('x3d-hide').disabled = !n;
  $('x3d-showall').disabled = !st.hidden;
  $('x3d-status').textContent = (st.edited ? st.edited + ' part(s) with hand-edited steps. ' : '') +
    (st.hidden ? st.hidden + ' part(s) hidden. ' : '') +
    (n > 1 ? 'Steps of the first selected part are listed; a drag moves every selected part.' : '');
  if (st.drag) return; // the lists stay put while dragging
  var ul = $('x3d-steps');
  ul.innerHTML = '';
  if (!n) { x3dParts(); return; }
  var solid = st.selected[0].solid;
  if (!st.steps.length) {
    var none = document.createElement('li');
    none.className = 'muted';
    none.textContent = 'No steps: this part stays put. Drag it to add one.';
    ul.appendChild(none);
  }
  st.steps.forEach(function (v, i) {
    var nz = [0, 1, 2].filter(function (j) { return Math.abs(v[j]) > 1e-6; });
    var k = nz.length === 1 ? nz[0] : -1;  // -1: along a screw's own (tilted) axis
    var len = k >= 0 ? v[k] : Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    var li = document.createElement('li');
    var lab = document.createElement('span');
    lab.textContent = (i + 1) + '.';
    var axis = document.createElement('select');
    AXIS.forEach(function (name, j) {
      var o = document.createElement('option');
      o.value = j; o.textContent = name; axis.appendChild(o);
    });
    if (k < 0) {
      var own = document.createElement('option');
      own.value = -1; own.textContent = 'Own axis'; own.title = "The screw's own axis, as planned";
      axis.appendChild(own);
    }
    axis.value = k;
    axis.addEventListener('change', function () { x3d.ed.setStepAxis(solid, i, Number(axis.value)); });
    var mm = document.createElement('input');
    mm.type = 'number'; mm.step = '1'; mm.value = Math.round(len * 100) / 100;
    mm.title = 'Length in mm along the axis; minus goes the other way; 0 deletes the step';
    mm.addEventListener('change', function () { x3d.ed.setStepLength(solid, i, Number(mm.value)); });
    var unit = document.createElement('span');
    unit.textContent = 'mm';
    li.appendChild(lab); li.appendChild(axis); li.appendChild(mm); li.appendChild(unit);
    [['↑', 'Earlier', function () { x3d.ed.moveStep(solid, i, -1); }],
     ['↓', 'Later', function () { x3d.ed.moveStep(solid, i, 1); }],
     ['✕', 'Delete this step', function () { x3d.ed.deleteStep(solid, i); }]].forEach(function (b) {
      var btn = document.createElement('button');
      btn.type = 'button'; btn.textContent = b[0]; btn.title = b[1];
      btn.addEventListener('click', b[2]);
      li.appendChild(btn);
    });
    ul.appendChild(li);
  });
  var parts = x3d.ed.parts();
  var picks = st.selected.map(function (p) { return parts.filter(function (q) { return q.solid === p.solid; })[0]; });
  var first = picks[0] ? picks[0].pick : null;
  var same = picks.every(function (q) { return q && q.pick === first; });
  $('x3d-pick').value = !same ? 'auto' : first === true ? 'on' : first === false ? 'off' : 'auto';
  x3dParts();
}

function x3dSelected() {
  return x3d && x3d.ed ? x3d.ed.state().selected.map(function (p) { return p.solid; }) : [];
}

function x3dDone(newState) {
  if (!x3d || !x3d.ed) return;
  var r = x3d.ed.result();
  var args = {paths: r.paths, picks: r.picks, pick_names: r.pick_names, edited: r.edited, hidden: r.hidden,
              hidden_names: r.hidden_names, lines: r.lines};
  if (x3d.id) args.id = x3d.id; else args.state = x3d.sid;
  if (x3d.angle && x3d.id) args.angle = x3d.angle;
  // A state keeps its line choice; a lone view keeps its own setting under View.
  if (x3d.sid || newState) args.line_mode = $('x3d-lines').value;
  if (newState) args.new_state = newState;
  x3dClose();
  say('Drawing the exploded view with the new steps…');
  run('set_explode_steps', args, function (res) {
    var n = (res && res.views) ? res.views.length : 0;
    say(newState ? 'Saved as explode state "' + esc(newState) + '". Drag it from the side panel to make more views.' :
        n > 1 ? 'Explode state updated: ' + n + ' views drawn again. Undo puts the old steps back.' :
        'Exploded view updated. Undo puts the old steps back.');
  });
}

// After a model change, views that kept hand-edited steps or line picks get their smart lines worked out again here.
var exReline = false;
function exRelines(ids) {
  if (exReline || !ids.length) return;
  exReline = true;
  var id = ids[0];
  Promise.all([post('explode_editor_data', {id: id}), x3dLoad(), x3dCopy()]).then(function (got) {
    var d = got[0].result;
    var lines = got[1].linesFor(got[2], 'model.glb', d.paths, d.shown, d.holds, d.blocks, d.picks, d.hidden || []);
    run('set_explode_steps', {id: id, paths: d.paths, picks: d.picks, pick_names: d.pick_names || {}, edited: d.edited,
                              hidden: d.hidden || [], hidden_names: d.hidden_names || {}, lines: lines},
        function () { exReline = false; });
  }).catch(function (err) { exReline = false; showError(err); });
}

// ---- side panel ----
var SIDE_WORD = {left: 'left of', right: 'right of', top: 'above', bottom: 'below'};

function viewPanel() {
  var f = frameById(scene.selected_view);
  $('view-tools').hidden = !f;
  // The toolbar's view tools stay in place and go grey when they cannot be used.
  Array.prototype.forEach.call(document.querySelectorAll('[data-side]'), function (b) {
    var to = b.getAttribute('data-side');
    b.disabled = !f || f.sides.indexOf(to) < 0;
    b.title = !f ? 'Projected view: select a view first' :
      b.disabled ? 'This view has no projected views' : 'Projected view ' + SIDE_WORD[to] + ' ' + f.label;
  });
  $('break-link').disabled = !f || !f.follows;
  secTools(f);
  detTools(f);
  if (!f) return;
  // A child view shows what its parent shows until Break link (ADR-209); its parent may be on another sheet.
  var p = f.follows ? frameById(f.follows) : null;
  var from = p ? p.label : 'its parent';
  var kids = scene.frames.filter(function (o) { return o.follows === f.id; }).map(function (o) { return o.label; });
  $('view-name').textContent = f.label;
  $('view-info').textContent = f.follows ? 'Follows ' + from : kids.length ? 'Parent view' : 'Independent';
  $('view-info').title = f.follows ? 'Scale and display come from ' + from + '. Break link makes this view independent.' :
    kids.length ? 'Drives ' + kids.join(', ') : 'Its own scale and display';
  var opts = scene.display_options || {};
  var detail = f.kind === 'detail';
  sheetChoices($('view-sheet'));
  ['style', 'quality'].forEach(function (field) {
    var sel = $('view-' + field);
    sel.innerHTML = '';
    (opts[field] || []).forEach(function (pair) {
      var o = document.createElement('option');
      o.value = pair[0];
      o.textContent = pair[1];
      sel.appendChild(o);
    });
    sel.value = f[field];
    sel.disabled = detail || !!f.follows;
    sel.title = detail ? 'A detail view shows its parent view; set the display on the parent' :
      f.follows ? 'Set on ' + from + ', or Break link' : '';
  });
  var real = $('view-real-threads');
  real.checked = !!f.real_threads;
  real.disabled = !(detail || f.kind === 'section');
  exTools(f);
}

function setDisplay(field) {
  var args = {id: scene.selected_view};
  args[field] = $('view-' + field).value;
  run('set_view_display', args);
}

function scaleRow(title, current, own, onPick, withSheet, sheetScale) {
  var row = document.createElement('div');
  row.className = 'row scale-row';
  var name = document.createElement('span');
  name.textContent = title;
  var sel = document.createElement('select');
  sel.setAttribute('aria-label', title);
  var opts = (scene.views.options || []).slice();
  if (withSheet) {
    var o = document.createElement('option');
    o.value = 'sheet';
    o.textContent = 'Sheet (' + sheetScale + ')';
    sel.appendChild(o);
  }
  var known = !own || opts.indexOf(own) >= 0;
  opts.forEach(function (label) {
    var o2 = document.createElement('option');
    o2.value = label;
    o2.textContent = label;
    sel.appendChild(o2);
  });
  var co = document.createElement('option');
  co.value = 'custom';
  co.textContent = known ? 'Custom…' : 'Custom (' + own + ')';
  sel.appendChild(co);
  sel.value = withSheet ? (own ? (known ? own : 'custom') : 'sheet') : (known ? current : 'custom');
  var box = document.createElement('div');
  box.className = 'custom';
  box.hidden = sel.value !== 'custom';
  var input = document.createElement('input');
  input.placeholder = '1:30';
  input.value = known ? '' : (own || current);
  var set = document.createElement('button');
  set.type = 'button';
  set.textContent = 'Set';
  set.addEventListener('click', function () { if (input.value) onPick(input.value); });
  input.addEventListener('keydown', function (e) { if (e.key === 'Enter' && input.value) { e.preventDefault(); onPick(input.value); } });
  box.appendChild(input);
  box.appendChild(set);
  sel.addEventListener('change', function () {
    if (sel.value === 'custom') { box.hidden = false; input.focus(); return; }
    onPick(sel.value);
  });
  row.appendChild(name);
  row.appendChild(sel);
  row.appendChild(box);
  return row;
}

$('sheet-size').addEventListener('change', function (e) {
  e.target.blur();
  run('set_sheet_size', {size: e.target.value});
});

function scales() {
  var host = $('scales');
  host.innerHTML = '';
  $('sheet-size').innerHTML = (scene.sheet_sizes || []).map(function (s) {
    return '<option value="' + esc(s[0]) + '"' + (s[0] === scene.sheet.size ? ' selected' : '') + '>' + esc(s[1]) + '</option>';
  }).join('');
  var v = scene.views || {views: []};
  var sheetScale = v.sheet_scale || '1:1';
  host.appendChild(scaleRow('Sheet', sheetScale, sheetScale, function (value) {
    run('set_sheet_scale', {sheet: scene.sheet.id, scale: value});
  }, false, sheetScale));
  // a view's own scale is with its other settings (ADR-190)
  var own = $('view-scale');
  own.innerHTML = '';
  v.views.filter(function (view) { return view.id === scene.selected_view; }).forEach(function (view) {
    var detail = view.kind === 'detail', f = frameById(view.id), p = f && f.follows ? frameById(f.follows) : null;
    var row = own.appendChild(scaleRow('Scale', view.shown, detail ? view.shown : view.scale, function (value) {
      run(detail ? 'set_detail' : 'set_view_scale', {id: view.id, scale: value});
    }, !detail, sheetScale));
    if (f && f.follows) {
      Array.prototype.forEach.call(row.querySelectorAll('select, input, button'), function (c) { c.disabled = true; });
      row.title = 'Set on ' + (p ? p.label : 'its parent') + ', or Break link';
    }
  });
  var probs = $('layout-problems');
  probs.innerHTML = '';
  ((scene.result && scene.result.problems) || []).forEach(function (text) {
    var li = document.createElement('li');
    li.textContent = text;
    probs.appendChild(li);
  });
  $('min-line').value = v.min_line_mm;
  $('small-feature').value = v.small_feature_mm;
  $('small-part').value = v.small_part_pct;
}

// BOM item panel, BOM list and Suggestions (restored: deleted by mistake in 6f7ef71)
function part() {
  var img = $('thumb');
  var text = $('part');
  var sel = scene.selection;
  var on = !!(sel && sel.key);
  $('split-above').disabled = !on;
  $('split-below').disabled = !on;
  if (sel && sel.thumbnail) {
    img.src = sel.thumbnail;
    img.alt = (sel.pn || sel.key) + ' thumbnail';
  } else {
    img.removeAttribute('src');
    img.alt = '';
  }
  bomCells(sel);
  if (!sel) { text.textContent = 'No row selected'; return; }
  var hits = (sel.highlight || []).map(function (h) { return h.type + ' ' + h.element; });
  text.textContent = hits.length ? '' : 'Not on a view';
  text.title = hits.length ? 'Highlighted: ' + hits.join(', ') : 'No view or balloon on this drawing shows it';
}

// ---- BOM cells tied to the part files (ADR-134): every cell locked except MFR P/N ----
var CELL_NAMES = [['item', 'ITEM'], ['qty', 'QTY'], ['pn', 'PART NUMBER'], ['desc', 'DESCRIPTION'],
                  ['mat', 'MATERIAL / FINISH']];

function bomCells(sel) {
  var box = $('bom-cells');
  box.hidden = !sel;
  if (!sel) return;
  $('bom-cell-rows').innerHTML = CELL_NAMES.map(function (c) {
    var v = sel[c[0]];
    return '<tr><th>' + c[1] + '</th><td class="lock">' + esc(v === null || v === undefined ? '' : v) + '</td></tr>';
  }).join('');
  var input = $('mfr-input');
  if (document.activeElement !== input || input.dataset.key !== sel.key) {
    input.value = sel.mfr || '';
    input.dataset.key = sel.key;
  }
  input.classList.toggle('edited', !!sel.mfr_edited);
  $('mfr-linked').textContent = sel.mfr_edited
    ? 'Part file: ' + (sel.mfr_linked || '(blank)') : '';
}

function applyMfr() {
  var input = $('mfr-input');
  var key = input.dataset.key;
  var row = (scene.bom || []).filter(function (r) { return r.key === key; })[0];
  if (!key || !row || (row.mfr || '') === input.value.trim()) return;
  run('edit_bom_mfr', {key: key, mfr: input.value}, function () { say('MFR P/N set on item ' + esc(row.item) + '.'); });
}

$('mfr-input').addEventListener('keydown', function (e) {
  if (e.key === 'Enter') { e.preventDefault(); applyMfr(); this.blur(); }
  if (e.key === 'Escape') { this.value = ''; this.blur(); draw(); }
  e.stopPropagation();   // Delete / Ctrl+Z in the box edit the text, not the drawing
});
$('mfr-input').addEventListener('change', applyMfr);

function rowByKey(key) {
  return (scene.bom || []).filter(function (r) { return r.key === key; })[0] || null;
}

function reviewOf(key) {
  return (scene.bom_review || []).filter(function (r) { return r.key === key; })[0] || null;
}

function onRowMenu(e) {
  var row = e.target.closest('[data-key]');
  if (!row) return;
  e.preventDefault();
  showRowMenu(row.getAttribute('data-key'), e.clientX, e.clientY);
}

function showRowMenu(key, x, y) {
  var row = rowByKey(key);
  var review = reviewOf(key);
  var menu = $('bom-menu');
  var items = [];
  if (row) {
    items.push('<div class="ctx-head">Item ' + esc(row.item) + ' ' + esc(row.pn || row.mfr || row.desc || '') + '</div>');
    items.push('<button type="button" data-act="mfr">Edit MFR P/N\u2026</button>');
    items.push('<button type="button" data-act="reset"' + (row.mfr_edited ? '' : ' disabled') +
               '>Reset to linked</button>');
  }
  if (review) items.push('<button type="button" data-act="checked">Mark checked</button>');
  if (!items.length) return;
  menu.innerHTML = items.join('');
  menu.hidden = false;
  menu.style.left = Math.min(x, window.innerWidth - 210) + 'px';
  menu.style.top = Math.min(y, window.innerHeight - 130) + 'px';
  menu.onclick = function (ev) {
    var act = ev.target.getAttribute('data-act');
    if (!act || ev.target.disabled) return;
    menu.hidden = true;
    if (act === 'mfr') {
      run('select_bom_row', {key: key}, function () { $('mfr-input').focus(); $('mfr-input').select(); });
    } else if (act === 'reset') {
      run('reset_bom_mfr', {key: key}, function () { say('MFR P/N back to the part file value.'); });
    } else if (act === 'checked') {
      var args = review.state === 'removed' ? {removed: key} : {key: key};
      run('check_bom_row', args, function () { say('Marked checked.'); });
    }
  };
}

document.addEventListener('pointerdown', function (e) {
  if (!e.target.closest('#bom-menu')) $('bom-menu').hidden = true;
});
document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape') $('bom-menu').hidden = true;
});

// A drawing from before ADR-317 lists every part: after a Rebuild the engineer sees the new list, and nothing changes before a yes.
function bomAsk() {
  if (!scene.bom_waits || !rb.ask) return;
  rb.ask = false;
  run('bom_offer', {}, function (r) {
    var row = function (x, cls) {
      return '<tr' + (cls ? ' class="' + cls + '"' : '') + '><td>' + esc(x.item) + '</td><td>' + esc(x.qty) +
        (x.was && x.was !== x.qty ? ' <span class="muted">(was ' + esc(x.was) + ')</span>' : '') + '</td><td>' + esc(x.number) + '</td><td>' + esc(x.desc) + '</td></tr>';
    };
    $('bom-dialog-text').textContent = 'A sub-assembly is now one row with one balloon. Its parts are on its own drawing. This list goes from ' +
      r.before + ' rows to ' + r.rows.length + '. Undo brings the old list back.';
    $('bom-dialog-new').innerHTML = r.rows.map(function (x) { return row(x, x.sub ? 'sub' : ''); }).join('');
    $('bom-dialog-gone-head').textContent = r.gone.length + (r.gone.length === 1 ? ' row goes' : ' rows go');
    $('bom-dialog-gone').innerHTML = r.gone.map(function (x) { return row(x); }).join('');
    var typed = r.gone.filter(function (x) { return x.typed; });
    $('bom-dialog-typed').hidden = !typed.length;
    $('bom-dialog-typed').textContent = "Maker's numbers typed on this drawing go too: " + typed.map(function (x) { return x.typed + ' (' + x.desc + ')'; }).join(', ') + '.';
    if (!$('bom-dialog').open) $('bom-dialog').showModal();
    $('bom-dialog-ok').focus();
  });
}
$('bom-dialog-ok').addEventListener('click', function () {
  $('bom-dialog').close();
  run('take_bom', {}, function (r) { rebuildTells('New parts list: ' + r.before + ' rows are now ' + r.rows + '.'); });
});

function bomReview() {
  $('bom-waits').hidden = !scene.bom_waits;
  var list = scene.bom_review || [];
  var note = scene.bom_note;
  $('bom-review-box').hidden = !list.length;
  var head = list.length + ' BOM change' + (list.length === 1 ? '' : 's') + ' to check';
  if (note && note.model === 'changed') head += ' (model changed)';
  $('bom-review-head').textContent = head;
  $('bom-review-all').hidden = list.length < 2;
  var ul = $('bom-review');
  ul.innerHTML = '';
  list.forEach(function (r) {
    var li = document.createElement('li');
    li.className = r.state;
    li.innerHTML = '<span>' + esc(r.text) + '</span><button type="button" class="mini" title="Mark checked" aria-label="Mark checked">' + icon('ok') + '</button>';
    li.querySelector('button').addEventListener('click', function (e) {
      e.stopPropagation();
      run('check_bom_row', r.state === 'removed' ? {removed: r.key} : {key: r.key});
    });
    li.addEventListener('click', function () { if (r.state !== 'removed') run('select_bom_row', {key: r.key}); });
    li.addEventListener('contextmenu', function (e) { e.preventDefault(); showRowMenu(r.key, e.clientX, e.clientY); });
    ul.appendChild(li);
  });
}

$('bom-review-all').addEventListener('click', function () { run('check_bom_row', {}); });

function list() {
  var bom = $('bom');
  bom.innerHTML = '';
  scene.bom.forEach(function (row) {
    var li = document.createElement('li');
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'rowbtn' + (scene.selection && scene.selection.key === row.key ? ' on' : '') +
      (row.review ? ' ' + row.review : '') + (row.no_number ? ' nonumber' : '');
    var desc = [row.desc === row.pn ? '' : row.desc, row.mfr].filter(Boolean).join('  ');
    b.innerHTML = '<b>' + esc(row.item) + '</b>' + (row.pn ? '<span class="pn">' + esc(row.pn) + '</span>' : '') +
      (row.no_number ? '<span class="nonum">NO PART NUMBER</span>' : '') + '<span class="desc">' + esc(desc) + '</span>';
    b.title = row.no_number ? "No part number. Give the part its number in Fusion, or right-click and type the maker's number in MFR P/N."
      : [row.pn, desc].filter(Boolean).join('  ');
    if (row.mfr_edited) {
      var star = document.createElement('span');
      star.className = 'star';
      star.textContent = ' *';
      b.appendChild(star);
    }
    b.addEventListener('click', function () { run('select_bom_row', {key: row.key}); });
    b.addEventListener('contextmenu', function (e) { e.preventDefault(); showRowMenu(row.key, e.clientX, e.clientY); });
    li.appendChild(b);
    bom.appendChild(li);
  });
  if (!scene.bom.length) bom.innerHTML = '<li class="muted">No BOM rows.</li>';
  bomReview();
  var sugs = $('sugs');
  sugs.innerHTML = '';
  (scene.suggestions || []).forEach(function (sug) {
    var li = document.createElement('li');
    var p = document.createElement('div');
    p.textContent = sug.text;
    var row = document.createElement('div');
    row.className = 'actions';
    var ok = document.createElement('button');
    ok.type = 'button';
    ok.className = 'primary';
    ok.textContent = 'Accept';
    ok.addEventListener('click', function () { run('accept_suggestion', {id: sug.id}); });
    var no = document.createElement('button');
    no.type = 'button';
    no.textContent = 'Dismiss';
    no.addEventListener('click', function () { run('dismiss_suggestion', {id: sug.id}); });
    row.appendChild(ok);
    row.appendChild(no);
    li.appendChild(p);
    li.appendChild(row);
    sugs.appendChild(li);
  });
  if (!(scene.suggestions || []).length) sugs.innerHTML = '';
}

// ---- drawing checks and Save to vault (only for a drawing SR Drawing made from Fusion) ----
function vaultPanel() {
  var v = scene.vault;
  $('vault').hidden = !v;
  var flags = ((v && v.flags) || []).concat(scene.model_checks || []);
  var spots = scene.sheet_checks || [];
  $('checks-box').hidden = !flags.length && !spots.length;
  var ul = $('checks');
  ul.innerHTML = '';
  // One entry for each part, its problems on one line under the name; a click finds its BOM row.
  var parts = [], byName = {};
  flags.forEach(function (text) {
    var m = /^(.{1,80}?): (.+)$/.exec(text);
    var name = m ? m[1] : '';
    if (!name) { parts.push({name: '', problems: [text]}); return; }
    if (!byName[name]) parts.push(byName[name] = {name: name, problems: []});
    byName[name].problems.push(m[2]);
  });
  parts.forEach(function (part) {
    var li = document.createElement('li');
    var row = (scene.bom || []).filter(function (r) {
      return part.name && (r.desc === part.name || r.pn === part.name || (r.pn && part.name.indexOf(r.pn + ' ') === 0));
    })[0];
    li.innerHTML = (part.name ? '<b>' + esc(part.name) + '</b>' : '') + '<span>' + esc(part.problems.join(', ')) + '</span>';
    if (row) {
      li.className = 'find';
      li.title = 'Show item ' + row.item + ' on the sheet';
      li.addEventListener('click', function () { run('select_bom_row', {key: row.key}); });
    }
    ul.appendChild(li);
  });
  spots.forEach(function (c) {
    var li = document.createElement('li');
    li.className = 'find';
    li.title = 'Show it on the sheet';
    li.innerHTML = '<span>' + esc(c.text) + '</span>';
    li.addEventListener('click', function () { if (c.bom_key) { showTab('bom', true); run('select_bom_row', {key: c.bom_key}); } else goTo(c); });
    // What one click can put right (ADR-248).
    if (c.rebuild) checkButton(li, 'refresh', 'Rebuild', 'Read the model again and draw the views from it', rebuild);
    if (c.detail) checkButton(li, 'detail', 'Add detail', 'Draw this step enlarged in an empty place on the sheet', function () {
      run('add_step_detail', {id: c.id}, function (r) { say('Detail ' + esc(r.letter) + ' placed at ' + esc(r.scale) + '. Drag it where you want it.'); });
    });
    if (c.size) checkButton(li, 'dim', c.size.at.length > 1 ? 'Add sizes' : 'Add size', 'Add to the view\u2019s dimensions', function () {
      run('part_dimensions', {id: c.size.id, axis: c.size.axis, at: c.size.at, added: true}, function () { goTo(c); say(c.size.at.length > 1 ? 'Sizes added.' : 'Size added.'); });
    });
    ul.appendChild(li);
  });
}

function checkButton(li, icon, text, title, act) {
  var b = document.createElement('button');
  b.type = 'button';
  b.title = title;
  b.innerHTML = '<svg class="ic"><use href="#i-' + icon + '"/></svg><span>' + text + '</span>';
  b.addEventListener('click', function (e) { e.stopPropagation(); act(); });
  li.appendChild(b);
}

// Select the thing a check is about, on its sheet. The Checks tab stays open, so the next one is a click away.
var GO_KIND = {dim: 'dim', hole: 'dim', text_note: 'note', weld: 'weld', rev_mark: 'rev', note_flag: 'flag', balloon: 'balloon'};
function goTo(c) {
  function pick() {
    if (c.kind === 'view') { if (c.id) run('select_view', {id: c.id}); return; }
    pickOnly(GO_KIND[c.kind], c.id);
    draw();
  }
  if (c.sheet === scene.sheet.id) pick(); else run('set_sheet', {sheet: c.sheet}, pick);
}

// The outputs to send: filled when the dialog opens and again when the part type changes.
// Windows' own file window, shown by the editor's server: a page cannot see a file's folder (ADR-162).
function browse(what, picked) {
  fetch('/api/browse', {method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({'for': what})}).then(function (res) {
    return res.json().then(function (got) {
      if (!res.ok) throw new Error(got.error || 'The file window did not open.');
      if (got.path) picked(got.path);
    });
  }).catch(function (err) {
    showError(err);
  });
}

// The one file a machine reads, made by Fusion with the STEP (ADR-311). Nobody attaches one.
function vaultShop() {
  var s = scene.vault.shop_files;
  $('vault-shop').hidden = !s;
  if (!s) return;
  $('vault-shop-choices').innerHTML = s.choices.map(function (c) {
    return '<label><input type="radio" name="shop-files" value="' + esc(c[0]) + '"' + (c[0] === s.answer ? ' checked' : '') +
      '> ' + esc(c[1]) + '</label>';
  }).join('');
  $('vault-shop-bad').textContent = s.problem || s.skipped;
  $('vault-shop-note').textContent = s.problem || s.skipped ? '' :
    s.kept ? 'The model is the one in the vault, so its shop file there stays.' :
    s.file ? s.label.replace(/ \(.*/, '') + ' ' + s.file + ', from ' + s.from + '.' :
    s.choices.length ? '' : 'None: this part is made from the STEP.';
}

// Parts that count as bought only because of their number: a part Spark makes can hide among them (ADR-202).
function vaultBought() {
  var rows = scene.vault.bought;
  $('vault-bought').hidden = !rows.length;
  $('vault-bought-head').textContent = rows.length === 1 ? '1 part counts as bought' : rows.length + ' parts count as bought';
  $('vault-bought-list').innerHTML = rows.map(function (r) {
    return '<li><b>' + esc(r.number) + '</b> ' + esc(r.name === r.number ? '' : r.name) + '</li>';
  }).join('');
}

$('vault-shop-choices').addEventListener('change', function (e) { run('set_shop_files', {answer: e.target.value}, vaultShop); });

// How the part is made is a note on the drawing: its steps are ticked, or it is typed freely. Shown on the Sheet tab and in Save to vault.
function processRows() {
  var p = scene.process;
  $('vault-material').textContent = scene.vault ? scene.vault.material_warning : '';
  if (scene.vault) vaultShop();        // the note decides which file
  Array.prototype.forEach.call(document.querySelectorAll('.process-row'), function (row) {
    row.hidden = !p;
    if (!p) return;
    var input = row.querySelector('[data-process]'), use = row.querySelector('[data-suggest]');
    if (input !== document.activeElement) input.value = p.text;
    input.disabled = p.own;
    use.hidden = !p.suggested;
    row.querySelector('[data-steps]').hidden = p.own;
    use.textContent = 'Use "' + p.suggested + '"';
    row.querySelector('[data-why]').textContent = p.own ? 'This is a note on the sheet. Double-click it there to change it.' :
      p.suggested ? 'Suggested from the model: ' + p.why + '.' : '';
  });
  if (p && p.ask && !scene.view_only && !procAsked[scene.file.path] && !document.querySelector('dialog[open]')) {
    procAsked[scene.file.path] = true;
    // asked before the engineer sees the first drawing (handbuilt-cad DRAWING-RULES 58a): the sheet shows once answered
    document.body.classList.add('proc-first');
    procAsk();
  }
}

// A part's first drawing asks once how the part is made: the answer sets the tolerance block (ADR-221).
var procAsked = {};
var PROC_KEY = '__process';

// Every step is ticked on its own (ADR-314): they print in the order ticked, and each is kept on its own.
var procPicked = [];

function procAsk() {
  var p = scene.process, choices = p.choices.slice();
  procPicked = p.steps.slice();
  procPicked.forEach(function (s) {
    if (!choices.some(function (c) { return c[0] === s; })) choices.unshift([s, s]);
  });
  $('sm-title').textContent = 'How is this part made?';
  $('sm-text').textContent = (p.also ? 'Its cut and bends are set under Sheet metal. Tick what else is done to it.' : 'Tick every step.') +
    (p.suggested ? ' The suggestion is only a guess from the model: nothing prints until you press Use these.' : '') +
    ' The tolerance block takes the looser value on each row.';
  $('sm-list').innerHTML = '';
  $('sm-choices').innerHTML = choices.map(function (c) {
    var on = procPicked.indexOf(c[0]) >= 0;
    return '<label><input type="checkbox" name="sm-step" value="' + esc(c[0]) + '"' + (on ? ' checked' : '') + '> ' +
      (on && !p.text ? '\u2b50 ' : '') + esc(c[1]) + (on && !p.text ? ' (suggested)' : '') + '</label>';
  }).join('') + '<label class="step-other">Other <input id="sm-step-other" type="text" autocomplete="off" placeholder="type a step"></label>';
  $('sm-ok').setAttribute('data-key', PROC_KEY);
  $('sm-accept').hidden = true;
  $('sm-ok').textContent = 'Use these';
  $('sm-dialog').returnValue = '';
  if (!$('sm-dialog').open) $('sm-dialog').showModal();
  clearTimeout(procTimer);
  if (p.reading) procTimer = setTimeout(procRead, 700);
}

// The question opens while the model's shape is still being read: the suggestion gets its star once it is there, unless
// the engineer has already ticked or typed something (ADR-314).
var procTimer = null;

function procRead() {
  queue = queue.then(function () {
    return fetch('/api/scene').then(function (r) { return r.json(); }).then(function (next) {
      if (!next.process || !scene.process || scene.process.text) return;
      scene.process = next.process;
      processRows();
      if (next.process.reading) { procTimer = setTimeout(procRead, 1500); return; }
      if (next.process.suggested && $('sm-dialog').open && $('sm-ok').getAttribute('data-key') === PROC_KEY && !procPicked.length &&
          !$('sm-step-other').value) procAsk();
    });
  }).catch(function () { procTimer = setTimeout(procRead, 2000); });
}

$('sm-choices').addEventListener('change', function (e) {
  if (e.target.name !== 'sm-step') return;
  procPicked = procPicked.filter(function (s) { return s !== e.target.value; });
  if (e.target.checked) procPicked.push(e.target.value);
});

Array.prototype.forEach.call(document.querySelectorAll('.process-row'), function (row) {
  row.querySelector('[data-process]').addEventListener('change', function (e) {
    e.target.blur();
    run('set_process', {text: e.target.value, confirm: true});
  });
  row.querySelector('[data-suggest]').addEventListener('click', function () {
    run('set_process', {text: scene.process.suggested, confirm: true});
  });
  row.querySelector('[data-steps]').addEventListener('click', function () { if (!document.querySelector('#sm-dialog[open]')) procAsk(); });
});

function partTypeChanged() {
  run('set_part_type', {part_type: $('vault-part-type').value});
}

function openVault() {
  if (!scene.vault) return;
  // sparkCAD's list is read again first, so the window never shows an old one (ADR-162).
  run('open_vault_window', {}, function () {
    var v = scene.vault;
    if (!v) return;
    $('vault-part-type').innerHTML = v.part_types.map(function (p) {
      return '<option value="' + esc(p[0]) + '">' + esc(p[1]) + '</option>';
    }).join('');
    $('vault-part-type').value = v.part_type;
    $('vault-type-row').hidden = v.part_types.length < 2;
    vaultConfirm(v.confirm);
    vaultShop();
    vaultBought();
    vaultMessage(v.checkout.text ? v.checkout.text : v.blocked.length ? 'This cannot be saved to the vault yet. ' + (v.rename ? v.rename + '.' :
      v.fix_in_fusion ? 'Fix it in Fusion, save the design, then click Rebuild.' : '') + '\n' + v.blocked.slice(0, 5).join('\n') +
      (v.blocked.length > 5 ? '\nThe rest is in the Checks tab' : '') : '', true);
    vaultBusy(false, !!scene.view_only);
    vaultOpen(v.checkout.url);
    if (!$('vault-dialog').open) $('vault-dialog').showModal();
  });
}

// First the engineer checks which file this is (ADR-339). An edit goes into Fusion's properties before anything is saved.
function vaultConfirm(c) {
  $('vault-confirm').hidden = !c;
  if (!c) return;
  $('vault-kind').textContent = c['new'] ? 'New part' : 'Revision of ' + c.number + (c.released ? ', released as Rev ' + c.released : ', not released yet');
  $('vault-file').textContent = c.file;
  $('vault-number').value = c.number;
  $('vault-number').hidden = !c.number_open;            // a part in sparkCAD keeps its number
  $('vault-number').title = 'Another number must come from sparkCAD and be free';
  $('vault-number-kept').textContent = c.number_open ? '' : c.number;
  $('vault-description').value = c.description;
  $('vault-rev').textContent = c.rev;
  vaultRenamed();
}

function vaultRenamed() {
  var c = scene.vault && scene.vault.confirm;
  if (!c) return;
  var number = $('vault-number').value.trim().toUpperCase(), text = $('vault-description').value.trim().toUpperCase();
  var name = number !== c.number || text !== c.description ? number + ' ' + text : c.renamed;
  $('vault-renamed').textContent = name && name !== c.file.toUpperCase() ? 'Save to vault renames the file in Fusion to "' + name + '".' : '';
}
['vault-number', 'vault-description'].forEach(function (id) { $(id).addEventListener('input', function () { vaultRenamed(); vaultMessage(''); }); });

var vaultAgain = null;      // the save that goes on by itself once Fusion has the confirmed words and the drawing took them

$('vault-dialog').addEventListener('close', function () { vaultAgain = null; });       // Cancel: Fusion keeps the words, nothing is saved

function vaultWritten(problem) {
  var a = vaultAgain;
  vaultAgain = null;
  if (!problem) { vaultSend({confirm: a.confirm, written: true}); return; }
  vaultBusy(false);
  vaultMessage('Not saved to the vault: ' + problem, true);
}

// The answer stays in the window, so a save that was refused is never missed (Daniel 2026-12-21).
function vaultMessage(text, bad) {
  $('vault-msg').textContent = text;
  $('vault-msg').className = bad ? 'bad' : '';
}

function vaultBusy(busy, done) {
  $('vault-go').disabled = $('vault-number').disabled = $('vault-description').disabled = busy;
  $('vault-go').hidden = !!done;
  $('vault-form').hidden = !!done;       // saved: only the answer and the way on are left
  $('vault-close').textContent = done ? 'Close' : 'Cancel';
  $('vault-open').hidden = true;
}

function vaultOpen(url) {
  if (url) $('vault-open').href = url;
  $('vault-open').hidden = !url;
}

function vaultWords(vault) {              // the save waits for what the changed words mean (ADR-319)
  vaultBusy(false);
  vaultMessage(vault.message, true);
  askWords(vault.ask_words, function (meaning) {
    if (meaning === 'clerical') { saveToVault(); return; }
    $('vault-dialog').close();
    newRevStart();
  });
}

function saveToVault() {
  vaultSend({confirm: scene.vault && scene.vault.confirm &&
    {number: $('vault-number').value, description: $('vault-description').value}});
}

function vaultSend(a) {
  vaultMessage('Saving to the vault\u2026');
  vaultBusy(true);
  vaultAgain = a.written ? null : a;
  run('save_to_vault', a, function (r) {
    if (r.vault.writing) { if (vaultAgain) vaultMessage(r.vault.message); return; }
    vaultAgain = null;
    if (r.vault.ask_words) { vaultWords(r.vault); return; }
    say(esc(r.vault.message));
    var sent = r.vault.uploaded;
    vaultMessage((sent ? '' : 'Not saved to the vault: ') +
      r.vault.message.replace(/^Not saved to the vault: /, '') +
      (!r.vault.sparkcad_url ? '' : !sent ? (r.vault.opened ? ' It is open in your browser.' : '') :
        r.vault.opened ? '\nNext, in sparkCAD (open in your browser): check it in, then submit it.' :
        '\nNext: open it in sparkCAD, check it in, then submit it.'), !sent);
    vaultBusy(false, sent);
    vaultOpen(r.vault.sparkcad_url);            // also there when the page opened: a closed tab is one click away
  }, function (err) {
    vaultAgain = null;
    vaultBusy(false);
    if (scene.locked) $('vault-dialog').close();       // the sign-in card is under this window
    else vaultMessage(err.message || String(err), true);
  });
}

// ---- Sheet metal (ADR-158): what the model does not say is asked once, one question at a time ----
var SM_NAMES = {material: 'Material', stock: 'Cut from', gauge: 'Thickness', cut: 'Cut by', flat_side: 'Flat pattern shows', mode: 'Model problems'};
var smAsked = {};   // questions already shown for this drawing: "Later" is not asked again until the button

function smQuestion(key) {
  return scene.sheet_metal.questions.filter(function (q) { return q.key === key; })[0];
}

function sheetMetal() {
  var s = scene.sheet_metal;
  $('sheet-metal').hidden = !s;
  if (!s) return;
  $('sm-answers').innerHTML = s.questions.map(function (q) {
    if (!q.choices.length) return '<p class="lost">' + esc(q.text) + '</p>';      // only Fusion can answer it
    return '<label>' + esc(SM_NAMES[q.key]) + ' <select data-sm="' + esc(q.key) + '">' +
      (q.answer ? '' : '<option value="" selected>Not answered</option>') +
      q.choices.map(function (c) {
        return '<option value="' + esc(c[0]) + '"' + (c[0] === q.answer ? ' selected' : '') + '>' + esc(c[1]) + '</option>';
      }).join('') + '</select></label>';
  }).join('');
  $('sm-grain-row').hidden = !s.grains.length;
  $('sm-grain').innerHTML = [['', 'None']].concat(s.grains).map(function (g) {
    return '<option value="' + esc(g[0]) + '"' + (g[0] === s.grain ? ' selected' : '') + '>' + esc(g[1]) + '</option>';
  }).join('');
  $('sm-accepted').innerHTML = s.accepted.map(function (a, i) {
    return '<li' + (a.lost ? ' class="lost"' : '') + ' title="' + esc(a.reason) + '">' + (a.lost ? 'No longer matches the model: ' : '') +
      esc(a.text) + ' <button type="button" data-sm-back="' + i + '">Take back</button></li>';
  }).join('');
  $('sm-problems').innerHTML = smProblems(s.problems) +
    (s.flat ? '' : '<li>' + (s.no_flat ? 'The bent model cannot be laid flat: ' + esc(s.no_flat) + '.' : 'No flat pattern in the model.') +
      ' In Fusion choose Create Flat Pattern, then click Rebuild.</li>');
  $('sm-ask').hidden = !s.open;
  if (!$('sm-notes').contains(document.activeElement)) smNotes(s.notes);
  var mark = scene.file.path + '|' + s.open + '|' + s.problems.join('|');
  if (s.open && !scene.view_only && !smAsked[mark] && !document.querySelector('dialog[open]')) {
    smAsked[mark] = true;
    smAsk();
  }
}

// A hole, flange or relief limit can be accepted as designed, one at a time, with initials (ADR-255).
function smProblems(list) {
  var can = scene.sheet_metal.can_accept;
  return list.map(function (p, i) {
    return '<li>' + esc(p) + (can[i] ? '<button type="button" data-sm-accept="' + i + '">Accept as designed</button>' : '') + '</li>';
  }).join('');
}

function smAccept(e) {
  var i = e.target.getAttribute('data-sm-accept');
  if (i === null) return;
  $('sm-title').textContent = 'Accept as designed';
  $('sm-text').textContent = scene.sheet_metal.problems[i];
  $('sm-list').innerHTML = $('sm-choices').innerHTML = '';
  $('sm-accept').hidden = false;
  $('sm-why').value = '';
  $('sm-ok').textContent = 'Accept';
  $('sm-ok').setAttribute('data-key', 'accept');
  $('sm-ok').smWhat = scene.sheet_metal.can_accept[i];
  if (!$('sm-dialog').open) $('sm-dialog').showModal();
  $('sm-by').focus();
}
$('sm-accept').addEventListener('keydown', function (e) {        // Enter accepts; the form's own Enter would close it
  if (e.key === 'Enter') { e.preventDefault(); $('sm-ok').click(); }
});
$('sm-problems').addEventListener('click', smAccept);
$('sm-list').addEventListener('click', smAccept);
$('sm-accepted').addEventListener('click', function (e) {
  var i = e.target.getAttribute('data-sm-back'), a = i !== null && scene.sheet_metal.accepted[i];
  if (a) run('accept_limit', {check: a.check, where: a.where, on: false});
});

// Generated notes are a starting point: typing over one keeps the engineer's words, "Use the drawing's text" undoes that.
function smNotes(notes) {
  $('sm-notes').innerHTML = [['part', 'Sheet 1'], ['flat', 'Flat pattern sheet']].map(function (w) {
    return '<h3>' + w[1] + '</h3>' + notes[w[0]].map(function (n) {
      var id = ' data-smw="' + w[0] + '" data-smn="' + esc(n.key) + '"';
      return '<textarea rows="3"' + id + (n.stale ? ' class="lost" title="The model changed since you reworded this"' : '') +
        '>' + esc(n.text) + '</textarea>' + (n.generated !== null && n.text !== n.generated ?
          '<button type="button"' + id + '>Use the drawing\'s text</button>' : '');
    }).join('') + '<textarea rows="2" data-smw="' + w[0] + '" placeholder="Add a note or reference"></textarea>';
  }).join('');
}

$('sm-notes').addEventListener('change', function (e) {
  var key = e.target.getAttribute('data-smn'), text = e.target.value.trim();
  if (!key && !text) return;
  e.target.blur();
  run('sheet_metal', {notes: e.target.getAttribute('data-smw'), note: key, text: text});
});
$('sm-notes').addEventListener('click', function (e) {
  if (e.target.tagName !== 'BUTTON') return;
  var b = e.target;
  b.blur();
  run('sheet_metal', {notes: b.getAttribute('data-smw'), note: b.getAttribute('data-smn'), text: null});
});

function smAsk() {
  var q = smQuestion(scene.sheet_metal.open);
  if (!q) return;
  $('sm-title').textContent = 'Sheet metal';
  $('sm-text').textContent = q.text;
  $('sm-list').innerHTML = q.list ? smProblems(q.list) : '';
  $('sm-accept').hidden = true;
  $('sm-ok').textContent = q.choices.length ? 'Use this' : 'OK';
  $('sm-choices').innerHTML = q.choices.map(function (c) {
    var pick = c[0] === q.suggest;
    return '<label><input type="radio" name="sm-choice" value="' + esc(c[0]) + '"' + (pick ? ' checked' : '') + '> ' +
      (pick ? '\u2b50 ' : '') + esc(c[1]) + '</label>';
  }).join('');
  $('sm-ok').setAttribute('data-key', q.key);
  $('sm-dialog').returnValue = '';
  if (!$('sm-dialog').open) $('sm-dialog').showModal();
  $('sm-ok').focus();
}

// Save to vault asks what is still open first, then opens its window by itself (ADR-191).
var vaultNext = false;

function smAskOrSave() {
  if (scene.view_only) { vaultNext = false; openVault(); return; }      // it cannot be saved: nothing to ask
  var open = scene.sheet_metal && scene.sheet_metal.open;
  if (scene.process && scene.process.ask) { procAsk(); return; }
  if (open && open !== 'mode') { smAsk(); return; }
  vaultNext = false;
  openVault();
}

function smAnswer(key, value) {
  if (key === PROC_KEY) {
    run('set_process', {processes: value, confirm: true}, function () { if (vaultNext) smAskOrSave(); });
    return;
  }
  run('sheet_metal', {key: key, value: value || null}, function () {
    if (vaultNext) { smAskOrSave(); return; }
    if (key === 'mode' && value === 'fix') say('Fix the model in Fusion, then click Rebuild.');
  });
}

$('sm-ask').addEventListener('click', smAsk);
$('sm-grain').addEventListener('change', function (e) { run('sheet_metal', {key: 'grain', value: e.target.value || null}); });
$('sm-answers').addEventListener('change', function (e) {
  var key = e.target.getAttribute('data-sm');
  if (key) smAnswer(key, e.target.value);
});
$('sm-ok').addEventListener('click', function () {
  if ($('sm-ok').getAttribute('data-key') === 'accept') {
    var by = $('sm-by').value.trim(), why = $('sm-why').value.trim(), what = $('sm-ok').smWhat;
    if (!by || !why) { $(by ? 'sm-why' : 'sm-by').focus(); return; }
    $('sm-dialog').close('ok');
    run('accept_limit', {check: what.check, where: what.where, by: by, reason: why});
    return;
  }
  if ($('sm-ok').getAttribute('data-key') === PROC_KEY) {
    var other = $('sm-step-other').value.trim(), steps = procPicked.concat(other ? [other] : []);
    if (!steps.length) { $('sm-step-other').focus(); return; }
    $('sm-dialog').close('ok');
    smAnswer(PROC_KEY, steps);
    return;
  }
  if (!$('sm-choices').children.length) { $('sm-dialog').close(''); return; }      // only Fusion can answer it
  var picked = document.querySelector('input[name="sm-choice"]:checked');
  if (!picked) return;
  $('sm-dialog').close('ok');
  smAnswer($('sm-ok').getAttribute('data-key'), picked.value);
});

// ---- Open from vault (T4a, ADR-112): the drawing here, the model in Fusion, or both. Checked out to you: to change it.
// Anything else opens view only (ADR-303). ----
var ov = {items: [], pick: '', ask: 0, started: false, timer: null};

function leaveUnsaved() {        // asked once another drawing is picked, not before the engineer has looked
  return !scene.file.dirty || window.confirm('This drawing has changes that are not saved. Open another anyway?');
}

function openFromVaultDialog(number) {
  var mine = ++ov.ask;
  clearTimeout(ov.timer);
  ov.items = [];
  ov.pick = '';
  $('open-vault-number').value = typeof number === 'string' ? number : '';
  ovBusy(false);
  ovList();
  ovSay('Looking in the vault\u2026');
  if (!$('open-vault-dialog').open) $('open-vault-dialog').showModal();
  $('open-vault-number').focus();
  post('vault_items').then(function (next) {
    if (mine !== ov.ask) return;                      // the window was opened again meanwhile
    ov.items = (next.result || {}).items || [];
    ovList();
  }).catch(function (err) {
    if (mine !== ov.ask) return;
    if (err.scene) { $('open-vault-dialog').close(); load(err.scene); showError(err); return; }
    ovSay(err.message || String(err), true);
  });
}

// SR Drawing was clicked in Fusion with no model of the engineer's own open: the editor starts on this window.
function ovStart() {
  if (scene.from_vault === null || scene.from_vault === undefined || ov.started) return;
  ov.started = true;
  openFromVaultDialog(scene.from_vault);
}

function ovSay(text, bad) {
  $('open-vault-info').textContent = text;
  $('open-vault-info').className = bad ? 'muted bad' : 'muted';
}

function ovPicked() { return ov.items.filter(function (i) { return i.number === ov.pick; })[0] || null; }

function ovRadio(name) { return document.querySelector('input[name="' + name + '"]:checked').value; }

function ovList() {
  var words = $('open-vault-number').value.trim().toLowerCase().split(/\s+/);
  var shown = ov.items.filter(function (i) {
    var text = (i.number + ' ' + i.description).toLowerCase();
    return words.every(function (w) { return text.indexOf(w) >= 0; });
  });
  if (!shown.some(function (i) { return i.number === ov.pick; })) ov.pick = shown.length === 1 ? shown[0].number : '';
  $('open-vault-list').innerHTML = shown.map(function (i) {
    return '<li role="presentation"><button type="button" role="option" data-number="' + esc(i.number) + '" aria-selected="' + (i.number === ov.pick) +
      '"><b>' + esc(i.number) + '</b><span title="' + esc(i.description) + '">' + esc(i.description) + '</span><span class="soft">' +
      (i.rev ? 'Rev ' + esc(i.rev) : '') + '</span><span class="soft"' + (i.held_by ? ' title="Checked out to ' + esc(i.held_by) + '"' : '') + '>' +
      (i.held_by ? 'Out: ' + esc(i.held_by) : !i.mine ? 'View only' : 'Yours') + '</span></button></li>';
  }).join('');
  ovShow(shown.length ? '' : 'Nothing found');
}

function ovBare() {              // to look at, an item with no drawing opens as its model only
  var i = ovPicked(), bare = !!i && !i.mine && !i.drawing;
  ['drawing', 'both'].forEach(function (v) { document.querySelector('input[name="ov-what"][value="' + v + '"]').disabled = bare; });
  return bare;
}

// What the picked part can open as, said before it is opened.
function ovShow(none) {
  var i = ovPicked(), look = !!i && !i.mine, bare = ovBare();
  if (bare && !ov.wanted) ov.wanted = ovRadio('ov-what');      // only the model can open; the next part gets the choice back
  if (bare || ov.wanted) document.querySelector('input[name="ov-what"][value="' + (bare ? 'model' : ov.wanted) + '"]').checked = true;
  if (!bare) ov.wanted = '';
  $('open-vault-which').classList.toggle('none', !(look && i.both));
  $('open-vault-rev').textContent = i && i.rev ? 'Rev ' + i.rev + ', released' : 'Released';
  document.querySelector('input[name="ov-which"][value="released"]').checked = true;
  $('open-vault-go').disabled = !i;
  ovSay(!i ? none || '' : i.mine ? 'Checked out to you: opens so you can change it.' + (i.drawing ? '' : ' It has no drawing yet.') :
    'Opens view only' + (i.held_by ? ', ' + i.held_by + ' has it checked out' : '') + '. To change it, ' +
    (i.held_by ? 'wait until it is checked in, check it out in sparkCAD' : i.both || !i.rev ? 'check it out in sparkCAD first' :
      'start a change in sparkCAD first, or check it out if one is open') + ', then open it here.' +
    (bare ? ' It has no drawing yet.' : ''));
}

function ovBusy(busy, done) {       // done: something opened, and the window can open the next one
  ['open-vault-number', 'open-vault-go'].forEach(function (id) { $(id).disabled = busy; });
  document.querySelectorAll('#open-vault-dialog input[type="radio"], #open-vault-list button').forEach(function (el) { el.disabled = busy; });
  if (!busy) ovBare();
  $('open-vault-close').textContent = done ? 'Close' : 'Cancel';
}

// The answer stays in the window until Fusion has the model, so a model that did not open is never missed.
function openFromVault() {
  var i = ovPicked(), what = ovRadio('ov-what'), mine = ov.ask;
  if (!i || $('open-vault-go').disabled || (what !== 'model' && !leaveUnsaved())) return;
  ovSay('Opening ' + i.number + '\u2026');
  ovBusy(true);
  run('open_from_vault', {part_number: i.number, what: what, which: !i.mine && i.both ? ovRadio('ov-which') : ''}, function (r) {
    var v = r.vault;
    say(esc(v.message));
    if (mine !== ov.ask) return;
    if (v.model) { ovSay('Fusion is opening the model of ' + i.number + '\u2026'); ovModel(v.model, 0); return; }
    if (v.model_problem || (what === 'drawing' && !v.opened)) { ovBusy(false, v.opened); ovSay(v.model_problem || v.message, true); return; }
    $('open-vault-dialog').close();
  }, function (err) {
    if (mine !== ov.ask) return;
    if (scene.locked) { $('open-vault-dialog').close(); return; }       // the sign-in card is under this window
    ovBusy(false);
    ovSay(err.message || String(err), true);
  });
}

function ovModel(id, missed) {
  var mine = ov.ask;
  ov.timer = setTimeout(function () {
    post('model_opening', {id: id}).then(function (next) {
      if (mine !== ov.ask) return;
      var r = next.result;
      if (r.state === 'done' || r.state === 'failed') {
        ovBusy(false, true);
        ovSay(r.text, r.state === 'failed');
        return;
      }
      if (!r.state && missed >= 6) {
        ovBusy(false, true);
        ovSay('Fusion no longer answers. Look there: the model may be open.', true);
        return;
      }
      if (r.state) ovSay(r.state === 'held' ? r.text + '.' : 'Fusion is opening the model of ' + ov.pick + '\u2026');
      ovModel(id, r.state ? 0 : missed + 1);
    }).catch(function (err) { if (mine === ov.ask) { ovBusy(false, true); ovSay(err.message || String(err), true); } });
  }, 700);
}

$('open-vault-list').addEventListener('click', function (e) {
  var b = e.target.closest('[data-number]');
  if (!b) return;
  ov.pick = b.getAttribute('data-number');
  Array.prototype.forEach.call(this.querySelectorAll('[data-number]'), function (o) { o.setAttribute('aria-selected', String(o === b)); });
  ovShow();
});
$('open-vault-list').addEventListener('dblclick', openFromVault);
$('open-vault-number').addEventListener('input', ovList);
$('open-vault-dialog').addEventListener('close', function () { ov.ask += 1; clearTimeout(ov.timer); });

var quietly = false;
function status() {
  var bar = scene.status_bar || {open: 0, indicator: null};
  $('bang').hidden = !bar.indicator;
  vaultPanel();
  if (sd || bc || sec || det || noteTool || exDraw || balMode || revTool || rtState) return;   // keep the tool's prompt
  if (scene.result && (scene.result.path || scene.result.paths || scene.result.vault)) return;   // keep the message
  if (quietly && $('status').classList.contains('bad')) return;
  if (rb.keep) { rebuildTells(rb.keep.html, rb.keep.bad); return; }
  say(bar.indicator ? bar.open + (bar.open === 1 ? ' suggestion open' : ' suggestions open') : 'Ready.');
}

// ---- file and export ----
function saveAs() {
  browse('save_as', function (path) { run('save', {path: path}, function (r) { say('Saved ' + esc(r.path)); }); });
}

function save() {
  if (!scene.file.path) { saveAs(); return; }
  run('save', {}, function (r) { say('Saved ' + esc(r.path)); });
}

$('save').addEventListener('click', save);
$('save-as').addEventListener('click', saveAs);
$('open').addEventListener('click', function () {
  browse('open', function (path) {
    if (leaveUnsaved()) run('open', {path: path}, function (r) { say('Opened ' + esc(r.path)); });
  });
});
$('pdf').addEventListener('click', function () {
  run('export_pdf', {}, function (r) {
    say('PDF written: ' + esc(r.path) + ' (' + r.pages + (r.pages === 1 ? ' page' : ' pages') +
        ') <a href="/api/file?kind=pdf" target="_blank" rel="noopener">open</a>');
  });
});
$('undo').addEventListener('click', function () { run('undo'); });
$('redo').addEventListener('click', function () { run('redo'); });
$('vault').addEventListener('click', function () { vaultNext = true; smAskOrSave(); });
$('sm-dialog').addEventListener('close', function () {
  document.body.classList.remove('proc-first');
  if ($('sm-dialog').returnValue !== 'ok') vaultNext = false;
});
$('open-vault').addEventListener('click', function () { openFromVaultDialog(''); });
$('open-vault-go').addEventListener('click', openFromVault);
$('open-vault-number').addEventListener('keydown', function (e) {
  if (e.key === 'Enter') { e.preventDefault(); openFromVault(); }
});
$('vault-go').addEventListener('click', saveToVault);
$('vault-part-type').addEventListener('change', partTypeChanged);
$('zoom').addEventListener('change', function () { zoomTo($('zoom').value); });
$('add-sheet').addEventListener('click', function () { run('add_sheet'); });

// Title block owner (ADR-204): the Spark logo is locked; only a customer's design shows another name or logo.
function ownerInfo(r) {
  $('logo-info').textContent = r.spark ? 'Spark Robotic' : r.picture || 'None';
  $('logo-lock').style.visibility = r.spark ? '' : 'hidden';
  $('logo-upload').disabled = r.spark;              // greyed, not hidden: controls stay put
  $('logo-clear').disabled = r.spark || !r.picture;
  if (document.activeElement !== $('customer')) $('customer').value = r.spark ? '' : r.name;
}
$('customer').addEventListener('change', function () { run('set_customer', {name: this.value}); });
$('customer').addEventListener('keydown', function (e) { if (e.key === 'Enter') this.blur(); });
$('logo-upload').addEventListener('click', function () { $('logo-file').click(); });
$('logo-file').addEventListener('change', function () {
  var f = this.files && this.files[0];
  this.value = '';
  if (!f) return;
  var reader = new FileReader();
  reader.onload = function () { run('set_customer', {data: reader.result, picture: f.name}); };
  reader.readAsDataURL(f);
});
$('logo-clear').addEventListener('click', function () { run('set_customer', {clear: true}); });

$('remove-sheet').addEventListener('click', function () {
  var name = (scene.sheet.name || scene.sheet.id);
  if (window.confirm('Remove ' + name + ' and everything on it?')) run('remove_sheet', {sheet: scene.sheet.id});
});
Array.prototype.forEach.call(document.querySelectorAll('[data-side]'), function (b) {
  b.addEventListener('click', function () {
    run('project_view', {id: scene.selected_view, side: b.getAttribute('data-side')});
  });
});
$('break-link').addEventListener('click', function () { run('break_link', {id: scene.selected_view}); });
['style', 'quality'].forEach(function (field) {
  $('view-' + field).addEventListener('change', function () { setDisplay(field); });
});
$('ex-lines').addEventListener('change', function () {
  run('set_explode_lines', {id: scene.selected_view, lines: $('ex-lines').value});
});
$('ex-direction').addEventListener('change', function () {
  say('Drawing the exploded view again from the model…');
  run('set_explode_direction', {id: scene.selected_view, view: $('ex-direction').value});
});
$('ex-draw').addEventListener('click', function () {
  if (exDraw) { exStopDraw(); say(''); return; }
  exDraw = {id: scene.selected_view, a: null};
  $('sheet').querySelector('svg').classList.add('ex-drawing');
  $('ex-draw').classList.add('on');
  say('Click where the explode line starts, then where it ends. Esc cancels.');
});
document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape' && exDraw) { exStopDraw(); say(''); }
});
$('view-balloon').addEventListener('click', function () {
  if (balMode) { balStop(); say(''); return; }
  if (exDraw) exStopDraw();
  if (sd) sdStop();
  if (sec) secStop();
  if (det) detStop();
  balMode = true;
  $('sheet').querySelector('svg').classList.add('balloon-mode');
  $('view-balloon').classList.add('on');
  say('Click a part on any view to balloon it with its BOM item number. Esc stops.');
});
document.addEventListener('keydown', function (e) {
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
  if (e.key === 'Escape' && balMode) { balStop(); say(''); }
  if ((e.key === 'Delete' || e.key === 'Backspace') && balSel && !x3d) {
    var id = balSel;
    balSel = null;
    e.stopImmediatePropagation();
    run('delete_balloon', {id: id}, function () { say('Balloon removed. Undo puts it back.'); });
  }
}, true);
$('ex-hand').addEventListener('click', function () { run('explode_lines_to_hand', {id: scene.selected_view}); });
$('ex-3d').addEventListener('click', function () { x3dOpen(scene.selected_view); });
$('x3d-cancel').addEventListener('click', x3dClose);
$('x3d-done').addEventListener('click', function () { x3dDone(); });
$('x3d-save-state').addEventListener('click', function () {
  var name = $('x3d-state-name').value.trim();
  if (!name) { $('x3d-state-name').focus(); $('x3d-status').textContent = 'Type a name for the new state first.'; return; }
  x3dDone(name);
});
$('x3d-hide').addEventListener('click', function () { if (x3d) x3d.ed.setHidden(x3dSelected(), true); });
$('x3d-showall').addEventListener('click', function () { if (x3d) x3d.ed.showAll(); });
$('x3d-undo').addEventListener('click', function () { if (x3d) x3d.ed.undo(); });
$('x3d-redo').addEventListener('click', function () { if (x3d) x3d.ed.redo(); });
$('x3d-fit').addEventListener('click', function () { if (x3d) x3d.ed.fit(); });
// "Use this angle" (ADR-142): Done draws the sheet view from the direction the window looks from at this click.
$('x3d-angle').addEventListener('click', function () {
  if (!x3d || !x3d.ed) return;
  if (!x3d.id) { say('Use this angle turns one exploded view: open the window from that view.'); return; }
  x3d.angle = x3d.ed.viewAngle();
  $('x3d-angle').setAttribute('aria-pressed', 'true');
  $('x3d-angle').lastElementChild.textContent = 'Angle kept ✓';
  say('Angle kept. Done draws the exploded view from it.');
});
$('x3d-lines').addEventListener('change', function () { if (x3d) x3d.ed.setLineMode($('x3d-lines').value); });
$('x3d-filter').addEventListener('input', x3dParts);
$('x3d-reset').addEventListener('click', function () { if (x3d) x3d.ed.resetToPlanner(x3dSelected()); });
$('x3d-pick').addEventListener('change', function () {
  var v = $('x3d-pick').value;
  if (x3d) x3d.ed.setPick(x3dSelected(), v === 'on' ? true : v === 'off' ? false : null);
});
document.addEventListener('keydown', function (e) {
  if (!x3d || e.target.tagName === 'INPUT') return;
  var k = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); e.stopImmediatePropagation(); x3d.ed.undo(); }
  else if ((e.ctrlKey || e.metaKey) && k === 'y') { e.preventDefault(); e.stopImmediatePropagation(); x3d.ed.redo(); }
  else if (!e.ctrlKey && !e.metaKey && !e.altKey && k === 'h') {
    e.preventDefault(); e.stopImmediatePropagation();
    if (e.shiftKey) x3d.ed.showAll(); else x3d.ed.setHidden(x3dSelected(), true);
  }
}, true);
$('ex-undo-line').addEventListener('click', function () {
  var f = frameById(scene.selected_view);
  if (f && f.hand_lines) run('delete_explode_line', {id: f.id, index: f.hand_lines - 1});
});
$('view-real-threads').addEventListener('change', function () {
  run('set_real_threads', {id: scene.selected_view, on: $('view-real-threads').checked});
});
// Delete on the ribbon is the Delete key: whatever is selected, one thing or several (ADR-190).
$('delete-view').addEventListener('click', function () {
  document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Delete', bubbles: true}));
});
$('apply-lines').addEventListener('click', function () {
  var opts = {min_line_mm: $('min-line').value, small_feature_mm: $('small-feature').value};
  if (String(scene.views.small_part_pct) !== $('small-part').value) opts.small_part_pct = $('small-part').value;
  run('set_view_options', opts);
});
$('split-above').addEventListener('click', function () {
  run('split_table', {row: scene.selection.key, where: 'above'});
});
$('split-below').addEventListener('click', function () {
  run('split_table', {row: scene.selection.key, where: 'below'});
});
$('bang').addEventListener('click', function () { showTab('checks'); });

document.addEventListener('keydown', function (e) {
  if (x3d) return; // the 3D explode window has its own keys
  var typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target && e.target.tagName) || '');
  if (scene && scene.locked) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !typing) { e.preventDefault(); run('undo'); return; }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); save(); return; }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b' && !typing && !(e.target && e.target.isContentEditable)) { e.preventDefault(); rebuild(); return; }     // as in SOLIDWORKS
  if (typing || !scene || scene.locked) return;
  if (e.key === 'Escape' && sd) { sdEscape(); return; }
  if (bc && e.key === 'Escape') { if (bc.picks.length) { bc.picks.pop(); bcDraw(); bcSay(); } else { bcStop(); say(''); } return; }
  if (bc && e.key === 'Enter') { e.preventDefault(); bcFinish(); return; }
  if ((e.key === 'Delete' || e.key === 'Backspace') && selDim) {
    e.preventDefault();
    dimDelete();
    return;
  }
  if ((e.key === 'Delete' || e.key === 'Backspace') && scene.selected_view) {
    e.preventDefault();
    run('delete_view', {id: scene.selected_view});
  } else if (e.key === 'Escape' && singlePick()) {
    pickOnly();
    draw();
  }
});
window.addEventListener('beforeunload', function (e) {
  if (!movedOn && scene && scene.file && scene.file.dirty) { e.preventDefault(); e.returnValue = ''; }
});

// ---- Smart dimensions (ADR-135, Daniel X6a 2026-12-12) ----
// The engine does every rule (snap, what a pick is, the dimension's value from the model); the page only asks
// what is under the mouse (snap_at, no undo step) and sends the picks.
function dimOverlay(svg) {
  var H = scene.sheet.height;
  var g = svg.querySelector('#overlay') || svg;
  (scene.dimensions || []).concat(scene.callouts || []).forEach(function (d) {
    if (!d.box) return;
    var r = document.createElementNS(NS, 'rect');
    r.setAttribute('class', 'dimhit' + (d.id === selDim ? ' sel' : '') + (d.lost ? ' lost' : ''));
    r.setAttribute('x', d.box[0]);
    r.setAttribute('y', H - d.box[3]);
    r.setAttribute('width', Math.max(0.5, d.box[2] - d.box[0]));
    r.setAttribute('height', Math.max(0.5, d.box[3] - d.box[1]));
    r.setAttribute('data-dim', d.id);
    var t = document.createElementNS(NS, 'title');
    t.textContent = d.lost ? d.text + ' (its model edge is gone: pick it again or delete it)' : d.text;
    r.appendChild(t);
    g.appendChild(r);
  });
  // the sizes the drawing writes by itself: tables, slots, radii, the flat pattern (ADR-295). An ordinate has its own menu.
  var named = {};
  (scene.ordinates || []).forEach(function (o) { named[o.size] = true; });
  (scene.sizes || []).forEach(function (d) {
    if (named[d.id]) return;
    var r = document.createElementNS(NS, 'rect');
    r.setAttribute('class', 'dimhit fixed' + (d.id === selDim ? ' sel' : ''));
    r.setAttribute('x', d.box[0]);
    r.setAttribute('y', H - d.box[3]);
    r.setAttribute('width', Math.max(0.5, d.box[2] - d.box[0]));
    r.setAttribute('height', Math.max(0.5, d.box[3] - d.box[1]));
    r.setAttribute('data-size', d.id);
    var t = document.createElementNS(NS, 'title');
    t.textContent = d.text + ': click for tolerance and text';
    r.appendChild(t);
    g.appendChild(r);
  });
  (scene.ordinates || []).forEach(function (o, i) {
    if (!o.box) return;
    var r = document.createElementNS(NS, 'rect');
    r.setAttribute('class', 'dimhit fixed' + (o.size === selDim ? ' sel' : ''));
    r.setAttribute('x', o.box[0]);
    r.setAttribute('y', H - o.box[3]);
    r.setAttribute('width', Math.max(0.5, o.box[2] - o.box[0]));
    r.setAttribute('height', Math.max(0.5, o.box[3] - o.box[1]));
    r.setAttribute('data-ord', i);
    var t = document.createElementNS(NS, 'title');
    t.textContent = o.name + ' ' + o.text + ': click for its name, tolerance and text';
    r.appendChild(t);
    g.appendChild(r);
  });
}

function sizeOpen(id) {
  selDim = id;
  draw();
  showTab('props', true);
}

// One named dimension of the Dimensions sheet (ADR-160): its name typed in place, ours back, or hidden. The distance
// itself always comes from the model.
function ordMenu(o, x, y) {
  var menu = $('bom-menu');
  menu.innerHTML = '<div class="ctx-head">Dimension ' + esc(o.text) + '</div>' +
    '<label class="ctx-field">Name <input id="ord-name" type="text" maxlength="24" value="' + esc(o.name) + '"></label>' +
    '<button type="button" data-act="ok">Rename</button>' +
    '<button type="button" data-act="auto"' + (o.name === o.auto ? ' disabled' : '') + '>Back to ' + esc(o.auto || 'no name') + '</button>' +
    '<button type="button" data-act="tol">Tolerance and text…</button>' +
    '<button type="button" data-act="hide">Hide this dimension</button>';
  menu.hidden = false;
  menu.style.left = Math.min(x, window.innerWidth - 230) + 'px';
  menu.style.top = Math.min(y, window.innerHeight - 170) + 'px';
  function done(change) {
    menu.hidden = true;
    var args = {id: o.id, axis: o.axis, at: o.at};
    Object.keys(change).forEach(function (k) { args[k] = change[k]; });
    run('part_dimensions', args);
  }
  var input = $('ord-name');
  input.focus();
  input.select();
  input.onkeydown = function (ev) {
    ev.stopPropagation();
    if (ev.key === 'Enter') done({name: input.value});
    if (ev.key === 'Escape') menu.hidden = true;
  };
  menu.onclick = function (ev) {
    var act = ev.target.getAttribute('data-act');
    if (!act) { ev.stopPropagation(); return; }
    if (ev.target.disabled) return;
    if (act === 'tol') { menu.hidden = true; sizeOpen(o.size); return; }
    done(act === 'ok' ? {name: input.value} : act === 'auto' ? {name: null} : {hidden: true});
  };
}

function dimPanel() {
  var u = scene.units || 'mm';
  ownerInfo(scene.owner);
  $('units-info').textContent = scene.units_read === false
    ? 'Not read from the model' : (u === 'in' ? 'Inches' : 'Millimeters');
  $('smart-dim').classList.toggle('on', !!sd);
  var mc = $('model-changed');
  mc.hidden = !toUpdate();
  $('update-why').textContent = scene.model_changed ? 'The model changed'
    : 'Drawn by an older version: an overall size or a hole callout can be wrong';
  var dim = (scene.dimensions || []).filter(function (d) { return d.id === selDim; })[0];
  var hole = (scene.callouts || []).filter(function (d) { return d.id === selDim; })[0];
  var size = (scene.sizes || []).filter(function (d) { return d.id === selDim; })[0];
  if (!dim && !hole && !size) { selDim = null; $('dim-tools').hidden = true; return; }
  $('dim-delete').hidden = !!size;      // it comes from the model
  $('s-dim').hidden = !dim || dim.measure === 'angle';      // an angle has no second unit
  $('dim-tools').hidden = false;
  var item = dim || hole || size;
  $('dim-text').textContent = item.text + (item.lost ? '\nIts model edge is gone: pick it again or delete it.' : '');
  dimArcEnds(dim);
  dimTolShow(item, !dim || dim.measure === 'chamfer');
  ['before', 'after', 'below'].forEach(function (k) {
    if (document.activeElement !== $('dim-' + k)) $('dim-' + k).value = item[k] || '';
  });
  if (dim) {
    $('dim-alt').value = dim.alt_units || '';
    $('dim-alt-dec').disabled = !dim.alt_units;
    $('dim-alt-dec').value = dim.alt_decimals == null ? '' : dim.alt_decimals;
  }
}

function dimDelete() {
  if ((scene.sizes || []).some(function (d) { return d.id === selDim; })) return;
  var hole = (scene.callouts || []).some(function (c) { return c.id === selDim; });
  var id = selDim;
  selDim = null;
  run(hole ? 'delete_hole_callout' : 'delete_dimension', {id: id});
}

function dimUnits(field, value) {
  var args = {id: selDim};
  args[field] = value === '' ? null : value;
  if (field === 'decimals') args.part = dimPart.part;
  run('set_dimension_units', args, null, dimPanel);     // refused: the box shows what is set
}

function sheetPt(svg, e) {
  var p = point(svg, e);
  return {x: p.x, y: scene.sheet.height - p.y};
}

// The tool picks like SOLIDWORKS Smart Dimension (ADR-137, Daniel 2026-12-13): a hole, circle, arc or chamfer
// shows its own dimension at once (a live preview on the pointer); a plain edge, corner or point waits for a
// second pick; with two picks the preview is the distance or angle between them, horizontal / vertical /
// aligned (or the angle's side) by where the pointer is. Right-click locks the orientation; a click places it.
// Esc undoes the last pick (and stops the tool when nothing is picked). Shift on a circle measures to its near
// side (SOLIDWORKS arc condition Min); Ctrl+click places the text even on a line.
function sdStart() {
  if (bc) bcStop();
  if (sec) secStop();
  if (det) detStop();
  if (noteTool) noteStop();
  if (exDraw) exStopDraw();
  if (balMode) balStop();
  sd = {picks: [], hover: null, asking: false, want: null, lock: null, lockAt: null, prev: null, pAsking: false, pWant: null};
  selDim = null;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.add('sd-on');
  $('smart-dim').classList.add('on');
  say('Smart dimension: pick a hole or arc, or two items. Esc stops.');
}

function sdStop() {
  sd = null;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.remove('sd-on');
  var g = $('sd-g');
  if (g) g.parentNode.removeChild(g);
  $('smart-dim').classList.remove('on');
}

function sdAsk(at) {
  return post('snap_at', {x: at.x, y: at.y}).then(function (body) { return body.result || {}; });
}

function sdReady() {
  // a preview can show: two picks, or one pick on a feature that has its own dimension
  return sd && (sd.picks.length === 2 || (sd.picks.length === 1 && sd.picks[0].alone));
}

function sdArgs(at) {
  var args = {picks: sd.picks.map(function (h) { return {x: h.px, y: h.py, prefer: h.prefer, cond: h.cond || null}; }),
              at: {x: at.x, y: at.y}};
  if (sd.lock) args.orient = sd.lock;
  if (sd.lockAt) args.side_at = sd.lockAt;
  return args;
}

function sdPreview(at) {
  if (!sdReady()) { if (sd) sd.prev = null; return; }
  sd.pWant = at;
  if (sd.pAsking) return;
  sd.pAsking = true;
  var key = sd.picks.length;
  post('smart_preview', sdArgs(at)).then(function (body) {
    if (!sd) return;
    sd.pAsking = false;
    if (sd.picks.length !== key) { sd.prev = null; sdDraw(); return; }
    sd.prev = body.result || null;
    sdDraw();
    if (sd.pWant !== at) sdPreview(sd.pWant);
  }).catch(function () { if (sd) sd.pAsking = false; });
}

function sdHover(svg, e) {
  if (!sd) return;
  sd.want = sheetPt(svg, e);
  sdPreview(sd.want);
  if (sd.asking) return;
  sd.asking = true;
  var at = sd.want;
  sdAsk(at).then(function (r) {
    if (!sd) return;
    sd.asking = false;
    sd.hover = sd.picks.length === 2 ? null : r.hit;   // two picks: the next click only places
    sdDraw();
    if (sd.want !== at) sdHover(svg, {clientX: e.clientX, clientY: e.clientY});
  }).catch(function () { if (sd) sd.asking = false; });
}

var FEATURE_TIP = {hole: 'hole callout', diameter: 'diameter', radius: 'radius', fillet: 'fillet radius',
                   chamfer: 'chamfer', edge: 'edge', vertex: 'corner', center: 'centre', point: 'point'};

function sdShape(g, hit, cls) {
  var H = scene.sheet.height;
  var el;
  if (hit.kind === 'circle' || hit.kind === 'arc') {
    el = document.createElementNS(NS, 'circle');
    el.setAttribute('cx', hit.x); el.setAttribute('cy', H - hit.y); el.setAttribute('r', hit.r);
  } else if (hit.kind === 'ellipse') {
    el = document.createElementNS(NS, 'ellipse');
    el.setAttribute('cx', hit.x); el.setAttribute('cy', H - hit.y);
    el.setAttribute('rx', hit.rx); el.setAttribute('ry', hit.ry);
    el.setAttribute('transform', 'rotate(' + (-(hit.rot || 0) * 180 / Math.PI) + ' ' + hit.x + ' ' + (H - hit.y) + ')');
  } else if (hit.kind === 'edge') {
    el = document.createElementNS(NS, 'line');
    el.setAttribute('x1', hit.a[0]); el.setAttribute('y1', H - hit.a[1]);
    el.setAttribute('x2', hit.b[0]); el.setAttribute('y2', H - hit.b[1]);
  } else {
    el = document.createElementNS(NS, 'circle');
    el.setAttribute('cx', hit.x); el.setAttribute('cy', H - hit.y); el.setAttribute('r', 0.9);
  }
  el.setAttribute('class', cls);
  g.appendChild(el);
}

function sdDraw() {
  var svg = $('sheet').querySelector('svg');
  if (!svg || !sd) return;
  var g = $('sd-g');
  if (g) g.parentNode.removeChild(g);
  g = document.createElementNS(NS, 'g');
  g.setAttribute('id', 'sd-g');
  sd.picks.forEach(function (h) { sdShape(g, h, 'sd-pick'); });
  if (sd.prev && sd.prev.svg && sdReady()) {
    var pg = document.createElementNS(NS, 'g');
    pg.setAttribute('class', 'sd-prev');
    pg.innerHTML = sd.prev.svg;
    g.appendChild(pg);
  }
  if (sd.hover) {
    sdShape(g, sd.hover, 'sd-hl');
    var t = document.createElementNS(NS, 'text');
    t.setAttribute('class', 'sd-tip');
    t.setAttribute('x', sd.hover.x + 2);
    t.setAttribute('y', scene.sheet.height - sd.hover.y - 2);
    var same = sd.picks.length === 1 && sdSame(sd.picks[0], sd.hover);
    t.textContent = same && sd.hover.kind === 'edge' ? 'edge length' : (FEATURE_TIP[sd.hover.feature] || sd.hover.feature || '');
    g.appendChild(t);
  }
  svg.appendChild(g);
}

function sdSame(a, b) {
  return a && b && a.kind === b.kind && Math.abs(a.x - b.x) < 1e-6 && Math.abs(a.y - b.y) < 1e-6 &&
    (a.kind !== 'edge' || (a.a[0] === b.a[0] && a.a[1] === b.a[1] && a.b[0] === b.b[0] && a.b[1] === b.b[1]));
}

function sdSameEdge(a, b) {
  return a && b && a.kind === 'edge' && b.kind === 'edge' &&
    ((a.a[0] === b.a[0] && a.a[1] === b.a[1] && a.b[0] === b.b[0] && a.b[1] === b.b[1]) ||
     (a.a[0] === b.b[0] && a.a[1] === b.b[1] && a.b[0] === b.a[0] && a.b[1] === b.a[1]));
}

function sdSay() {
  if (!sd) return;
  if (sd.picks.length === 0) {
    say('Smart dimension: pick a hole or arc, or two items. Esc stops.');
  } else if (sd.picks.length === 1 && sd.picks[0].alone) {
    say('Click where the ' + (FEATURE_TIP[sd.picks[0].feature] || 'dimension') + ' goes, or pick a second item. Esc undoes.');
  } else if (sd.picks.length === 1) {
    say('Pick a second item, or the same edge again for its length. Esc undoes.');
  } else {
    say('Click to place. Right-click locks the direction. Esc undoes.');
  }
}

function sdPlace(at) {
  var args = sdArgs(at);
  sd.picks = [];
  sd.hover = null;
  sd.prev = null;
  sd.lock = null;
  sd.lockAt = null;
  run('smart_dimension', args, function (res) {
    if (res && res.id) { pickOnly('dim', res.id); draw(); showTab('props', true); }
    say('Dimension placed. Pick the next item, or Esc to stop.');
  });
}

function sdClick(svg, e) {
  var at = sheetPt(svg, e);
  var force = e.ctrlKey || e.metaKey;   // Ctrl+click: put the text here even on a line
  var shift = e.shiftKey;               // Shift on a circle: its near side (arc condition Min)
  if (sd.picks.length === 2 || (force && sdReady())) { sdPlace(at); return; }
  sdAsk(at).then(function (r) {
    if (!sd) return;
    var hit = r.hit;
    if (sd.picks.length === 0) {
      if (!hit) { say('Nothing to dimension there: pick a hole, arc, chamfer, edge or corner.'); return; }
      sd.picks.push(dict(hit, at, shift));
    } else if (hit && (!sdSame(sd.picks[0], hit) || sdSameEdge(sd.picks[0], hit))) {
      sd.picks.push(dict(hit, at, shift));
    } else if (sd.picks[0].alone) {
      sdPlace(at);
      return;
    } else {
      say('Pick a second item, or the same edge again for its length.');
      return;
    }
    sd.hover = null;
    sd.prev = null;
    sdPreview(at);
    sdDraw();
    sdSay();
  });
}

function sdEscape() {
  if (!sd) return;
  if (!sd.picks.length) { sdStop(); say(''); return; }
  sd.picks.pop();             // SOLIDWORKS: Esc undoes the last pick
  sd.lock = null;
  sd.lockAt = null;
  sd.prev = null;
  if (sd.want) sdPreview(sd.want);
  sdDraw();
  sdSay();
}

function sdLock(svg, e) {
  // Right-click while a two-pick preview shows: lock its orientation (or the angle's side), again to unlock.
  if (!sd || sd.picks.length !== 2) return false;
  e.preventDefault();
  if (sd.lock || sd.lockAt) {
    sd.lock = null; sd.lockAt = null;
    say('Unlocked: the dimension follows the pointer again.');
  } else if (sd.prev && sd.prev.measure === 'angle') {
    sd.lockAt = sheetPt(svg, e);
    say('Angle side locked: move the text anywhere, click to place. Right-click unlocks.');
  } else if (sd.prev && sd.prev.orient) {
    sd.lock = sd.prev.orient;
    say('Locked ' + ({h: 'horizontal', v: 'vertical', aligned: 'aligned'}[sd.lock] || sd.lock) + ': click to place. Right-click unlocks.');
  }
  if (sd.want) sdPreview(sd.want);
  return true;
}

function dict(hit, at, shift) {
  // the hit as shown, plus the click spot sent back as the pick (the engine snaps it again)
  var out = {};
  Object.keys(hit).forEach(function (k) { out[k] = hit[k]; });
  out.px = at.x; out.py = at.y;
  var round = hit.kind === 'circle' || hit.kind === 'arc' || hit.kind === 'ellipse';
  out.prefer = hit.kind === 'edge' ? 'edge' : round ? 'round' : null;
  if (shift && round) out.cond = 'min';
  return out;
}

function dimArcEnds(dim) {
  var box = $('dim-arc');
  var ends = (dim && dim.arc_ends) || {};
  var keys = Object.keys(ends);
  box.hidden = !keys.length;
  ['p1', 'p2'].forEach(function (k) {
    var sel = $('dim-arc-' + k);
    sel.parentNode.hidden = !(k in ends);
    if (k in ends) sel.value = ends[k];
  });
}

$('smart-dim').addEventListener('click', function () { if (sd) { sdStop(); say(''); } else sdStart(); });

// ---- Rebuild (ADR-298): SR Tools in Fusion reads the model again, then the drawing takes it. The page stays free.
var rb = {timer: null, count: null, said: '', keep: null, ask: false};     // keep: what it said last, until the next command; ask: bomAsk

function rebuild() {
  if ($('rebuild').disabled) return;
  $('rebuild').disabled = true;
  rb.said = '';
  rb.ask = true;
  say('Rebuild: asking Fusion…');
  run('rebuild', {}, null, rebuildState);
}
$('rebuild').addEventListener('click', rebuild);

function rebuildState() {
  clearTimeout(rb.timer);
  var r = scene.rebuild;
  if (!r) return;
  var drawing = !!(scene.drawing && scene.drawing.updating), b = $('rebuild');
  b.disabled = !!r.now || drawing || !!scene.view_only;     // view only shows what the vault holds (ADR-303)
  if (!b.hasAttribute('data-title')) b.setAttribute('data-title', b.title);
  b.title = scene.view_only ? 'Off while the drawing is open view only: it shows what the vault holds' : b.getAttribute('data-title');
  b.classList.toggle('busy', !!r.now || drawing);
  b.classList.toggle('due', !b.disabled && toUpdate());
  if (rb.count !== null && r.count !== rb.count) rebuildEnded(r.report || {}, drawing);
  rb.count = r.count;
  if (r.now) { rebuildSays(r.now); rb.timer = setTimeout(rebuildAsk, 700); }
}

function rebuildSays(text) {
  if (!$('status').classList.contains('bad')) say('Rebuild: ' + esc(text) + '…');
}

function rebuildAsk() {
  fetch('/api/drawing').then(function (r) { return r.json(); }).then(function (got) {
    var r = got.rebuild;
    if (r.count === rb.count && r.now) {
      rebuildSays(r.now);
      rb.timer = setTimeout(rebuildAsk, 700);
      return;
    }
    if (drag || exDraw) { rb.timer = setTimeout(rebuildAsk, 700); return; }
    queue = queue.then(function () {
      return fetch('/api/scene').then(function (r) { return r.json(); }).then(load);
    }).catch(function () { rb.timer = setTimeout(rebuildAsk, 2000); });
  }).catch(function () { rb.timer = setTimeout(rebuildAsk, 2000); });
}

function rebuildTells(html, bad) {
  rb.keep = {html: html, bad: bad};
  say(html);
  if (bad) $('status').className = 'bad';
}

function rebuildEnded(report, drawing) {
  if (report.problem) rebuildTells(esc(report.problem), true);
  else if (drawing) { rb.said = report.said ? esc(report.said) + ' ' : ''; rebuildTells(rb.said + 'Drawing the views again…'); }
  else rebuildTells(esc(report.said || 'The views are drawn again.'));      // never empty: say('') asks for the kept words again
  if (vaultAgain && (report.problem || !drawing)) vaultWritten(report.problem);
  if (!drawing) bomAsk();
}

function viewsUpdated(r) {
  var said = rb.said;
  rb.said = '';
  if (vaultAgain) vaultWritten(r.error && 'The views were not updated: ' + r.error);
  if (r.error) { rebuildTells('The views were not updated: ' + esc(r.error), true); return; }
  var lost = r.lost || [], sizes = r.sizes || [];
  if (sizes.length) {
    said += 'New sizes: ' + sizes.slice(0, 6).map(function (s) { return esc(s[0]) + ' is now ' + esc(s[1]); }).join(', ') +
      (sizes.length > 6 ? ' and ' + (sizes.length - 6) + ' more' : '') + '. ';
  }
  rebuildTells(said + 'Views drawn again: ' + (r.redrawn || []).length + '. ' +
      (lost.length ? lost.length + (lost.length === 1 ? ' note' : ' notes') + ' lost the model edge: see the Checks tab.' : 'Every note ' + ((r.waiting || []).length ? 'on the other views ' : '') + 'found its edge again.') +
      ((r.waiting || []).length ? ' Exploded views are planned again from the model.' : ''));
  bomAsk();
}
$('dim-alt').addEventListener('change', function () { dimUnits('alt_units', $('dim-alt').value); });
$('dim-dec').addEventListener('change', function () { dimUnits('decimals', $('dim-dec').value); });
$('dim-alt-dec').addEventListener('change', function () { dimUnits('alt_decimals', $('dim-alt-dec').value); });
['before', 'after', 'below'].forEach(function (k) {
  $('dim-' + k).addEventListener('change', function () {
    var args = {id: selDim};
    args[k] = $('dim-' + k).value;
    run('set_dimension_text', args);
  });
});
$('dim-delete').addEventListener('click', dimDelete);
['p1', 'p2'].forEach(function (k) {
  $('dim-arc-' + k).addEventListener('change', function () {
    run('set_arc_condition', {id: selDim, end: k, cond: $('dim-arc-' + k).value});
  });
});

fetch('/api/scene').then(function (r) { return r.json(); }).then(function (first) {
  load(first);
  if (first.window_note) say(esc(first.window_note));
}).catch(showError);

// ---- Section view tool (ADR-140, builds ADR-117) ----
// Like SOLIDWORKS' Section View: pick Horizontal, Vertical, Auxiliary (any angle) or Stepped, click the cut on
// the parent view (clicks snap to hole centres and corners), then move the pointer to the side the section goes
// (in third angle the arrows point away from it, F flips them) and click to place it, lined up with its parent
// (Ctrl: anywhere).
// The engine cuts the model; the page only draws the live preview of the cut line, arrows and frame.
// ---- Detail view tool (SOLIDWORKS Detail View): click the middle, then the edge of the circle, then the place ----
var det = null;   // {parent, c, r, at, phase 'circle' | 'place'}

function detStart() {
  if (sd) sdStop();
  if (exDraw) exStopDraw();
  if (balMode) balStop();
  if (sec) secStop();
  if (noteTool) noteStop();
  var f = frameById(scene.selected_view);
  det = {parent: f.id, c: null, r: 0, at: null, phase: 'circle', down: null};
  $('sheet').querySelector('svg').classList.add('sec-on');
  $('detail-tool').classList.add('on');
  detSay();
}

function detSay() {
  say(det.phase === 'place' ? 'Click where the detail goes.' : det.c ? 'Click how far the circle reaches.' : 'Click the middle of the detail, or drag the circle.');
}

// The circle never reaches past the view it is taken from.
function detRadius(at) {
  var f = frameById(det.parent);
  return Math.min(Math.hypot(at.x - det.c.x, at.y - det.c.y), Math.hypot(f.w, f.h) / 2);
}

function detStop() {
  det = null;
  var svg = $('sheet').querySelector('svg'), g = $('det-g');
  if (svg) svg.classList.remove('sec-on');
  if (g) g.parentNode.removeChild(g);
  $('detail-tool').classList.remove('on');
}

function detDraw() {
  var svg = $('sheet').querySelector('svg'), H = scene.sheet.height, g = $('det-g');
  if (!svg || !det) return;
  if (g) g.parentNode.removeChild(g);
  g = secSvg('g', {id: 'det-g'}, svg);
  if (!det.c) return;
  var r = det.phase === 'place' ? det.r : det.at ? detRadius(det.at) : 0;
  secSvg('circle', {'class': 'sec-ghost', cx: det.c.x, cy: H - det.c.y, r: r}, g);
  if (det.phase !== 'place' || !det.at) return;
  secSvg('circle', {'class': 'sec-ghost', cx: det.at.x, cy: H - det.at.y, r: 2 * r}, g);
}

function detMove(svg, e) { det.at = sheetPt(svg, e); detDraw(); }

function detClick(svg, e) {
  var at = sheetPt(svg, e), f = frameById(det.parent);
  det.at = at;
  if (!f) { detStop(); return; }
  if (!det.c) {
    if (at.x < f.x || at.x > f.x + f.w || at.y < f.y || at.y > f.y + f.h) { say('Click on ' + esc(f.label) + ', the selected view.'); return; }
    det.c = at;
    det.down = {x: e.clientX, y: e.clientY};
    detSay();
  } else if (det.phase === 'circle') {
    var r = detRadius(at);
    if (r < 1) return;   // a double-click's second click
    det.r = r;
    det.phase = 'place';
    detSay();
  } else {
    var args = {parent: det.parent, cx: round4(det.c.x), cy: round4(det.c.y), r: round4(det.r), x: round4(at.x), y: round4(at.y)};
    detStop();
    run('add_detail_view', args, function (r) { say('Detail ' + esc(r.letter) + ' placed at ' + esc(r.scale) + '.'); });
    return;
  }
  detDraw();
}

// Pressing, dragging and letting go draws the circle in one go, as in a SOLIDWORKS sketch.
document.addEventListener('pointerup', function (e) {
  var svg = $('sheet').querySelector('svg'), from = det && det.down;
  if (!from) return;
  det.down = null;
  if (svg && Math.hypot(e.clientX - from.x, e.clientY - from.y) > 6) detClick(svg, e);
});

function detTools(f) {
  var b = $('detail-tool');
  b.disabled = !f || !scene.model;
  b.title = !scene.model ? 'Detail view: open the drawing with its model first' : f ? 'Detail view. Click the middle, the edge of the circle, then where it goes' :
    'Detail view: select a view first';
}

$('detail-tool').addEventListener('click', function () { if (det) { detStop(); say(''); } else detStart(); });
document.addEventListener('keydown', function (e) {
  if (!det || e.key !== 'Escape') return;
  e.preventDefault(); e.stopImmediatePropagation();
  if (det.phase === 'place') { det.phase = 'circle'; detDraw(); detSay(); } else if (det.c) { det.c = null; detDraw(); detSay(); } else { detStop(); say(''); }
}, true);

var sec = null;   // {mode, parent, pts, hover, snap, phase 'cut' | 'place', at, flip, edit, ctrl}
var SEC_RUN = 4.0;  // the cut runs this far past the parent view's frame (sheet mm)

function secStart(mode, parentId, editId) {
  if (sd) sdStop();
  if (exDraw) exStopDraw();
  if (balMode) balStop();
  if (det) detStop();
  if (!scene.model) { showError(new Error('A section is cut from the model: open the design in Fusion, then click Rebuild.')); return; }
  sec = {mode: mode, parent: parentId, pts: [], hover: null, snap: null, phase: 'cut', at: null, flip: false,
         edit: editId || null, ctrl: false};
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.add('sec-on');
  secButtons();
  say({h: 'Horizontal section: click where the cut goes.', v: 'Vertical section: click where the cut goes.',
       a: 'Auxiliary section: click two points on the cut (Shift: 15 degree steps).',
       s: 'Stepped section: click the corners; the cut steps square to itself. Double-click or Enter ends it.'}[mode] +
      ' Clicks snap to hole centres and corners. Esc cancels.');
}

function secStop() {
  sec = null;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.remove('sec-on');
  var g = $('sec-g');
  if (g) g.parentNode.removeChild(g);
  secButtons();
}

function secButtons() {
  Array.prototype.forEach.call(document.querySelectorAll('[data-sec]'), function (b) {
    b.classList.toggle('on', !!sec && !sec.edit && b.getAttribute('data-sec') === sec.mode);
  });
  $('sec-recut').classList.toggle('on', !!sec && !!sec.edit);
}

function secFrame() { return frameById(sec.parent); }

function secUnit(dx, dy) { var n = Math.hypot(dx, dy) || 1; return [dx / n, dy / n]; }

// The cut runs across the whole parent frame: from the frame's edge to the other edge along the line, plus SEC_RUN.
function secAcross(p, d) {
  var f = secFrame();
  var lo = -Infinity, hi = Infinity;
  [[d[0], p.x, f.x, f.x + f.w], [d[1], p.y, f.y, f.y + f.h]].forEach(function (c) {
    if (Math.abs(c[0]) < 1e-9) return;
    var t0 = (c[2] - c[1]) / c[0], t1 = (c[3] - c[1]) / c[0];
    lo = Math.max(lo, Math.min(t0, t1));
    hi = Math.min(hi, Math.max(t0, t1));
  });
  if (!isFinite(lo) || !isFinite(hi) || hi < lo) { lo = -10; hi = 10; }
  return [{x: p.x + d[0] * (lo - SEC_RUN), y: p.y + d[1] * (lo - SEC_RUN)},
          {x: p.x + d[0] * (hi + SEC_RUN), y: p.y + d[1] * (hi + SEC_RUN)}];
}

// Out past the frame along the leg, from point p going direction d.
function secOut(p, d) {
  var ends = secAcross(p, d);
  var a = ends[0], b = ends[1];
  return ((b.x - p.x) * d[0] + (b.y - p.y) * d[1]) > ((a.x - p.x) * d[0] + (a.y - p.y) * d[1]) ? b : a;
}

// The leg axis of a stepped cut (set by its first leg) and where the pointer bends the next segment.
function secStepPoint(at) {
  var last = sec.pts[sec.pts.length - 1];
  if (sec.pts.length === 1) {
    return Math.abs(at.x - last.x) >= Math.abs(at.y - last.y) ? {x: at.x, y: last.y} : {x: last.x, y: at.y};
  }
  var a = sec.pts[0], b = sec.pts[1];
  var legH = Math.abs(b.x - a.x) >= Math.abs(b.y - a.y);
  var onLeg = (sec.pts.length % 2) === 1;   // segments alternate: leg, jog, leg ...
  var alongX = legH === onLeg;
  return alongX ? {x: at.x, y: last.y} : {x: last.x, y: at.y};
}

function secAngle(a, at, shift) {
  var dx = at.x - a.x, dy = at.y - a.y;
  if (!shift) return at;
  var ang = Math.round(Math.atan2(dy, dx) / (Math.PI / 12)) * (Math.PI / 12);
  var n = Math.hypot(dx, dy);
  return {x: a.x + Math.cos(ang) * n, y: a.y + Math.sin(ang) * n};
}

// The finished cut line (sheet mm) for the points picked so far and the pointer at `at`.
function secLine(at, shift) {
  var m = sec.mode, p = sec.pts;
  if (m === 'h') return p.length || at ? secAcross(p[0] || at, [1, 0]) : null;
  if (m === 'v') return p.length || at ? secAcross(p[0] || at, [0, 1]) : null;
  if (m === 'a') {
    if (!p.length) return null;
    var q = p.length > 1 ? p[1] : (at ? secAngle(p[0], at, shift) : null);
    if (!q || Math.hypot(q.x - p[0].x, q.y - p[0].y) < 0.5) return null;
    return secAcross(p[0], secUnit(q.x - p[0].x, q.y - p[0].y));
  }
  // stepped
  var pts = p.slice();
  if (at && sec.phase === 'cut' && pts.length) pts.push(secStepPoint(at));
  if (pts.length < 2) return null;
  if (pts.length % 2 === 1) pts.pop();   // it ends on a leg
  if (pts.length < 2) return null;
  var d0 = secUnit(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
  var n = pts.length;
  var d1 = secUnit(pts[n - 1].x - pts[n - 2].x, pts[n - 1].y - pts[n - 2].y);
  var out = [secOut(pts[0], [-d0[0], -d0[1]])].concat(pts.slice(1, n - 1)).concat([secOut(pts[n - 1], d1)]);
  return out;
}

// Arrows point to the right of the first leg (the engine's arrow_dir), the other way when flipped.
function secArrow(cut, flip) {
  var d = secUnit(cut[1].x - cut[0].x, cut[1].y - cut[0].y);
  var a = [d[1], -d[0]];
  return flip ? [-a[0], -a[1]] : a;
}

function secLetter() {
  if (sec && sec.edit) { var f = frameById(sec.edit); return f && f.section ? f.section.letter : '?'; }
  var used = (scene.frames || []).map(function (f) { return f.section ? f.section.letter : null; });
  for (var i = 0; i < 26; i++) {
    var c = String.fromCharCode(65 + i);
    if ('IOQ'.indexOf(c) < 0 && used.indexOf(c) < 0) return c;
  }
  return '?';
}

function secSvg(tag, attrs, parent) {
  var el = document.createElementNS(NS, tag);
  Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
  parent.appendChild(el);
  return el;
}

function secDraw() {
  var svg = $('sheet').querySelector('svg');
  if (!svg || !sec) return;
  var H = scene.sheet.height;
  var g = $('sec-g');
  if (g) g.parentNode.removeChild(g);
  g = secSvg('g', {id: 'sec-g'}, svg);
  var cut = sec.phase === 'place' ? sec.cut : secLine(sec.hover, sec.shift);
  if (sec.snap) secSvg('circle', {'class': 'sec-snap', cx: sec.snap.x, cy: H - sec.snap.y, r: dotR(4)}, g);
  if (!cut) return;
  secSvg('polyline', {'class': 'sec-cut', points: cut.map(function (p) { return p.x + ',' + (H - p.y); }).join(' ')}, g);
  if (sec.mode === 's' && sec.phase === 'cut' && sec.pts.length && sec.hover) {
    var last = sec.pts[sec.pts.length - 1], nxt = secStepPoint(sec.hover);
    secSvg('line', {'class': 'sec-band', x1: last.x, y1: H - last.y, x2: nxt.x, y2: H - nxt.y}, g);
  }
  var a = secArrow(cut, sec.flip);
  var mark = sec.edit && frameById(sec.edit) ? frameById(sec.edit).section.mark : (scene.section_options || {}).defaults || {arrow: 3, letter: 3.4};
  var size = mark.arrow || 3, reach = Math.max(6, size + 2.5), letter = secLetter();
  [[cut[0], cut[1]], [cut[cut.length - 1], cut[cut.length - 2]]].forEach(function (pair) {
    var end = pair[0], d = secUnit(end.x - pair[1].x, end.y - pair[1].y);
    var tip = {x: end.x + a[0] * reach, y: end.y + a[1] * reach};
    secSvg('line', {'class': 'sec-band', x1: end.x, y1: H - end.y, x2: tip.x, y2: H - tip.y}, g);
    var bx = tip.x - a[0] * size, by = tip.y - a[1] * size, px = -a[1] * size / 3, py = a[0] * size / 3;
    secSvg('polygon', {'class': 'sec-arrow', points: [tip.x + ',' + (H - tip.y), (bx + px) + ',' + (H - by - py),
                                                     (bx - px) + ',' + (H - by + py)].join(' ')}, g);
    var t = secSvg('text', {'class': 'sec-letter', x: tip.x + a[0] * 3 + d[0] * 2.5, y: H - (tip.y + a[1] * 3 + d[1] * 2.5),
                            'text-anchor': 'middle', 'dominant-baseline': 'middle'}, g);
    t.textContent = letter;
  });
  if (sec.phase === 'place' && sec.at) {
    var w = sec.size[0], h = sec.size[1];
    var c = secPlaceAt(sec.at);
    secSvg('rect', {'class': 'sec-ghost', x: c.x - w / 2, y: H - (c.y + h / 2), width: w, height: h}, g);
    var cap = secSvg('text', {'class': 'sec-letter', x: c.x, y: H - (c.y - h / 2 - 5), 'text-anchor': 'middle'}, g);
    cap.textContent = 'SECTION ' + letter + '-' + letter;
  }
}

// The section goes on the side the arrows point, lined up with its parent along the arrows (Ctrl: anywhere).
function secPlaceAt(at) {
  if (sec.ctrl) return at;
  var f = secFrame(), a = secArrow(sec.cut, sec.flip);
  var cx = f.x + f.w / 2, cy = f.y + f.h / 2;
  var t = (at.x - cx) * a[0] + (at.y - cy) * a[1];
  return {x: cx + a[0] * t, y: cy + a[1] * t};
}

function secSnap(at) {
  return post('snap_at', {x: at.x, y: at.y}).then(function (body) {
    var hit = body.result && body.result.hit;
    if (!hit || body.result.view !== sec.parent) return null;
    if (hit.kind === 'circle' || hit.kind === 'arc' || hit.kind === 'ellipse' || hit.kind === 'vertex' || hit.kind === 'center') return {x: hit.x, y: hit.y};
    return null;
  }).catch(function () { return null; });
}

function secMove(svg, e) {
  var at = sheetPt(svg, e);
  sec.shift = e.shiftKey;
  sec.ctrl = e.ctrlKey || e.metaKey;
  if (sec.phase === 'place') {
    var a = secArrow(sec.cut, false), s = (at.x - sec.cut[0].x) * a[0] + (at.y - sec.cut[0].y) * a[1];
    // Third angle: the section goes on the side it is seen from, so the arrows point away from it; first angle:
    // toward it (ASME Y14.3, as SOLIDWORKS does). F turns them round (SOLIDWORKS Flip direction).
    var toward = scene.projection === 'first';
    sec.flip = ((s < 0) === toward) !== !!sec.flipKey;
    sec.at = at;
    secDraw();
    return;
  }
  sec.hover = at;
  secDraw();
  if (sec.asking) { sec.want = at; return; }
  sec.asking = true;
  secSnap(at).then(function (hit) {
    if (!sec) return;
    sec.asking = false;
    sec.snap = hit;
    secDraw();
    if (sec.want) { sec.want = null; secMove(svg, {clientX: e.clientX, clientY: e.clientY, shiftKey: sec.shift, ctrlKey: sec.ctrl}); }
  });
}

function secPoint(at) {
  var p = sec.snap && Math.hypot(sec.snap.x - at.x, sec.snap.y - at.y) < 3 ? {x: sec.snap.x, y: sec.snap.y} : at;
  if (sec.mode === 's' && sec.pts.length) p = secStepPoint(p);
  if (sec.mode === 'a' && sec.pts.length) p = secAngle(sec.pts[0], p, sec.shift);
  return p;
}

function secClick(svg, e) {
  var at = sheetPt(svg, e);
  if (sec.phase === 'place') { secPlace(); return; }
  var f = secFrame();
  if (!f) { secStop(); return; }
  if (!sec.pts.length && (at.x < f.x - 6 || at.x > f.x + f.w + 6 || at.y < f.y - 6 || at.y > f.y + f.h + 6)) {
    say('Click on the view the section is cut from (outlined in blue).');
    return;
  }
  var p = secPoint(at), last = sec.pts[sec.pts.length - 1];
  if (last && Math.hypot(p.x - last.x, p.y - last.y) < 0.5) return;   // a double-click's second click
  sec.pts.push(p);
  var done = sec.mode === 'h' || sec.mode === 'v' || (sec.mode === 'a' && sec.pts.length === 2);
  if (done) secCutDone();
  else secDraw();
}

function secCutDone() {
  var cut = secLine(null, false);
  if (!cut || cut.length < 2) { say('That cut is too short. Click again.'); sec.pts = []; secDraw(); return; }
  sec.cut = cut;
  if (sec.edit) {
    var id = sec.edit;
    var wire = cut.map(function (p) { return [round4(p.x), round4(p.y)]; });
    secStop();
    say('Cutting the section again from the model…');
    run('set_section', {id: id, cut: wire}, function () { say('Section cut again along the new line.'); });
    return;
  }
  var f = secFrame();
  sec.size = [f.w, f.h];
  sec.phase = 'place';
  say('Click to place the section. F flips it, Ctrl places it anywhere.');
  secDraw();
}

function round4(v) { return Math.round(v * 10000) / 10000; }

function secPlace() {
  var c = secPlaceAt(sec.at || sec.cut[0]);
  var args = {parent: sec.parent, cut: sec.cut.map(function (p) { return [round4(p.x), round4(p.y)]; }),
              flip: sec.flip, x: round4(c.x), y: round4(c.y)};
  secStop();
  say('Cutting the section from the model…');
  run('add_section_view', args, function (r) { say('Section ' + esc(r.letter) + '-' + esc(r.letter) + ' placed. Undo removes it.'); });
}

function secFinish() {
  if (!sec || sec.phase !== 'cut' || sec.mode !== 's') return;
  if (sec.pts.length % 2 === 1 && sec.hover) sec.pts.push(secStepPoint(sec.hover));
  if (sec.pts.length < 2) { say('A stepped cut needs at least one straight leg: click two points or more.'); return; }
  secCutDone();
}

function secTools(f) {
  var can = f && f.kind !== 'exploded' && f.kind !== 'detail';
  Array.prototype.forEach.call(document.querySelectorAll('[data-sec]'), function (b) {
    if (!b.hasAttribute('data-title')) b.setAttribute('data-title', b.title);
    b.disabled = !can;
    b.title = can ? b.getAttribute('data-title') : f ? 'No section from this view' : 'Section view: select a view first';
  });
  var s = f && f.section;
  $('sec-tools').hidden = !s;
  if (!s) return;
  var a = secArrow(s.cut.map(function (p) { return {x: p[0], y: p[1]}; }), false);
  [['sec-dir-a', false, a], ['sec-dir-b', true, [-a[0], -a[1]]]].forEach(function (b) {
    var el = $(b[0]);
    el.textContent = secGlyph(b[2]) + ' Look ' + secWord(b[2]);
    el.classList.toggle('on', s.flip === b[1]);
    el.onclick = function () { if (s.flip !== b[1]) { say('Cutting the section again from the model…'); run('set_section', {id: f.id, flip: b[1]}); } };
  });
  if (document.activeElement !== $('sec-letter')) $('sec-letter').value = s.letter;
  if (document.activeElement !== $('sec-arrow')) $('sec-arrow').value = s.mark.arrow;
  if (document.activeElement !== $('sec-height')) $('sec-height').value = s.mark.letter;
  var opt = scene.section_options || {lines: []}, line = $('sec-line');
  line.innerHTML = '';
  opt.lines.forEach(function (pair) {
    var o = document.createElement('option');
    o.value = pair[0];
    o.textContent = pair[1];
    line.appendChild(o);
  });
  line.value = s.mark.line;
  var r = opt.range || {};
  if (r.arrow) { $('sec-arrow').min = r.arrow[0]; $('sec-arrow').max = r.arrow[1]; }
  if (r.letter) { $('sec-height').min = r.letter[0]; $('sec-height').max = r.letter[1]; }
}

function secGlyph(a) {
  var ang = Math.atan2(a[1], a[0]) * 180 / Math.PI;
  var glyphs = ['→', '↗', '↑', '↖', '←', '↙', '↓', '↘'];
  return glyphs[((Math.round(ang / 45) % 8) + 8) % 8];
}

function secWord(a) {
  if (Math.abs(a[0]) > 0.92) return a[0] > 0 ? 'right' : 'left';
  if (Math.abs(a[1]) > 0.92) return a[1] > 0 ? 'up' : 'down';
  return (a[1] > 0 ? 'up' : 'down') + '-' + (a[0] > 0 ? 'right' : 'left');
}

Array.prototype.forEach.call(document.querySelectorAll('[data-sec]'), function (b) {
  b.addEventListener('click', function () {
    var mode = b.getAttribute('data-sec');
    if (sec && !sec.edit && sec.mode === mode) { secStop(); say(''); return; }
    secStart(mode, scene.selected_view);
  });
});
$('sec-recut').addEventListener('click', function () {
  var f = frameById(scene.selected_view);
  if (!f || !f.section) return;
  if (sec && sec.edit) { secStop(); say(''); return; }
  var c = f.section.cut, mode = c.length > 2 ? 's' : Math.abs(c[0][1] - c[1][1]) < 1e-6 ? 'h' : Math.abs(c[0][0] - c[1][0]) < 1e-6 ? 'v' : 'a';
  secStart(mode, f.section.parent, f.id);
});
$('sec-letter').addEventListener('keydown', function (e) {
  if (e.key !== 'Enter') return;
  e.preventDefault();
  run('set_section', {id: scene.selected_view, letter: $('sec-letter').value});
});
function secMark(field, value) {
  var m = {};
  m[field] = value;
  run('set_section', {id: scene.selected_view, mark: m});
}
$('sec-arrow').addEventListener('change', function () { secMark('arrow', parseFloat($('sec-arrow').value)); });
$('sec-height').addEventListener('change', function () { secMark('letter', parseFloat($('sec-height').value)); });
$('sec-line').addEventListener('change', function () { secMark('line', $('sec-line').value); });
document.addEventListener('keydown', function (e) {
  if (!sec || /^(INPUT|SELECT|TEXTAREA)$/.test((e.target && e.target.tagName) || '')) return;
  if (e.key === 'Escape') {
    e.preventDefault(); e.stopImmediatePropagation();
    if (sec.phase === 'cut' && sec.pts.length) { sec.pts.pop(); secDraw(); } else { secStop(); say(''); }
  } else if (e.key === 'Enter') {
    e.preventDefault(); e.stopImmediatePropagation(); secFinish();
  } else if (e.key.toLowerCase() === 'f' && sec.phase === 'place') {
    e.preventDefault(); sec.flipKey = !sec.flipKey; sec.flip = !sec.flip; secDraw();   // SOLIDWORKS Flip direction
  }
}, true);

// ---- Rich-text notes (ADR-141, SOLIDWORKS Note) ----
// Note tool: click an edge, corner or hole for the leader tip (it snaps there and is tied to the model), or empty
// sheet for a note with no leader; then click where the text goes and type. The small toolbar sets bold, italic,
// underline, superscript, subscript, bullets, size and drawing symbols. The engine lays the note out into the
// sheet's own items, so the screen and the PDF match. Double-click a note to edit it; drag to move; Delete.
var noteTool = null;   // {tip: {x, y} | null, phase 'tip' | 'text', snap, hover}
var selNote = null;
var noteClickAt = null;
var rtState = null;    // {id | null, x, y, tip}

function noteById(id) { return (scene.text_notes || []).filter(function (n) { return n.id === id; })[0] || null; }

function noteOverlay(svg) {
  var H = scene.sheet.height;
  var g = svg.querySelector('#overlay') || svg;
  (scene.text_notes || []).forEach(function (n) {
    var b = n.box;
    var r = secSvg('rect', {'class': 'notehit' + (n.id === selNote ? ' sel' : '') + (n.lost ? ' lost' : ''),
                            x: b[0] - 0.6, y: H - b[3] - 0.6, width: Math.max(1, b[2] - b[0] + 1.2),
                            height: Math.max(1, b[3] - b[1] + 1.2), 'data-note': n.id}, g);
    var t = document.createElementNS(NS, 'title');
    t.textContent = n.lost ? n.text + ' (its leader lost its model edge: drag it onto an edge again)' : n.text;
    r.appendChild(t);
  });
}

function notePanel() {
  $('note-tool').classList.toggle('on', !!noteTool && !noteTool.weld && !noteTool.flag);
  $('weld-tool').classList.toggle('on', !!noteTool && !!noteTool.weld);
  var n = noteById(selNote);
  if (!n) { selNote = null; $('note-tools').hidden = true; return; }
  $('note-tools').hidden = false;
  $('note-text').textContent = n.leader ? (n.tied ? 'Leader on ' + (n.on === 'point' ? 'a face' : n.on) : 'Leader not on a view') : 'No leader';
  $('note-text').title = n.text;
  if (document.activeElement !== $('note-h')) $('note-h').value = n.h;
  if (document.activeElement !== $('note-w')) $('note-w').value = n.width;
  $('note-leader').disabled = !n.leader;
}

function noteStart() {
  if (sd) sdStop();
  if (sec) secStop();
  if (det) detStop();
  if (exDraw) exStopDraw();
  if (balMode) balStop();
  noteTool = {tip: null, phase: 'tip', snap: null, hover: null};
  selNote = null;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.add('note-on');
  $('note-tool').classList.add('on');
  say('Note: click an edge or hole for a leader, or empty sheet for none. Esc stops.');
}

function noteStop() {
  noteTool = null;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.remove('note-on');
  var g = $('note-g');
  if (g) g.parentNode.removeChild(g);
  $('note-tool').classList.remove('on');
  $('weld-tool').classList.remove('on');
}

function noteDraw() {
  var svg = $('sheet').querySelector('svg');
  if (!svg || !noteTool) return;
  var H = scene.sheet.height;
  var g = $('note-g');
  if (g) g.parentNode.removeChild(g);
  g = secSvg('g', {id: 'note-g'}, svg);
  if (noteTool.phase === 'tip' && noteTool.snap) sdShape(g, noteTool.snap, 'sd-hl');
  if (noteTool.tip) {
    secSvg('circle', {'class': 'sec-snap', cx: noteTool.tip.x, cy: H - noteTool.tip.y, r: dotR(3.5)}, g);
    if (noteTool.hover) {
      secSvg('line', {'class': 'sec-band', x1: noteTool.tip.x, y1: H - noteTool.tip.y, x2: noteTool.hover.x, y2: H - noteTool.hover.y}, g);
      secSvg('rect', {'class': 'sec-ghost', x: noteTool.hover.x, y: H - noteTool.hover.y, width: 30, height: 6}, g);
    }
  }
}

function noteMove(svg, e) {
  var at = sheetPt(svg, e);
  noteTool.hover = at;
  noteDraw();
  if (noteTool.phase !== 'tip' || noteTool.asking) return;
  noteTool.asking = true;
  sdAsk(at).then(function (r) {
    if (!noteTool) return;
    noteTool.asking = false;
    noteTool.snap = r.hit || null;
    noteDraw();
  }).catch(function () { if (noteTool) noteTool.asking = false; });
}

function noteClick(svg, e) {
  var at = sheetPt(svg, e);
  if (noteTool.phase === 'tip') {
    var hit = noteTool.snap;
    if (hit && Math.hypot(hit.x - at.x, hit.y - at.y) < 4 && hit.kind !== 'circle' && hit.kind !== 'arc') {
      noteTool.tip = {x: hit.x, y: hit.y};
    } else if (hit && (hit.kind === 'circle' || hit.kind === 'arc')) {
      // on a hole's rim, at the side nearest the click (SOLIDWORKS attaches to the edge)
      var d = Math.hypot(at.x - hit.x, at.y - hit.y) || 1;
      noteTool.tip = {x: hit.x + (at.x - hit.x) / d * hit.r, y: hit.y + (at.y - hit.y) / d * hit.r};
    } else {
      var f = (scene.frames || []).filter(function (fr) { return at.x >= fr.x && at.x <= fr.x + fr.w && at.y >= fr.y && at.y <= fr.y + fr.h; })[0];
      if (f) { noteTool.tip = at; }      // on a view, not on a line: the leader ends on a face (a dot)
      else if (noteTool.weld) { say('Weld symbol: click the joint on a view.'); return; }
      else if (noteTool.flag) { say('Click something on a view.'); return; }
      else { var p = at; noteStop(); rtOpen(null, p.x, p.y, null); return; }
    }
    noteTool.phase = 'text';
    say(noteTool.weld ? 'Now click where the symbol goes.' : noteTool.flag ? 'Now click where the flag goes.' : 'Now click where the note text goes.');
    noteDraw();
    return;
  }
  var tip = noteTool.tip, weld = noteTool.weld, flag = noteTool.flag;
  noteStop();
  if (flag) { flagPlace(flag, at, tip); return; }
  if (weld) { weldOpen(null, at, tip); return; }
  rtOpen(null, at.x, at.y + 3, tip);
}

// ---- the rich-text box ----
function rtRunHtml(r) {
  var t = esc(r.t);
  if (r.h) t = '<span data-h="' + r.h + '" style="font-size:' + (r.h / 3 * 100) + '%">' + t + '</span>';
  if (r.sup) t = '<sup>' + t + '</sup>';
  if (r.sub) t = '<sub>' + t + '</sub>';
  if (r.u) t = '<u>' + t + '</u>';
  if (r.i) t = '<i>' + t + '</i>';
  if (r.b) t = '<b>' + t + '</b>';
  return t;
}

function rtHtml(paras) {
  var out = '', inList = false;
  (paras || []).forEach(function (p) {
    var body = (p.runs || []).map(rtRunHtml).join('') || '<br>';
    if (p.bullet && !inList) { out += '<ul>'; inList = true; }
    if (!p.bullet && inList) { out += '</ul>'; inList = false; }
    out += p.bullet ? '<li>' + body + '</li>' : '<div>' + body + '</div>';
  });
  if (inList) out += '</ul>';
  return out;
}

// The edited box back to paragraphs of runs: each block (div, p, li) or <br> starts a paragraph.
function rtParas(box) {
  var paras = [], cur = null;
  function para(bullet) { cur = {bullet: bullet, runs: []}; paras.push(cur); }
  function walk(node, st, bullet) {
    if (node.nodeType === 3) {
      if (!cur) para(bullet);
      if (node.nodeValue) cur.runs.push(Object.assign({t: node.nodeValue.replace(/ /g, ' ')}, st));
      return;
    }
    if (node.nodeType !== 1) return;
    var tag = node.tagName.toLowerCase();
    if (tag === 'br') {
      // a <br> ends a line only when more follows in its block; a block's last <br> just keeps an empty line open
      if (node.nextSibling) para(bullet); else if (!cur) para(bullet);
      return;
    }
    var s = Object.assign({}, st);
    if (tag === 'b' || tag === 'strong') s.b = true;
    if (tag === 'i' || tag === 'em') s.i = true;
    if (tag === 'u') s.u = true;
    if (tag === 'sup') { s.sup = true; delete s.sub; }
    if (tag === 'sub') { s.sub = true; delete s.sup; }
    if (node.getAttribute('data-h')) s.h = parseFloat(node.getAttribute('data-h'));
    var fw = node.style && node.style.fontWeight;
    if (fw === 'bold' || parseInt(fw, 10) >= 600) s.b = true;
    if (node.style && node.style.fontStyle === 'italic') s.i = true;
    if (node.style && /underline/.test(node.style.textDecoration || '')) s.u = true;
    var li = tag === 'li';
    var block = li || tag === 'div' || tag === 'p' || tag === 'ul' || tag === 'ol';
    // a list item starts its paragraph at once; a div starts one only when text (or an empty line) comes, so a
    // div that only wraps a list adds no empty line
    if (li) para(true); else if (block) cur = null;
    Array.prototype.forEach.call(node.childNodes, function (c) { walk(c, s, li || (bullet && !block) ); });
    if (block) cur = null;
  }
  Array.prototype.forEach.call(box.childNodes, function (c) { walk(c, {}, false); });
  // drop empty paragraphs at the end, keep empty lines between
  while (paras.length && !paras[paras.length - 1].runs.some(function (r) { return r.t.trim(); })) paras.pop();
  return paras;
}

function rtOpen(id, x, y, tip) {
  var n = id ? noteById(id) : null;
  rtState = {id: id, x: n ? n.x : x, y: n ? n.y : y, tip: tip};
  var box = $('rt-box');
  box.innerHTML = n ? rtHtml(n.paras) : '<div><br></div>';
  var svg = $('sheet').querySelector('svg');
  var H = scene.sheet.height;
  var pt = svg.createSVGPoint();
  pt.x = rtState.x; pt.y = H - rtState.y;
  var q = pt.matrixTransform(svg.getScreenCTM());
  var rt = $('rt');
  rt.hidden = false;
  var area = $('sheet').getBoundingClientRect();     // stays over the sheet, never over the side panel
  rt.style.left = Math.max(area.left + 4, Math.min(area.right - rt.offsetWidth - 8, q.x)) + 'px';
  rt.style.top = Math.max(area.top + 4, Math.min(area.bottom - 200, q.y - 40)) + 'px';
  document.execCommand('styleWithCSS', false, false);
  box.focus();
  var range = document.createRange();
  range.selectNodeContents(box);
  range.collapse(false);
  var sel = window.getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
  say('Type the note. Ctrl+Enter places it, Esc cancels.');
}

function rtClose() { $('rt').hidden = true; rtState = null; }

function rtOk() {
  if (!rtState) return;
  var paras = rtParas($('rt-box'));
  var st = rtState;
  rtClose();
  if (!paras.some(function (p) { return p.runs.some(function (r) { return r.t.trim(); }); })) {
    if (st.id) run('delete_text_note', {id: st.id}, function () { say('Empty note removed.'); });
    else say('Empty note: nothing placed.');
    return;
  }
  if (st.id) { run('move_text_note', {id: st.id, paras: paras}, function () { say('Note changed.'); }); return; }
  var args = {sheet: scene.sheet.id, x: round4(st.x), y: round4(st.y), paras: paras};
  if (st.tip) { args.ax = round4(st.tip.x); args.ay = round4(st.tip.y); }
  run('place_text_note', args, function (r) {
    pickOnly('note', r.id);
    draw();
    showTab('props', true);
    say(r.tied ? 'Note placed; its leader is tied to the model.' : 'Note placed.');
  });
}

(function rtBar() {
  Array.prototype.forEach.call(document.querySelectorAll('[data-rt]'), function (b) {
    b.addEventListener('mousedown', function (e) { e.preventDefault(); });   // keep the text selection
    b.addEventListener('click', function () { document.execCommand(b.getAttribute('data-rt')); $('rt-box').focus(); });
  });
  $('rt-ok').addEventListener('click', rtOk);
  $('rt-cancel').addEventListener('click', function () { rtClose(); say(''); });
  $('rt-box').addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); rtOk(); }
    else if (e.key === 'Escape') { e.preventDefault(); rtClose(); say(''); }
  });
  $('rt-size').addEventListener('mousedown', function () { rtState && (rtState.range = rtRange()); });
  $('rt-size').addEventListener('change', function () {
    var h = parseFloat($('rt-size').value);
    $('rt-size').value = '';
    if (!h || !rtState) return;
    rtRestore(rtState.range);
    // wrap the selection in a span that carries its height in mm
    document.execCommand('fontSize', false, '7');
    Array.prototype.forEach.call($('rt-box').querySelectorAll('font[size="7"]'), function (f) {
      var span = document.createElement('span');
      span.setAttribute('data-h', h);
      span.style.fontSize = (h / 3 * 100) + '%';
      while (f.firstChild) span.appendChild(f.firstChild);
      f.parentNode.replaceChild(span, f);
    });
    $('rt-box').focus();
  });
})();

function rtRange() { var s = window.getSelection(); return s.rangeCount ? s.getRangeAt(0).cloneRange() : null; }
function rtRestore(r) { if (!r) return; var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); }

function rtFill() {
  var o = scene.note_options || {sizes: [], symbols: []};
  var size = $('rt-size');
  if (size.options.length <= 1) {
    o.sizes.forEach(function (h) { var op = document.createElement('option'); op.value = h; op.textContent = h + ' mm'; size.appendChild(op); });
  }
  var sym = $('rt-symbols');
  if (!sym.childNodes.length) {
    o.symbols.forEach(function (pair) {
      var b = document.createElement('button');
      b.type = 'button';
      b.textContent = pair[1] === '⌴' ? '⌴' : pair[1];
      b.title = pair[0];
      b.addEventListener('mousedown', function (e) { e.preventDefault(); });
      b.addEventListener('click', function () { document.execCommand('insertText', false, pair[1]); $('rt-box').focus(); });
      sym.appendChild(b);
    });
  }
}

$('note-tool').addEventListener('click', function () { if (noteTool) { noteStop(); say(''); } else noteStart(); });
$('note-edit').addEventListener('click', function () { if (selNote) rtOpen(selNote); });
$('note-delete').addEventListener('click', function () { var id = selNote; selNote = null; run('delete_text_note', {id: id}); });
$('note-leader').addEventListener('click', function () { run('move_text_note', {id: selNote, leader: false}); });
$('note-h').addEventListener('change', function () { run('move_text_note', {id: selNote, h: parseFloat($('note-h').value)}); });
$('note-w').addEventListener('change', function () { run('move_text_note', {id: selNote, width: parseFloat($('note-w').value) || 0}); });
document.addEventListener('keydown', function (e) {
  if (/^(INPUT|SELECT|TEXTAREA)$/.test((e.target && e.target.tagName) || '') || (e.target && e.target.isContentEditable)) return;
  if (e.key === 'Escape' && noteTool) { e.preventDefault(); e.stopImmediatePropagation(); noteStop(); say(''); return; }
  if ((e.key === 'Delete' || e.key === 'Backspace') && selNote && !rtState) {
    e.preventDefault(); e.stopImmediatePropagation();
    var id = selNote; selNote = null;
    run('delete_text_note', {id: id}, function () { say('Note removed. Undo puts it back.'); });
  }
}, true);


// ---- Weldments (ADR-161, SOLIDWORKS Weld Symbol) ----
// The Weld symbol tool is the Note tool with a different ending: arrow on the joint, then the symbol's place, then
// its fields. Drag to move; double-click to change; Delete.
var selWeld = null, weldClickAt = null, weldState = null;    // weldState: {id | null, at, tip}

function weldById(id) { return (scene.welds || []).filter(function (w) { return w.id === id; })[0] || null; }

function weldmentPanel() {
  var w = scene.weldment;
  $('weldment').hidden = !w;
  $('weld-tool').disabled = !(w && w.on);
  if (!weldById(selWeld)) selWeld = null;
  $('weld-tools').hidden = !selWeld;
  if (!w) return;
  $('wm-on').checked = w.on;
  $('wm-set').hidden = !w.on;
  $('wm-table').checked = !!w.weld_table;
  $('wm-why').hidden = w.on || !w.suggested;
  $('wm-why').textContent = w.suggested ? 'Looks welded: ' + w.suggested + '. Tick the box if it is.' : '';
  if (!w.on) return;
  ['process', 'quality'].forEach(function (k) { if ($('wm-' + k) !== document.activeElement) $('wm-' + k).value = w[k]; });
  if ($('wm-notes').contains(document.activeElement)) return;
  $('wm-notes').innerHTML = w.notes.map(function (n) {
    var id = ' data-wmn="' + esc(n.key) + '"';
    return '<textarea rows="3"' + id + (n.stale ? ' class="lost" title="The drawing changed since you reworded this"' : '') + '>' +
      esc(n.text) + '</textarea>' + (n.generated !== null && n.text !== n.generated ?
        '<button type="button"' + id + '>Use the drawing\'s text</button>' : '');
  }).join('') + '<textarea rows="2" placeholder="Add a note or reference"></textarea>';
}

$('wm-on').addEventListener('change', function (e) {
  var on = e.target.checked;
  run('weldment', {on: on}, function () { say(on ? 'Weldment on. The BOM is now a cut list.' : 'Weldment off. Undo brings its weld symbols back.'); });
});
$('wm-process').addEventListener('change', function (e) { run('weldment', {process: e.target.value}); });
$('wm-quality').addEventListener('change', function (e) { run('weldment', {quality: e.target.value}); });
$('wm-table').addEventListener('change', function (e) { run('weldment', {weld_table: e.target.checked}); });
$('wm-notes').addEventListener('change', function (e) {
  var key = e.target.getAttribute('data-wmn'), text = e.target.value.trim();
  if (!key && !text) return;
  e.target.blur();
  run('weldment', {notes: true, note: key, text: text});
});
$('wm-notes').addEventListener('click', function (e) {
  if (e.target.tagName !== 'BUTTON') return;
  e.target.blur();
  run('weldment', {notes: true, note: e.target.getAttribute('data-wmn'), text: null});
});

function weldOverlay(svg) {
  var H = scene.sheet.height, g = svg.querySelector('#overlay') || svg;
  (scene.welds || []).forEach(function (w) {
    var b = w.box;
    var r = secSvg('rect', {'class': 'notehit' + (w.id === selWeld ? ' sel' : '') + (w.lost ? ' lost' : ''), x: b[0], y: H - b[3],
                            width: b[2] - b[0], height: b[3] - b[1], 'data-weld-id': w.id}, g);
    var t = document.createElementNS(NS, 'title');
    t.textContent = 'Weld symbol' + (w.lost ? ' (its arrow lost its model edge: delete it and place it again)' : '');
    r.appendChild(t);
  });
}

function weldStart() {
  noteStart();
  noteTool.weld = true;
  $('note-tool').classList.remove('on');
  $('weld-tool').classList.add('on');
  say('Weld symbol: click the joint for the arrow. Esc stops.');
}

function weldUp(done, p) {
  pickOnly('weld', done.id);
  if (done.moved) {
    var w = weldById(done.id);
    run('move_weld', {id: done.id, x: round4(w.x + (p.x - done.start.x)), y: round4(w.y - (p.y - done.start.y))});
    return;
  }
  var now = Date.now(), again = weldClickAt && weldClickAt.id === done.id && now - weldClickAt.t < 450;
  weldClickAt = {id: done.id, t: now};
  draw();
  showTab('props', true);
  if (again) weldOpen(done.id);
}

function weldDelete() {
  var id = selWeld;
  selWeld = null;
  run('delete_weld', {id: id}, function () { say('Weld symbol removed. Undo puts it back.'); });
}

var WELD_NUMBERS = {'weld-size': 'size', 'weld-other': 'other_size', 'weld-length': 'length', 'weld-count': 'count',
                    'weld-gap': 'gap', 'weld-places': 'places', 'weld-angle': 'angle', 'weld-root': 'root_gap'};
var WELD_CHECKS = {'weld-around': 'all_around', 'weld-field': 'field', 'weld-flat': 'flat'};

function weldOpen(id, at, tip) {
  var o = scene.weldment, w = (id && weldById(id)) || {kind: 'fillet', side: 'arrow'};
  if (!o || !o.on) return;
  weldState = {id: id || null, at: at, tip: tip};
  function fill(sel, rows, value) {
    $(sel).innerHTML = rows.map(function (r) { return '<option value="' + esc(r[0]) + '">' + esc(r[1]) + '</option>'; }).join('');
    $(sel).value = value;
  }
  fill('weld-kind', o.kinds, w.kind || 'fillet');
  fill('weld-side', o.sides, w.side || 'arrow');
  fill('weld-letter', o.letters.map(function (l) { return [l, l]; }), w.letter || ((w.kind || 'fillet') === 'fillet' ? 'z' : 's'));
  Object.keys(WELD_NUMBERS).forEach(function (k) { $(k).value = w[WELD_NUMBERS[k]] || ''; });
  Object.keys(WELD_CHECKS).forEach(function (k) { $(k).checked = !!w[WELD_CHECKS[k]]; });
  $('weld-process').value = w.process || o.process;
  $('weld-bad').hidden = true;
  weldBoth();
  $('weld-dialog').showModal();
  $('weld-size').focus();
}

function weldBoth() {
  var both = $('weld-side').value === 'both';
  document.querySelectorAll('[data-weld=both]').forEach(function (el) { el.hidden = !both; });
}

$('weld-side').addEventListener('change', weldBoth);
$('weld-kind').addEventListener('change', function () { $('weld-letter').value = $('weld-kind').value === 'fillet' ? 'z' : 's'; });
function weldSave() {
  var a = {kind: $('weld-kind').value, side: $('weld-side').value, letter: $('weld-letter').value}, bad = '';
  Object.keys(WELD_NUMBERS).forEach(function (k) {
    if (!$(k).checkValidity()) bad = 'Check the numbers.';
    a[WELD_NUMBERS[k]] = $(k).value === '' ? null : parseFloat($(k).value);
  });
  Object.keys(WELD_CHECKS).forEach(function (k) { a[WELD_CHECKS[k]] = $(k).checked; });
  if (a.side !== 'both') a.other_size = null;
  a.process = $('weld-process').value.trim() === scene.weldment.process ? '' : $('weld-process').value;
  if (a.kind === 'fillet' && !a.size) bad = 'A fillet weld needs a size.';
  if ((a.count || a.gap) && !a.length) bad = 'Intermittent welds need a length.';
  $('weld-bad').hidden = !bad;
  $('weld-bad').textContent = bad;
  if (bad) return;
  $('weld-dialog').close();
  if (weldState.id) { a.id = weldState.id; run('move_weld', a); return; }
  a.x = round4(weldState.at.x); a.y = round4(weldState.at.y); a.ax = round4(weldState.tip.x); a.ay = round4(weldState.tip.y);
  run('place_weld', a, function (r) { selWeld = r.id; draw(); });
}
$('weld-ok').addEventListener('click', weldSave);
$('weld-edit').addEventListener('click', function () { weldOpen(selWeld); });
$('weld-delete').addEventListener('click', weldDelete);
$('weld-dialog').addEventListener('keydown', function (e) {
  if (e.key === 'Enter' && e.target.tagName !== 'BUTTON') { e.preventDefault(); weldSave(); }
});
$('weld-tool').addEventListener('click', function () { if (noteTool && noteTool.weld) { noteStop(); say(''); } else weldStart(); });
document.addEventListener('keydown', function (e) {
  if (/^(INPUT|SELECT|TEXTAREA)$/.test((e.target && e.target.tagName) || '') || (e.target && e.target.isContentEditable)) return;
  if ((e.key === 'Delete' || e.key === 'Backspace') && selWeld && !document.querySelector('dialog[open]')) {
    e.preventDefault(); e.stopImmediatePropagation(); weldDelete();
  }
}, true);

// ---- Dots that stay the same size on screen at any zoom (PR 5, f1a) ----
// A snap or pick dot is `px` screen pixels across whatever the zoom: SOLIDWORKS draws its inference points that way.
function dotR(px) {
  var svg = $('sheet').querySelector('svg');
  if (!svg || !scene) return px * 0.25;
  var w = svg.getBoundingClientRect().width || 1;
  return px * scene.sheet.width / w;
}

// ---- Bolt circle centerline (ADR-145, SOLIDWORKS Bolt Circle Centerline) ----
// Click three or more holes of one view; Enter, a double-click or a right-click places the chain circle through
// their centres. Esc takes the last hole back, then stops the tool.
var bc = null;

function bcStart() {
  if (sd) sdStop();
  if (sec) secStop();
  if (det) detStop();
  if (noteTool) noteStop();
  if (exDraw) exStopDraw();
  if (balMode) balStop();
  bc = {picks: [], hover: null, asking: false, want: null, view: null};
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.add('sd-on');
  $('bolt-circle').classList.add('on');
  bcSay();
}

function bcStop() {
  bc = null;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.remove('sd-on');
  var g = $('bc-g');
  if (g) g.parentNode.removeChild(g);
  $('bolt-circle').classList.remove('on');
}

function bcSay() {
  var n = bc ? bc.picks.length : 0;
  say('Bolt circle: click the holes on one view (' + n + ' picked' + (n >= 3 ? '; Enter, double-click or right-click places it' : ', 3 or more') + '). Esc takes the last back.');
}

function bcHover(svg, e) {
  bc.want = sheetPt(svg, e);
  if (bc.asking) return;
  bc.asking = true;
  var at = bc.want;
  post('snap_at', {x: at.x, y: at.y, prefer: 'round'}).then(function (body) {
    if (!bc) return;
    bc.asking = false;
    var hit = (body.result || {}).hit;
    var view = (body.result || {}).view;
    bc.hover = hit && hit.kind === 'circle' && (!bc.view || view === bc.view) ? hit : null;
    if (bc.hover) bc.hover.view = view;
    bcDraw();
    if (bc.want !== at) bcHover(svg, {clientX: e.clientX, clientY: e.clientY});
  }).catch(function () { if (bc) bc.asking = false; });
}

function bcClick(svg, e) {
  var h = bc.hover;
  if (!h) { say('Bolt circle: click on a hole (a full circle)' + (bc.view ? ' of the same view.' : '.')); return; }
  var i = bc.picks.findIndex(function (p) { return Math.hypot(p.x - h.x, p.y - h.y) < 1e-3; });
  if (i >= 0) bc.picks.splice(i, 1); else bc.picks.push(h);
  bc.view = bc.picks.length ? bc.picks[0].view : null;
  bcDraw();
  bcSay();
}

function bcFinish() {
  if (!bc) return;
  if (bc.picks.length < 3) { say('Bolt circle: pick at least 3 holes first.'); return; }
  var picks = bc.picks.map(function (p) { return {x: p.x, y: p.y}; });
  bcStop();
  run('place_bolt_circle', {picks: picks}, function (res) {
    say('Bolt circle through ' + res.holes + ' holes, ⌀' + (+res.dia.toFixed(3)) + ' (model mm). Undo takes it back.');
  });
}

function bcDraw() {
  var svg = $('sheet').querySelector('svg');
  if (!svg || !bc) return;
  var g = $('bc-g');
  if (g) g.parentNode.removeChild(g);
  g = document.createElementNS(NS, 'g');
  g.setAttribute('id', 'bc-g');
  bc.picks.forEach(function (h) { sdShape(g, h, 'sd-pick'); });
  if (bc.hover) sdShape(g, bc.hover, 'sd-hl');
  svg.appendChild(g);
}

$('bolt-circle').addEventListener('click', function () { if (bc) { bcStop(); say(''); } else bcStart(); });

// ---- Right-click menus on the sheet (PR 5, f1a): what the thing under the pointer can do, like SOLIDWORKS ----
function sheetMenu(svg, e) {
  var ordHit = e.target.closest('[data-ord]');
  if (ordHit) { ordMenu(scene.ordinates[+ordHit.getAttribute('data-ord')], e.clientX, e.clientY); return; }
  var sizeHit = e.target.closest('[data-size]');
  if (sizeHit) { sizeOpen(sizeHit.getAttribute('data-size')); return; }
  var dimHit = e.target.closest('[data-dim]');
  var noteHit = e.target.closest('[data-note]');
  var weldHit = e.target.closest('[data-weld-id]');
  var viewHit = e.target.closest('[data-view]');
  var items = [], acts = {};
  function add(label, fn, off) {
    var key = 'a' + items.length;
    items.push('<button type="button" data-act="' + key + '"' + (off ? ' disabled' : '') + '>' + esc(label) + '</button>');
    acts[key] = fn;
  }
  if (dimHit) {
    var id = dimHit.getAttribute('data-dim');
    items.push('<div class="ctx-head">Dimension</div>');
    add('Properties…', function () { selDim = id; draw(); showTab('props', true); });
    add('Delete', function () { selDim = id; dimDelete(); });
  } else if (weldHit) {
    var wid = weldHit.getAttribute('data-weld-id');
    items.push('<div class="ctx-head">Weld symbol</div>');
    add('Properties…', function () { weldOpen(wid); });
    add('Delete', function () { selWeld = wid; weldDelete(); });
  } else if (noteHit) {
    var nid = noteHit.getAttribute('data-note');
    items.push('<div class="ctx-head">Note</div>');
    add('Edit text…', function () { selNote = nid; rtOpen(nid); });
    add('Delete', function () { selNote = null; run('delete_text_note', {id: nid}); });
  } else if (viewHit) {
    var vid = viewHit.getAttribute('data-view');
    var f = frameById(vid) || {};
    var sides = f.sides || [];
    items.push('<div class="ctx-head">' + esc(f.label || vid) + '</div>');
    [['top', 'Project view above'], ['bottom', 'Project view below'], ['left', 'Project view left'],
     ['right', 'Project view right']].forEach(function (s) {
      add(s[1], function () { run('project_view', {id: vid, side: s[0]}); }, sides.indexOf(s[0]) < 0);
    });
    add('Section view…', function () { run('select_view', {id: vid}, function () { say('Pick a Section view tool in the toolbar, then draw the cut.'); }); },
        f.kind === 'exploded' || f.kind === 'detail');
    (scene.ordinates || []).filter(function (o) { return o.hidden && o.view === vid; }).forEach(function (o) {
      add('Show ' + (o.name ? o.name + ' ' : '') + o.text, function () { run('part_dimensions', {id: o.id, axis: o.axis, at: o.at, hidden: false}); });
    });
    add('Break alignment', function () { run('break_link', {id: vid}); }, !(f.link && f.link.linked));
    scene.sheets.forEach(function (s) {
      if (s.id !== scene.sheet.id) add('Move to ' + (s.name || s.id), function () { toSheet([vid], s.id); });
    });
    add('Delete view', function () { run('delete_view', {id: vid}); });
  } else {
    items.push('<div class="ctx-head">Sheet</div>');
    add('Smart dimension', function () { sdStart(); });
    add('Note', function () { noteStart(); });
    if (scene.weldment && scene.weldment.on) add('Weld symbol', weldStart);
    add('Bolt circle centerline', function () { bcStart(); });
    add('Add sheet', function () { run('add_sheet'); });
  }
  var menu = $('bom-menu');
  menu.innerHTML = items.join('');
  menu.hidden = false;
  menu.style.left = Math.min(e.clientX, window.innerWidth - 210) + 'px';
  menu.style.top = Math.min(e.clientY, window.innerHeight - 30 * items.length) + 'px';
  menu.onclick = function (ev) {
    var act = ev.target.getAttribute('data-act');
    if (!act || ev.target.disabled) return;
    menu.hidden = true;
    acts[act]();
  };
}


// ---- A dimension's tolerance, like the SOLIDWORKS Tolerance/Precision box (ADR-146) ----
// Bilateral and Limit take + and - as sizes; a fit takes ISO 286 class and its signed upper and lower deviations,
// typed (the ISO 286 tables are not built in).
function dimTolKind(t) {
  if (!t) return '';
  if (t.kind === 'fit') return t.show === 'fit' ? 'fit' : t.show;
  return t.kind;
}

function dimTolFields(kind) {
  var fit = kind === 'fit' || kind === 'fit_tol' || kind === 'tol_only';
  $('dim-tol-cls-l').hidden = !fit;
  var two = kind === 'dev' || kind === 'limits' || kind === 'fit_tol' || kind === 'tol_only';
  $('dim-tol-a-l').hidden = !(two || kind === 'pm');
  $('dim-tol-b-l').hidden = !two;
  $('dim-tol-a-t').textContent = kind === 'pm' ? '±' : (fit ? 'Upper' : '+');
  $('dim-tol-b-t').textContent = fit ? 'Lower' : '−';
}

// A callout has more than one number (a hole and its depth): the engineer picks which one the decimals and the tolerance are for (ADR-295, ADR-326).
var dimPart = {id: null, part: null};

function dimTolShow(dim, noBox) {
  var parts = dim.parts || [];
  $('dim-tol-row').hidden = !parts.length;
  if (!parts.length) return;
  if (dimPart.id !== dim.id || !parts.some(function (p) { return p.id === dimPart.part; })) dimPart = {id: dim.id, part: parts[0].id};
  var part = parts.filter(function (p) { return p.id === dimPart.part; })[0];
  $('dim-tol-part-l').hidden = parts.length < 2;
  $('dim-tol-part').innerHTML = parts.map(function (p) {
    return '<option value="' + esc(p.id) + '">' + esc(p.name) + '</option>';
  }).join('');
  $('dim-tol-part').value = part.id;
  $('dim-dec').parentNode.hidden = !part.zeros;
  $('dim-dec').value = part.decimals == null ? '' : part.decimals;
  var angle = part.angle;
  Array.prototype.forEach.call($('dim-tol-kind').options, function (o) {
    o.hidden = o.disabled = (o.value === 'basic' && (noBox || angle)) || (angle && /^(fit|fit_tol|tol_only)$/.test(o.value));
  });
  var t = part.tol || null, kind = dimTolKind(t);
  if (document.activeElement !== $('dim-tol-kind')) $('dim-tol-kind').value = kind;
  dimTolFields(kind);
  var a = '', b = '';
  if (t && t.kind === 'pm') a = t.value;
  else if (t && (t.kind === 'dev' || t.kind === 'limits') && t.plus != null) { a = t.plus; b = t.minus; }
  else if (t && (t.kind === 'limits' || t.kind === 'fit') && t.upper != null) { a = t.upper; b = t.lower; }
  if (document.activeElement !== $('dim-tol-a')) $('dim-tol-a').value = a;
  if (document.activeElement !== $('dim-tol-b')) $('dim-tol-b').value = b;
  if (document.activeElement !== $('dim-tol-cls')) $('dim-tol-cls').value = (t && t.cls) || '';
}

function dimTolApply() {
  var kind = $('dim-tol-kind').value;
  dimTolFields(kind);
  var a = $('dim-tol-a').value, b = $('dim-tol-b').value, cls = $('dim-tol-cls').value.trim();
  var tol = null;
  if (kind === 'basic' || kind === 'ref') tol = {kind: kind};
  else if (kind === 'pm') { if (a === '') return; tol = {kind: 'pm', value: +a}; }
  else if (kind === 'dev' || kind === 'limits') { if (a === '' && b === '') return; tol = {kind: kind, plus: +(a || 0), minus: +(b || 0)}; }
  else if (kind === 'fit' || kind === 'fit_tol' || kind === 'tol_only') {
    if (!cls) { $('dim-tol-cls').focus(); return; }
    tol = {kind: 'fit', cls: cls, show: kind};
    if (kind !== 'fit') { if (a === '' || b === '') return; tol.upper = +a; tol.lower = +b; }
  }
  run('set_dimension_tol', {id: selDim, part: dimPart.part, tol: tol}, function (r) {
    if (r.same_as_block) say('Same as the title block, so it is not printed twice.');
  });
}

$('dim-tol-part').addEventListener('change', function (e) {
  dimPart.part = e.target.value;
  e.target.blur();
  dimPanel();
});
['dim-tol-kind', 'dim-tol-a', 'dim-tol-b', 'dim-tol-cls'].forEach(function (id) {
  $(id).addEventListener('change', dimTolApply);
});

// ---- New Rev and rev markers (ADR-098, ADR-100, ADR-148) ----
// The engine does every rule (next letter, draft date, where a marker fits, what it follows, the missing-marker
// check that stops Save to vault); the page only asks and shows.
var revTool = false;   // the rev-marker tool is on
var selRev = null;     // the selected rev marker id

function revInfo() { return scene.revisions || {rows: [], marks: [], needed: [], missing: [], new_rev: {}}; }
function revMarkById(id) { return revInfo().marks.filter(function (m) { return m.id === id; })[0] || null; }

function revOverlay(svg) {
  var H = scene.sheet.height;
  var g = svg.querySelector('#overlay') || svg;
  revInfo().marks.forEach(function (m) {
    var b = m.box;
    var r = document.createElementNS(NS, 'rect');
    r.setAttribute('class', 'revhit' + (m.id === selRev ? ' sel' : ''));
    r.setAttribute('x', b[0] - 0.5);
    r.setAttribute('y', H - b[3] - 0.5);
    r.setAttribute('width', b[2] - b[0] + 1);
    r.setAttribute('height', b[3] - b[1] + 1);
    r.setAttribute('data-revmark', m.id);
    var t = document.createElementNS(NS, 'title');
    t.textContent = 'Rev ' + m.rev + ' marker' + (m.pin ? ' (follows its ' + ({balloon: 'balloon', bom: 'BOM row', note: 'note', view: 'view'}[m.pin] || m.pin) + ')' : '');
    r.appendChild(t);
    g.appendChild(r);
  });
}

function revPanel() {
  var info = revInfo();
  $('rev-mark-tool').classList.toggle('on', revTool);
  // Daniel 2026-12-19: the rev-marker tool works only while a letter rev from New Rev is open; a clerical rev uses none.
  var letters = info.markable || [];
  if (!letters.length && revTool) revStop();
  var sel = $('rev-mark-letter');
  var keep = sel.value;
  sel.innerHTML = '';
  letters.slice().reverse().forEach(function (l) {
    var o = document.createElement('option');
    o.value = l;
    o.textContent = 'Rev ' + l;
    sel.appendChild(o);
  });
  if (!letters.length) sel.innerHTML = '<option value="">Rev</option>';
  if (keep && letters.indexOf(keep) >= 0) sel.value = keep;
  $('rev-mark-tool').disabled = !letters.length;
  if (!$('rev-mark-tool').hasAttribute('data-title')) $('rev-mark-tool').setAttribute('data-title', $('rev-mark-tool').title || '');
  $('rev-mark-tool').title = letters.length ? $('rev-mark-tool').getAttribute('data-title') :
    'Rev markers go on only during a letter rev: click New Rev first. A clerical (drawing-only) rev uses none.';
  sel.disabled = !letters.length;
  var table = $('rev-rows');
  table.innerHTML = '';
  info.rows.slice().reverse().forEach(function (row) {
    var tr = document.createElement('tr');
    var c1 = document.createElement('td'); c1.innerHTML = '<b>' + esc(row.rev) + '</b>'; tr.appendChild(c1);
    var c2 = document.createElement('td');
    if (row.rev === 'A') {
      c2.textContent = row.desc || 'Initial';
    } else {
      var inp = document.createElement('input');
      inp.type = 'text';
      inp.value = row.desc;
      inp.title = 'Description: free text, edit it any time';
      inp.addEventListener('change', function () { run('edit_rev_desc', {rev: row.rev, desc: inp.value}); });
      c2.appendChild(inp);
    }
    tr.appendChild(c2);
    var c3 = document.createElement('td'); c3.textContent = row.by; tr.appendChild(c3);
    var c4 = document.createElement('td');
    c4.textContent = row.date + (row.draft ? ' (draft)' : '');
    if (row.draft) { c4.className = 'draft'; c4.title = 'New Rev\'s date. sparkCAD puts the approval date here when the rev is approved.'; }
    tr.appendChild(c4);
    var c5 = document.createElement('td');
    if (row.draft && row.rev !== 'A') {
      var off = document.createElement('button');
      off.type = 'button';
      off.textContent = 'Remove';
      off.title = 'Take Rev ' + row.rev + ' off again, with its rev markers. Undo puts it back';
      off.addEventListener('click', function () {
        run('remove_rev', {rev: row.rev}, function () { say('Rev ' + esc(row.rev) + ' removed. Undo puts it back.'); });
      });
      c5.appendChild(off);
    }
    tr.appendChild(c5);
    table.appendChild(tr);
  });
  if (!info.rows.length) table.innerHTML = '<tr><td class="muted">No revisions yet</td></tr>';
  var ul = $('rev-missing');
  ul.innerHTML = '';
  info.missing.forEach(function (l) {
    var li = document.createElement('li');
    li.textContent = 'Rev ' + l + ' needs a rev marker';
    li.title = 'Save to vault is blocked until it has one';
    ul.appendChild(li);
  });
  var m = revMarkById(selRev);
  if (!m) selRev = null;
  $('rev-mark-tools').hidden = !m;
  if (m) $('rev-mark-text').textContent = 'Rev ' + m.rev + ' marker' + (m.pin ? ', follows its ' + ({balloon: 'balloon', bom: 'BOM row', note: 'note', view: 'view'}[m.pin] || m.pin) : '');
}

function revStart() {
  if (sd) sdStop();
  if (sec) secStop();
  if (det) detStop();
  if (exDraw) exStopDraw();
  if (balMode) balStop();
  if (noteTool) noteStop();
  revTool = true;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.add('revmark-on');
  $('rev-mark-tool').classList.add('on');
  say('Rev marker: click beside each thing that changed for Rev ' + esc($('rev-mark-letter').value) + '. Esc stops.');
}

function revStop() {
  revTool = false;
  var svg = $('sheet').querySelector('svg');
  if (svg) svg.classList.remove('revmark-on');
  $('rev-mark-tool').classList.remove('on');
}

function revClick(svg, e) {
  var p = point(svg, e);
  var H = scene.sheet.height;
  run('place_rev_mark', {x: round4(p.x), y: round4(H - p.y), rev: $('rev-mark-letter').value}, function (r) {
    pickOnly('rev', r.id);
    draw();
    say('Rev ' + esc(r.rev) + ' marker placed. Click the next thing that changed, or Esc to stop.');
  });
}

$('rev-mark-tool').addEventListener('click', function () { if (revTool) { revStop(); say(''); } else revStart(); });
$('rev-mark-delete').addEventListener('click', function () { if (selRev) { var id = selRev; selRev = null; run('delete_rev_mark', {id: id}); } });
var newRev = {};                      // what sparkCAD said about the rev New rev would start
$('new-rev').addEventListener('click', newRevStart);
function newRevStart() {
  post('new_rev_info', {}).then(function (answer) {
    newRev = answer.result || answer;
    $('new-rev-form').hidden = true;
    say('');
    if ((newRev.ask_words || []).length) { askWords(newRev.ask_words, newRevStart); return; }
    if (newRev.blocked) { say(esc(newRev.reason)); return; }
    newRevForm();
  }).catch(showError);
}
// Words on the drawing changed since the released rev, and nobody but the engineer knows what they mean (ADR-319).
var wordsThen = null;
function askWords(words, then) {
  wordsThen = then;
  $('words-list').innerHTML = words.map(function (w) {
    return '<li>' + (!w.was ? 'New: ' + esc(w.now) : !w.now ? 'Taken off: ' + esc(w.was) : esc(w.was) + ' \u2192 ' + esc(w.now)) + '</li>';
  }).join('');
  $('words-dialog').showModal();
}
Array.prototype.forEach.call(document.querySelectorAll('[data-words]'), function (b) {
  b.addEventListener('click', function () {
    $('words-dialog').close();
    run('words_mean', {meaning: b.getAttribute('data-words')}, function () { wordsThen(b.getAttribute('data-words')); });
  });
});
function newRevForm() {
  var info = newRev;
  $('new-rev-letter').textContent = info.next;
  $('new-rev-by').value = info.by || '';
  $('new-rev-desc').value = info.next === 'A' ? 'Initial' : '';
  $('new-rev-desc').disabled = info.next === 'A';      // rev A is always "Initial"
  $('new-rev-form').hidden = false;
  showTab('sheet', true);
  $('s-revs').open = true;
  (!$('new-rev-by').value ? $('new-rev-by') : info.next === 'A' ? $('new-rev-ok') : $('new-rev-desc')).focus();
}
$('new-rev-cancel').addEventListener('click', function () { $('new-rev-form').hidden = true; tabBack(); });
$('new-rev-ok').addEventListener('click', function () {
  if (!$('new-rev-by').value.trim()) {
    say('Type your initials (2 to 4 letters) in By.');
    $('new-rev-by').focus();
    return;
  }
  run('new_rev', {by: $('new-rev-by').value.trim(), desc: $('new-rev-desc').value}, function (r) {
    $('new-rev-form').hidden = true;
    tabBack();
    if (r.needs_marker) {
      $('rev-mark-letter').value = r.rev;
      revStart();
      say('Rev ' + esc(r.rev) + ' started. Click beside each thing that changed. Esc stops.');
    } else {
      say('Rev ' + esc(r.rev) + ' started.');
    }
  });
});
document.addEventListener('keydown', function (e) {
  if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.isContentEditable)) return;
  if (e.key === 'Escape' && revTool) { revStop(); say(''); return; }
  if ((e.key === 'Delete' || e.key === 'Backspace') && selRev) {
    e.preventDefault();
    var id = selRev;
    selRev = null;
    run('delete_rev_mark', {id: id});
  }
});

// The editor's server ends once this connection closes with the page (ADR-159).
if (window.EventSource) {
  window.srAlive = new EventSource('/api/alive');
  window.srAlive.onmessage = function (e) {
    if (e.data === 'moved') {       // the drawing goes on in the page that just opened (ADR-173); nothing is lost here
      movedOn = true;
      window.srAlive.close();
      $('moved').hidden = false;
      window.close();
    } else if (e.data === 'read') {     // SR Drawing was clicked again with a new read of the model
      fetch('/api/scene').then(function (r) { return r.json(); }).then(load).catch(showError);
    }
  };
}
