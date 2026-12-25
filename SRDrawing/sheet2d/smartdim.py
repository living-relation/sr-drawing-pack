"""The editor's smart dimension tool (ADR-135, Daniel X6a 2026-12-12; two picks like SOLIDWORKS, ADR-137,
Daniel 2026-12-13), as engine commands.

Like the SOLIDWORKS Smart Dimension tool: the engineer picks one item, then another, then where the text goes;
the tool works out what kind of dimension or note it is (sheet2d.features):

- one pick on a feature shows that feature's own dimension: a circle is a hole callout when the model says it
  is a hole (thread, counterbore, countersink, depth, count), else a diameter; an arc a radius (fillets too); a
  short line across a square corner a chamfer note. A circle's centre point counts as the circle;
- one pick on a plain edge, corner or point makes nothing: it waits for a second pick (Daniel 2026-12-13). The
  same edge picked twice is its length;
- two picks: two lines that are not parallel make an angle, its side picked by where the text goes; anything
  else the distance between them: a circle counts by its centre (a hole location) unless its end is set to its
  near (min) or far (max) side, two parallel lines by the gap between them, a corner and a line by the square
  distance to the line; horizontal, vertical or aligned by where the text goes, or as `orient` says;
- a view that looks along no model axis (isometric, trimetric, most exploded views) takes no size at all: a size goes
  where its feature is parallel to the screen (handbuilt-cad DRAWING-RULES 49, ADR-302).

Every result is tied to the model (sheet2d.anchors): its value is true size, it follows the view, and it is
found again after a model change. Units come from the drawing (sheet2d.units); a dimension can add an
alternate unit. `smart_preview` draws what a click would place, changing nothing (the editor's live preview).
"""
import math

from . import anchors as A
from . import formedpart
from .features import chamfer, default_tol, is_fillet, match_hole, view_holes
from .model import alloc_id, find_element, sheet_by_id

PICK_MM = 2.0      # how far from a line (paper mm) a click still picks it
_MODEL = {'features': None}


def use_model_features(features):
    """The editor's model holes (vieweng.features3d.model_features), or None without a model."""
    _MODEL['features'] = features


def _features(doc, args):
    from .tapped import with_threads
    feats = args.get('features')
    if feats is None and args.get('step'):
        from vieweng.features3d import model_features
        feats = model_features(args['step'])
    return with_threads(_MODEL['features'] if feats is None else feats, doc.properties)


def _pick(doc, sheet, point, radius_mm, view=None):
    x, y = float(point['x']), float(point['y'])
    # A part's outline often lies on its view's frame: a click just outside the frame still picks it.
    vel = view or A.view_at(doc, sheet, x, y) or A.view_at(doc, sheet, x, y, margin=radius_mm)
    if vel is None:
        return None, None, None
    place = A.view_place(doc, sheet, vel)
    if place is None:
        return vel, None, None
    u, v = A.to_model(place, x, y)
    hit = A.snap(place, u, v, radius_mm / place['s'], prefer=point.get('prefer'))
    if hit is not None and hit['kind'] == 'center':
        # A circle's centre point is the circle (a small hole's rim and centre are both under the pointer).
        hit = A.round_of_center(A.snap_index(place['geom']), hit) or hit
    if hit is not None and point.get('cond') in ('min', 'max') and hit['kind'] in A.ROUND_KINDS:
        hit['cond'] = point['cond']   # SOLIDWORKS arc condition: the near or far side, not the centre
    return vel, place, hit


def cmd_snap_at(doc, args):
    """What a click at (x, y) would pick: the target in sheet mm for the editor to light up, and what the tool
    would make of it. Changes nothing."""
    _i, sheet = sheet_by_id(doc, args.get('sheet') or doc.sheets[0]['id'])
    vel, place, hit = _pick(doc, sheet, args, float(args.get('radius') or PICK_MM))
    if hit is None:
        return {'hit': None, 'view': vel.get('id') if vel else None}
    return {'hit': _describe(doc, place, hit, _features(doc, args)), 'view': vel.get('id')}


def _describe(doc, place, hit, feats=None):
    """The target as the editor draws it (sheet mm) and the feature it was recognised as."""
    out = {'kind': hit['kind']}
    x, y = A.to_sheet(place, hit['u'], hit['v'])
    out['x'], out['y'] = round(float(x), 4), round(float(y), 4)
    if hit.get('r'):
        out['r'] = round(float(hit['r']) * place['s'], 4)
    if hit['kind'] == 'ellipse':
        out['rx'], out['ry'] = round(hit['rx'] * place['s'], 4), round(hit['ry'] * place['s'], 4)
        out['rot'] = hit.get('rot') or 0.0
    if hit['kind'] == 'arc':
        out['a0'], out['a1'] = hit['a0'], hit['a1']
    if hit['kind'] == 'edge':
        a = A.to_sheet(place, *hit['a'])
        b = A.to_sheet(place, *hit['b'])
        out['a'], out['b'] = [round(a[0], 4), round(a[1], 4)], [round(b[0], 4), round(b[1], 4)]
    out['feature'] = _recognise(doc, place, hit, feats)[0]
    out['alone'] = out['feature'] in ALONE   # one pick is enough (its own dimension shows at once)
    return out


