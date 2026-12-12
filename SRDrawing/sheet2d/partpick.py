"""Which part is where in a drawing view, and its BOM row (ADR-130; ADR-100: a balloon shows the BOM item number of
the part its leader tip is on).

Every view, exploded views included, is drawn from the engine's own solid list (vieweng.xq.load_shape), so solid i is
the same part in every view and in the exploded view's plan (planner part id p<i>, ADR-123). A part picture is a
flat-colour picture of the view with one colour per solid (vieweng.owners), from the view's own direction, with each
solid moved by its explode move in an exploded view. A sheet point on the view then reads one solid, and the solid's
name finds its BOM row.

A balloon placed on a part keeps a link {view, solid, u, v}: the point on the part in the view's model millimetres
without the part's explode move. The leader tip is worked out from the link each time the sheet is drawn
(tip_of), so it stays on its part when the view moves, its scale changes or the part's explode steps change.
"""
import re

import numpy as np

PICTURE_PX = 1400
_MESH = {}
_PICTURES = {}


def clean_name(text):
    """A part name as the BOM matches it: Fusion's instance number (':1') and outer spaces dropped."""
    return re.sub(r'\s*:\d+$', '', str(text or '')).strip()


def _owned(step):
    """(names, triangle corners (n, 3, 3), solid index per triangle) for a STEP, kept while the file is unchanged."""
    from .exploded import step_sha
    from vieweng.owners import _owned_mesh
    from vieweng.xq import _mesh, _solid_list, _solids, load_shape
    sha = step_sha(step)
    if sha not in _MESH:
        shape, _s, _f, names = load_shape(step, sha)
        shape = _solids(shape)
        solids = _solid_list(shape) or [shape]
        verts, owner = _owned_mesh(shape, solids, _mesh)
        if verts is None:
            raise ValueError('the model\'s parts could not be told apart in its mesh')
        names = list(names or []) + [''] * max(0, len(solids) - len(names or []))
        _MESH.clear()
        _MESH[sha] = (names[:len(solids)], verts, owner)
    return _MESH[sha]


def view_direction(el, geom):
    """The direction name a view looks from: an exploded view's own, else the one its lines were drawn from.
    ValueError for a view that cannot be read part by part yet (section and detail views)."""
    from .exploded import view_name_of
    from .project import is_view_name
    if el.get('kind') == 'exploded':
        return view_name_of(el)
    if el.get('kind') in ('section', 'detail') or (geom or {}).get('section'):
        raise ValueError('balloons on section and detail views are not built yet; balloon the parent view')
    name = (geom or {}).get('name')
    if not is_view_name(name):
        raise ValueError('%s: this view has no direction to read its parts from' % el.get('id'))
    return name


def _moves(el):
    if el.get('kind') != 'exploded':
        return {}
    return {int(i): np.array(d, float) for i, d in ((el.get('explode') or {}).get('moves') or {}).items()}


def _shown(el, count):
    """The solids an exploded view draws (hidden parts left out, ADR-131); None for every solid."""
    from .exploded import drawn_of
    if el.get('kind') != 'exploded':
        return None
    shown = drawn_of(el.get('explode') or {}, count)
    return None if shown is None else set(int(i) for i in shown)


def picture(step, el, geom):
    """(solid index per pixel, top row first, -1 for none; extent (u0, u1, v0, v1) in the view's model mm; names)."""
    import json
    from .project import basis_of
    from vieweng.owners import _id_picture
    from .exploded import step_sha
    name = view_direction(el, geom)
    names, verts, owner = _owned(step)
    moves, shown = _moves(el), _shown(el, len(names))
    key = json.dumps([step_sha(step), name, {str(k): list(v) for k, v in sorted(moves.items())},
                      sorted(shown) if shown is not None else None], sort_keys=True)
    if key in _PICTURES:
        return _PICTURES[key]
    if shown is not None:
        keep = np.isin(owner, sorted(shown))
        verts, owner = verts[keep], owner[keep]
    if moves:
        shift = np.zeros((len(names), 3))
        for i, d in moves.items():
            if 0 <= i < len(names):
                shift[i] = d
        verts = verts + shift[owner][:, None, :]
    if not len(verts):
        raise ValueError('%s: no part to read' % el.get('id'))
    toward, right, up = (np.array(v, float) for v in basis_of(name))
    pts = verts.reshape(-1, 3)
    ext_r = float(np.ptp(pts @ right))
    ext_u = float(np.ptp(pts @ up))
    ids, extent = _id_picture(verts, owner, toward, right, up, ext_r, ext_u, PICTURE_PX)
    if len(_PICTURES) > 16:
        _PICTURES.clear()
    _PICTURES[key] = (ids, extent, names)
    return _PICTURES[key]


