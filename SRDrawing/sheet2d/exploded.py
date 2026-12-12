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
        'moves': {solid index: [dx, dy, dz]},   # mm, model axes, where each part ends up
        'shown': [solid index, ...] or None,    # a subassembly's own view shows only its parts
        'lines': {'simple': [[[x, y, z], ...], ...], 'all': [...]},   # smart explode lines, model mm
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
    lines = variant.get('lines') or {}
    return {
        'variant': variant['id'],
        'label': _clean_label(variant.get('label') or 'Exploded'),
        'planner': planner_version,
        'model': model_key,
        'step': step_sha,
        'moves': {str(i): [round(c, 4) for c in d] for i, d in sorted(moves_of(variant.get('paths') or []).items())},
        'shown': shown_of(variant.get('partIds')),
        'lines': {mode: [[[round(float(c), 4) for c in p] for p in line] for line in lines.get(mode) or []]
                  for mode in ('simple', 'all')},
    }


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
    body = json.dumps({'m': ex.get('moves') or {}, 's': ex.get('shown'), 'l': ex.get('lines') or {},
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


def project_exploded(step, doc, el, workers=None):
    """Draw the exploded view from the model and keep its lines under the view's geometry key. Returns the key.
    ValueError when the view has no plan, or its plan was made for another model (the editor plans it again)."""
    from .engines import display_of, small_part_pct
    from .project import basis_of
    from .viewsheet import mark_view_stale, register_view_geometry, view_geometry
    from vieweng.xq import render_exploded
    ex = el.get('explode') or {}
    if ex.get('moves') is None:
        raise ValueError('%s: the exploded view has no plan yet' % (el.get('id') or 'view'))
    if not planned_for(el, step_sha(step)):
        raise ValueError('%s: the exploded view was planned for another version of the model' % el.get('id'))
    key = el.get('geom') or 'exploded:%s' % el['id']
    el['geom'] = key
    mark_view_stale(key, 'exploded view redraw')
    style, quality, tangent = display_of(el)
    name = view_name_of(el)
    moves = {int(i): tuple(d) for i, d in (ex.get('moves') or {}).items()}
    view, _timing = render_exploded(step, name, moves, shown=ex.get('shown'),
                                    small_pct=small_part_pct(doc.properties.get('small_part_pct')),
                                    style=style, tangent=tangent, quality=quality, workers=workers)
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
