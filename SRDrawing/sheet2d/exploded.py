"""Exploded views (ADR-123, ADR-108 Phase 3): the model's parts moved apart along the steps sparkCAD's explode
planner gives them, drawn from the model with exact lines (vieweng.xq.render_exploded), with the planner's smart
explode lines and the engineer's own hand-drawn explode lines on top.

The planner runs in the editor (sparkCAD's own code, built unchanged: drawing_editor/static/explode-planner.js). What it gives one
exploded view is kept on the view element, so the view can be drawn again from the STEP with no planner (the
server's re-export at release, ADR-115):

    el['kind'] = 'exploded'
    el['view'] = direction name the view looks from (a standard view or a dir|... name; default trimetric)
    el['explode'] = {
        'variant': 'all' | 'parts' | 'g:<group id>',  'label': caption text,
        'planner': sparkCAD's explode file version, 'model': the planner's model key,
        'step': fingerprint (xq._hash) of the STEP it was planned for,
        'moves': {solid index: [dx, dy, dz]},   # mm, model axes, where each part ends up (sum of its steps)
        'paths': {solid index: [[dx, dy, dz], ...]},   # its steps (model axes; a screw's along its own axis)
        'shown': [solid index, ...] or None,    # a subassembly's own view shows only its parts
        'lines': {'simple': [[[x, y, z], ...], ...], 'all': [...]},   # smart explode lines, model mm
        'holds': [[screw part id, [held part id, ...]], ...],   # the planner's line rule input (ADR-111)
        'blocks': [{'id', 'partIds'}, ...],      # subassemblies that move as one block in this view
        'picks': {solid index: true | false},    # the engineer's own line picks (3D explode window, ADR-129)
        'pick_names': {solid index: part name},  # the name of each picked part, to keep a pick over a model change
        'edited': {solid index: part name},      # solids whose steps the engineer made or changed (ADR-129)
    }
    el['explode_lines'] = 'simple' | 'all' | 'off'   # which smart lines the view shows (default simple)
    el['sketch'] = [{'pts': [[u, v], ...]}, ...]    # hand-drawn explode lines, the view's model (u, v)

Hand lines are kept in the view's own model units, so they stay put when the view redraws, moves or is scaled;
only a change of the view's direction leaves them where they were (the editor warns). Explode lines are thin
chain lines (ISO 128 phantom) and run straight along the model axes, as the planner moves parts (ADR-111).
"""
import hashlib
import json

LINE_MODES = ('simple', 'all', 'off')
DEFAULT_VIEW = 'trimetric'
_PART = 'p'


def solid_index(part_id):
    """Engine solid index of a planner part id: 'p12' -> 12, 'p12.1' (a split piece of solid 12) -> 12."""
    text = str(part_id)
    if not text.startswith(_PART):
        return None
    head = text[1:].split('.', 1)[0]
    return int(head) if head.isdigit() else None


def moves_of(paths):
    """{solid index: (dx, dy, dz)} at full explode from the planner's paths [[part id, [step, ...]], ...]. A solid
    the reader split into pieces moves with its first piece (the piece that keeps the solid's own id)."""
    out = {}
    first = {}
    for pid, steps in paths:
        index = solid_index(pid)
        if index is None:
            continue
        total = [0.0, 0.0, 0.0]
        for s in steps or []:
            for k in range(3):
                total[k] += float(s[k])
        own = str(pid) == '%s%d' % (_PART, index)
        if own or index not in first:
            first[index] = own
            out[index] = tuple(total)
    return out


def paths_of(paths):
    """{solid index: [step, ...]} from the planner's paths, as moves_of picks them (a solid's own piece first)."""
    out = {}
    first = {}
    for pid, steps in paths:
        index = solid_index(pid)
        if index is None:
            continue
        own = str(pid) == '%s%d' % (_PART, index)
        if own or index not in first:
            first[index] = own
            out[index] = [[round(float(c), 4) for c in s] for s in steps or []]
    return out


def _sum(steps):
    total = [0.0, 0.0, 0.0]
    for s in steps:
        for k in range(3):
            total[k] += float(s[k])
    return [round(c, 4) for c in total]


