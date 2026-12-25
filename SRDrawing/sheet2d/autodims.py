"""Automatic overall dimensions, and where callout text goes, for the first draft (ADR-121).

Ported from handbuilt-cad (read-only source, ADR-009; credit: handbuilt-cad `drawing/part.py` `make_part`
overall dims, `hole_callouts` placement and `place_leaders`; `drawing/asm.py` overall reference dims). The rules:

- Parts get full dimensions (ADR-006): overall width below the front view, height left of it, depth below the right
  view (handbuilt-cad `make_part`, `side_pos` 9 mm out), two decimals with trailing zeros dropped (`dwg.fmt`).
- Assemblies get overall sizes only, as reference dimensions in parentheses, one decimal (ADR-006, `asm.py`).
- Callout text goes to the nearest free spot (`place_leaders`). What is called out: `sheet2d.partdims` (ADR-160).
Plain Python.
"""
import math

from .annotate import scale_value
from .canvas import dimension_layout
from .features import num
from .model import resolved_view, sheet_scale

DIM_OFF = 9.0          # first dimension line this far from the view (handbuilt-cad `side_pos`)
LEADER_DX = range(8, 150, 5)
LEADER_DY = range(-100, 101, 4)
LIGHT = 12.0
ON_VIEW = 400.0        # callout text on a view: worse than a longer leader, better than text on text (DRAWING-RULES 49, ADR-263)
TEXT_H = 2.5


def _view(doc, sheet, vid):
    from .viewsheet import view_geometry
    el = next((e for e in sheet.get('elements') or [] if e.get('id') == vid and e.get('type') == 'view'), None)
    geom = view_geometry(el.get('geom')) if el else None
    if el is None or geom is None:
        return None
    shown = resolved_view(doc, sheet, el)
    s = float(scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0)
    return el, shown, geom, s


def drawn_box(shown, geom, s):
    """(x0, y0, x1, y1) of a view's lines on the sheet: the extent centred in the frame at the view's scale."""
    u0, u1, v0, v1 = geom['extent']
    cx = float(shown['x']) + float(shown['w']) / 2.0
    cy = float(shown['y']) + float(shown['h']) / 2.0
    hw, hh = (u1 - u0) / 2.0 * s, (v1 - v0) / 2.0 * s
    return (cx - hw, cy - hh, cx + hw, cy + hh)


def _band(side, box, off):
    """The strip a dimension line and its text take on `side` of a view box, `off` mm out."""
    x0, y0, x1, y1 = box
    t = TEXT_H + 2.0
    if side == 'below':
        return (x0 - 1, y0 - off - 1, x1 + 1, y0 - off + t)
    if side == 'above':
        return (x0 - 1, y1 + off - 1, x1 + 1, y1 + off + t)
    if side == 'left':
        return (x0 - off - t, y0 - 1, x0 - off + 1, y1 + 1)
    return (x1 + off - 1, y0 - 1, x1 + off + t, y1 + 1)


def _free(rect, blocked, bounds):
    if bounds and (rect[0] < bounds[0] or rect[1] < bounds[1] or rect[2] > bounds[2] or rect[3] > bounds[3]):
        return False
    return not any(_hits(rect, b) for b in blocked)


def _drawn_points(geom):
    """[(u, v)] along every line the view draws (hidden lines are left out), model units: polyline corners, and
    circles, arcs and ellipses stepped finely with their outermost points."""
    from .engines.curves import arc_points
    out = []
    for line in geom.get('lines') or []:
        if str(line.get('style') or '').startswith('hid') or line.get('style') == 'bend':
            continue
        kind = line.get('kind')
        if kind == 'circle':
            (cu, cv), r = line['c'], float(line['r'])
            out += [(cu + r * math.cos(k * math.pi / 12.0), cv + r * math.sin(k * math.pi / 12.0)) for k in range(24)]
        elif kind == 'arc':
            (cu, cv), r, a0, a1 = line['c'], float(line['r']), float(line['a0']), float(line['a1'])
            out += [tuple(p) for p in arc_points(line, 24)]
            lo, hi = min(a0, a1), max(a0, a1)
            k = math.ceil(lo / (math.pi / 2.0))
            while k * math.pi / 2.0 <= hi:          # where the arc reaches furthest left, right, up and down
                out.append((cu + r * math.cos(k * math.pi / 2.0), cv + r * math.sin(k * math.pi / 2.0)))
                k += 1
        elif kind == 'ellipse':
            from .viewsheet import _ellipse_pts
            out += [tuple(p) for p in _ellipse_pts(line, 48)]
        else:
            out += [(float(p[0]), float(p[1])) for p in line.get('pts') or []]
    return out


