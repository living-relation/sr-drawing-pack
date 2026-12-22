// Arranging the sheet (ADR-177): select several things, line them up, snap a dragged view to the others, move views to
// another sheet, and zoom and pan with the mouse. The server moves things; this page only previews the drag.
'use strict';

var picks = [];        // ids of what is selected together, in the order picked: line up follows the first
var SNAP_PX = 8;       // a dragged view snaps within this many screen pixels of a line-up
var PICKED = [['data-dim', 'dim'], ['data-note', 'note'], ['data-weld-id', 'weld'], ['data-balloon', 'balloon'],
              ['data-revmark', 'rev'], ['data-flag', 'flag'], ['data-block', 'block'], ['data-view', 'view']];

function pickAt(target) {
  for (var i = 0; i < PICKED.length; i++) {
    var hit = target.closest('[' + PICKED[i][0] + ']');
    if (hit) return hit.getAttribute(PICKED[i][0]);
  }
  return null;
}

function pickEl(id) {
  for (var i = 0; i < PICKED.length; i++) {
    var hit = document.querySelector('#sheet [' + PICKED[i][0] + '="' + id + '"]');
    if (hit) return hit;
  }
  return null;
}

function singlePick() { return scene.selected_view || selNote || selDim || selWeld || selRev || selFlag || balSel; }

function setPicks(ids) {
  picks = ids.filter(function (id, i) { return pickEl(id) && ids.indexOf(id) === i; });
  selNote = selDim = selWeld = selRev = selFlag = balSel = null;
  if (picks.length === 1 && frameById(picks[0])) {
    var one = picks[0];
    picks = [];
    run('select_view', {id: one});
    showTab('props', true);
    return;
  }
  if (scene.selected_view) run('select_view', {id: null}); else draw();
  if (picks.length > 1) { showTab('props', true); say(picks.length + ' selected'); } else tabBack();
}

function clearPicks() {
  if (!picks.length) return false;
  picks = [];
  tabBack();
  draw();
  return true;
}

function picksOverlay() {
  picks = picks.filter(pickEl);
  if (picks.length === 1) picks = [];
  picks.forEach(function (id) { pickEl(id).classList.add('pick'); });
}

function picksPanel() {
  var many = picks.length > 1;
  $('many-tools').hidden = !many;
  if (!many) return;
  $('many-name').textContent = picks.length + ' selected';
  Array.prototype.forEach.call(document.querySelectorAll('[data-lineup]'), function (b) {
    b.disabled = /^spread/.test(b.getAttribute('data-lineup')) && picks.length < 3;
  });
  var views = picks.filter(frameById);
  sheetChoices($('many-sheet'));
  if (!views.length) $('many-sheet').disabled = true;
}

// The sheet a view is on: pick another to move it there.
function sheetChoices(sel) {
  sel.innerHTML = '';
  scene.sheets.forEach(function (s) {
    var o = document.createElement('option');
    o.value = s.id;
    o.textContent = s.name || s.id;
    sel.appendChild(o);
  });
  sel.value = scene.sheet.id;
  sel.disabled = scene.sheets.length < 2;
}

function toSheet(ids, sheet) {
  run('views_to_sheet', {ids: ids, sheet: sheet}, function () {
    picks = [];
    say((ids.length === 1 ? 'View' : ids.length + ' views') + ' moved to ' + esc(scene.sheet.name || scene.sheet.id));
  });
}

function deletePicks() {
  var ids = picks;
  picks = [];
  run('delete_items', {ids: ids}, function (r) { say(r.removed.length + ' removed. Undo puts them back.'); });
}

// ---- mouse on the sheet: the editor's own handlers ask these first ----
function arrangeDown(svg, e) {
  var id = pickAt(e.target);
  if (id && (e.ctrlKey || e.metaKey || e.shiftKey)) {
    var now = picks.length ? picks.slice() : [singlePick()].filter(Boolean);
    var at = now.indexOf(id);
    if (at >= 0) now.splice(at, 1); else now.push(id);
    setPicks(now);
    return true;
  }
  if (id && picks.length > 1 && picks.indexOf(id) >= 0) {
    var start = point(svg, e);
    drag = {mode: 'many', id: id, start: start, last: start, moved: false};
    svg.setPointerCapture(e.pointerId);
    return true;
  }
  if (picks.length && id) { picks = []; picksPanel(); }
  return false;
}

