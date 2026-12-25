// Numbered notes and their flags, one list per sheet (ADR-180), and the leader of a balloon, flag or note: a live picture
// while it is dragged and a handle on its tip that puts it on another part or edge.
'use strict';

var selFlag = null;      // the note flag last clicked
var relisting = false;   // the list is being built again
var listed = '';         // what the list shows now

function flagById(id) { return scene.numbered_notes.flags.filter(function (f) { return f.id === id; })[0] || null; }

// ---- the list in the Sheet tab ----
function noteRow(n) {
  var tr = document.createElement('tr'), num = document.createElement('td'), cell = document.createElement('td');
  var box = document.createElement('textarea'), act = document.createElement('td');
  num.textContent = n.number + '.';
  box.rows = Math.min(6, Math.max(1, Math.ceil(n.text.length / 24)));
  box.value = n.text;
  box.spellcheck = true;
  box.disabled = !!n.auto;
  box.setAttribute('aria-label', 'Note ' + n.number);
  if (n.auto) box.title = 'From the model or the drawing settings';
  if (n.isNew) { box.placeholder = 'Add a note'; box.id = 'note-new'; }
  box.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!n.isNew) { $('note-new').focus(); return; }
      var text = box.value.trim();
      box.value = '';                      // ready for the next note while this one is added
      if (text) run('add_note', {text: text});
    }
    if (e.key === 'Escape') { e.stopPropagation(); box.value = n.text; box.blur(); }
  });
  box.addEventListener('change', function () {
    if (relisting) return;           // the browser also says "change" for a box taken off the page
    var text = box.value.trim();
    if (n.isNew) { if (text) run('add_note', {text: text}); }
    else if (text) run('edit_note', {key: n.key, text: text});
    else run('delete_note', {key: n.key});
  });
  cell.appendChild(box);
  if (!n.isNew && !n.auto) {
    [['i-flag', 'Put its flag on a view', function () { flagStart(n); }],
     ['i-trash', 'Delete note and its flags', function () { run('delete_note', {key: n.key}); }]].forEach(function (b) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'mini' + (b[0] === 'i-flag' && noteTool && noteTool.flag && noteTool.flag.key === n.key ? ' on' : '');
      btn.title = b[1];
      btn.setAttribute('aria-label', b[1] + ' (note ' + n.number + ')');
      btn.innerHTML = '<svg class="ic"><use href="#' + b[0] + '"/></svg>';
      btn.addEventListener('click', b[2]);
      act.appendChild(btn);
    });
  }
  [num, cell, act].forEach(function (td) { tr.appendChild(td); });
  return tr;
}

function numberedNotes() {
  var table = $('note-rows'), rows = scene.numbered_notes.rows;
  var shows = JSON.stringify([rows, noteTool && noteTool.flag ? noteTool.flag.key : '']);
  if (shows === listed) return;
  listed = shows;
  var at = document.activeElement, keep = table.contains(at) && at.tagName === 'TEXTAREA' ?     // go on typing in it
    {label: at.id || at.getAttribute('aria-label'), text: at.value, from: at.selectionStart, to: at.selectionEnd} : null;
  relisting = true;
  table.innerHTML = '';
  relisting = false;
  var own = rows.filter(function (n) { return !n.auto; });
  own.forEach(function (n) { table.appendChild(noteRow(n)); });
  table.appendChild(noteRow({isNew: true, number: own.length + 1, text: ''}));
  rows.slice(own.length).forEach(function (n) { table.appendChild(noteRow(n)); });
  if (!keep) return;
  Array.prototype.forEach.call(table.querySelectorAll('textarea'), function (box) {
    if ((box.id || box.getAttribute('aria-label')) !== keep.label || box.disabled) return;
    box.focus();
    box.value = keep.text;
    box.setSelectionRange(keep.from, keep.to);
  });
}

$('num-note').addEventListener('click', function () {
  showTab('sheet');
  $('s-notes').open = true;
  $('note-new').scrollIntoView({block: 'nearest'});
  $('note-new').focus();
});

// ---- placing a flag: the note tool's own two clicks (the thing, then the flag) ----
function flagStart(n) {
  if (noteTool && noteTool.flag && noteTool.flag.key === n.key) { noteStop(); say(''); numberedNotes(); return; }
  noteStart();
  $('note-tool').classList.remove('on');
  noteTool.flag = n;
  numberedNotes();
  say('Flag ' + n.number + ': click the thing it is about. Esc stops.');
}