def edge_point(geom, orient, end, side, s=1.0, points=None):
    """(u, v) of the drawn point an overall dimension measures from (handbuilt-cad `View.edge_point`, DRAWING-RULES 62;
    Daniel 2026-12-22: extension lines "must all be this distance from the measured feature line"): orient 'h' takes
    the leftmost (end 'min') or rightmost ('max') drawn points, 'v' the lowest or highest, and of those the one nearest
    the dimension line's side, so the extension line starts at the real edge and not at the corner of the view's box.
    The measured way stays the view's true extent. A view with no lines: the corner."""
    u0, u1, v0, v1 = geom['extent']
    k = 0 if orient == 'h' else 1
    ex = (u0, u1, v0, v1)[2 * k + (0 if end == 'min' else 1)]
    pts = _drawn_points(geom) if points is None else points
    far = (v0 if side in ('below', 'left') else v1) if k == 0 else (u0 if side in ('below', 'left') else u1)
    if not pts:
        return (ex, far) if k == 0 else (far, ex)
    tol = max(0.05 / float(s or 1.0), 1e-4 * max(u1 - u0, v1 - v0))
    best = min(abs(p[k] - ex) for p in pts)
    near = [p[1 - k] for p in pts if abs(p[k] - ex) <= best + tol]
    cross = min(near, key=lambda c: abs(c - far))
    return (ex, cross) if k == 0 else (cross, ex)


def _segments(geom, points=None):
    """[((u, v), (u, v))] of the drawn lines, for crossing counts."""
    from .engines.curves import arc_points
    out = []
    for line in geom.get('lines') or []:
        if str(line.get('style') or '').startswith('hid') or line.get('style') == 'bend':
            continue
        kind = line.get('kind')
        if kind == 'circle':
            (cu, cv), r = line['c'], float(line['r'])
            pts = [(cu + r * math.cos(k * math.pi / 12.0), cv + r * math.sin(k * math.pi / 12.0)) for k in range(25)]
        elif kind == 'arc':
            pts = arc_points(line, 16)
        elif kind == 'ellipse':
            from .viewsheet import _ellipse_pts
            pts = _ellipse_pts(line, 32)
        else:
            pts = line.get('pts') or []
        out += list(zip(pts, pts[1:]))
    return out


def ext_score(geom, orient, side, p1, p2, gap_model, segs=None):
    """(crossings, run) of an overall dimension on `side` (handbuilt-cad `dwg.ext_lines_score`): the drawn lines its two
    extension lines cross on their way out of the view, and how far they run alongside the view before they leave its
    box (model units). Fewer is better."""
    u0, u1, v0, v1 = geom['extent']
    k = 0 if orient == 'h' else 1            # the extension lines run along the other axis, j
    j = 1 - k
    out_to = (v0, u0)[k] if side in ('below', 'left') else (v1, u1)[k]
    sign = -1.0 if side in ('below', 'left') else 1.0
    n, run = 0, 0.0
    segs = _segments(geom) if segs is None else segs
    eps = 1e-6 * max(u1 - u0, v1 - v0, 1.0)
    for p in (p1, p2):
        start, end = p[j] + sign * gap_model, out_to + sign * eps
        run += abs(out_to - p[j])
        if sign * (end - start) <= eps:       # it starts outside the view: nothing to cross
            continue
        lo, hi = sorted((start, end))
        x = p[k]
        for a, b in segs:
            da, db = a[k] - x, b[k] - x
            if (da > eps and db > eps) or (da < -eps and db < -eps):
                continue
            if abs(da - db) <= eps:           # a line that runs along the extension line
                if abs(da) <= eps and min(a[j], b[j]) < hi and max(a[j], b[j]) > lo:
                    n += 1
                continue
            at = a[j] + (b[j] - a[j]) * (-da / (db - da))
            if lo < at < hi:
                n += 1
    return n, round(run, 4)


def _met(lines, others):
    """How many times lines cross others; a line that only touches the end of another does not."""
    from .callouts import crosses

    def inner(p, q):
        n = math.dist(p, q)
        f = min(0.5, n / 4.0) / n if n else 0.0
        return [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f) for a, b in ((p, q), (q, p))]
    others = [inner(*o) for o in others]
    return sum(1 for a in lines for o in others if crosses(*a, *o))


def _text_strip(side, box, off, half):
    """The place of a size's own text: midway along the dimension line, `half` mm to each side of it."""
    x0, y0, x1, y1 = box
    if side in ('below', 'above'):
        x, y = (x0 + x1) / 2.0, y0 - off if side == 'below' else y1 + off
    else:
        x, y = x0 - off if side == 'left' else x1 + off, (y0 + y1) / 2.0
    return (x - half, y - TEXT_H, x + half, y + TEXT_H)