# Features whose own dimension shows on the first pick; a plain edge, corner or point waits for a second pick.
ALONE = ('hole', 'diameter', 'radius', 'fillet', 'chamfer')


def _recognise(doc, place, hit, feats=None):
    """(name, detail): 'hole', 'diameter', 'radius', 'fillet', 'chamfer', 'edge', 'point'."""
    kind = hit['kind']
    if kind in ('circle', 'ellipse'):
        basis = A.view_basis(place)
        seen = view_holes(feats, basis)
        rec, count = match_hole(seen, hit['u'], hit['v'], hit['r'])
        if rec is not None:
            return 'hole', (rec, formedpart.alike(doc, seen, rec))
        return ('edge' if kind == 'ellipse' else 'diameter'), None
    if kind == 'arc':
        idx = A.snap_index(place['geom'])
        arc = {'c': (hit['u'], hit['v']), 'r': hit['r'], 'a0': hit['a0'], 'a1': hit['a1']}
        return ('fillet' if is_fillet(idx, arc) else 'radius'), None
    if kind == 'edge':
        if not hit.get('curved'):
            ch = chamfer(A.snap_index(place['geom']), hit, _units(doc))
            if ch:
                return 'chamfer', ch
        return 'edge', None
    return kind, None


def _units(doc):
    from .units import shown_units
    return shown_units(doc.properties)


def _offset_through(orient, p1, p2, at):
    """The dimension's offset (canvas.draw_dimension) that puts its line through the sheet point `at`."""
    (x1, y1), (x2, y2) = p1, p2
    if orient == 'h':
        top, bot = max(y1, y2), min(y1, y2)
        off = at[1] - top if at[1] >= top else at[1] - bot
    elif orient == 'v':
        left, right = min(x1, x2), max(x1, x2)
        off = left - at[0] if at[0] <= left else right - at[0]
    else:
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1.0
        off = (at[0] - x1) * (-dy / L) + (at[1] - y1) * (dx / L)
    if abs(off) < 0.5:
        off = 0.5 if off >= 0 else -0.5
    return round(off, 4)


def _dir_of(a, b):
    """The direction of a to b in degrees, 0 to 180."""
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180.0


def _auto_orient(p1, p2, at):
    (x1, y1), (x2, y2) = p1, p2
    span = max(abs(x2 - x1), abs(y2 - y1))
    if abs(y2 - y1) <= 1e-3 * span:
        return 'h'
    if abs(x2 - x1) <= 1e-3 * span:
        return 'v'
    lo_x, hi_x, lo_y, hi_y = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    out_x = at[0] < lo_x or at[0] > hi_x
    out_y = at[1] < lo_y or at[1] > hi_y
    if out_y and not out_x:
        return 'h'
    if out_x and not out_y:
        return 'v'
    return 'aligned'


def _as_point(hit):
    """A pick used as one end of a distance: a circle by its centre (or its min / max side, cond)."""
    a = dict(hit)
    if a['kind'] in A.ROUND_KINDS:
        a['rim'] = False
    return a


def _same_edge(h1, h2):
    if h1['kind'] != 'edge' or h2['kind'] != 'edge':
        return False
    a1, b1, a2, b2 = h1['a'], h1['b'], h2['a'], h2['b']
    close = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1]) < 1e-6   # noqa: E731
    return (close(a1, a2) and close(b1, b2)) or (close(a1, b2) and close(b1, a2))


def _parallel(h1, h2, tol_deg=1.0):
    d1 = A._dir_deg(h1['b'][0] - h1['a'][0], h1['b'][1] - h1['a'][1])
    d2 = A._dir_deg(h2['b'][0] - h2['a'][0], h2['b'][1] - h2['a'][1])
    return min(abs(d1 - d2), 180.0 - abs(d1 - d2)) <= tol_deg


def _foot(p, edge):
    (ax, ay), (bx, by) = edge['a'], edge['b']
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy or 1.0
    t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2
    return (ax + t * dx, ay + t * dy), t