def _round_lines(lines):
    return {mode: [[[round(float(c), 4) for c in p] for p in line] for line in (lines or {}).get(mode) or []]
            for mode in ('simple', 'all')}


def shown_of(part_ids):
    """Solid indexes a variant shows, or None for all."""
    if part_ids is None:
        return None
    return sorted({i for i in (solid_index(p) for p in part_ids) if i is not None})


def _clean_label(text):
    """A caption from a planner label: Fusion's instance number (':1') is not part of the name."""
    import re
    return re.sub(r'\s*:\d+$', '', str(text)).strip() or 'Exploded'


def element_explode(variant, planner_version, model_key, step_sha):
    """The 'explode' record of a view element for one of the planner's variants (tools/explode_bundle/drawing.ts
    DrawingVariant)."""
    paths = paths_of(variant.get('paths') or [])
    return {
        'variant': variant['id'],
        'label': _clean_label(variant.get('label') or 'Exploded'),
        'planner': planner_version,
        'model': model_key,
        'step': step_sha,
        'moves': {str(i): _sum(st) for i, st in sorted(paths.items())},
        'paths': {str(i): st for i, st in sorted(paths.items())},
        'shown': shown_of(variant.get('partIds')),
        'lines': _round_lines(variant.get('lines')),
        'holds': [[str(h[0]), [str(x) for x in h[1]]] for h in variant.get('holds') or []],
        'blocks': [{'id': str(b['id']), 'partIds': [str(x) for x in b.get('partIds') or []]}
                   for b in variant.get('blocks') or []],
        'picks': {},
        'pick_names': {},
        'edited': {},
        'hidden': [],
        'hidden_names': {},
    }


def _step(value):
    """One explode step: three finite numbers (mm), else ValueError. A drag in the 3D explode window adds a step
    along one model axis (ADR-111); a screw's planned steps run along the screw's own axis, which may be tilted
    (ADR-108), so a step's direction is not checked here."""
    import math
    try:
        v = [float(c) for c in value]
    except (TypeError, ValueError):
        raise ValueError('a step is three numbers (mm)')
    if len(v) != 3 or not all(math.isfinite(c) and abs(c) < 1e6 for c in v):
        raise ValueError('a step is three numbers (mm)')
    return [round(c, 4) for c in v]


def set_steps(ex, paths, picks=None, edited=None, lines=None, pick_names=None, hidden=None, hidden_names=None):
    """The 3D explode window's result (ADR-129) on a view's 'explode' record, in place: every solid's steps, the
    engineer's line picks, which solids are hand-edited (with their names), the parts the engineer hid (X4a,
    ADR-131; None keeps the record's own) and the smart lines for those steps. Raises ValueError on anything else."""
    if not isinstance(paths, dict):
        raise ValueError('paths: {solid index: [step, ...]}')
    ex.pop('turns', None)       # parts never turn in an exploded view (ADR-147)
    shown = ex.get('shown')
    keep = None if shown is None else {int(i) for i in shown}
    out = {}
    for key, steps in paths.items():
        index = int(key)
        if index < 0 or (keep is not None and index not in keep):
            raise ValueError('solid %s is not in this exploded view' % key)
        if not isinstance(steps, list) or len(steps) > 200:
            raise ValueError('solid %s: steps must be a list (at most 200)' % key)
        st = [s for s in (_step(v) for v in steps) if any(abs(c) > 1e-6 for c in s)]
        if st:
            out[index] = st
    ex['paths'] = {str(i): st for i, st in sorted(out.items())}
    ex['moves'] = {str(i): _sum(st) for i, st in sorted(out.items())}
    ex['picks'] = {str(int(k)): bool(v) for k, v in sorted((picks or {}).items(), key=lambda kv: int(kv[0]))}
    names = pick_names or {}
    ex['pick_names'] = {k: str(names.get(k, names.get(int(k), ''))) for k in ex['picks']}
    ex['edited'] = {str(int(k)): str(v) for k, v in sorted((edited or {}).items(), key=lambda kv: int(kv[0]))}
    if hidden is not None:
        if not isinstance(hidden, list) or len(hidden) > 100000:
            raise ValueError('hidden: a list of solid indexes')
        gone = sorted({int(i) for i in hidden})
        if any(i < 0 or (keep is not None and i not in keep) for i in gone):
            raise ValueError('a hidden part is not in this exploded view')
        hn = hidden_names or {}
        ex['hidden'] = gone
        ex['hidden_names'] = {str(i): str(hn.get(str(i), hn.get(i, ''))) for i in gone}
    if lines is not None:
        ex['lines'] = _round_lines(lines)
        ex.pop('lines_stale', None)
    return ex


