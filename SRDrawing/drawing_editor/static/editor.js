// SR Drawing Editor page. The server owns the drawing and every rule; this page draws the scene it gets,
// turns mouse actions into commands, and sends them one at a time (a queue, so fast clicks cannot race).
// It repeats one rule for the drag preview only: a linked child slides on one axis.
'use strict';

var scene = null;
var drag = null;
var zoom = 'fit';
var queue = Promise.resolve();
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

function run(command, args, after) {
  queue = queue.then(function () {
    return post(command, args).then(function (next) {
      load(next);
      if (after) after(next.result);
    }).catch(function (err) {
      if (err.scene) load(err.scene);
      showError(err);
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
  var el = $('status');
  el.textContent = err.message || String(err);
  el.className = 'bad';
}

function say(html) {
  var el = $('status');
  el.innerHTML = html;
  el.className = '';
}

function esc(text) {
  return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function load(next) {
  scene = next;
  if (signin()) return;
  draw();
}

// ---- sign-in (ADR-128): only sparkCAD Engineers edit; the server decides who is one ----
function viewOnly() {
  return !!(scene && scene.access && !scene.access.can_edit);
}

function signin() {
  var a = scene.access;
  $('signin').hidden = !scene.locked;
  document.body.classList.toggle('view-only', viewOnly());
  $('view-only-bar').hidden = !(a && a.can_view && !a.can_edit);
  $('view-only-bar').textContent = a && a.can_view && !a.can_edit ? a.message : '';
  $('who').innerHTML = a && a.email ? 'Signed in: <b>' + esc(a.email) + '</b> &middot; ' + esc(a.label) +
      (a.until ? ' &middot; until ' + esc(a.until) : '') : '';
  if (!scene.locked) return false;
  $('signin-msg').textContent = a.message;
  $('signin-msg').className = 'muted';
  $('signin-fields').hidden = !a.can_sign_in;
  $('signin-hours').textContent = 'You stay signed in until the editor closes or ' + a.hours + ' hours pass.';
  ($('signin-email').value ? $('signin-password') : $('signin-email')).focus();
  return true;
}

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
  var host = $('sheet');
  host.innerHTML = scene.svg;
  var svg = host.querySelector('svg');
  sizeSheet();
  overlay(svg);
  svg.addEventListener('pointerdown', onDown);
  if (exDraw) svg.classList.add('ex-drawing');
  svg.addEventListener('pointermove', onMove);
  svg.addEventListener('pointerup', onUp);
  header();
  tabs();
  modelViews();
  explodedViews();
  viewPanel();
  scales();
  part();
  list();
  status();
  editorWindow();
}

function editorWindow() {
  var sel = $('editor-window');
  var ew = scene.editor_window || {modes: []};
  sel.innerHTML = '';
  ew.modes.forEach(function (pair) {
    var o = document.createElement('option');
    o.value = pair[0];
    o.textContent = pair[1];
    sel.appendChild(o);
  });
  sel.value = ew.mode;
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
    var p = f.link.linked ? frameById(f.link.parent) : null;
    if (!p) return;
    var line = document.createElementNS(NS, 'line');
    line.setAttribute('class', 'vlink');
    line.setAttribute('x1', p.x + p.w / 2);
    line.setAttribute('y1', H - (p.y + p.h / 2));
    line.setAttribute('x2', f.x + f.w / 2);
    line.setAttribute('y2', H - (f.y + f.h / 2));
    g.appendChild(line);
  });
  (scene.frames || []).forEach(function (f) {
    var r = document.createElementNS(NS, 'rect');
    r.setAttribute('class', 'vframe' + (f.id === scene.selected_view ? ' sel' : ''));
    r.setAttribute('x', f.x);
    r.setAttribute('y', H - (f.y + f.h));
    r.setAttribute('width', f.w);
    r.setAttribute('height', f.h);
    r.setAttribute('data-view', f.id);
    var t = document.createElementNS(NS, 'title');
    t.textContent = f.label;
    r.appendChild(t);
    g.appendChild(r);
  });
  // BOM rows, table bands and balloons stay on top so they can still be clicked.
  var first = svg.querySelector('[data-balloon], [data-drag], [data-key]');
  if (first) svg.insertBefore(g, first); else svg.appendChild(g);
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
  if (viewOnly()) return;      // ADR-128: Read-only looks, never drags
  if (exDraw) { exClick(svg, e); e.preventDefault(); return; }
  var view = e.target.closest('[data-view]');
  var head = e.target.closest('[data-drag]');
  var balloon = e.target.closest('[data-balloon]');
  var row = e.target.closest('[data-key]');
  var start = point(svg, e);
  if (head) {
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
  } else if (view) {
    var f = frameById(view.getAttribute('data-view'));
    drag = {mode: 'view', frame: f, ids: followers(f.id), start: start, last: start, moved: false};
  } else {
    drag = {mode: 'blank', start: start};
    return;
  }
  svg.setPointerCapture(e.pointerId);
  e.preventDefault();
}

function viewDelta(d) {
  var dx = d.last.x - d.start.x;
  var dy = -(d.last.y - d.start.y);
  var link = d.frame.link;
  if (link.linked) {
    if (link.side === 'left' || link.side === 'right') dy = 0; else dx = 0;
  }
  return {dx: dx, dy: dy};
}

function onMove(e) {
  if (!drag || !drag.last) return;
  var p = point(e.currentTarget, e);
  if (Math.hypot(p.x - drag.start.x, p.y - drag.start.y) > 0.5) drag.moved = true;
  drag.last = p;
  if (drag.mode === 'view' && drag.moved) {
    var d = viewDelta(drag);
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
  if (done.mode === 'row') {
    if (Math.hypot(p.x - done.start.x, p.y - done.start.y) < 3) run('select_bom_row', {key: done.key});
    return;
  }
  if (done.mode === 'blank') {
    if (scene.selected_view) run('select_view', {id: null});
    return;
  }
  if (done.mode === 'view') {
    if (!done.moved) { run('select_view', {id: done.frame.id}); return; }
    var d = viewDelta(done);
    run('drag_view', {id: done.frame.id, dx: d.dx, dy: d.dy});
    return;
  }
  if (!done.moved) return;
  var dx = done.last.x - done.start.x;
  var dy = -(done.last.y - done.start.y);
  if (done.mode === 'balloon') {
    run('move_balloon', {id: done.id, x: done.x + dx, y: done.y + dy, ax: done.ax, ay: done.ay});
  } else {
    run('move_bom', {id: done.id, x1: done.x1 + dx, ytop: done.ytop + dy});
  }
}

// ---- header and sheet tabs ----
function header() {
  var f = $('file');
  f.textContent = scene.file.name || 'not saved yet';
  f.title = scene.file.path || '';
  f.className = scene.file.dirty ? 'dirty' : '';
  $('undo').disabled = !scene.can_undo;
  document.title = (scene.file.dirty ? '* ' : '') + (scene.file.name || 'Drawing') + ' - SR Drawing Editor';
}

function tabs() {
  var box = $('tabs');
  box.innerHTML = '';
  scene.sheets.forEach(function (sh) {
    var b = document.createElement('button');
    b.type = 'button';
    b.textContent = sh.name || sh.id;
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
  var path = document.createElementNS(NS, 'path');
  path.setAttribute('d', pic.d);
  svg.appendChild(path);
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
    info.textContent = 'Open the drawing with its model (SR Drawing in Fusion, or Open from vault) to add views.';
  } else if (state === 'failed') {
    info.textContent = 'The views could not be drawn: ' + (box.error || 'engine error');
  } else if (state === 'building') {
    info.textContent = 'Drawing the model views in the background. You can keep working.';
  } else {
    info.textContent = 'Drag a view onto the sheet. Double-click puts it in the middle of the sheet.';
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
      w.textContent = box.model ? 'drawing…' : 'no model';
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
    card.draggable = !!box.model;
    card.addEventListener('dragstart', function (e) {
      e.dataTransfer.setData(MV_DRAG, v.view);
      e.dataTransfer.effectAllowed = 'copy';
    });
    card.addEventListener('dblclick', function () {
      if (!box.model) return;
      run('place_model_view', {view: v.view, x: scene.sheet.width / 2, y: scene.sheet.height / 2});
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
  '      var plan = SRExplode.planDrawing(buf, "model.glb", e.data.hardware);',
  '      delete plan.file;',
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
    ex.planning = false;
    if (m.data.error) { ex.error = m.data.error; explodedViews(); return; }
    run('explode_plan', {plan: m.data.plan}, function () {
      // Views planned for another version of the model, or by another planner version, take the new plan
      // (their hand lines stay).
      if (scene.explode && scene.explode.stale.length && !ex.replanned) {
        ex.replanned = true;
        run('replan_exploded', {});
      }
    });
  };
  worker.postMessage({planner: location.origin + '/explode-planner.js', copy: location.origin + '/api/explode/copy.glb',
                      hardware: box.hardware || []});
  explodedViews();
}

function explodedViews() {
  var box = scene && scene.explode;
  var grid = $('ex-grid');
  var info = $('ex-info');
  if (!box) return;
  clearTimeout(ex.timer);
  if (box.state === 'building') {
    ex.timer = setTimeout(function () {
      fetch('/api/scene').then(function (r) { return r.json(); }).then(function (next) {
        if (!drag && !exDraw) load(next);
      }).catch(function () {});
    }, 2000);
  }
  if (box.state === 'ready' && !box.planned && !ex.planning && !ex.error && ex.version !== box.version) exPlan(box);
  if (!box.model) {
    info.textContent = 'Open the drawing with its model to add exploded views.';
  } else if (box.state === 'no_planner') {
    info.textContent = 'Exploded views need sparkCAD\'s explode planner (explode-planner.js), which is missing from this install. Run pull.cmd to repair it.';
  } else if (box.state === 'failed' || ex.error) {
    info.textContent = 'Exploded views could not be planned: ' + (ex.error || box.error || 'engine error');
  } else if (box.state === 'building') {
    info.textContent = 'Reading the model for exploded views in the background. You can keep working.';
  } else if (ex.planning || !box.planned) {
    info.textContent = 'Planning the explode (' + (box.parts || 0) + ' parts)…';
  } else {
    info.textContent = 'Drag an exploded view onto the sheet. Double-click puts it in the middle.' +
      (box.stale.length ? ' ' + box.stale.length + ' placed view(s) were planned for another version of the model or planner.' : '');
  }
  var shown = JSON.stringify([box.state, box.views]);
  if (shown === ex.shown) return;
  ex.shown = shown;
  grid.innerHTML = '';
  (box.views || []).forEach(function (v) {
    var card = document.createElement('div');
    card.className = 'ex-card' + (v.on_sheet ? ' placed' : '');
    card.textContent = v.label;
    var n = document.createElement('span');
    n.className = 'ex-parts';
    n.textContent = v.parts + ' parts';
    card.appendChild(n);
    card.title = v.label + (v.on_sheet ? ' - already on the drawing' : '');
    card.draggable = true;
    card.addEventListener('dragstart', function (e) {
      e.dataTransfer.setData(EX_DRAG, v.id);
      e.dataTransfer.effectAllowed = 'copy';
    });
    card.addEventListener('dblclick', function () {
      run('place_exploded_view', {variant: v.id, x: scene.sheet.width / 2, y: scene.sheet.height / 2});
    });
    grid.appendChild(card);
  });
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
    run('place_exploded_view', {variant: id, x: p.x, y: scene.sheet.height - p.y});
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
  $('ex-undo-line').textContent = 'Delete last hand line' + (f.hand_lines ? ' (' + f.hand_lines + ')' : '');
}

// ---- side panel ----
var SIDE_WORD = {left: 'left of', right: 'right of', top: 'above', bottom: 'below'};

function viewPanel() {
  var f = frameById(scene.selected_view);
  var info = $('view-info');
  $('view-tools').hidden = !f;
  if (!f) {
    info.textContent = 'Click a view to select it. Drag a view to move it; its projected views follow.';
    return;
  }
  var text = f.label;
  if (f.link.linked) {
    var p = frameById(f.link.parent);
    var axis = (f.link.side === 'left' || f.link.side === 'right') ? 'left-right' : 'up-down';
    text += '\nProjected ' + SIDE_WORD[f.link.side] + ' ' + (p ? p.label : 'its parent') +
      '. Linked: it follows its parent and slides ' + axis + ' only.';
  } else {
    text += '\nFree view: moves anywhere.';
  }
  info.textContent = text;
  Array.prototype.forEach.call(document.querySelectorAll('[data-side]'), function (b) {
    var side = b.getAttribute('data-side');
    b.disabled = f.sides.indexOf(side) < 0;
    b.title = b.disabled ? 'No projected view from this view (isometric, trimetric, detail and section views have none)' : 'Make the view ' + SIDE_WORD[side] + ' this one';
  });
  $('break-link').disabled = !f.link.linked;
  var opts = scene.display_options || {};
  var detail = f.kind === 'detail';
  ['style', 'quality', 'tangent'].forEach(function (field) {
    var sel = $('view-' + field);
    sel.innerHTML = '';
    (opts[field] || []).forEach(function (pair) {
      var o = document.createElement('option');
      o.value = pair[0];
      o.textContent = pair[1];
      sel.appendChild(o);
    });
    sel.value = f[field];
    sel.disabled = detail;
    sel.title = detail ? 'A detail view shows its parent view; set the display on the parent' : '';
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
  row.className = 'scale-row' + (withSheet ? '' : ' sheet');
  var name = document.createElement('span');
  name.textContent = title;
  var sel = document.createElement('select');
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

function scales() {
  var host = $('scales');
  host.innerHTML = '';
  var v = scene.views || {views: []};
  var sheetScale = v.sheet_scale || '1:1';
  host.appendChild(scaleRow('Sheet', sheetScale, sheetScale, function (value) {
    run('set_sheet_scale', {sheet: scene.sheet.id, scale: value});
  }, false, sheetScale));
  v.views.forEach(function (view) {
    if (view.kind === 'detail') return;
    host.appendChild(scaleRow(view.label, view.shown, view.scale, function (value) {
      run('set_view_scale', {id: view.id, scale: value});
    }, true, sheetScale));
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
  var preset = $('preset');
  preset.innerHTML = '';
  (v.presets || []).forEach(function (pair) {
    var o = document.createElement('option');
    o.value = pair[0];
    o.textContent = pair[1];
    preset.appendChild(o);
  });
  preset.value = v.preset;
}

// BOM item panel, BOM list and Suggestions (restored: deleted by mistake with the DXF code in 6f7ef71)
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
  if (!sel) { text.textContent = 'Click a BOM row.'; return; }
  var hits = (sel.highlight || []).map(function (h) { return h.type + ' ' + h.element; });
  text.textContent = 'Item ' + sel.item + '  ' + (sel.pn || '') +
    (hits.length ? '\nHighlighted: ' + hits.join(', ') : '\nNot on a view or balloon on this drawing.');
}

function list() {
  var bom = $('bom');
  bom.innerHTML = '';
  scene.bom.forEach(function (row) {
    var li = document.createElement('li');
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'rowbtn' + (scene.selection && scene.selection.key === row.key ? ' on' : '');
    b.textContent = row.item + '  ' + row.pn + '  ' + row.desc;
    b.addEventListener('click', function () { run('select_bom_row', {key: row.key}); });
    li.appendChild(b);
    bom.appendChild(li);
  });
  if (!scene.bom.length) bom.innerHTML = '<li class="muted">No BOM rows.</li>';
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
  if (!(scene.suggestions || []).length) sugs.innerHTML = '<li class="muted">None open.</li>';
}

// ---- drawing checks and Save to vault (only for a drawing SR Drawing made from Fusion) ----
function vaultPanel() {
  var v = scene.vault;
  $('vault').hidden = !v;
  $('checks-box').hidden = !(v && v.flags.length);
  var ul = $('checks');
  ul.innerHTML = '';
  ((v && v.flags) || []).forEach(function (text) {
    var li = document.createElement('li');
    li.textContent = text;
    ul.appendChild(li);
  });
}

// The ticks follow the part type (G9a): filled when the dialog opens and again when the part type changes.
function vaultRoles() {
  var v = scene.vault;
  $('vault-roles').innerHTML = v.roles.map(function (r) {
    return '<label><input type="checkbox" data-role="' + esc(r[0]) + '"' +
      (v.ticked.indexOf(r[0]) >= 0 ? ' checked' : '') + '> ' + esc(r[1]) + '</label>';
  }).join('');
}

function partTypeChanged() {
  run('set_part_type', {part_type: $('vault-part-type').value}, function () {
    vaultRoles();
  });
}

function openVault() {
  var v = scene.vault;
  if (!v) return;
  $('vault-part-type').innerHTML = v.part_types.map(function (p) {
    return '<option value="' + esc(p[0]) + '">' + esc(p[1]) + '</option>';
  }).join('');
  $('vault-part-type').value = v.part_type;
  vaultRoles();
  $('vault-attach').innerHTML = v.attach.map(function (r) {
    return '<label>' + esc(r[1]) + ' (full path, optional) <input type="text" data-attach="' + esc(r[0]) + '"></label>';
  }).join('');
  $('vault-dialog').showModal();
}

function saveToVault() {
  var wanted = [], attachments = {};
  Array.prototype.forEach.call(document.querySelectorAll('[data-role]'), function (b) {
    if (b.checked) wanted.push(b.getAttribute('data-role'));
  });
  Array.prototype.forEach.call(document.querySelectorAll('[data-attach]'), function (b) {
    if (b.value) { attachments[b.getAttribute('data-attach')] = b.value; wanted.push(b.getAttribute('data-attach')); }
  });
  $('vault-dialog').close();
  run('save_to_vault', {wanted: wanted, attachments: attachments}, function (r) {
    say(esc(r.vault.message) + ' &middot; package folder: ' + esc(r.vault.folder));
  });
}

// ---- Open from vault (T4a, ADR-112): check out of sparkCAD, download, open here ----
function openFromVaultDialog() {
  if (scene.file.dirty && !window.confirm('This drawing has changes that are not saved. Open another anyway?')) return;
  $('open-vault-dialog').showModal();
  $('open-vault-number').focus();
}

function openFromVault() {
  var number = $('open-vault-number').value.trim();
  if (!number) { $('open-vault-number').focus(); return; }
  $('open-vault-dialog').close();
  say('Opening ' + esc(number) + ' from the vault&hellip;');
  run('open_from_vault', {part_number: number}, function (r) {
    say(esc(r.vault.message) + ' &middot; ' + esc(r.path));
  });
}

function status() {
  var bar = scene.status_bar || {open: 0, indicator: null};
  $('bang').hidden = !bar.indicator;
  vaultPanel();
  if (scene.result && (scene.result.path || scene.result.paths || scene.result.vault)) return;   // keep the message
  say(bar.indicator ? bar.open + (bar.open === 1 ? ' suggestion open' : ' suggestions open') : 'Ready.');
}

// ---- file and export ----
function saveAs() {
  var path = window.prompt('Save the drawing as (full path, .srdrawing; .json keeps no view lines):', scene.file.path || '');
  if (path) run('save', {path: path}, function (r) { say('Saved ' + esc(r.path)); });
}

function save() {
  if (!scene.file.path) { saveAs(); return; }
  run('save', {}, function (r) { say('Saved ' + esc(r.path)); });
}

$('save').addEventListener('click', save);
$('save-as').addEventListener('click', saveAs);
$('open').addEventListener('click', function () {
  if (scene.file.dirty && !window.confirm('This drawing has changes that are not saved. Open another anyway?')) return;
  var path = window.prompt('Open a drawing file (full path):', '');
  if (path) run('open', {path: path}, function (r) { say('Opened ' + esc(r.path)); });
});
$('pdf').addEventListener('click', function () {
  run('export_pdf', {}, function (r) {
    say('PDF written: ' + esc(r.path) + ' (' + r.pages + (r.pages === 1 ? ' page' : ' pages') +
        ') <a href="/api/file?kind=pdf" target="_blank" rel="noopener">open</a>');
  });
});
$('undo').addEventListener('click', function () { run('undo'); });
$('vault').addEventListener('click', openVault);
$('open-vault').addEventListener('click', openFromVaultDialog);
$('open-vault-go').addEventListener('click', openFromVault);
$('open-vault-number').addEventListener('keydown', function (e) {
  if (e.key === 'Enter') { e.preventDefault(); openFromVault(); }
});
$('vault-go').addEventListener('click', saveToVault);
$('vault-part-type').addEventListener('change', partTypeChanged);
$('zoom').addEventListener('change', function () { zoom = $('zoom').value; sizeSheet(); });
$('editor-window').addEventListener('change', function () {
  run('set_editor_window', {mode: $('editor-window').value});
});
$('add-sheet').addEventListener('click', function () { run('add_sheet'); });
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
['style', 'quality', 'tangent'].forEach(function (field) {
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
$('ex-hand').addEventListener('click', function () { run('explode_lines_to_hand', {id: scene.selected_view}); });
$('ex-undo-line').addEventListener('click', function () {
  var f = frameById(scene.selected_view);
  if (f && f.hand_lines) run('delete_explode_line', {id: f.id, index: f.hand_lines - 1});
});
$('view-real-threads').addEventListener('change', function () {
  run('set_real_threads', {id: scene.selected_view, on: $('view-real-threads').checked});
});
$('delete-view').addEventListener('click', function () { run('delete_view', {id: scene.selected_view}); });
$('preset').addEventListener('change', function () { run('set_view_preset', {preset: $('preset').value}); });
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
$('bang').addEventListener('click', function () { $('sugs').scrollIntoView({block: 'nearest'}); });

document.addEventListener('keydown', function (e) {
  var typing = /^(INPUT|SELECT|TEXTAREA)$/.test((e.target && e.target.tagName) || '');
  if (scene && (scene.locked || viewOnly())) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !typing) { e.preventDefault(); run('undo'); return; }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); save(); return; }
  if (typing || !scene || scene.locked || viewOnly()) return;
  if ((e.key === 'Delete' || e.key === 'Backspace') && scene.selected_view) {
    e.preventDefault();
    run('delete_view', {id: scene.selected_view});
  } else if (e.key === 'Escape' && scene.selected_view) {
    run('select_view', {id: null});
  }
});
window.addEventListener('beforeunload', function (e) {
  if (scene && scene.file && scene.file.dirty) { e.preventDefault(); e.returnValue = ''; }
});

fetch('/api/scene').then(function (r) { return r.json(); }).then(load).catch(showError);