def _vertex(u, v, ref):
    """An anchor at a point of an edge (an edge end, or a foot on it): kept as a point on that edge."""
    out = {'u': round(u, 5), 'v': round(v, 5), 'kind': 'edge', 'a': list(ref['a']), 'b': list(ref['b'])}
    (ax, ay), (bx, by) = ref['a'], ref['b']
    L2 = (bx - ax) ** 2 + (by - ay) ** 2 or 1.0
    out['t'] = round(((u - ax) * (bx - ax) + (v - ay) * (by - ay)) / L2, 5)
    return out


def _corner(idx, u, v):
    """An anchor at an edge end: the corner there when there is one (found again by its shape)."""
    hit = idx.nearest_point(u, v, idx.size * 1e-4 + 1e-6, kinds=('vertex',))
    if hit:
        return {'u': round(hit[0], 5), 'v': round(hit[1], 5), 'kind': 'vertex',
                'dirs': idx.corner_dirs(hit[0], hit[1], idx.size * 1e-4 + 1e-6)}
    return None


def _distance_ends(idx, h1, h2):
    """(anchor 1, anchor 2, forced orient or None) for a distance between two picks."""
    k1, k2 = h1['kind'], h2['kind']
    if k1 == 'edge' and k2 == 'edge':
        d1 = A._dir_deg(h1['b'][0] - h1['a'][0], h1['b'][1] - h1['a'][1])
        if _parallel(h1, h2):
            # Two parallel lines: the gap between them, square to both.
            p = (h1['u'], h1['v'])
            f, _t = _foot(p, h2)
            orient = 'v' if d1 < 1.0 or d1 > 179.0 else ('h' if abs(d1 - 90.0) < 1.0 else 'aligned')
            return _vertex(p[0], p[1], h1), _vertex(f[0], f[1], h2), orient
    if k1 == 'edge' and k2 != 'edge':
        a2, a1, orient = _distance_ends(idx, h2, h1)
        return a1, a2, orient
    if k2 == 'edge' and k1 != 'edge':
        p = (h1['u'], h1['v'])
        f, _t = _foot(p, h2)
        d2 = A._dir_deg(h2['b'][0] - h2['a'][0], h2['b'][1] - h2['a'][1])
        orient = 'v' if d2 < 1.0 or d2 > 179.0 else ('h' if abs(d2 - 90.0) < 1.0 else 'aligned')
        return _as_point(h1), _vertex(f[0], f[1], h2), orient
    return _as_point(h1), _as_point(h2), None