def hide_solids(ex, hide, boxes, slack=1.0):
    """Leave solids out of a planned view, in place: `hide` {solid index: name}; `boxes` [(low, high)] of every solid where
    it is built. Of the smart lines, those that start or end on a part still shown and stay within what is shown are kept."""
    ex['hidden'] = sorted(int(i) for i in hide)
    ex['hidden_names'] = {str(i): str(n) for i, n in hide.items()}
    shown = []
    for i in drawn_of(ex, len(boxes)) or []:
        move = ex['moves'].get(str(i)) or (0.0, 0.0, 0.0)
        shown.append(tuple([c + m + side for c, m in zip(box, move)] for box, side in zip(boxes[i], (-slack, slack))))
    if not shown:
        return
    room = [min(b[0][k] for b in shown) for k in range(3)], [max(b[1][k] for b in shown) for k in range(3)]

    def inside(p, box):
        return all(lo <= c <= hi for lo, c, hi in zip(box[0], p, box[1]))
    for mode, lines in ex['lines'].items():
        ex['lines'][mode] = [line for line in lines if all(inside(p, room) for p in line)
                             and any(inside(p, box) for box in shown for p in (line[0], line[-1]))]


def carry_edits(old, new, names):
    """After a model change: the new plan `new` (an 'explode' record) keeps the engineer's hand-edited steps and
    line picks of `old`, matched to the new model's solids by part name (`names`: the new copy's solid names, in
    solid order; the k-th solid of a name matches the k-th of that name). Returns the names of edited parts that are
    gone from the model (to be checked by the engineer). Parts the engineer never edited take the new plan's steps.
    The smart lines are left as planned; the editor works them out again for the kept steps."""
    edited = old.get('edited') or {}
    old_names = old.get('pick_names') or {}
    old_hidden = old.get('hidden_names') or {}
    if not edited and not old_names and not old_hidden:
        return []
    free = {}
    for i, n in enumerate(names or []):
        free.setdefault(_clean_label(n or 'Part %d' % (i + 1)), []).append(i)
    shown = new.get('shown')
    keep = None if shown is None else {int(i) for i in shown}
    old_paths = old.get('paths') or {}
    old_picks = old.get('picks') or {}
    gone = []
    paths = dict(new.get('paths') or {})
    picks = dict(new.get('picks') or {})
    kept = {}
    for key, name in sorted(edited.items(), key=lambda kv: int(kv[0])):
        slot = free.get(_clean_label(name)) or []
        if not slot:
            gone.append(str(name))
            continue
        index = slot.pop(0)
        if keep is not None and index not in keep:
            gone.append(str(name))
            continue
        if old_paths.get(key):
            paths[str(index)] = old_paths[key]
        else:
            paths.pop(str(index), None)
        if key in old_picks:
            picks[str(index)] = old_picks[key]
        kept[str(index)] = str(name)
    pick_names = {k: kept.get(k, '') for k in picks}
    for key, name in sorted(old_names.items(), key=lambda kv: int(kv[0])):
        if key in edited or key not in old_picks:
            continue
        slot = free.get(_clean_label(name)) or []
        if slot:
            index = slot.pop(0)
            picks[str(index)] = old_picks[key]
            pick_names[str(index)] = str(name)
    hidden, hidden_names = [], {}
    by_name = {}
    for i, n in enumerate(names or []):
        if keep is None or i in keep:
            by_name.setdefault(_clean_label(n or 'Part %d' % (i + 1)), []).append(i)
    for key, name in sorted(old_hidden.items(), key=lambda kv: int(kv[0])):
        slot = by_name.get(_clean_label(name)) or []
        if slot:
            index = slot.pop(0)
            hidden.append(index)
            hidden_names[str(index)] = str(name)
    set_steps(new, paths, picks, kept, pick_names=pick_names, hidden=hidden, hidden_names=hidden_names)
    new['lines_stale'] = bool(kept or picks or hidden)
    return gone