def _frame(doc, el, geom):
    """(sheet mm -> view model (u, v), view model (u, v) -> sheet mm) for the view as it is drawn now."""
    from .annotate import scale_value
    from .model import find_element, resolved_view, sheet_scale
    sheet, _el = find_element(doc, el['id'])
    shown = resolved_view(doc, sheet, el)
    s = float(scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0)   # as the view is drawn
    u0, u1, v0, v1 = geom['extent']
    uc, vc = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    fx = float(shown['x']) + float(shown['w']) / 2.0
    fy = float(shown['y']) + float(shown['h']) / 2.0
    return ((lambda x, y: (uc + (float(x) - fx) / s, vc + (float(y) - fy) / s)),
            (lambda u, v: (fx + (float(u) - uc) * s, fy + (float(v) - vc) * s)))


def _geom(el):
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    if geom is None:
        raise ValueError('%s: draw the view first' % el.get('id'))
    return geom


def solid_at(step, doc, el, x, y, reach_px=6):
    """(solid index, view (u, v)) of the part under sheet point (x, y) on view `el`, or (None, (u, v)). A point a
    few pixels off a part (on its outline) takes the nearest part within reach_px."""
    geom = _geom(el)
    to_view, _to_sheet = _frame(doc, el, geom)
    u, v = to_view(x, y)
    ids, (u0, u1, v0, v1), _names = picture(step, el, geom)
    h, w = ids.shape
    c = int((u - u0) / (u1 - u0) * w)
    r = int((v1 - v) / (v1 - v0) * h)
    best, dist = None, None
    for dr in range(-reach_px, reach_px + 1):
        for dc in range(-reach_px, reach_px + 1):
            rr, cc = r + dr, c + dc
            if 0 <= rr < h and 0 <= cc < w and ids[rr, cc] >= 0:
                d = dr * dr + dc * dc
                if dist is None or d < dist:
                    best, dist = int(ids[rr, cc]), d
    return best, (u, v)


def bubble_spot(step, doc, el, x, y, radius=5.2, taken=(), blocked=(), bounds=None):
    """Where a balloon's bubble goes for a leader tip at sheet (x, y) on view `el`: straight out from the view's
    middle through the tip, the first spot at least 8 mm out whose bubble covers no part of the view, no other
    balloon (`taken`: their (x, y, radius)) and no `blocked` rectangle (title block, BOM, rev table), inside `bounds`
    (x0, y0, x1, y1). Turned up to half a circle when straight out is blocked; 14 mm straight out when nothing
    is free within 60 mm."""
    geom = _geom(el)
    to_view, _to_sheet = _frame(doc, el, geom)
    ids, (u0, u1, v0, v1), _n = picture(step, el, geom)
    h, w = ids.shape
    mx = float(el['x']) + float(el['w']) / 2.0
    my = float(el['y']) + float(el['h']) / 2.0
    dx, dy = x - mx, y - my
    n = (dx * dx + dy * dy) ** 0.5
    if n < 1e-6:
        dx, dy, n = 1.0, 1.0, 2 ** 0.5
    dx, dy = dx / n, dy / n
    clear = radius + 1.5
    ring = [(clear * np.cos(a), clear * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 16, endpoint=False)] + [(0, 0)]

    def covers_part(bx, by):
        for ox, oy in ring:
            u, v = to_view(bx + ox, by + oy)
            c = int((u - u0) / (u1 - u0) * w)
            r = int((v1 - v) / (v1 - v0) * h)
            if 0 <= r < h and 0 <= c < w and ids[r, c] >= 0:
                return True
        return False

    # Straight out first; then turned a little more each way, so a bubble blocked below goes beside the drawing.
    for turn in (0, 25, -25, 50, -50, 75, -75, 100, -100, 135, -135, 180):
        a = np.radians(turn)
        ex, ey = dx * np.cos(a) - dy * np.sin(a), dx * np.sin(a) + dy * np.cos(a)
        for k in np.arange(8.0, 60.0, 1.0):
            bx, by = x + ex * k, y + ey * k
            if covers_part(bx, by):
                continue
            if any((bx - tx) ** 2 + (by - ty) ** 2 < (radius + tr + 1.0) ** 2 for tx, ty, tr in taken):
                continue
            if any(x0 - radius < bx < x1 + radius and y0 - radius < by < y1 + radius for x0, y0, x1, y1 in blocked):
                continue
            if bounds and not (bounds[0] + radius < bx < bounds[2] - radius
                               and bounds[1] + radius < by < bounds[3] - radius):
                continue
            return float(bx), float(by)
    return x + dx * 14.0, y + dy * 14.0