def cmd_smart_dimension(doc, args):
    """Make the dimension or note for one or two picks (sheet mm) and the text spot `at`."""
    _i, sheet = sheet_by_id(doc, args.get('sheet') or doc.sheets[0]['id'])
    picks = list(args.get('picks') or [])
    if not 1 <= len(picks) <= 2:
        raise ValueError('pick one or two things on a view')
    at = args.get('at') or picks[-1]
    at = (float(at['x']), float(at['y']))
    radius = float(args.get('radius') or PICK_MM)
    feats = _features(doc, args)
    vel, place, h1 = _pick(doc, sheet, picks[0], radius)
    if vel is None:
        raise ValueError('click on a view to dimension it')
    if place is None:
        raise ValueError('%s has no lines yet: draw it from the model first' % (vel.get('label') or vel['id']))
    if A.is_pictorial(place):
        raise ValueError(A.NO_SIZE)
    if h1 is None:
        raise ValueError('nothing to dimension there: click on a line, corner, circle or arc')
    h2 = None
    if len(picks) == 2:
        vel2, _p2, h2 = _pick(doc, sheet, picks[1], radius, view=vel)
        if h2 is None:
            raise ValueError('the second pick is not on a line of the same view')
    tol, decimals = default_tol(doc)
    if 'tol' in args:
        from .annotate import normalize_tol
        tol = normalize_tol(args['tol'])
    if args.get('decimals') is not None:
        decimals = int(args['decimals'])
    measure = args.get('measure') or 'auto'
    idx = A.snap_index(place['geom'])
    base = {'id': args.get('id') or alloc_id(doc, 'dim'), 'view': vel['id']}
    for key in ('alt_units', 'alt_decimals'):
        if args.get(key) not in (None, ''):
            base[key] = args[key]
    if h2 is None:
        if h1['kind'] in A.ROUND_KINDS:
            formedpart.refuse(doc, place, h1)
        if h1['kind'] == 'ellipse':
            raise ValueError(A.AT_AN_ANGLE)
        what, detail = _recognise(doc, place, h1, feats)
        if measure in ('diameter', 'radius') and h1['kind'] in A.ROUND_KINDS:
            what = measure
        if what == 'hole' and measure in ('auto', 'note'):
            return _hole_callout(doc, sheet, place, vel, h1, detail, at, args)
        if what in ('diameter', 'radius', 'fillet', 'hole'):
            m = 'radius' if what in ('radius', 'fillet') else 'diameter'
            if m == 'diameter' and h1['kind'] == 'arc' and measure != 'diameter':
                m = 'radius'
            anchor = dict(h1, rim=False)
            el = dict(base, type='dim', measure=m, anchors={'p1': anchor}, tx=round(at[0], 4), ty=round(at[1], 4),
                      x1=0.0, y1=0.0, x2=0.0, y2=0.0, tol=tol, decimals=decimals)
            if what == 'fillet':
                el['fillet'] = True
            return _finish(doc, sheet, el, place)
        if what == 'chamfer':
            el = dict(base, type='dim', measure='chamfer', leg=round(detail['leg'], 5),
                      angle=round(detail['angle'], 3), anchors={'p1': dict(h1)}, tx=round(at[0], 4),
                      ty=round(at[1], 4), x1=0.0, y1=0.0, x2=0.0, y2=0.0)
            return _finish(doc, sheet, el, place)
        # Daniel 2026-12-13: a plain edge, corner or point alone makes nothing; it waits for a second pick.
        raise ValueError('pick a second item to measure from this %s (the same edge again for its length)'
                         % {'edge': 'edge', 'vertex': 'corner'}.get(h1['kind'], 'point'))
    elif _same_edge(h1, h2) and not h1.get('curved'):
        a1, a2, forced = _edge_length(idx, h1)
    elif h1['kind'] == 'edge' and h2['kind'] == 'edge' and not _parallel(h1, h2):
        if h1.get('curved') or h2.get('curved'):
            raise ValueError('an angle needs two straight lines')
        return _angle(doc, sheet, place, base, h1, h2, at, args)
    else:
        a1, a2, forced = _distance_ends(idx, h1, h2)
    p1 = A.to_sheet(place, a1['u'], a1['v'])
    p2 = A.to_sheet(place, a2['u'], a2['v'])
    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-6:
        raise ValueError('the two picks are the same point')
    orient = args.get('orient') or 'auto'
    if orient == 'auto':
        orient = forced or _auto_orient(p1, p2, at)
    a1, a2 = (_near_end(place, a, orient, at) for a in (a1, a2))
    p1, p2 = (A.to_sheet(place, a['u'], a['v']) for a in (a1, a2))
    el = dict(base, type='dim', measure='linear', orient=orient, anchors={'p1': a1, 'p2': a2},
              x1=round(p1[0], 4), y1=round(p1[1], 4), x2=round(p2[0], 4), y2=round(p2[1], 4),
              offset=_offset_through(orient, p1, p2, at), tol=tol, decimals=decimals)
    return _finish(doc, sheet, el, place)


def _near_end(place, a, orient, at):
    """An end on an edge that runs the way the extension line does starts at that edge's end nearest the dimension line, so the
    extension line is never drawn along the edge it measures (handbuilt-cad DRAWING-RULES 62, 107; ADR-263). at: a sheet point on
    the dimension line. A dimension line that stands beside the edge itself leaves the end where it is."""
    if a.get('kind') != 'edge' or orient not in ('h', 'v') or not a.get('a') or a.get('lost'):
        return a
    k = 0 if orient == 'h' else 1
    if abs(a['a'][k] - a['b'][k]) > 1e-3 or abs(a['a'][1 - k] - a['b'][1 - k]) < 1e-6:
        return a
    line = A.to_model(place, *at)[1 - k]
    lo, hi = sorted((a['a'], a['b']), key=lambda p: p[1 - k])
    if lo[1 - k] < line < hi[1 - k]:
        return a
    end = lo if line <= lo[1 - k] else hi
    return dict(a, **_vertex(end[0], end[1], a))


def _edge_length(idx, h):
    """(anchor 1, anchor 2, orient) for one edge measured along itself: a level edge across, an upright one up,
    a slanted one aligned."""
    ca = _corner(idx, *h['a']) or _vertex(h['a'][0], h['a'][1], h)
    cb = _corner(idx, *h['b']) or _vertex(h['b'][0], h['b'][1], h)
    d = _dir_of(h['a'], h['b'])
    return ca, cb, ('h' if d < 0.5 or d > 179.5 else ('v' if abs(d - 90.0) < 0.5 else 'aligned'))


