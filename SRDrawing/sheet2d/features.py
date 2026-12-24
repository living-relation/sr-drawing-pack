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

from .units import from_mm, inch_places, mm_places, places_text, primary_decimals, tight, units_of

COUNTERBORE = '⌴'   # ⌴ drawn by sheet2d.symbols
COUNTERSINK = '⌵'   # ⌵ drawn by sheet2d.symbols
DEPTH = '↧'         # ↧
DIA = '⌀'           # ⌀

# ISO 261 coarse pitches (mm), and the nominal sizes a measured major diameter is rounded to.
ISO_COARSE = ((1.6, 0.35), (2, 0.4), (2.5, 0.45), (3, 0.5), (4, 0.7), (5, 0.8), (6, 1.0), (8, 1.25),
              (10, 1.5), (12, 1.75), (14, 2.0), (16, 2.0), (18, 2.5), (20, 2.5), (22, 2.5), (24, 3.0),
              (27, 3.0), (30, 3.5), (36, 4.0))
ISO_FINE = (0.2, 0.25, 0.35, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0)


def num(value_mm, units, decimals=None):
    """A length printed in the drawing's units with the drawing's places, zeros kept (units.shown_units, ADR-281). A plain 'in'
    prints 3; a plain 'mm' at most `decimals` (2) with trailing zeros dropped but never fewer than one (50.0; ADR-158)."""
    v = from_mm(value_mm, units)
    if units_of(units) == 'in':
        d = inch_places(units)
        text = places_text(v, d)
        return text[1:] if text.startswith('0.') else text
    if decimals is None and mm_places(units) is not None:
        return places_text(v, mm_places(units))
    d = 2 if decimals is None else int(decimals)
    text = places_text(v, max(1, d))
    while text.endswith('0') and text[-2] != '.':
        text = text[:-1]
    return text


def iso_thread(major, pitch, internal=True):
    """'M6x1 - 6H' (internal) or 'M6x1 - 6g' (external), ISO 965 / ISO 6410. The size is the nearest ISO
    nominal within 4 %, else the measured size; the pitch the nearest standard one; tolerance class 6H / 6g."""
    nominal = min((row[0] for row in ISO_COARSE), key=lambda d: abs(d - major))
    size = nominal if abs(nominal - major) <= 0.04 * major else round(major, 1)
    if pitch and pitch > 0:
        p = min(ISO_FINE + tuple(r[1] for r in ISO_COARSE), key=lambda q: abs(q - pitch))
    else:
        p = dict(ISO_COARSE).get(size) or 1.0
    return 'M%gx%g - %s' % (size, p, '6H' if internal else '6g')


def _fusion_thread_lines(rec, th, units, lead):
    """A tapped hole as Fusion defines it (ADR-172): its own designation and class, the real thread depth, then the
    tap drill with the drilled depth (ADR-034). No drill in Fusion's table: a deeper drilled depth still prints."""
    name, cls = th['designation'], th.get('class') or ''
    text = name + ((' - ' if name.startswith('M') else '-') + cls if cls else '')
    lines = ['%s%s %s' % (lead, text, 'THRU' if th.get('through') else '%s %s' % (DEPTH, num(th['length'], units, 1)))]
    if th.get('far'):
        lines[0] += ' FAR SIDE'
    if rec.get('nodepth'):      # its depth differs round the rim: no number (ADR-286)
        lines = ['%s%s%s' % (lead, text, ' FAR SIDE' if th.get('far') else '')]
        return lines + (['%s%s' % (DIA, num(th['drill'], units))] if th.get('drill') else [])
    deeper = not th.get('through') if rec.get('through') else (rec.get('depth') or 0.0) > th['length'] + 0.05
    if th.get('drill') or deeper:
        depth = 'THRU' if rec.get('through') else '%s %s' % (DEPTH, num(rec.get('depth') or 0.0, units, 1))
        lines.append('%s%s %s' % (DIA, num(th.get('drill') or rec['dia'], units), depth))
    return lines