function guide(svg, x1, y1, x2, y2) {
  return secSvg('line', {'class': 'guide', x1: x1, y1: y1, x2: x2, y2: y2}, svg);
}

function clearGuides() {
  Array.prototype.forEach.call(document.querySelectorAll('#sheet .guide, #sheet .rubber'), function (n) { n.remove(); });
}

// The drag (dx, dy; sheet mm, y up) pulled onto the nearest line-up of the moving box with a view that stays.
function snapDrag(svg, box, dx, dy, moving, free) {
  clearGuides();
  var near = SNAP_PX / svg.getScreenCTM().a, H = scene.sheet.height;
  var still = scene.frames.filter(function (f) { return moving.indexOf(f.id) < 0; });
  function best(lo, size, d, flo, fsize) {
    var hit = null;
    still.forEach(function (f) {
      [[0.5, 0.5], [0, 0], [1, 1]].forEach(function (p, i) {
        var goal = f[flo] + f[fsize] * p[1], off = goal - (box[lo] + box[size] * p[0] + d);
        var cost = Math.abs(off) + i * 0.001;
        if (Math.abs(off) <= near && (!hit || cost < hit.cost)) hit = {cost: cost, off: off, at: goal, f: f};
      });
    });
    return hit;
  }
  var h = free.x ? best('x', 'w', dx, 'x', 'w') : null, v = free.y ? best('y', 'h', dy, 'y', 'h') : null;
  if (h) dx += h.off;
  if (v) dy += v.off;
  if (h) {
    guide(svg, h.at, H - Math.max(box.y + box.h + dy, h.f.y + h.f.h) - 4, h.at, H - Math.min(box.y + dy, h.f.y) + 4);
  }
  if (v) {
    guide(svg, Math.min(box.x + dx, v.f.x) - 4, H - v.at, Math.max(box.x + box.w + dx, v.f.x + v.f.w) + 4, H - v.at);
  }
  return {dx: dx, dy: dy};
}

function boxOf(frames) {
  var x = Math.min.apply(null, frames.map(function (f) { return f.x; }));
  var y = Math.min.apply(null, frames.map(function (f) { return f.y; }));
  return {x: x, y: y, w: Math.max.apply(null, frames.map(function (f) { return f.x + f.w; })) - x,
          h: Math.max.apply(null, frames.map(function (f) { return f.y + f.h; })) - y};
}

function manyDelta(svg, e) {
  var dx = drag.last.x - drag.start.x, dy = drag.start.y - drag.last.y;
  var views = picks.map(frameById).filter(Boolean), moving = [];
  views.forEach(function (f) { moving = moving.concat(followers(f.id)); });
  if (!views.length || (e && e.altKey)) { clearGuides(); return {dx: dx, dy: dy, moving: moving}; }
  var d = snapDrag(svg, boxOf(views), dx, dy, moving, {x: true, y: true});
  d.moving = moving;
  return d;
}

function overTab(e) {
  var el = document.elementFromPoint(e.clientX, e.clientY);
  var tab = el && el.closest('#tabs [data-sheet]');
  Array.prototype.forEach.call(document.querySelectorAll('#tabs .drop'), function (b) { b.classList.remove('drop'); });
  if (!tab || tab.getAttribute('data-sheet') === scene.sheet.id) return null;
  tab.classList.add('drop');
  return tab.getAttribute('data-sheet');
}

