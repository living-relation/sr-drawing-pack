"""Feature recognition for the smart dimension tool, and ISO notes (ADR-135, Daniel 2026-12-12).

What a pick on a view is, and which note it gets:
- a circle that is a hole of the model (vieweng.features3d, seen down its axis): a hole callout, ISO 129-1 /
  ISO 15786 style: count, diameter or thread, THRU or depth, counterbore, countersink;
      4X ⌀6.6 THRU / ⌴ ⌀11 ↧ 6.4          M6x1 - 6H ↧ 12 / ⌀5 ↧ 14          ⌀6.6 THRU / ⌵ ⌀12.4 X 90°
- any other circle (a boss, a pin, a hole with no model at hand): a diameter, ⌀12;
- an arc: a radius, R3 (a fillet when it runs smoothly into the lines at both its ends);
- a short straight line cutting a square corner: a chamfer, C1 for 45°, else 1 X 30°;
- any other straight line: its length; two picks: the distance between them (centres for circles).
The counterbore and countersink symbols are drawn as lines (sheet2d.symbols): the font has no glyph for them.

Plain Python.
"""
import math

from .units import at_hole, degrees_text, from_mm, inch_places, mm_places, places_text, primary_decimals, units_of

COUNTERBORE = '⌴'   # ⌴ drawn by sheet2d.symbols
COUNTERSINK = '⌵'   # ⌵ drawn by sheet2d.symbols
DEPTH = '↧'         # ↧
DIA = '⌀'           # ⌀
SAME = 0.01         # model mm: two steps this alike print the same

# ISO 261 coarse pitches (mm), and the nominal sizes a measured major diameter is rounded to.


def num(value_mm, units, decimals=None, kind=None, where=None):
    """A length printed in the drawing's units with the decimals the model gives it (ADR-295), else the drawing's places, zeros kept
    (units.shown_units, ADR-281). kind: 'dia', 'depth', 'rad' or 'cham', None for a distance. where: which feature it is (`units.at_hole`).
    decimals: the ones the engineer asked for, which only add (ADR-326). A plain 'in' prints 3; a plain 'mm' at most `decimals` (2) with
    trailing zeros dropped but never fewer than one (50.0; ADR-158)."""
    v, modeled = from_mm(value_mm, units), getattr(units, 'least', None) is not None
    if units_of(units) == 'in':
        text = places_text(v, primary_decimals(value_mm, units, decimals, kind, where) if modeled else inch_places(units))
        return text[1:] if text.startswith('0.') else text
    if modeled:
        return places_text(v, primary_decimals(value_mm, units, decimals, kind, where))
    if decimals is None and mm_places(units) is not None:
        return places_text(v, mm_places(units))
    d = 2 if decimals is None else int(decimals)
    text = places_text(v, max(1, d))
    while text.endswith('0') and text[-2] != '.':
        text = text[:-1]
    return text


def cut_thread(th, units):
    """A cut thread the model gives no name or class for: what it measures, never a guessed standard size, pitch or class
    (ADR-295). 'THREAD \u23006.0 X 1 PITCH'; in inches 'THREAD \u2300.25, 20 TPI'."""
    major = round(th['major'], 1) if units_of(units) == 'mm' else th['major']
    text, pitch = 'THREAD %s%s' % (DIA, places_text(from_mm(major, units), 1 if units_of(units) == 'mm' else 2).lstrip('0')), th.get('pitch')
    if not pitch or pitch <= 0:
        return text
    return text + (', %g TPI' % round(25.4 / pitch, 1) if units_of(units) == 'in' else ' X %g PITCH' % round(pitch, 2))