def hole_note(rec, units='mm', count=1, tol=None, props=None):
    """The lines of a hole callout for one hole record (vieweng.features3d), ISO style. tol is the size tolerance of
    a plain hole, in the drawing's units (ADR-190); a tapped hole's fit is its thread class."""
    lead = '%dX ' % count if count > 1 else ''
    lines = []
    one = None if mm_places(units) is not None else 1       # a drawing's own places, else at most 1 for a depth
    fit = tight(units) if tol else units
    th = rec.get('thread')
    if th and th.get('designation'):
        lines.extend(_fusion_thread_lines(rec, th, units, lead))
    elif th:
        depth = 'THRU' if th.get('through') or rec.get('through') else '%s %s' % (DEPTH, num(th['length'], units, one))
        lines.append(('%s%s %s' % (lead, iso_thread(th['major'], th.get('pitch')), '' if rec.get('nodepth') else depth)).rstrip())
        if not rec.get('through') and not rec.get('nodepth') and rec.get('depth') and rec['depth'] > th['length'] + 0.05:
            lines.append('%s%s %s %s' % (DIA, num(rec['dia'], units), DEPTH, num(rec['depth'], units, one)))
    else:
        depth = 'THRU' if rec.get('through') else '%s %s' % (DEPTH, num(rec.get('depth') or 0.0, units, one))
        size = DIA + num(rec['dia'], units)
        if tol:
            from .annotate import dim_text
            size = dim_text(num(rec['dia'], fit), tol, prefix=DIA, props=props).replace('\n', ' / ')
        lines.append(('%s%s %s' % (lead, size, '' if rec.get('nodepth') else depth)).rstrip())
    for step in rec.get('steps') or []:         # the near side's, then the far side's, each named (DRAWING-RULES 21b)
        if step['kind'] == 'cbore':
            text = '%s %s%s %s %s' % (COUNTERBORE, DIA, num(step['dia'], units), DEPTH, num(step['value'], units, one))
        else:
            text = '%s %s%s X %g\u00b0' % (COUNTERSINK, DIA, num(step['dia'], units, one), step['value'])
        lines.append(text + (' FAR SIDE' if step.get('far') else ''))
    # a callout saved before ADR-280 holds one step of each kind
    if rec.get('cbore'):
        lines.append('%s %s%s %s %s' % (COUNTERBORE, DIA, num(rec['cbore'][0], units), DEPTH,
                                         num(rec['cbore'][1], units, one)))
    if rec.get('fcbore'):
        lines.append('%s %s%s %s %s FAR SIDE' % (COUNTERBORE, DIA, num(rec['fcbore'][0], units), DEPTH,
                                                  num(rec['fcbore'][1], units, one)))
    if rec.get('csk'):
        lines.append('%s %s%s X %g°' % (COUNTERSINK, DIA, num(rec['csk'][0], units, one), round(rec['csk'][1])))
    return lines


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _seen_from(rec, toward):
    """The hole as a viewer on that side reads it: a step cut from the other face, and a part-length thread that starts there,
    marked 'far' (ADR-243, ADR-280). A blind hole is always read from its open end, where its steps are."""
    if rec.get('steps'):
        up = _dot(rec['dir'], toward) > 0
        found = [dict(s, far=True) if rec.get('through') and s['hi'] != up else s for s in rec['steps']]
        found.sort(key=lambda s: bool(s.get('far')))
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


def holes_in_view(features, basis):
    """[{'u', 'v', 'r', 'rmax', 'rec', 'key'}]: the model's holes that look at the viewer in a view with this
    basis (toward, right, up), at their entry centre in the view's model units. key groups holes that print the
    same note. A hole along no axis is also rec 'slanted', with 'mouth', the middle of its near end in model mm."""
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
            rec = dict({k: v for k, v in rec.items() if k != 'rims'}, slanted=True)
        key = tuple(hole_note(rec))     # the printed words: the same cut thread measures a hair different in each hole
        out.append({'u': _dot(c, right), 'v': _dot(c, up), 'r': rec['dia'] / 2.0, 'rmax': rec.get('rmax'),
                    'rec': rec, 'key': key, 'index': i, 'mouth': list(c)})
    # of two blind holes cut toward each other the viewer sees the one on this side: the other one is 'far'
    faces = lambda h: (h['rec'].get('open') or 0) * _dot(h['rec'].get('dir') or (0, 0, 1), toward)
    near = [(h['u'], h['v']) for h in out if faces(h) > 0]
    for h in out:
        if faces(h) < 0 and any(math.dist((h['u'], h['v']), p) < 0.05 for p in near):
            h['far'] = True
    return out


def _flat_ellipse(rim, right, up):
    """(u, v, larger half axis, smaller half axis, angle of the larger one) of a round edge of the model as a view draws it."""
    a, b = (_dot(rim['x'], right), _dot(rim['x'], up)), (_dot(rim['y'], right), _dot(rim['y'], up))
    p, q, m = a[0] ** 2 + b[0] ** 2, a[1] ** 2 + b[1] ** 2, a[0] * a[1] + b[0] * b[1]
    mid, off = (p + q) / 2.0, math.hypot((p - q) / 2.0, m)
    return _dot(rim['c'], right), _dot(rim['c'], up), math.sqrt(mid + off), math.sqrt(max(mid - off, 0.0)), \
        math.atan2(2 * m, p - q) / 2.0