def drawn_of(ex, count):
    """The solids an exploded view draws: its parts (`shown`, None = all `count` solids) less the hidden ones.
    None when every solid is drawn."""
    hidden = {int(i) for i in ex.get('hidden') or []}
    shown = ex.get('shown')
    if not hidden:
        return shown
    base = range(int(count)) if shown is None else shown
    return [int(i) for i in base if int(i) not in hidden]


def view_name_of(el):
    from .project import is_view_name
    name = el.get('view') or DEFAULT_VIEW
    return name if is_view_name(name) else DEFAULT_VIEW


def line_mode(el):
    mode = el.get('explode_lines') or 'simple'
    return mode if mode in LINE_MODES else 'simple'


def explode_signature(doc, el):
    """What the view's lines depend on, as text: the moves, the parts shown, the direction, the display and the
    small-part cutoff. Hand lines and the line mode are drawn on top and are not part of it."""
    from .engines import display_of, small_part_pct
    ex = el.get('explode') or {}
    body = json.dumps({'m': ex.get('moves') or {}, 's': ex.get('shown'), 'h': ex.get('hidden') or [],
                       'l': ex.get('lines') or {},
                       'v': view_name_of(el), 'd': list(display_of(el)), 'step': ex.get('step'),
                       'p': small_part_pct(doc.properties.get('small_part_pct'))}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:24]


_SHA = {}


def step_sha(step):
    """The STEP's fingerprint (vieweng.xq._hash), remembered while the file's size and time stay the same, so the
    editor's checks after each edit do not read a large STEP again."""
    import os
    from vieweng.xq import _hash
    st = os.stat(step)
    key = (os.path.abspath(step), st.st_size, st.st_mtime_ns)
    if key not in _SHA:
        _SHA.clear()
        _SHA[key] = _hash(step)
    return _SHA[key]


def same_model_again(doc, states, was, now):
    """Fusion wrote the same model again (another time in the file, a linked file with a new name): the plans made for STEP
    `was` are as good for STEP `now`, solid for solid, and so are the lines drawn from them. `states`: the drawing's saved
    explode states. In place; True when something moved over (ADR-123)."""
    from .detailview import detail_signature, detail_out_of_date, source_of
    from .viewsheet import view_geometry, view_is_right
    views = [el for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'view']
    mine = [el for el in views if el.get('kind') == 'exploded' and (el.get('explode') or {}).get('step') == was]
    ids = {el['id'] for el in mine}
    details = [el for el in views if el.get('kind') == 'detail' and (source_of(doc, el)[1] or {}).get('id') in ids
               and view_geometry(el.get('geom')) is not None and not detail_out_of_date(doc, el)]
    for el in mine:
        geom, before = view_geometry(el.get('geom')), explode_signature(doc, el)
        el['explode']['step'] = now
        after = explode_signature(doc, el)
        if geom is not None and geom.get('explode_sig') in (before, after):     # after: an undo to before the new file
            geom['explode_sig'] = after
            view_is_right(el['geom'])
    for el in details:
        view_geometry(el['geom'])['detail_sig'] = detail_signature(doc, el)
        view_is_right(el['geom'])
    states = [st['explode'] for st in states if (st.get('explode') or {}).get('step') == was]
    for ex in states:
        ex['step'] = now
    return bool(mine or states)


def names_now(ex, names):
    """The names an engineer's edits go by, as the model calls those solids now: a renamed part keeps its edits when the
    model changes next (carry_edits finds them by name)."""
    for field in ('edited', 'pick_names', 'hidden_names'):
        ex[field] = {k: names[int(k)] or v if v and int(k) < len(names) else v for k, v in (ex.get(field) or {}).items()}


def planned_for(el, step_sha):
    """True when the view's plan was made for this STEP (same fingerprint)."""
    ex = el.get('explode') or {}
    return bool(ex.get('moves') is not None and ex.get('step') and ex.get('step') == step_sha)