def hole_note(rec, units='mm', count=1, own=None, props=None, parts=None):
    """The lines of a hole callout for one hole record (vieweng.features3d), ISO style. own: the callout, or the `own` entry, with
    the tolerances the engineer typed on its numbers (ownsize, ADR-295). parts: a list that gets (id, name, is an angle) of
    every number printed."""
    from .ownsize import angled, phrased, sized
    lead = '%dX ' % count if count > 1 else ''
    lines, seen = [], [] if parts is None else parts
    one = None if getattr(units, 'least', None) is not None or mm_places(units) is not None else 1       # a drawing's own places, else at most 1 for a depth

    def size(part, name, value, prefix='', decimals=None, kind=None):
        seen.append((part, name, False))
        return sized(own, part, value, units, props, prefix, decimals, kind, at_hole(rec.get('center')) if kind in ('dia', 'depth') else None)

    def deep(part, name, value, through):
        if rec.get('nodepth') and not through:      # it differs round the rim: no number (ADR-305)
            return ''
        return 'THRU' if through else '%s %s' % (DEPTH, size(part, name, value or 0.0, decimals=one, kind='depth'))
    th = rec.get('thread')
    if th:
        seen.append(('thread', 'Thread', False, False))
        name = th.get('designation')
        if name:        # as Fusion defines it (ADR-172): its own designation and class
            text = name + ((' - ' if name.startswith('M') else '-') + th['class'] if th.get('class') else '') + ('-LH' if th.get('left') else '')
        else:
            text = cut_thread(th, units)
        through = th.get('through') or not name and rec.get('through')
        lines.append(' '.join(t for t in (lead + phrased(own, 'thread', text), deep('thread_depth', 'Thread depth', th.get('length'), through),
                                          'FAR SIDE' if name and th.get('far') else '') if t))
        # a bore deeper than its thread: its own size and depth as modeled, never a drill from a table (ADR-295). Fusion works a tapped
        # bore out from the thread (M6x1: 5.035), so nobody typed it and it prints with the normal places
        deeper = not through if rec.get('through') else (rec.get('depth') or 0.0) > (th.get('length') or 0.0) + 0.05
        if deeper and (name or not rec.get('through')):
            lines.append(('%s %s' % (size('drill', 'Bore', rec['dia'], DIA, kind='tapped' if name else 'dia'),
                                     deep('depth', 'Bore depth', rec.get('depth'), rec.get('through')))).rstrip())
    else:
        lines.append(('%s%s %s' % (lead, size('size', 'Hole', rec['dia'], DIA, kind='dia'),
                                   deep('depth', 'Depth', rec.get('depth'), rec.get('through')))).rstrip())

    def end(far, both):
        return ' BOTH SIDES' if both else ' FAR SIDE' if far else ''

    def cbore(part, dia, value, far, both=False):
        name = 'Counterbore' + (' (far side)' if far else '')
        lines.append('%s %s %s%s' % (COUNTERBORE, size(part, name, dia, DIA, kind='dia'), deep(part + '_depth', name + ' depth', value, False), end(far, both)))

    def csk(part, dia, angle, far, both=False):
        name = 'Countersink' + (' (far side)' if far else '')
        text = '%s %s X ' % (COUNTERSINK, size(part, name, dia, DIA, one, 'dia'))
        seen.append((part + '_angle', name + ' angle', True))
        lines.append(text + angled(own, part + '_angle', angle) + end(far, both))
    for i, step in enumerate(rec.get('steps') or []):       # the near side's, then the far side's, each named (DRAWING-RULES 21b)
        (cbore if step['kind'] == 'cbore' else csk)('%s%d' % (step['kind'], i), step['dia'], step['value'], step.get('far'), step.get('both'))
    # a callout saved before ADR-280 holds one step of each kind
    for part, make, far in (('cbore', cbore, False), ('fcbore', cbore, True), ('csk', csk, False)):
        if rec.get(part):
            make(part, rec[part][0], rec[part][1] if make is cbore else round(rec[part][1]), far)
    if rec.get('both'):         # an equal hole faces it on the other side (DRAWING-RULES 21d)
        lines = lines + ['BOTH SIDES'] if len(lines) > 1 else [lines[0] + ' BOTH SIDES']
    return lines


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _seen_from(rec, toward):
    """The hole as a viewer on that side reads it: a step cut from the other face, and a part-length thread that starts there,
    marked 'far' (ADR-243, ADR-280); the same step on both faces is one, marked 'both' (ADR-309). A blind hole is always read from its open
    end, where its steps are."""
    if rec.get('steps'):
        up = _dot(rec['dir'], toward) > 0
        found = [dict(s, far=True) if rec.get('through') and s['hi'] != up else s for s in rec['steps']]
        found.sort(key=lambda s: bool(s.get('far')))
        same = lambda s, o: s['kind'] == o['kind'] and abs(s['dia'] - o['dia']) < SAME and abs(s['value'] - o['value']) < SAME
        near, far = ([s for s in found if bool(s.get('far')) == side] for side in (False, True))
        found = [dict(s, both=True) if any(same(s, o) for o in far) else s for s in near] + [o for o in far if not any(same(s, o) for s in near)]
        rec = dict(rec, steps=[{k: v for k, v in s.items() if k != 'hi'} for s in found],
                   rmax=max([rec['dia'] / 2.0] + [s['dia'] / 2.0 for s in found if not s.get('far')]))
    th = rec.get('thread') or {}
    if 'out' not in th:
        return rec
    seen = {k: v for k, v in th.items() if k != 'out'}
    if _dot(th['out'], toward) < 0:
        seen['far'] = True
    return dict(rec, thread=seen)