def _drawn_oval(polys, u, v, big, small, rot, tol):
    """The oval as a round of the view (anchors.SnapIndex) when visible curves run all the way round it, else None: a rim in a
    face that is not square to its hole is drawn as short lines."""
    if small < tol:
        return None
    cs, sn, seen = math.cos(rot), math.sin(rot), set()
    for pts in polys:
        at = [((x - u) * cs + (y - v) * sn, (y - v) * cs - (x - u) * sn) for x, y in pts]
        if any(abs(math.hypot(a / big, b / small) - 1.0) * small > tol for a, b in at):
            continue
        turn = [math.atan2(b / small, a / big) for a, b in at]
        for a, b in zip(turn, turn[1:]):
            step = (b - a + math.pi) % (2 * math.pi) - math.pi
            if abs(step) < math.pi / 4:
                seen.update(int((a + step * k / 8.0) % (2 * math.pi) / (math.pi / 18)) % 36 for k in range(9))
    if len(seen) < 36:
        return None
    return {'kind': 'ellipse', 'c': (u, v), 'r': big, 'rx': big, 'ry': small, 'rot': rot, 'style': 'vis'}


def slanted_in_view(features, basis, geom):
    """The model's holes along no X, Y or Z axis whose mouth this view draws whole, as an ellipse in visible lines (geom: the view's
    lines), in the shape of `holes_in_view`; 'hit' is the drawn ellipse, 'face' how squarely the view looks at
    the hole (1: straight down it), 'index' its place in the model's list (ADR-285)."""
    if not features or not basis:
        return []
    toward, right, up = basis
    from .anchors import snap_index
    polys = [line['pts'] for line in geom.get('lines') or [] if line.get('pts') and len(line['pts']) > 2 and (line.get('style') or 'vis') == 'vis']
    drawn = [r for r in snap_index(geom).rounds if r['kind'] in ('ellipse', 'circle') and (r.get('style') or 'vis') == 'vis']
    out = []
    for i, rec in enumerate(features.get('holes') or []):
        if not rec.get('rims'):
            continue
        face = _dot(rec['dir'], toward)
        rim = rec['rims'][1 if face > 0 else 0]
        if rim is None or not 0.05 < abs(face) < 1 - 1e-3:
            continue
        u, v, big, small, rot = _flat_ellipse(rim, right, up)
        tol = max(0.02, 0.01 * big)
        hit = next((r for r in drawn if math.hypot(r['c'][0] - u, r['c'][1] - v) < tol and abs(r['r'] - big) < tol
                    and abs(min(r.get('rx', r['r']), r.get('ry', r['r'])) - small) < tol), None) or _drawn_oval(polys, u, v, big, small, rot, tol)
        if hit is None:
            continue
        seen = _seen_from(rec, toward)
        seen = {k: val for k, val in seen.items() if k != 'rims'}
        out.append({'u': hit['c'][0], 'v': hit['c'][1], 'r': hit['r'], 'rmax': hit['r'], 'rec': dict(seen, slanted=True),
                    'key': tuple(hole_note(seen)), 'hit': hit, 'face': abs(face), 'index': i})
    return out


def flat_sized(rec):
    """True for a slanted hole the flat pattern of a sheet metal part sizes, where it is round: plain and square through a flange
    (handbuilt-cad rules 21c, 81)."""
    return bool(rec.get('through') and rec.get('square') and not rec.get('steps') and not rec.get('thread'))


def view_holes(features, basis, geom):
    """Every hole a callout can point at in a view: the ones it looks straight into and the slanted ones."""
    return [h for h in holes_in_view(features, basis) if not h.get('far')] + slanted_in_view(features, basis, geom)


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
        return {'leg': leg1, 'angle': 45.0, 'text': 'C%s' % num(leg1, units)}
    return {'leg': leg1, 'angle': angle, 'text': '%s X %g°' % (num(leg1, units), round(angle, 1))}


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
    full dimensions under the general tolerance. An assembly is a drawing whose BOM has more than one row."""
    return ({'kind': 'ref'}, 1) if len(doc.bom) > 1 else (None, None)


def primary_text(value_mm, units, decimals=None, tol=None):
    """The primary value as dim_text expects it: a number in the drawing's units with its decimals."""
    v = from_mm(value_mm, units)
    return v, primary_decimals(v, units, decimals, tol)