function arrangeMove(svg, e) {
  if (drag.mode === 'blank' && drag.moved) {
    clearGuides();
    secSvg('rect', {'class': 'rubber', x: Math.min(drag.start.x, drag.last.x), y: Math.min(drag.start.y, drag.last.y),
                    width: Math.abs(drag.last.x - drag.start.x), height: Math.abs(drag.last.y - drag.start.y)}, svg);
    return;
  }
  if (drag.mode !== 'many' || !drag.moved) return;
  var d = manyDelta(svg, e);
  var shift = 'translate(' + d.dx + ' ' + (-d.dy) + ')';
  picks.concat(d.moving).forEach(function (id) {
    var el = pickEl(id);
    if (el) { el.setAttribute('transform', shift); el.classList.add('ghost'); }
  });
  overTab(e);
}

// True when the button came up on something this file handles.
function arrangeUp(svg, e, done) {
  var sheet = done.moved && (done.mode === 'view' || done.mode === 'many') ? overTab(e) : null;
  if (sheet) {
    var ids = done.mode === 'view' ? [done.frame.id] : picks.filter(frameById);
    clearGuides();
    if (ids.length) { toSheet(ids, sheet); return true; }
  }
  if (done.mode === 'blank' && done.moved) {
    var x0 = Math.min(done.start.x, done.last.x), x1 = Math.max(done.start.x, done.last.x);
    var y0 = Math.min(done.start.y, done.last.y), y1 = Math.max(done.start.y, done.last.y);
    clearGuides();
    var found = [], seen = {};
    PICKED.forEach(function (p) {
      Array.prototype.forEach.call(document.querySelectorAll('#sheet [' + p[0] + ']'), function (el) {
        var id = el.getAttribute(p[0]), b = el.getBBox();
        if (seen[id] || b.x < x0 || b.y < y0 || b.x + b.width > x1 || b.y + b.height > y1) return;
        seen[id] = true;
        found.push(id);
      });
    });
    // Views first: line up follows a view, not a note inside it.
    found.sort(function (a, b) { return (frameById(b) ? 1 : 0) - (frameById(a) ? 1 : 0); });
    setPicks((e.ctrlKey || e.metaKey || e.shiftKey ? picks : []).concat(found));
    return true;
  }
  if (done.mode !== 'many') return false;
  if (!done.moved) {
    // A plain click on one of them picks just that one.
    picks = [];
    var f = frameById(done.id);
    if (f) { run('select_view', {id: f.id}); return true; }
    tabBack();
    draw();
    return true;
  }
  drag = done;
  var d = manyDelta(svg, e);
  drag = null;
  clearGuides();
  run('move_items', {ids: picks, dx: d.dx, dy: d.dy});
  return true;
}

Array.prototype.forEach.call(document.querySelectorAll('[data-lineup]'), function (b) {
  b.addEventListener('click', function () {
    run('line_up', {ids: picks, how: b.getAttribute('data-lineup')}, function (r) {
      if (r.kept.length) say(esc(r.kept.join(', ')) + ' stayed: linked to another view. Break link frees it.');
    });
  });
});
$('many-delete').addEventListener('click', deletePicks);
$('many-sheet').addEventListener('change', function () { toSheet(picks.filter(frameById), this.value); });
$('view-sheet').addEventListener('change', function () { toSheet([scene.selected_view], this.value); });

document.addEventListener('keydown', function (e) {
  if (!scene || scene.locked || x3d || document.querySelector('dialog[open]')) return;
  if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName || '') || e.target.isContentEditable) return;
  var ctrl = e.ctrlKey || e.metaKey, k = e.key;
  function mine() { e.preventDefault(); e.stopImmediatePropagation(); }
  if (ctrl && (k.toLowerCase() === 'y' || (e.shiftKey && k.toLowerCase() === 'z'))) { mine(); run('redo'); return; }
  if (ctrl && k.toLowerCase() === 'a') {
    mine();
    setPicks(scene.frames.map(function (f) { return f.id; }));
    return;
  }
  if (ctrl || e.altKey) return;
  if (k === 'f' || k === 'F') { mine(); zoomTo('fit'); return; }
  if (picks.length > 1 && (k === 'Delete' || k === 'Backspace')) { mine(); deletePicks(); return; }
  if (picks.length && k === 'Escape') { mine(); clearPicks(); return; }
  var step = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1]}[k];
  var ids = picks.length ? picks : [scene.selected_view || selNote || selRev || selFlag || balSel || selWeld].filter(Boolean);
  if (step && ids.length && !sd && !sec && !det && !noteTool) {
    mine();
    var by = e.shiftKey ? 10 : 1;
    run('move_items', {ids: ids, dx: step[0] * by, dy: step[1] * by});
  }
}, true);