def _pick_side(box, sides, blocked, bounds, score=None, half=0.0):
    """The side an overall dimension goes on. Of the sides whose strip is clear, the one whose extension lines cross
    the fewest drawn lines, then the fewest other extension lines, then run the least alongside the view (`score(side)`,
    handbuilt-cad `dwg.overall_dim`); a tie, or no score, keeps handbuilt's own first side. When none is clear, the first whose text stays inside the border.
    half: half the width of the size's text, which prints level and so reaches past an upright dimension line."""
    free = [side for side in sides if _free(_band(side, box, DIM_OFF), blocked, bounds)
            and _free(_text_strip(side, box, DIM_OFF, half), blocked, bounds)]
    if not free:
        return next((side for side in sides if _free(_text_strip(side, box, DIM_OFF, half), (), bounds)), sides[0])
    if score is None or len(free) == 1:
        return free[0]
    return min(free, key=lambda side: (score(side), free.index(side)))


def crossing_overalls(doc):
    """[(sheet, dimension)]: automatic overall sizes whose extension lines cross (or run along) drawn lines of their view, or the
    line of another dimension, on the side they are on, and would on the opposite side too (handbuilt-cad DRAWING-RULES 62, its
    `dim_crossings`). Two extension lines may cross (ADR-323).
    Placement takes the side with no crossing, so this is left only when neither side is clear, or after an end was
    moved. The engineer then gives that size in another view."""
    out = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            a = el.get('anchors') or {}
            if el.get('type') != 'dim' or not str(el.get('id')).startswith('ad-') or not a.get('p1') or not a.get('p2'):
                continue
            view = _view(doc, sheet, el.get('view') or (el.get('bind') or {}).get('view'))
            orient = el.get('orient')
            if view is None or orient not in ('h', 'v') or a['p1'].get('lost') or a['p2'].get('lost'):
                continue
            _el, shown, geom, s = view
            off = float(el.get('offset') or 10.0)
            sides = ('left', 'right') if orient == 'v' else ('above', 'below')
            mine = sides[0] if off >= 0 else sides[1]
            other = sides[1] if mine == sides[0] else sides[0]
            segs = _segments(geom)
            ends = [(float(a[k]['u']), float(a[k]['v'])) for k in ('p1', 'p2')]
            points, box = _drawn_points(geom), drawn_box(shown, geom, s)
            at = lambda side: [edge_point(geom, orient, end, side, s, points) for end in ('min', 'max')]
            near = {mine: ends, other: ends}
            if all(math.dist(p, q) * s < 0.05 for p, q in zip(sorted(ends), sorted(at(mine)))):      # as placed: the other side has its own ends
                near[other] = at(other)
            lines = [(m['a'], m['b']) for m in (dimension_layout(e, '0') for e in sheet['elements'] if e is not el and e.get('type') == 'dim'
                                                 and (e.get('measure') or 'linear') == 'linear')]

            def over(side):
                there = dict(_dim_args(el['id'], side, box, _el, '0', None, [_on_sheet(box, geom, s, p) for p in near[side]]), **({'offset': off} if side == mine else {}))
                return _met(dimension_layout(there, '0')['ext'], lines)
            if all(ext_score(geom, orient, side, *near[side], 1.0 / s, segs)[0] or over(side) for side in (mine, other)):
                out.append((sheet, el))
    return out


def _on_sheet(box, geom, s, p):
    """The sheet place of a point (u, v) of a view drawn in `box`."""
    u0, u1, v0, v1 = geom['extent']
    return ((box[0] + box[2]) / 2.0 + (p[0] - (u0 + u1) / 2.0) * s, (box[1] + box[3]) / 2.0 + (p[1] - (v0 + v1) / 2.0) * s)


def overall_text(geom, orient, ends, units, dec):
    """An overall size as printed: `ends`, the two ends of the view's outline along `orient`, are one distance of the model (ADR-295)."""
    from .anchors import view_basis
    from .units import along
    basis = view_basis({'geom': geom}) if geom else None
    dec = None if getattr(units, 'least', None) is not None else dec        # the model gives them (rule 50a)
    return num(ends[1] - ends[0], units, dec, where=along(basis and basis[2 if orient == 'v' else 1], *ends))