def _angle(doc, sheet, place, base, h1, h2, at, args):
    """An angle between two straight lines; `at` (or `side_at`, a locked pointer spot) picks which of the
    four angles round the corner."""
    keep = ('u', 'v', 'kind', 'a', 'b', 't', 'style')
    p1 = {k: h1[k] for k in keep if k in h1}
    p2 = {k: h2[k] for k in keep if k in h2}
    if A.line_cross(p1, p2) is None:
        raise ValueError('the two lines are parallel: that is a distance, not an angle')
    el = dict(base, type='dim', measure='angle', clear=True, anchors={'p1': p1, 'p2': p2}, tx=round(at[0], 4),
              ty=round(at[1], 4), x1=0.0, y1=0.0, x2=0.0, y2=0.0)
    if args.get('decimals') is not None:
        el['decimals'] = int(args['decimals'])
    side = args.get('side_at') or {'x': at[0], 'y': at[1]}
    A.set_angle_side(el, place, float(side['x']), float(side['y']))
    return _finish(doc, sheet, el, place)


def _finish(doc, sheet, el, place):
    from .render import dimension_text
    el = {k: v for k, v in el.items() if v is not None}
    _owner, old = find_element(doc, el['id'])
    if old is not None:
        _owner['elements'].remove(old)
    sheet['elements'].append(el)
    el['bind'] = A._snapshot(place)
    A._write(el, place, place)
    if el.get('measure') in ('diameter', 'radius') and el['anchors']['p1'].get('kind') in A.ROUND_KINDS:
        _center_mark(doc, sheet, place, el['anchors']['p1'])
    return {'id': el['id'], 'type': el['type'], 'measure': el.get('measure'), 'text': dimension_text(doc, sheet, el),
            'value': A.measure(doc, sheet, el), 'orient': el.get('orient')}


def _center_mark(doc, sheet, place, circle):
    """A center mark on a dimensioned circle, once (hole centres for location dimensions)."""
    for el in sheet.get('elements') or []:
        c = (el.get('anchors') or {}).get('c')
        if el.get('type') == 'center_mark' and c and math.hypot(c['u'] - circle['u'], c['v'] - circle['v']) < 1e-4:
            return el['id']
    anchor = {'u': circle['u'], 'v': circle['v'], 'kind': circle['kind'] if circle['kind'] != 'ellipse' else 'center',
              'r': circle.get('r'), 'rim': False}
    if circle['kind'] == 'arc':
        anchor.update(a0=circle['a0'], a1=circle['a1'])
    x, y = A.to_sheet(place, circle['u'], circle['v'])
    el = {'id': alloc_id(doc, 'cmark'), 'type': 'center_mark', 'view': place['view'], 'x': round(x, 4),
          'y': round(y, 4), 'anchors': {'c': anchor}}
    sheet['elements'].append(el)
    el['bind'] = A._snapshot(place)
    A._write(el, place, place)
    return el['id']


def _hole_callout(doc, sheet, place, vel, circle, detail, at, args):
    from .annotate import hole_callout_lines
    rec, count = detail
    anchor = dict(circle)
    anchor['rim'] = True
    el = {'id': args.get('id') or alloc_id(doc, 'hole'), 'type': 'hole', 'view': vel['id'],
          'x': round(at[0], 4), 'y': round(at[1], 4), 'ax': 0.0, 'ay': 0.0,
          'feature': {k: rec['rec'][k] for k in rec['rec'] if k not in ('dir',)}, 'count': int(count or 1),
          'dia': round(rec['rec']['dia'], 4), 'anchors': {'a': anchor}}
    _owner, old = find_element(doc, el['id'])
    if old is not None:
        _owner['elements'].remove(old)
    sheet['elements'].append(el)
    el['bind'] = A._snapshot(place)
    A._write(el, place, place)
    _center_mark(doc, sheet, place, circle)
    return {'id': el['id'], 'type': 'hole', 'measure': 'hole', 'lines': hole_callout_lines(el, doc.properties)}


def cmd_place_center_mark(doc, args):
    """A center mark on the circle or arc at (x, y) of a view."""
    _i, sheet = sheet_by_id(doc, args.get('sheet') or doc.sheets[0]['id'])
    vel, place, hit = _pick(doc, sheet, dict(args, prefer='round'), float(args.get('radius') or PICK_MM))
    if hit is None or hit['kind'] not in A.ROUND_KINDS + ('center',):
        raise ValueError('click on a circle or arc to mark its centre')
    return {'id': _center_mark(doc, sheet, place, hit)}