// Esc ends the tool: the pressed button in the list comes up again.
document.addEventListener('keyup', function (e) { if (e.key === 'Escape' && scene && scene.numbered_notes) numberedNotes(); });

function flagPlace(n, at, tip) {
  run('place_note_flag', {note_key: n.key, x: round4(at.x), y: round4(at.y), ax: round4(tip.x), ay: round4(tip.y)}, function (r) {
    pickOnly('flag', r.id);
    draw();
    flagStart(n);
    say('Flag ' + r.number + ' placed. Click the next thing, or Esc to stop.');
  });
}

// ---- on the sheet ----
function leaderOf(kind, id) {
  // {x, y, r, tip}: where the leader starts and ends, sheet mm.
  if (kind === 'balloon') {
    var b = document.querySelector('#sheet [data-balloon="' + id + '"]');
    if (!b) return null;
    var n = ['x', 'y', 'ax', 'ay'].map(function (k) { return parseFloat(b.getAttribute('data-' + k)); });
    return {x: n[0], y: n[1], r: parseFloat(b.getAttribute('r')) - 1.2, tip: [n[2], n[3]]};
  }
  var el = kind === 'flag' ? flagById(id) : noteById(id), tip = el && (kind === 'flag' ? el.tip : el.leader);
  if (!tip) return null;
  return {x: (el.box[0] + el.box[2]) / 2, y: (el.box[1] + el.box[3]) / 2, box: el.box, tip: tip};
}

function pickedLeader() {
  var kind = balSel ? 'balloon' : selFlag ? 'flag' : selNote ? 'note' : null;
  if (!kind) return null;
  var id = balSel || selFlag || selNote, at = leaderOf(kind, id);
  return at && {kind: kind, id: id, at: at};
}

function notesOverlay(svg) {
  var H = scene.sheet.height, nn = scene.numbered_notes, g = svg.querySelector('#overlay') || svg;
  if (selFlag && !flagById(selFlag)) selFlag = null;
  if (nn.box) {
    var b = nn.box, note = g.querySelector('[data-note]');
    var block = secSvg('rect', {'class': 'notehit', x: b[0] - 1, y: H - b[3] - 1, width: b[2] - b[0] + 2, height: b[3] - b[1] + 2,
                    'data-block': nn.block}, g);
    if (note) note.parentNode.insertBefore(block, note);    // under the free notes: one may stand inside the block
  }
  nn.flags.forEach(function (f) {
    var q = f.box;
    secSvg('rect', {'class': 'notehit' + (f.id === selFlag ? ' sel' : ''), x: q[0] - 0.6, y: H - q[3] - 0.6,
                    width: q[2] - q[0] + 1.2, height: q[3] - q[1] + 1.2, 'data-flag': f.id}, g);
  });
  var p = pickedLeader();
  if (!p || picks.length) return;
  if (p.kind === 'balloon') {
    secSvg('circle', {'class': 'notehit sel', cx: p.at.x, cy: H - p.at.y, r: p.at.r + 0.6, 'pointer-events': 'none'}, svg);
  }
  secSvg('circle', {'class': 'tip', cx: p.at.tip[0], cy: H - p.at.tip[1], r: dotR(5), 'data-tip': p.kind}, svg);
}

// True when the button went down on something this file moves.
function notesDown(svg, e) {
  var tip = e.target.closest('[data-tip]'), flag = e.target.closest('[data-flag]'), block = e.target.closest('[data-block]');
  if (!tip && !flag && !block) { selFlag = null; return false; }
  var start = point(svg, e);
  if (tip) drag = {mode: 'tip', leader: pickedLeader(), snap: null};
  else drag = {mode: 'item', kind: flag ? 'flag' : 'block', id: (flag || block).getAttribute(flag ? 'data-flag' : 'data-block'), el: flag || block};
  drag.start = drag.last = start;
  drag.moved = false;
  svg.setPointerCapture(e.pointerId);
  return true;
}