def _dim_args(ident, side, box, el, text, tol, ends=None):
    """place_dimension args for an overall size on `side` of the drawn box. ends: the two sheet points it measures from
    (edge_point); none: the box's corners."""
    x0, y0, x1, y1 = box
    if side in ('below', 'above'):
        y = y0 if side == 'below' else y1
        (ax, ay), (bx, by) = ends or ((x0, y), (x1, y))
        off = (y0 - DIM_OFF) - min(ay, by) if side == 'below' else (y1 + DIM_OFF) - max(ay, by)
        args = dict(id=ident, x1=ax, y1=ay, x2=bx, y2=by, orient='h', offset=off)
    else:
        x = x0 if side == 'left' else x1
        (ax, ay), (bx, by) = ends or ((x, y0), (x, y1))
        off = min(ax, bx) - (x0 - DIM_OFF) if side == 'left' else max(ax, bx) - (x1 + DIM_OFF)
        args = dict(id=ident, x1=ax, y1=ay, x2=bx, y2=by, orient='v', offset=off)
    args.update(view=el['id'], value=text, exact=True)
    if tol:
        args['tol'] = tol
    return args


def _overall(ident, view, orient, sides, dec, tol, units, blocked, bounds, placed=()):
    """One overall size of a view: on the better side, measured from the real edges. placed: the sizes that are there already."""
    el, shown, geom, s = view
    box = drawn_box(shown, geom, s)
    points, segs = _drawn_points(geom), []
    text = overall_text(geom, orient, geom['extent'][2:] if orient == 'v' else geom['extent'][:2], units, dec)
    there = [e for size in placed for e in dimension_layout(size, '0')['ext']]
    ends = {side: (edge_point(geom, orient, 'min', side, s, points), edge_point(geom, orient, 'max', side, s, points))
            for side in sides}

    def args(side):
        return _dim_args(ident, side, box, el, text, tol, [_on_sheet(box, geom, s, p) for p in ends[side]])

    def score(side):
        if not segs:
            segs.extend(_segments(geom))
        n, run = ext_score(geom, orient, side, ends[side][0], ends[side][1], 1.0 / s, segs)
        return n, _met(dimension_layout(args(side), '0')['ext'], there), run
    from .font import text_width_mm
    half = text_width_mm(text + ('()' if tol else ''), TEXT_H) / 2.0
    return args(_pick_side(box, sides, blocked, bounds, score, half))


def overall_dims(doc, sheet, reference, blocked=(), bounds=None):
    """[place_dimension args]: overall width and height on the front view and depth on the right view.
    reference: an assembly (sizes in parentheses, one decimal); else a part (two decimals).
    Sides follow handbuilt `part.make_part` (width below the front view, height left of it, depth below the right
    view); a side whose strip runs into `blocked` rectangles or out of `bounds` gives way to the opposite side, and so
    does one whose extension lines would cross more of the part (a wide top over a narrow base: the width goes above)."""
    dec = 1 if reference else 2
    from .units import shown_units
    units = shown_units(doc.properties)        # the view lines are model mm, the text the drawing's units
    tol = {'kind': 'ref'} if reference else None
    out = []
    front = _view(doc, sheet, 'v_front')
    if front:
        out.append(_overall('ad-w', front, 'h', ('below', 'above'), dec, tol, units, blocked, bounds))
        out.append(_overall('ad-h', front, 'v', ('left', 'right'), dec, tol, units, blocked, bounds, out))
    right = _view(doc, sheet, 'v_right')
    if right:
        out.append(_overall('ad-d', right, 'h', ('below', 'above'), dec, tol, units, blocked, bounds))
    return out


def _drawn_circle(geom, c, radii, tol):
    """The largest drawn circle (or arc of 150 deg or more) centred on c, of one of `radii`, or None."""
    best = None
    for line in geom.get('lines') or []:
        if str(line.get('style') or '').startswith('hid') or line.get('kind') not in ('circle', 'arc'):
            continue
        if line['kind'] == 'arc' and abs(line['a1'] - line['a0']) < math.radians(150):
            continue
        lc = line['c']
        if abs(lc[0] - c[0]) > tol or abs(lc[1] - c[1]) > tol:
            continue
        if any(abs(line['r'] - r) <= max(tol, 0.02 * r) for r in radii):
            if best is None or line['r'] > best:
                best = line['r']
    return best


def _text_box(lines, x, y, left):
    from .font import text_width_mm
    w = max([text_width_mm(t, TEXT_H) for t in lines] or [0]) + 2.0
    tall = 0.6 + TEXT_H * 1.6 * max(1, len(lines))
    return (x, y, x + w, y + tall) if left else (x - w, y, x, y + tall)