def cmd_set_dimension_units(doc, args):
    """A dimension's alternate unit (ISO style, in brackets after the value): alt_units 'mm', 'in' or null (none), with its
    alt_decimals, null for the default. decimals: `_set_decimals`, on any size."""
    if 'decimals' in args:
        text = _set_decimals(doc, args)
        if not any(k in args for k in ('alt_units', 'alt_decimals')):
            return {'id': args['id'], 'text': text, 'decimals': args['decimals']}
    _s, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'dim':
        raise ValueError('no dimension %r' % args.get('id'))
    from .units import units_of
    if 'alt_units' in args:
        if args['alt_units'] in (None, '', 'none'):
            el.pop('alt_units', None)
        else:
            el['alt_units'] = units_of(args['alt_units'])
    if args.get('alt_decimals') not in (None, ''):
        d = int(args['alt_decimals'])
        if not 0 <= d <= 6:
            raise ValueError('alt_decimals must be 0 to 6')
        el['alt_decimals'] = d
    elif 'alt_decimals' in args:
        el.pop('alt_decimals', None)
    from .render import dimension_text
    return {'id': el['id'], 'text': dimension_text(doc, _s, el), 'alt_units': el.get('alt_units'),
            'alt_decimals': el.get('alt_decimals'), 'decimals': el.get('decimals')}


MOST = 5                # decimals: a model length is kept to 0.00001 mm


def _set_decimals(doc, args):
    """The decimals the engineer asks for on one number of any size, to pick a tighter row of the tolerance block (handbuilt-cad
    DRAWING-RULES 50c, ADR-326): None for the model's own. Returns the size as it prints now. Fewer than the model's own would take a zero
    away or change the size, so that is refused with the model's size named."""
    from . import ownsize
    el, h, part, text, change = _number(doc, args)
    asked = None if args['decimals'] in (None, '') else int(args['decimals'])
    if asked is not None and not ownsize.takes_zeros(part):
        raise ValueError('%s takes no added zeros' % part[1])
    if asked is not None and not 0 <= asked <= MOST:
        raise ValueError('decimals must be 0 to %d' % MOST)
    put = lambda n: change(lambda target: ownsize.set_decimals(target, part[0], n))
    was = ownsize.tol_of(ownsize.find(el, h['k'], h['p']) if h else el, part[0])
    change(lambda target: ownsize.set_tol(target, part[0], None))       # limits print no size: it is read without them
    put(None)
    plain = text()
    if asked is not None:
        put(asked)
        if text() == plain:         # the model's own already, or fewer
            put(asked + 1)
            fewer = text() == plain
            put(asked)
            if fewer:
                raise ValueError('the model\'s size is %s: a decimal can only be added, never taken away. Change the size in the model' % plain.replace('\n', ' / '))
    change(lambda target: ownsize.set_tol(target, part[0], was))
    return text()


def _number(doc, args):
    """(item, the size as noted or None, the part, text(), change(fn)) of the number the args name: change applies fn to what
    holds the engineer's own tolerance and decimals."""
    from . import ownsize
    sheet, el, h = _sized(doc, args.get('id'))
    parts = h['parts'] if h else size_parts(doc, el)
    part = next((p for p in parts if p[0] == (args.get('part') or parts[0][0])), None)
    if part is None:
        raise ValueError('that size has no number %r' % args.get('part'))

    def text():
        return ownsize.resolve(doc, h['id'])[2]['text'] if h else text_of(doc, sheet, el)

    def change(fn):
        if h:
            ownsize.put(el, h, fn)
        else:
            fn(el)
    return el, h, part, text, change


def cmd_set_dimension_tol(doc, args):
    """The engineer's own tolerance on any size (ADR-146, ADR-295): a dimension, a hole callout, or a size the drawing writes by
    itself (its id from ownsize). part: which of its numbers, when it has more than one ('depth', 'drill', 'cbore0');
    left out, its first. tol null for the general (title block) tolerance, or a tolerance dict (annotate.normalize_tol): pm,
    dev, limits, basic, ref or an ISO 286 fit."""
    from . import ownsize
    from .annotate import normalize_tol
    el, h, part, text, change = _number(doc, args)
    tol = normalize_tol(args.get('tol'))
    if tol is not None:
        if tol['kind'] == 'basic' and (part[2] or el['type'] != 'dim' or el.get('measure') == 'chamfer'):
            raise ValueError('basic is for lengths, diameters and radii')       # the box is drawn round a dimension's value
        if tol['kind'] == 'fit' and part[2]:
            raise ValueError('a fit is for sizes, not angles')

    put = lambda value: change(lambda target: ownsize.set_tol(target, part[0], value))
    put(None)
    plain = text()
    put(tol)
    if tol and 'upper' in tol and tol['kind'] == 'limits':        # kept as the distance from the model's size (ADR-319)
        from .modelrule import settle
        settle(doc)
        tol = ownsize.tol_of(ownsize.find(el, h['k'], h['p']) if h else el, part[0])
    now = text()
    # The same as the title block's: it is not printed twice, and the engineer is told so.
    return {'id': args['id'], 'part': part[0], 'text': now, 'tol': tol, 'same_as_block': bool(tol and tol['kind'] != 'basic' and now == plain)}