def exploded_out_of_date(doc, el):
    """True when the view has lines but they were made for another plan, direction or display."""
    from .viewsheet import view_geometry
    if el.get('kind') != 'exploded':
        return False
    geom = view_geometry(el.get('geom'))
    if geom is None:
        return False
    return geom.get('explode_sig') != explode_signature(doc, el)


def _project(lines3d, basis):
    _t, r, u = basis
    out = []
    for line in lines3d or []:
        pts = []
        for p in line:
            q = (p[0] * r[0] + p[1] * r[1] + p[2] * r[2], p[0] * u[0] + p[1] * u[1] + p[2] * u[2])
            if not pts or abs(q[0] - pts[-1][0]) + abs(q[1] - pts[-1][1]) > 1e-9:
                pts.append(q)
        if len(pts) >= 2:
            out.append(pts)
    return out


def exploded_view(step, doc, el, workers=None, window=None):
    """The exploded view's parts drawn from the model (vieweng.xq.render_exploded), without its explode lines and
    not kept anywhere. `window` draws only a detail view's window of it at the detail's scale (ADR-165).
    ValueError when the view has no plan, or its plan was made for another model (the editor plans it again)."""
    from .engines import display_of, small_part_pct
    from vieweng.xq import render_exploded
    ex = el.get('explode') or {}
    if ex.get('moves') is None:
        raise ValueError('%s: the exploded view has no plan yet' % (el.get('id') or 'view'))
    if not planned_for(el, step_sha(step)):
        raise ValueError('%s: the exploded view was planned for another version of the model' % el.get('id'))
    style, quality = display_of(el)
    moves = {int(i): tuple(d) for i, d in (ex.get('moves') or {}).items()}
    drawn = ex.get('shown')
    if ex.get('hidden'):
        from vieweng.xq import _hash, load_shape
        drawn = drawn_of(ex, len(load_shape(step, _hash(step))[3] or []))
    view, _timing = render_exploded(step, view_name_of(el), moves, shown=drawn,
                                    small_pct=small_part_pct(doc.properties.get('small_part_pct')),
                                    style=style, quality=quality, workers=workers, window=window)
    return view


def project_exploded(step, doc, el, workers=None):
    """Draw the exploded view from the model and keep its lines under the view's geometry key. Returns the key.
    ValueError when the view has no plan, or its plan was made for another model (the editor plans it again)."""
    from .project import basis_of
    from .viewsheet import mark_view_stale, register_view_geometry, view_geometry
    ex = el.get('explode') or {}
    if ex.get('moves') is None:
        raise ValueError('%s: the exploded view has no plan yet' % (el.get('id') or 'view'))
    if not planned_for(el, step_sha(step)):
        raise ValueError('%s: the exploded view was planned for another version of the model' % el.get('id'))
    key = el.get('geom') or 'exploded:%s' % el['id']
    el['geom'] = key
    mark_view_stale(key, 'exploded view redraw')
    view = exploded_view(step, doc, el, workers)
    name = view_name_of(el)
    basis = basis_of(name)
    trails = {mode: _project((ex.get('lines') or {}).get(mode), basis) for mode in ('simple', 'all')}
    u0, u1, v0, v1 = view['extent']
    for pts in trails['all'] + trails['simple']:
        for a, b in pts:
            u0, u1, v0, v1 = min(u0, a), max(u1, a), min(v0, b), max(v1, b)
    # Named 'exploded', never the direction's own name, so no projected or palette view takes these lines.
    view = dict(view, name='exploded', extent=(u0, u1, v0, v1), explode_lines=trails)
    register_view_geometry(key, view)
    view_geometry(key)['explode_sig'] = explode_signature(doc, el)
    return key


def trail_lines(el, geom):
    """The explode lines the view draws, as (u, v) polylines in the view's model units: the smart lines of the
    view's line mode, then the hand-drawn lines."""
    out = []
    mode = line_mode(el)
    if mode != 'off':
        out.extend((geom.get('explode_lines') or {}).get(mode) or [])
    for sk in el.get('sketch') or []:
        pts = [tuple(map(float, p)) for p in sk.get('pts') or []]
        if len(pts) >= 2:
            out.append(pts)
    return out