function leaderGhost(svg, at, tip) {
  var H = scene.sheet.height;
  clearGuides();
  var a = {x: at.x, y: H - at.y}, b = {x: tip[0], y: H - tip[1]}, d = Math.hypot(b.x - a.x, b.y - a.y);
  if (at.r) {
    secSvg('circle', {'class': 'guide lead', cx: a.x, cy: a.y, r: at.r}, svg);
    if (d > at.r) { a.x += (b.x - a.x) / d * at.r; a.y += (b.y - a.y) / d * at.r; }
  } else if (at.box) {
    // from the side of the text or flag that faces the tip
    var w = (at.box[2] - at.box[0]) / 2;
    if (Math.abs(b.x - a.x) > w) a.x += b.x > a.x ? w : -w;
  }
  secSvg('line', {'class': 'guide lead', x1: a.x, y1: a.y, x2: b.x, y2: b.y}, svg);
}

function notesMove(svg, e) {
  if (!drag.moved) return;
  var dx = drag.last.x - drag.start.x, dy = drag.start.y - drag.last.y;
  if (drag.mode === 'item') {
    drag.el.setAttribute('transform', 'translate(' + dx + ' ' + (-dy) + ')');
    drag.el.classList.add('sel');
  }
  var kind = {balloon: 'balloon', note: 'note', item: drag.kind}[drag.mode];
  if (kind && kind !== 'block') {
    var at = leaderOf(kind, drag.id);
    if (at) leaderGhost(svg, {x: at.x + dx, y: at.y + dy, r: at.r, box: at.box}, at.tip);
  }
  if (drag.mode !== 'tip') return;
  var now = sheetPt(svg, e), d = drag;
  if (e.altKey) d.snap = null;
  leaderGhost(svg, d.leader.at, d.snap ? [d.snap.x, d.snap.y] : [now.x, now.y]);
  if (d.asking || d.leader.kind === 'balloon' || e.altKey) return;     // a balloon goes on a part, not on an edge
  d.asking = true;
  sdAsk(now).then(function (r) {
    d.asking = false;
    d.snap = r.hit ? tipOn(r.hit, now) : null;
  }).catch(function () { d.asking = false; });
}

// Where a leader lands on what the pointer found: a corner, the nearest spot on a rim, or the pointer itself on a line.
function tipOn(hit, at) {
  if (hit.kind === 'circle' || hit.kind === 'arc') {
    var d = Math.hypot(at.x - hit.x, at.y - hit.y) || 1;
    return {x: hit.x + (at.x - hit.x) / d * hit.r, y: hit.y + (at.y - hit.y) / d * hit.r};
  }
  return Math.hypot(hit.x - at.x, hit.y - at.y) < 4 ? {x: hit.x, y: hit.y} : null;
}

function viewUnder(at) {
  return scene.frames.filter(function (f) { return at.x >= f.x && at.x <= f.x + f.w && at.y >= f.y && at.y <= f.y + f.h; })
    .sort(function (a, b) { return a.w * a.h - b.w * b.h; })[0] || null;
}

// True when the button came up on something this file moves.
function notesUp(svg, e, done) {
  if (done.mode === 'item') {
    clearGuides();
    pickOnly(done.kind === 'flag' ? 'flag' : null, done.id);
    if (done.moved) {
      run('move_items', {ids: [done.id], dx: round4(done.last.x - done.start.x), dy: round4(done.start.y - done.last.y)});
    } else {
      draw();
      showTab('sheet', true);
      $('s-notes').open = true;
    }
    return true;
  }
  if (done.mode !== 'tip') return false;
  clearGuides();
  if (!done.moved) return true;
  var now = sheetPt(svg, e), to = done.snap && !e.altKey ? done.snap : now, p = done.leader;
  var args = {id: p.id, ax: round4(to.x), ay: round4(to.y)};
  if (p.kind === 'flag') run('move_note_flag', args);
  else if (p.kind === 'note') run('move_text_note', args);
  else {
    var f = viewUnder(now);
    if (!f) { draw(); say('Drop the leader on a part.'); return true; }
    run('balloon_part', {id: p.id, view: f.id, x: round4(now.x), y: round4(now.y), bx: p.at.x, by: p.at.y}, function (r) {
      say('Item ' + esc(r.item) + ': ' + esc(r.name));
    });
  }
  return true;
}

document.addEventListener('keydown', function (e) {
  if (!selFlag || x3d || document.querySelector('dialog[open]')) return;
  if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName || '') || e.target.isContentEditable) return;
  if (e.key !== 'Delete' && e.key !== 'Backspace') return;
  e.preventDefault();
  e.stopImmediatePropagation();
  var id = selFlag;
  selFlag = null;
  run('delete_note_flag', {id: id}, function () { say('Flag removed. Undo puts it back.'); });
}, true);