def _sized(doc, name):
    """(sheet, item, the size as noted or None) for the id of a dimension, a hole callout or a size the drawing writes by itself."""
    from . import ownsize
    if '|' in str(name or ''):
        return ownsize.resolve(doc, name)
    sheet, el = find_element(doc, name)
    if el is None or el.get('type') not in ('dim', 'hole'):
        raise ValueError('no dimension or hole callout %r' % name)
    return sheet, el, None


def size_parts(doc, el):
    """[(id, name, is an angle)] of the numbers of a dimension or hole callout that take a tolerance."""
    if el['type'] == 'hole':
        from .annotate import hole_callout_lines
        parts = []
        hole_callout_lines(el, doc.properties, parts)
        return parts
    if el.get('measure') == 'chamfer':
        slant = abs(float(el.get('angle') or 45.0) - 45.0) > 0.5
        return [('size', 'Length', False)] + ([('angle', 'Angle', True)] if slant else [])
    return [('size', 'Size', el.get('measure') == 'angle')]


def text_of(doc, sheet, el):
    if el['type'] == 'hole':
        from .annotate import hole_callout_lines
        return '\n'.join(hole_callout_lines(el, doc.properties))
    from .render import dimension_text
    return dimension_text(doc, sheet, el)


def cmd_set_dimension_text(doc, args):
    """The engineer's own text round any size (ADR-190, ADR-295): before and after the value, and a line below (after it, where
    the size has one line only). Only the fields given change; empty text takes one away. The value always comes from the model."""
    from . import ownsize
    from .annotate import TEXT_FIELDS, TEXT_MAX
    sheet, el, h = _sized(doc, args.get('id'))
    given = {k: ' '.join(str(args[k] or '').split()) for k in TEXT_FIELDS if k in args}
    if any(len(t) > TEXT_MAX for t in given.values()):
        raise ValueError('keep the text under %d letters: use a note for more' % TEXT_MAX)
    from .modelrule import check_words
    for words in given.values():
        check_words(words)

    def write(target):
        for k, t in given.items():
            target.pop(k, None)
            if t:
                target[k] = t
    if h:
        ownsize.put(el, h, write)
        el, text = ownsize.find(el, h['k'], h['p']), ownsize.resolve(doc, h['id'])[2]['text']
    else:
        write(el)
        text = text_of(doc, sheet, el)
    return dict({'id': args['id'], 'text': text}, **{k: el.get(k) or '' for k in TEXT_FIELDS})


def cmd_delete_center_mark(doc, args):
    for sheet in doc.sheets:
        for i, el in enumerate(sheet.get('elements') or []):
            if el.get('id') == args.get('id') and el.get('type') == 'center_mark':
                del sheet['elements'][i]
                return {'removed': True, 'id': args.get('id')}
    return {'removed': False, 'id': args.get('id')}


# ---------------------------------------------------------------- text spot: select and drag in the editor
def _text_w(text, h):
    from .font import text_width_mm
    from .symbols import has_symbols, line_width
    lines = str(text).split('\n')
    return max([line_width(t, h) if has_symbols(t) else text_width_mm(t, h) for t in lines] or [0]), len(lines)


def text_box(doc, sheet, el):
    """(x0, y0, x1, y1) of an annotation's text on the sheet (mm): where a click picks it in the editor."""
    from .canvas import DIM_TEXT_H
    from .render import dimension_text
    h = DIM_TEXT_H
    kind = el.get('type')
    if kind == 'hole':
        from .layoutcheck import element_box
        return element_box(doc, el)
    if kind != 'dim':
        return None
    text = dimension_text(doc, sheet, el)
    w, n = _text_w(text, h)
    tall = h * 1.6 * n + 0.6
    m = el.get('measure')
    if m == 'angle':
        if 'cx' not in el or not el.get('ends'):
            return None
        from .canvas import angle_layout
        x, y = angle_layout(el)['text']
        return (x - w / 2.0 - 1.0, y - tall / 2.0, x + w / 2.0 + 1.0, y + tall / 2.0)
    if m in ('diameter', 'radius', 'chamfer'):
        tx, ty = float(el.get('tx', 0.0)), float(el.get('ty', 0.0))
        ax = float(el.get('x1', tx))
        right = (tx >= ax) if m == 'chamfer' else (tx - ax >= 0)
        return (tx, ty, tx + w + 2.0, ty + tall) if right else (tx - w - 2.0, ty, tx, ty + tall)
    from .canvas import dimension_text_box
    return dimension_text_box(el, text, pad=1.0)