def rims(rec):
    """The radii of the circles a hole shows to its viewer: its bore, the steps cut from that face and its thread."""
    out = [rec['dia'] / 2.0, rec.get('rmax') or 0.0]
    out += [s['dia'] / 2.0 for s in rec.get('steps') or [] if not s.get('far')]
    out += [rec[k][0] / 2.0 for k in ('cbore', 'csk') if rec.get(k)]            # a callout saved before ADR-280
    return out + ([rec['thread']['major'] / 2.0] if rec.get('thread') else [])


def hole_key(rec):
    """What holes of one callout share: the printed words (the same cut thread measures a hair different in each hole) and the
    decimals typed in Fusion for that very hole."""
    return tuple(hole_note(rec)) + tuple(rec.get('typed') or ())


def holes_in_view(features, basis):
    """[{'u', 'v', 'r', 'rmax', 'rec', 'key'}]: the model's holes that look at the viewer in a view with this
    basis (toward, right, up), at their entry centre in the view's model units. key groups holes that print the
    same note. rec 'angled': the hole runs along no axis. mouth: the middle of its near end in model mm; index: its
    place in the model's list. far: a blind hole behind an equal line that opens the other way; twin: the one on the near side is the same,
    so its callout, whose rec says 'both', gives this one too (ADR-309)."""
    if not features or not basis:
        return []
    toward, right, up = basis
    out = []
    for i, rec in enumerate(features.get('holes') or []):
        d = rec.get('dir') or (0, 0, 1)
        if abs(abs(_dot(d, toward)) - 1.0) > 1e-3:
            continue
        rec = _seen_from(rec, toward)
        c = rec['center']
        if rec.get('rims'):
            rim = rec['rims'][1 if _dot(d, toward) > 0 else 0]
            c = rim['c'] if rim else c
            rec = dict({k: v for k, v in rec.items() if k not in ('rims', 'face', 'square')}, angled=True)
        key = hole_key(rec)
        out.append({'u': _dot(c, right), 'v': _dot(c, up), 'r': rec['dia'] / 2.0, 'rmax': rec.get('rmax'),
                    'rec': rec, 'key': key, 'index': i, 'mouth': list(c)})
    # of two blind holes cut toward each other the viewer sees the one on this side: the other one is 'far'
    faces = lambda h: (h['rec'].get('open') or 0) * _dot(h['rec'].get('dir') or (0, 0, 1), toward)
    near = [h for h in out if faces(h) > 0]
    for h in out:
        over = [n for n in near if faces(h) < 0 and math.dist((h['u'], h['v']), (n['u'], n['v'])) < 0.05]
        if over:
            h['far'] = True
            if over[0]['key'] == h['key'] and 'both' not in over[0]['rec']:
                h['twin'], over[0]['rec'] = True, dict(over[0]['rec'], both=True)
    for h in near:
        if h['rec'].get('both'):
            h['key'] = hole_key(h['rec'])
    return out


def view_holes(features, basis):
    """Every hole a callout can point at in a view: the ones it looks straight into, on the viewer's side."""
    return [h for h in holes_in_view(features, basis) if not h.get('far')]


def match_hole(view_holes, u, v, r):
    """The hole whose centre is at (u, v) and whose bore, counterbore, countersink or thread has radius r, with
    how many holes of the view share its note: (hole, count) or (None, 0)."""
    best = None
    for h in view_holes:
        d = math.hypot(h['u'] - u, h['v'] - v)
        radii = [h['r']] if h.get('hit') else rims(h['rec'])
        if d <= max(0.05, 0.02 * h['r']) and any(abs(x - r) <= max(0.05, 0.03 * r) for x in radii):
            if best is None or d < best[0]:
                best = (d, h)
    if best is None:
        return None, 0
    hole = best[1]
    count = sum(1 for h in view_holes if h['key'] == hole['key'])
    return hole, count