def bom_key_of(doc, name):
    """The BOM row key of a part name: the row made from that component (its 'names'), else a row whose
    description or name key is the part name. None when the BOM has no row for it."""
    want = clean_name(name).lower()
    if not want:
        return None
    for row in doc.bom:
        if want in [clean_name(n).lower() for n in row.get('names') or []]:
            return row.get('key')
    for row in doc.bom:
        key = str(row.get('key') or '')
        if key.lower() == 'name:' + want or clean_name(row.get('desc')).lower() == want:
            return row.get('key')
    return None


def part_at(step, doc, el, x, y):
    """{'solid', 'name', 'bom_key', 'u', 'v'} for the part under sheet point (x, y) on view `el`; solid None when
    the point is on no part, bom_key None when the part has no BOM row."""
    solid, (u, v) = solid_at(step, doc, el, x, y)
    if solid is None:
        return {'solid': None, 'name': '', 'bom_key': None, 'u': u, 'v': v}
    names = _owned(step)[0]
    name = names[solid] if solid < len(names) else ''
    return {'solid': solid, 'name': clean_name(name), 'bom_key': bom_key_of(doc, name), 'u': u, 'v': v}


def _move_uv(el, geom, solid):
    """The part's explode move as seen in the view (u, v): (0, 0) outside exploded views."""
    from .project import basis_of
    d = _moves(el).get(int(solid))
    if d is None:
        return 0.0, 0.0
    _t, r, up = basis_of(view_direction(el, geom))
    return float(d @ np.array(r, float)), float(d @ np.array(up, float))


def link_for(el, geom, solid, u, v):
    """The balloon link for a point (u, v) on solid `solid` of view `el`: the point without the part's move."""
    mu, mv = _move_uv(el, geom, solid)
    return {'view': el['id'], 'solid': int(solid), 'u': round(u - mu, 4), 'v': round(v - mv, 4)}


def tip_of(doc, link):
    """Sheet (x, y) of a balloon link's leader tip on its view as drawn now, or None when the view or its lines
    are missing (the balloon then keeps its stored tip)."""
    from .model import find_element
    if not link or not link.get('view'):
        return None
    _sheet, el = find_element(doc, link['view'])
    if el is None or el.get('type') != 'view':
        return None
    from .viewsheet import view_geometry
    geom = view_geometry(el.get('geom'))
    if geom is None:
        return None
    try:
        _to_view, to_sheet = _frame(doc, el, geom)
        mu, mv = _move_uv(el, geom, link.get('solid', -1))
    except ValueError:
        return None
    return to_sheet(float(link['u']) + mu, float(link['v']) + mv)


def balloon_tip(doc, el):
    """(ax, ay): a linked balloon's leader tip on its part as drawn now, else the balloon's own stored tip."""
    tip = tip_of(doc, el.get('link')) if el.get('link') else None
    return tip if tip is not None else (float(el['ax']), float(el['ay']))