def cmd_move_annotation(doc, args):
    """Drag a dimension's or hole callout's text to (x, y) on the sheet. A length dimension's line goes through
    that spot; a diameter, radius, chamfer or hole note puts its text there. Its model points stay."""
    owner, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') not in ('dim', 'hole'):
        raise ValueError('no dimension or hole callout %r' % args.get('id'))
    x, y = float(args['x']), float(args['y'])
    if el['type'] == 'hole':
        el['x'], el['y'] = round(x, 4), round(y, 4)
    elif el.get('measure') == 'angle':
        # Dragged across a line, the angle measures the side the text is now on (SOLIDWORKS does the same).
        el['tx'], el['ty'] = round(x, 4), round(y, 4)
        place = _place_of(doc, el)
        if place is not None:
            A.set_angle_side(el, place, x, y)
    elif el.get('measure') in ('diameter', 'radius', 'chamfer'):
        el['tx'], el['ty'] = round(x, 4), round(y, 4)
    else:
        place, ends = _place_of(doc, el), el.get('anchors') or {}
        if place is not None and A._same(el.get('bind'), place):
            for key in ('p1', 'p2'):
                a = _near_end(place, ends[key], el.get('orient'), (x, y)) if ends.get(key) else None
                if a is not None and a is not ends[key]:
                    ends[key] = a
                    el['x' + key[1]], el['y' + key[1]] = (round(c, 4) for c in A.to_sheet(place, a['u'], a['v']))
        p1 = (float(el['x1']), float(el['y1']))
        p2 = (float(el['x2']), float(el['y2']))
        el['offset'] = _offset_through(el.get('orient') or 'aligned', p1, p2, (x, y))
    return {'id': el['id']}


def _place_of(doc, el):
    vid = (el.get('bind') or {}).get('view') or el.get('view')
    hit = A.views_of(doc).get(vid)
    return A.view_place(doc, hit[0], hit[1]) if hit else None


def cmd_set_arc_condition(doc, args):
    """Where a distance dimension meets a circle or arc (SOLIDWORKS arc condition): end 'p1' or 'p2', cond
    'center' (default), 'min' (the near side) or 'max' (the far side)."""
    owner, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'dim' or (el.get('measure') or 'linear') != 'linear':
        raise ValueError('no distance dimension %r' % args.get('id'))
    end = args.get('end') or 'p1'
    a = (el.get('anchors') or {}).get(end)
    if a is None or a.get('kind') not in A.ROUND_KINDS + ('center',):
        raise ValueError('end %s of %s is not on a circle or arc' % (end, el['id']))
    cond = args.get('cond') or 'center'
    if cond not in A.ARC_CONDS:
        raise ValueError('cond must be center, min or max')
    if cond == 'center':
        a.pop('cond', None)
    else:
        a['cond'] = cond
    place = _place_of(doc, el)
    if place is not None:
        A._write(el, place, place)
    from .render import dimension_text
    return {'id': el['id'], 'end': end, 'cond': cond, 'text': dimension_text(doc, owner, el)}


def cmd_smart_preview(doc, args):
    """What smart_dimension would place for these picks and this pointer spot, drawn as SVG (sheet mm, y down
    like the editor's sheet), without changing the drawing: the editor's live preview. {'svg', 'text',
    'measure', 'orient'}, or {'svg': '', 'wait': reason} when the picks need a second item."""
    from .canvas import Sheet
    from .model import size_of
    from .render import draw_annotation
    from .scene import _item
    try:
        res = cmd_smart_dimension(doc, dict(args, id='__preview'))
    except ValueError as exc:
        return {'svg': '', 'wait': str(exc)}
    _i, sheet = sheet_by_id(doc, args.get('sheet') or doc.sheets[0]['id'])
    height = float(size_of(doc, sheet.get('size') or 'B')['height'])
    canvas = Sheet()
    _owner, el = find_element(doc, '__preview')
    draw_annotation(canvas, doc, sheet, el)
    svg = ''.join(_item(it, height) for it in canvas.items)
    return {'svg': svg, 'text': res.get('text') or '\n'.join(res.get('lines') or []),
            'measure': res.get('measure'), 'orient': res.get('orient')}


def cmd_set_drawing_units(doc, args):
    """The drawing's units from the model (ADR-135): units is the model's length unit as Fusion or the STEP file
    names it ('mm', 'inch', 'InchDistanceUnits', ...); source 'fusion', 'step' or 'engineer'. A unit that cannot be
    read keeps the drawing's units and the drawing check asks the engineer to look."""
    from .units import drawing_units_for
    units = drawing_units_for(args.get('units'))
    source = args.get('source') or 'engineer'
    if units is None:
        doc.properties['units_from'] = 'unknown'
    else:
        doc.properties['units'] = units
        doc.properties['units_from'] = source
    return {'units': doc.properties.get('units') or '', 'from': doc.properties['units_from']}