def view_trails(doc, el, geom):
    """The explode lines to draw on a view: an exploded view's own, or for a detail of one (or a detail of that), the
    part of them inside its boundary. They are the source view's, so they follow its line mode and hand lines at once."""
    if el.get('kind') == 'exploded':
        return trail_lines(el, geom)
    if el.get('kind') != 'detail' or not geom.get('clip'):
        return []
    from .detail import clip_lines
    from .detailview import source_of
    from .viewsheet import view_geometry
    _sheet, src = source_of(doc, el)
    sgeom = view_geometry(src.get('geom')) if src and src.get('kind') == 'exploded' else None
    if not sgeom:
        return []
    lines = [{'kind': 'poly', 'style': 'thin', 'pts': pts} for pts in trail_lines(src, sgeom)]
    return [line['pts'] for line in clip_lines(lines, geom['clip'])]


def snap_orthogonal(basis, a, b):
    """Hand line from a to b ((u, v) on the view) bent to run along the nearest projected model axis, so every
    explode line is orthogonal in the model (ADR-111). Returns the new end point."""
    _t, r, u = basis
    du, dv = float(b[0]) - float(a[0]), float(b[1]) - float(a[1])
    best, end = -1.0, tuple(b)
    for axis in range(3):
        au, av = r[axis], u[axis]
        n2 = au * au + av * av
        if n2 < 1e-6:
            continue  # this axis points at the viewer
        k = (du * au + dv * av) / n2
        n = (au * au + av * av) ** 0.5
        score = abs(du * au + dv * av) / n
        if score > best:
            best, end = score, (float(a[0]) + k * au, float(a[1]) + k * av)
    return end


def _frame(doc, el):
    """(to_view, geom): sheet mm on the view's frame -> the view's model (u, v), as draw_view_lines places them."""
    from .annotate import scale_value
    from .model import find_element, resolved_view, sheet_scale
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    if geom is None:
        raise ValueError('%s: draw the exploded view first' % el.get('id'))
    sheet, _el = find_element(doc, el['id'])
    shown = resolved_view(doc, sheet, el)
    s = scale_value(shown.get('scale') or sheet_scale(doc, sheet))
    if not s:
        raise ValueError('%s: the view has no scale' % el.get('id'))
    u0, u1, v0, v1 = geom['extent']
    uc, vc = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    fx = float(shown['x']) + float(shown['w']) / 2.0
    fy = float(shown['y']) + float(shown['h']) / 2.0
    return (lambda p: (uc + (float(p[0]) - fx) / s, vc + (float(p[1]) - fy) / s)), geom


def add_hand_line(doc, el, a, b):
    """Add one hand-drawn explode line from sheet point a to b on the view. It is bent to the nearest model axis
    (ADR-111) and kept in the view's model units. Returns its index."""
    from .project import basis_of
    to_view, geom = _frame(doc, el)
    pa, pb = to_view(a), to_view(b)
    basis = geom.get('basis') or basis_of(view_name_of(el))
    pb = snap_orthogonal(basis, pa, pb)
    if abs(pb[0] - pa[0]) + abs(pb[1] - pa[1]) < 1e-6:
        raise ValueError('the explode line is too short')
    el.setdefault('sketch', []).append({'pts': [[round(pa[0], 4), round(pa[1], 4)], [round(pb[0], 4), round(pb[1], 4)]]})
    return len(el['sketch']) - 1


def lines_to_hand(el):
    """Edit the smart lines by hand: copy the lines the view shows now into hand lines and turn the smart lines
    off, so each can be moved or deleted. Returns how many were copied."""
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    if geom is None:
        raise ValueError('%s: draw the exploded view first' % el.get('id'))
    mode = line_mode(el)
    smart = [] if mode == 'off' else (geom.get('explode_lines') or {}).get(mode) or []
    sketch = el.setdefault('sketch', [])
    for pts in smart:
        sketch.append({'pts': [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in pts]})
    el['explode_lines'] = 'off'
    return len(smart)