def _hits(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _seg_hits(p, q, r):
    """True when segment p-q passes through rectangle r."""
    x0, y0, x1, y1 = r
    if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 or x0 <= q[0] <= x1 and y0 <= q[1] <= y1:
        return True
    edges = (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))
    from .callouts import crosses
    return any(crosses(p, q, a, b) for a, b in edges)


def place_text(lines, tip, right, occupied, bounds, min_dy=0.0):
    """(x, y) of a callout's shelf start: the cheapest free spot near the tip (handbuilt-cad `place_leaders`:
    distance, a 10 mm penalty for the other side, 0.2 per mm up or down, 1000 per item the text covers, 150 per
    item the leader crosses). occupied: rectangles; bounds: (x0, y0, x1, y1) the text must stay inside. min_dy: the
    text sits at least this far above or below the tip, so the leader slants."""
    best = best_text(lines, tip, right, occupied, bounds, min_dy)
    return best[1:] if best else (tip[0] + 10.0, tip[1] + 10.0)


class Grid:
    """Rectangles by 8 mm cell, so a spot or a leader is only checked against what is near it. views: the views' own boxes,
    which callout text keeps off while a leader may cross them."""
    CELL = 8.0

    def __init__(self, rects=(), views=()):
        self.cells, self.views = {}, list(views)
        for r in set(rects):
            for key in self._keys(r):
                self.cells.setdefault(key, []).append(r)

    def _keys(self, r):
        c = self.CELL
        return [(i, j) for i in range(int(r[0] // c), int(r[2] // c) + 1) for j in range(int(r[1] // c), int(r[3] // c) + 1)]

    def covers(self, box):
        return any(_hits(box, r) for key in self._keys(box) for r in self.cells.get(key, ()))

    def crossed(self, p, q):
        n = max(1, int(math.dist(p, q) / (self.CELL / 2)))
        keys = set()
        for i in range(n + 1):
            x, y = (p[0] + (q[0] - p[0]) * i / n) / self.CELL, (p[1] + (q[1] - p[1]) * i / n) / self.CELL
            keys.update((int(x + dx), int(y + dy)) for dx in (-0.3, 0.3) for dy in (-0.3, 0.3))
        near = {r for key in keys for r in self.cells.get(key, ())}
        return sum(1 for r in near if not (r[0] <= p[0] <= r[2] and r[1] <= p[1] <= r[3]) and _seg_hits(p, q, r))


def best_text(lines, tip, right, occupied, bounds, min_dy=0.0, light=None):
    """(cost, x, y) of `place_text`'s spot, or None when the text fits nowhere inside the bounds.
    light: a Grid of rectangles the text keeps off too, that a leader may cross for LIGHT each, and of views it stays beside
    where it can (ON_VIEW)."""
    spots = sorted(((math.hypot(dx, dy) + (0 if go_right == right else 10) + abs(dy) * 0.2, dx, dy, go_right)
                    for dx in LEADER_DX for dy in LEADER_DY if abs(dy) >= min_dy for go_right in (True, False)),
                   key=lambda spot: spot[0])
    blocks = [r for r in occupied if r[2] - r[0] < 200 and not (r[0] <= tip[0] <= r[2] and r[1] <= tip[1] <= r[3])]
    best = None
    for cost, dx, dy, go_right in spots:       # nearest first, so nothing after the best one needs a look
        if best is not None and cost >= best[0]:
            break
        tx = tip[0] + (dx if go_right else -dx)
        ty = tip[1] + dy
        box = _text_box(lines, tx, ty, go_right)
        if box[0] < bounds[0] or box[1] < bounds[1] or box[2] > bounds[2] or box[3] > bounds[3]:
            continue
        grown = (box[0] - 1.5, box[1] - 1.5, box[2] + 1.5, box[3] + 1.5)
        cost += 1000 * sum(1 for r in occupied if _hits(grown, r)) + (1000 if light and light.covers((box[0], box[1] - 1.0) + box[2:]) else 0)      # nor its shelf on an edge
        if light and any(_hits(grown, r) for r in light.views):
            cost += ON_VIEW
        if best is not None and cost >= best[0]:
            continue
        leader = (min(tip[0], tx), min(tip[1], ty), max(tip[0], tx), max(tip[1], ty))
        cost += 150 * sum(1 for r in blocks if r[0] <= leader[2] and leader[0] <= r[2] and r[1] <= leader[3]
                          and leader[1] <= r[3] and _seg_hits(tip, (tx, ty), r))
        if light and (best is None or cost < best[0]):
            cost += LIGHT * light.crossed(tip, (tx, ty))
        if best is None or cost < best[0]:
            best = (cost, tx, ty)
    return best