def _len(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _unit(a, b):
    L = _len(a, b) or 1.0
    return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)


def _neighbour(idx, p, skip, tol):
    """The other straight edge that ends at point p (not `skip`), as (edge, far end)."""
    best = None
    sa, sb = tuple(skip['a']), tuple(skip['b'])
    for i in idx.near(p[0], p[1], tol, 'e'):
        e = idx.edges[i]
        if e.get('curved'):
            continue
        ea, eb = tuple(e['a']), tuple(e['b'])
        if (_len(ea, sa) <= tol and _len(eb, sb) <= tol) or (_len(ea, sb) <= tol and _len(eb, sa) <= tol):
            continue   # the picked edge itself
        for near_end, far_end in ((e['a'], e['b']), (e['b'], e['a'])):
            d = _len(near_end, p)
            if d <= tol and (best is None or d < best[0]):
                best = (d, e, far_end)
    return (best[1], best[2]) if best else (None, None)


def chamfer(idx, edge, units='mm'):
    """{'leg', 'angle', 'text'} when a straight edge is a chamfer: shorter than the two edges it joins, and those
    two meet at a right angle. 45 degrees prints C<leg> (ISO 129-1), any other angle <leg> X <angle>°."""
    a, b = tuple(edge['a']), tuple(edge['b'])
    L = _len(a, b)
    tol = idx.size * 1e-4 + 1e-6
    n1, f1 = _neighbour(idx, a, edge, tol)
    n2, f2 = _neighbour(idx, b, edge, tol)
    if n1 is None or n2 is None:
        return None
    d1 = _unit(a, f1)
    d2 = _unit(b, f2)
    if abs(d1[0] * d2[0] + d1[1] * d2[1]) > math.sin(math.radians(1.0)):
        return None   # the two edges are not square to each other
    if L >= 0.5 * min(_len(a, f1), _len(b, f2)):
        return None   # a chamfer is small next to what it cuts
    e = _unit(a, b)
    # The legs: how far the chamfer cuts back along each edge (the corner is where the two edge lines meet).
    leg1 = abs(e[0] * d2[0] + e[1] * d2[1]) * L
    leg2 = abs(e[0] * d1[0] + e[1] * d1[1]) * L
    if leg1 < 1e-9 or leg2 < 1e-9:
        return None
    angle = math.degrees(math.atan2(leg2, leg1))
    if abs(angle - 45.0) <= 0.5:
        return {'leg': leg1, 'angle': 45.0, 'text': 'C%s' % num(leg1, units, kind='cham')}
    return {'leg': leg1, 'angle': angle, 'text': '%s X %s°' % (num(leg1, units, kind='cham'), degrees_text(angle))}


def is_fillet(idx, arc):
    """True when an arc runs smoothly (tangent within 3°) into a line at both its ends: a fillet or round."""
    c, r = arc['c'], arc['r']
    tol = idx.size * 1e-4 + 1e-6
    for ang, sign in ((arc['a0'], -1.0), (arc['a1'], 1.0)):
        p = (c[0] + r * math.cos(ang), c[1] + r * math.sin(ang))
        tangent = (-math.sin(ang), math.cos(ang))
        found = False
        for i in idx.near(p[0], p[1], tol, 'e'):
            e = idx.edges[i]
            for near_end, far_end in ((e['a'], e['b']), (e['b'], e['a'])):
                if _len(near_end, p) <= tol:
                    d = _unit(near_end, far_end)
                    if abs(abs(d[0] * tangent[0] + d[1] * tangent[1]) - 1.0) < 1 - math.cos(math.radians(3.0)):
                        found = True
        if not found:
            return False
    return True


def default_tol(doc):
    """handbuilt-cad rule (ADR-006, ADR-121): an assembly drawing's dimensions are reference sizes; a part's are
    full dimensions under the general tolerance. An assembly is a drawing whose BOM has more than one row, or a sub-assembly on it."""
    return ({'kind': 'ref'}, 1) if len(doc.bom) > 1 or any(row.get('sub') for row in doc.bom) else (None, None)