// ---- zoom and pan: wheel zooms at the pointer, the middle button drags the sheet, F fits it ----
var PX_MM = 96 / 25.4;

function zoomTo(value) {
  zoom = String(value);
  var sel = $('zoom'), own = sel.querySelector('[data-own]');
  if (own) own.remove();
  if (zoom !== 'fit' && !sel.querySelector('option[value="' + zoom + '"]')) {
    var o = document.createElement('option');
    o.value = zoom;
    o.setAttribute('data-own', '');
    o.textContent = Math.round(parseFloat(zoom) * 100) + '%';
    sel.appendChild(o);
  }
  sel.value = zoom;
  sizeSheet();
}

(function () {
  var host = $('sheet'), pan = null;
  host.addEventListener('wheel', function (e) {
    var svg = host.querySelector('svg');
    if (!svg || e.shiftKey) return;
    e.preventDefault();
    var at = point(svg, e), was = svg.getScreenCTM().a / PX_MM;
    var next = Math.max(0.2, Math.min(12, was * Math.pow(1.0015, -e.deltaY * (e.deltaMode ? 30 : 1))));
    var fit = Math.min((host.clientWidth - 28) / (scene.sheet.width * PX_MM), (host.clientHeight - 28) / (scene.sheet.height * PX_MM));
    if (next <= fit) { zoomTo('fit'); return; }
    zoomTo(next.toFixed(3));
    var m = svg.getScreenCTM();
    host.scrollLeft += m.a * at.x + m.e - e.clientX;
    host.scrollTop += m.d * at.y + m.f - e.clientY;
  }, {passive: false});
  host.addEventListener('pointerdown', function (e) {
    if (e.button !== 1) return;
    e.preventDefault();
    e.stopPropagation();
    pan = {x: e.clientX, y: e.clientY, l: host.scrollLeft, t: host.scrollTop};
    host.setPointerCapture(e.pointerId);
    host.classList.add('panning');
  }, true);
  host.addEventListener('pointermove', function (e) {
    if (!pan) return;
    e.stopPropagation();
    host.scrollLeft = pan.l - (e.clientX - pan.x);
    host.scrollTop = pan.t - (e.clientY - pan.y);
  }, true);
  host.addEventListener('pointerup', function (e) {
    if (!pan) return;
    e.stopPropagation();
    pan = null;
    host.classList.remove('panning');
  }, true);
})();

// ---- New view (Views tab): what a view starts at when it is placed. The pictures are drawn the same way. ----
function newViewPanel() {
  var opts = scene.display_options || {}, v = scene.views;
  var all = {style: (opts.style || []), preset: v.presets || [],
             scale: [['', 'Sheet scale']].concat((v.options || []).map(function (s) { return [s, s]; }))};
  var now = {style: v.new_style || 'visible', preset: v.preset, scale: v.new_scale || ''};
  Object.keys(all).forEach(function (field) {
    var sel = $('new-' + field);
    sel.innerHTML = all[field].map(function (p) { return '<option value="' + esc(p[0]) + '">' + esc(p[1]) + '</option>'; }).join('');
    if (now[field] && !all[field].some(function (p) { return p[0] === now[field]; })) {
      sel.insertAdjacentHTML('beforeend', '<option>' + esc(now[field]) + '</option>');
    }
    sel.value = now[field];
  });
}
['style', 'preset', 'scale'].forEach(function (field) {
  $('new-' + field).addEventListener('change', function () {
    var a = {};
    a[field] = this.value;
    run('set_view_preset', a);
  });
});
