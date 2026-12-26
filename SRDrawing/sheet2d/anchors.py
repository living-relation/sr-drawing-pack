"""Annotations tied to the model (ADR-135, Daniel X6a, 2026-12-12).

A dimension, hole callout, balloon, note flag or center mark that points at a view keeps, for each point it is
attached by, an anchor in that view's own model units: the (u, v) the view's lines use (sheet2d.viewsheet), plus
what it snapped to (a corner, a circle, an edge, or a bare point). The sheet position is worked out from the anchor
every time the view moves, changes scale, or is drawn again from a changed model, so:

- a dimension never stays behind when its view is dragged or rescaled, and its value is the true model size
  (model units between the anchors), whatever the view scale;
- text (a balloon, a callout's words) moves as if drawn on the view; a dimension line keeps its paper distance
  from what it measures;
- after a model change each anchor is found again by its geometry (reattach): a corner by the edges that meet at
  it, a circle by its radius or centre, an edge by its direction. One that cannot be found is kept where it was
  and flagged `lost`, for the engineer to pick again.

Element fields this module adds (all plain JSON):
    el['anchors'] = {'p1': {'u', 'v', 'kind', ...}, 'p2': {...}}   ('a' for a leader tip, 'c' for a center mark)
    el['bind'] = {'view', 'cx', 'cy', 's', 'uc', 'vc'}               the view's placement the sheet fields match

Plain Python: no Fusion and no OCP.
"""
import math

# Sheet fields of each attach point: (anchor key, x field, y field).
ATTACH = {
    'dim': (('p1', 'x1', 'y1'), ('p2', 'x2', 'y2')),
    'hole': (('a', 'ax', 'ay'),),
    'balloon': (('a', 'ax', 'ay'),),
    'note_flag': (('a', 'ax', 'ay'),),
    'text_note': (('a', 'ax', 'ay'),),    # a rich note's leader tip (ADR-141)
    'weld': (('a', 'ax', 'ay'),),         # a weld symbol's arrow (ADR-161)
    'center_mark': (('c', 'x', 'y'),),
}
# Text points that move with the view (as if drawn on it).
TEXT = {
    'hole': (('x', 'y'),),
    'balloon': (('x', 'y'),),
    'note_flag': (('x', 'y'),),
    'text_note': (('x', 'y'),),
    'weld': (('x', 'y'),),
    'dim': (('tx', 'ty'),),      # radius, diameter and chamfer dimensions: where the text sits
}
POINT_KINDS = ('vertex', 'center')
ROUND_KINDS = ('circle', 'arc', 'ellipse')
SNAP_MM = 0.6         # a point given on the sheet this close to a line (paper mm) is on it
CORNER_DEG = 20.0     # a polyline turning more than this at a point makes a corner there
STRAIGHT_DEG = 1.0    # segments within this angle are one straight edge
SEARCH_FRAC = 0.25    # reattach looks this far (a share of the view's size) for a moved feature


# ---------------------------------------------------------------- placement
def view_place(doc, sheet, el):
    """Where a view's model units sit on the sheet: {'view', 'cx', 'cy', 's', 'uc', 'vc', 'geom'}, or None when
    the view has no lines or no scale. A detail view has its own lines, drawn at its own scale (ADR-165)."""
    from .annotate import scale_value
    from .model import resolved_view, sheet_scale
    from .viewsheet import view_geometry
    if el is None or el.get('type') != 'view':
        return None
    geom = view_geometry(el.get('geom'))
    if geom is None or not geom.get('extent'):
        return None
    shown = resolved_view(doc, sheet, el)
    s = scale_value(shown.get('scale') or sheet_scale(doc, sheet))
    if not s:
        return None
    u0, u1, v0, v1 = geom['extent']
    return {'view': el.get('id'), 'cx': float(el['x']) + float(el['w']) / 2.0,
            'cy': float(el['y']) + float(el['h']) / 2.0, 's': float(s),
            'uc': (u0 + u1) / 2.0, 'vc': (v0 + v1) / 2.0, 'geom': geom}


def to_sheet(place, u, v):
    return (place['cx'] + (float(u) - place['uc']) * place['s'], place['cy'] + (float(v) - place['vc']) * place['s'])


def to_model(place, x, y):
    return (place['uc'] + (float(x) - place['cx']) / place['s'], place['vc'] + (float(y) - place['cy']) / place['s'])


def _snapshot(place):
    return {'view': place['view'], 'cx': round(place['cx'], 6), 'cy': round(place['cy'], 6),
            's': round(place['s'], 9), 'uc': round(place['uc'], 6), 'vc': round(place['vc'], 6)}


def _same(bind, place):
    if not bind or bind.get('view') != place['view']:
        return False
    snap = _snapshot(place)
    return all(abs(float(bind.get(k, 1e99)) - snap[k]) < 1e-6 for k in ('cx', 'cy', 's', 'uc', 'vc'))


def views_of(doc):
    """{view id: (sheet, element)} for every view of the drawing."""
    out = {}
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'view':
                out[el.get('id')] = (sheet, el)
    return out


def view_at(doc, sheet, x, y, margin=0.0):
    """The view under a sheet point: the smallest frame that holds it (a detail on top of its parent), or None."""
    best = None
    for el in sheet.get('elements') or []:
        if el.get('type') != 'view':
            continue
        x0, y0 = float(el['x']) - margin, float(el['y']) - margin
        x1, y1 = float(el['x']) + float(el['w']) + margin, float(el['y']) + float(el['h']) + margin
        if x0 <= x <= x1 and y0 <= y <= y1:
            area = (x1 - x0) * (y1 - y0)
            if best is None or area < best[0]:
                best = (area, el)
    return best[1] if best else None


# ---------------------------------------------------------------- snapping
def _ang(dx, dy):
    return math.atan2(dy, dx)


def _dir_deg(dx, dy):
    """Direction of a line with no sense, 0 to 180 degrees."""
    a = math.degrees(math.atan2(dy, dx)) % 180.0
    return 0.0 if a > 179.999 else a


def _turn_deg(a, b, c):
    ux, uy = b[0] - a[0], b[1] - a[1]
    vx, vy = c[0] - b[0], c[1] - b[1]
    lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
    if lu < 1e-12 or lv < 1e-12:
        return 0.0
    cosv = max(-1.0, min(1.0, (ux * vx + uy * vy) / (lu * lv)))
    return math.degrees(math.acos(cosv))


class SnapIndex(object):
    """Snap targets of one view's lines (model units), with a grid for quick lookups.

    points:  corners and polyline ends ('vertex'), circle and arc centres ('center')
    rounds:  circles, arcs and ellipses
    edges:   straight runs (a polyline split at its corners), with the style they are drawn in
    """

    def __init__(self, geom):
        from .engines.curves import arc_points
        self.points = []   # (u, v, kind, info)
        self.rounds = []   # dict(kind, c, r, rx, ry, rot, a0, a1, style, line)
        self.edges = []    # dict(a, b, style, line, curved)
        self.curves = []   # (pts, style, line) of curved polylines (splines): point-on-curve only
        lines = geom.get('lines') or []
        u0, u1, v0, v1 = geom['extent']
        self.size = max(u1 - u0, v1 - v0, 1e-6)
        self.extent = (u0, u1, v0, v1)
        for li, line in enumerate(lines):
            kind = line.get('kind')
            style = line.get('style') or 'vis'
            if kind == 'circle':
                c, r = tuple(line['c']), float(line['r'])
                self.rounds.append({'kind': 'circle', 'c': c, 'r': r, 'style': style, 'line': li})
                self.points.append((c[0], c[1], 'center', {'r': r, 'line': li}))
            elif kind == 'arc':
                c, r = tuple(line['c']), float(line['r'])
                a0, a1 = float(line['a0']), float(line['a1'])
                full = abs(a1 - a0) >= 2 * math.pi - 1e-3
                self.rounds.append({'kind': 'circle' if full else 'arc', 'c': c, 'r': r, 'a0': a0, 'a1': a1,
                                    'style': style, 'line': li})
                self.points.append((c[0], c[1], 'center', {'r': r, 'line': li}))
                if not full:
                    pts = arc_points(line, 2)
                    self.points.append((pts[0][0], pts[0][1], 'vertex', {'line': li}))
                    self.points.append((pts[-1][0], pts[-1][1], 'vertex', {'line': li}))
            elif kind == 'ellipse':
                c = tuple(line['c'])
                self.rounds.append({'kind': 'ellipse', 'c': c, 'rx': float(line['rx']), 'ry': float(line['ry']),
                                    'r': max(float(line['rx']), float(line['ry'])), 'rot': float(line.get('rot') or 0.0),
                                    'style': style, 'line': li})
                self.points.append((c[0], c[1], 'center', {'r': max(float(line['rx']), float(line['ry'])),
                                                           'line': li}))
            else:
                self._poly([tuple(map(float, p)) for p in line.get('pts') or []], style, li, bool(line.get('closed')))
        self._grid()

    def _poly(self, pts, style, li, closed):
        if len(pts) < 2:
            return
        if closed and pts[0] != pts[-1]:
            pts = pts + [pts[0]]
        n = len(pts)
        corners = [0]
        for i in range(1, n - 1):
            if _turn_deg(pts[i - 1], pts[i], pts[i + 1]) > CORNER_DEG:
                corners.append(i)
        corners.append(n - 1)
        if closed and len(corners) > 2 and _turn_deg(pts[-2], pts[0], pts[1]) <= CORNER_DEG:
            corners = corners[1:-1] or [0, n - 1]  # the closing point is not a corner
        for i in corners:
            self.points.append((pts[i][0], pts[i][1], 'vertex', {'line': li}))
        # Straight runs between corners: a run whose points all sit on its chord is one edge.
        for a, b in zip(corners, corners[1:]):
            run = pts[a:b + 1]
            self._runs(run, style, li)

    def _runs(self, run, style, li):
        start = 0
        while start < len(run) - 1:
            end = start + 1
            d0 = _dir_deg(run[end][0] - run[start][0], run[end][1] - run[start][1])
            while end + 1 < len(run):
                d = _dir_deg(run[end + 1][0] - run[end][0], run[end + 1][1] - run[end][1])
                diff = abs(d - d0)
                if min(diff, 180.0 - diff) > STRAIGHT_DEG:
                    break
                end += 1
            a, b = run[start], run[end]
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
                curved = end - start == 1 and len(run) > 6
                self.edges.append({'a': a, 'b': b, 'style': style, 'line': li, 'curved': curved})
            start = end

    def _grid(self):
        self.cell = self.size / 64.0
        grid = {}
        cell = self.cell

        def add(key, x0, y0, x1, y1, item):
            for gx in range(int(math.floor(x0 / cell)), int(math.floor(x1 / cell)) + 1):
                for gy in range(int(math.floor(y0 / cell)), int(math.floor(y1 / cell)) + 1):
                    grid.setdefault((gx, gy), {}).setdefault(key, []).append(item)
        for i, p in enumerate(self.points):
            add('p', p[0], p[1], p[0], p[1], i)
        for i, e in enumerate(self.edges):
            add('e', min(e['a'][0], e['b'][0]), min(e['a'][1], e['b'][1]),
                max(e['a'][0], e['b'][0]), max(e['a'][1], e['b'][1]), i)
        for i, r in enumerate(self.rounds):
            rr = r['r']
            if rr / cell > 400:   # a huge circle: kept out of the grid, checked one by one
                self.big = getattr(self, 'big', []) + [i]
                continue
            add('r', r['c'][0] - rr, r['c'][1] - rr, r['c'][0] + rr, r['c'][1] + rr, i)
        self.grid = grid

    def near(self, u, v, radius, key):
        cell = self.cell
        seen = set()
        for gx in range(int(math.floor((u - radius) / cell)), int(math.floor((u + radius) / cell)) + 1):
            for gy in range(int(math.floor((v - radius) / cell)), int(math.floor((v + radius) / cell)) + 1):
                for i in self.grid.get((gx, gy), {}).get(key, ()):
                    if i not in seen:
                        seen.add(i)
                        yield i
        if key == 'r':
            for i in getattr(self, 'big', ()):
                if i not in seen:
                    yield i

    # -- queries
    def nearest_point(self, u, v, radius, kinds=POINT_KINDS):
        best = None
        for i in self.near(u, v, radius, 'p'):
            pu, pv, kind, info = self.points[i]
            if kind not in kinds:
                continue
            d = math.hypot(pu - u, pv - v)
            # A centre wins a tie with a corner (a hole's centre over the arc ends at it).
            rank = d - (1e-9 if kind == 'center' else 0.0)
            if d <= radius and (best is None or rank < best[0]):
                best = (rank, i)
        return self.points[best[1]] if best else None

    def nearest_round(self, u, v, radius):
        best = None
        for i in self.near(u, v, radius, 'r'):
            r = self.rounds[i]
            d = _round_distance(r, u, v)
            if d is not None and d <= radius and (best is None or d < best[0]):
                best = (d, i)
        return self.rounds[best[1]] if best else None

    def nearest_edge(self, u, v, radius, straight_only=False):
        # Edges just as near (lines drawn on top of each other): the longest wins, so a click on a long edge
        # picks that edge and not a short piece lying on it.
        tie = self.size * 1e-5 + 1e-6
        best = None
        for i in self.near(u, v, radius, 'e'):
            e = self.edges[i]
            if straight_only and e['curved']:
                continue
            d, _t = _seg_distance(e['a'], e['b'], u, v)
            if d > radius:
                continue
            length = math.hypot(e['b'][0] - e['a'][0], e['b'][1] - e['a'][1])
            if best is None or d < best[0] - tie or (abs(d - best[0]) <= tie and length > best[2]):
                best = (d, i, length)
        return self.edges[best[1]] if best else None

    def corner_dirs(self, u, v, tol):
        """Directions (degrees 0-360, rounded) of the edges that leave the point (u, v): its shape signature."""
        dirs = []
        for i in self.near(u, v, tol, 'e'):
            e = self.edges[i]
            for p, q in ((e['a'], e['b']), (e['b'], e['a'])):
                if math.hypot(p[0] - u, p[1] - v) <= tol:
                    dirs.append(round(math.degrees(_ang(q[0] - p[0], q[1] - p[1])) % 360.0, 1))
        for i in self.near(u, v, tol, 'r'):
            r = self.rounds[i]
            if r['kind'] != 'arc':
                continue
            for a in (r['a0'], r['a1']):
                p = (r['c'][0] + r['r'] * math.cos(a), r['c'][1] + r['r'] * math.sin(a))
                if math.hypot(p[0] - u, p[1] - v) <= tol:
                    tangent = a + (math.pi / 2 if a == r['a0'] else -math.pi / 2) * (1 if r['a1'] > r['a0'] else -1)
                    dirs.append(round(math.degrees(tangent) % 360.0, 1))
        return sorted(set(dirs))


def _seg_distance(a, b, u, v):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-18 else max(0.0, min(1.0, ((u - ax) * dx + (v - ay) * dy) / L2))
    px, py = ax + t * dx, ay + t * dy
    return math.hypot(u - px, v - py), t


def _angle_in(a, a0, a1):
    lo, hi = min(a0, a1), max(a0, a1)
    while a < lo:
        a += 2 * math.pi
    while a > lo + 2 * math.pi:
        a -= 2 * math.pi
    return a <= hi + 1e-9


def _round_distance(r, u, v):
    if r['kind'] == 'ellipse':
        c, rot = r['c'], r.get('rot') or 0.0
        cs, sn = math.cos(-rot), math.sin(-rot)
        lx, ly = (u - c[0]) * cs - (v - c[1]) * sn, (u - c[0]) * sn + (v - c[1]) * cs
        t = math.atan2(ly / max(r['ry'], 1e-9), lx / max(r['rx'], 1e-9))
        ex, ey = r['rx'] * math.cos(t), r['ry'] * math.sin(t)
        return math.hypot(lx - ex, ly - ey)
    c = r['c']
    d = math.hypot(u - c[0], v - c[1])
    if r['kind'] == 'arc' and not _angle_in(math.atan2(v - c[1], u - c[0]), r['a0'], r['a1']):
        return None
    return abs(d - r['r'])


_INDEX = {}


def snap_index(geom):
    """The SnapIndex of a view's lines, kept on the lines record (a key starting with _ is never saved)."""
    idx = geom.get('_snap')
    if idx is None:
        idx = SnapIndex(geom)
        geom['_snap'] = idx
    return idx


def snap(place, u, v, radius, prefer=None):
    """The best snap target near (u, v) in a view, as an anchor dict, or None.

    Order: a corner or centre, then a circle, arc or ellipse, then an edge (any line, tangent and silhouette lines
    included). prefer='round' tries the circle first; prefer='edge' the edge first."""
    idx = snap_index(place['geom'])
    order = ('point', 'round', 'edge')
    if prefer == 'round':
        order = ('round', 'point', 'edge')
    elif prefer == 'edge':
        order = ('edge', 'point', 'round')
    for what in order:
        if what == 'point':
            hit = idx.nearest_point(u, v, radius)
            if hit:
                info = dict(hit[3])
                info.pop('line', None)
                out = {'u': hit[0], 'v': hit[1], 'kind': hit[2]}
                if hit[2] == 'center':
                    out['r'] = info.get('r')
                else:
                    out['dirs'] = idx.corner_dirs(hit[0], hit[1], idx.size * 1e-4 + 1e-6)
                return _rounded(out)
        elif what == 'round':
            r = idx.nearest_round(u, v, radius)
            if r:
                return round_anchor(r)
        else:
            e = idx.nearest_edge(u, v, radius)
            if e:
                d, t = _seg_distance(e['a'], e['b'], u, v)
                pu = e['a'][0] + t * (e['b'][0] - e['a'][0])
                pv = e['a'][1] + t * (e['b'][1] - e['a'][1])
                return _rounded({'u': pu, 'v': pv, 'kind': 'edge', 'a': list(e['a']), 'b': list(e['b']), 't': t,
                                 'style': e['style'], 'curved': e['curved']})
    return None


def round_anchor(r):
    """An anchor dict for one of a SnapIndex's rounds (circle, arc or ellipse)."""
    out = {'u': r['c'][0], 'v': r['c'][1], 'kind': r['kind'], 'r': r['r']}
    if r['kind'] == 'arc':
        out['a0'], out['a1'] = r['a0'], r['a1']
    if r['kind'] == 'ellipse':
        out['rx'], out['ry'], out['rot'] = r['rx'], r['ry'], r['rot']
    out['style'] = r['style']
    return _rounded(out)


def round_of_center(idx, hit):
    """The circle or arc a centre point belongs to (the largest full circle first), or None."""
    tol = idx.size * 1e-5 + 1e-6
    best = None
    for r in idx.rounds:
        if math.hypot(r['c'][0] - hit['u'], r['c'][1] - hit['v']) > tol:
            continue
        rank = (abs(r['r'] - float(hit.get('r') or 0.0)) <= tol, r['kind'] == 'circle', r['r'])
        if best is None or rank > best[0]:
            best = (rank, r)
    return round_anchor(best[1]) if best else None


def _rounded(anchor):
    out = {}
    for k, val in anchor.items():
        if isinstance(val, float):
            out[k] = round(val, 5)
        elif isinstance(val, (list, tuple)) and val and isinstance(val[0], float):
            out[k] = [round(x, 5) for x in val]
        else:
            out[k] = val
    return out


def point_of(anchor, toward=None):
    """The model point an anchor attaches at. A circle used as a leader tip attaches on its rim, facing `toward`
    (a model point); used by a dimension it is its centre."""
    u, v = float(anchor['u']), float(anchor['v'])
    if toward is not None and anchor.get('kind') in ROUND_KINDS and anchor.get('rim', True):
        r = float(anchor.get('r') or 0.0)
        dx, dy = toward[0] - u, toward[1] - v
        d = math.hypot(dx, dy)
        if d > 1e-9 and r > 0:
            if anchor.get('kind') == 'ellipse':
                rot = float(anchor.get('rot') or 0.0)
                t = math.atan2(dy, dx) - rot
                rx, ry = float(anchor['rx']), float(anchor['ry'])
                k = 1.0 / math.sqrt((math.cos(t) / rx) ** 2 + (math.sin(t) / ry) ** 2)
                return (u + k * dx / d, v + k * dy / d)
            if anchor.get('kind') == 'arc':
                a = math.atan2(dy, dx)
                if not _angle_in(a, anchor['a0'], anchor['a1']):
                    a = (anchor['a0'] + anchor['a1']) / 2.0
                return (u + r * math.cos(a), v + r * math.sin(a))
            return (u + r * dx / d, v + r * dy / d)
    return (u, v)


# ---------------------------------------------------------------- binding
def bind(doc, sheet, el, given=(), view_id=None, snap_mm=SNAP_MM, plain=False):
    """Tie an annotation to the view it points at. `given`: anchor keys whose sheet point was just set (they are
    snapped again from the sheet point); points with no anchor yet are snapped too. An anchor passed in
    el['anchors'] already (the smart dimension tool's own picks) is kept. plain: the points stay exactly where they
    are (an automatic overall size starts at the outermost point of an edge, never at a circle's centre). Returns True
    when it is bound."""
    spec = ATTACH.get(el.get('type'))
    if not spec:
        return False
    vid = view_id or el.get('view') or (el.get('bind') or {}).get('view')
    views = views_of(doc)
    if vid not in views:
        vid = None
        for key, fx, fy in spec:
            if fx in el and fy in el:
                hit = view_at(doc, sheet, float(el[fx]), float(el[fy]), margin=0.5)
                if hit is None:
                    return False
                if vid not in (None, hit.get('id')):
                    return False   # points on two views: a plain sheet annotation
                vid = hit.get('id')
    if vid not in views:
        return False
    vsheet, vel = views[vid]
    place = view_place(doc, vsheet, vel)
    if place is None:
        return False
    anchors = dict(el.get('anchors') or {})
    old_bind = el.get('bind') or {}
    if old_bind.get('view') not in (None, vid):
        anchors = {}
    for key, fx, fy in spec:
        if fx not in el or fy not in el:
            continue
        if key in anchors and key not in given:
            continue
        u, v = to_model(place, el[fx], el[fy])
        hit = None if plain else snap(place, u, v, snap_mm / place['s'])
        if hit is None:
            hit = {'u': round(u, 5), 'v': round(v, 5), 'kind': 'point'}
        elif hit['kind'] in ROUND_KINDS and el.get('type') in ('dim', 'center_mark'):
            hit['rim'] = False
        anchors[key] = hit
    el['anchors'] = anchors
    el['view'] = vid
    el['bind'] = _snapshot(place)
    _write(el, place, place)
    return True


def _write(el, place, old):
    """Put the sheet fields where the anchors and the text's model spots say, for the view's placement `place`.
    `old` is the placement the sheet fields were written for (text points move with the view from there)."""
    kind = el.get('type')
    anchors = el.get('anchors') or {}
    shift = (0.0, 0.0)
    if len(anchors) == 1:
        a = next(iter(anchors.values()))
        if 'u0' in a:
            shift = (float(a['u']) - float(a.pop('u0')), float(a['v']) - float(a.pop('v0')))
    texts = []
    for fx, fy in TEXT.get(kind, ()):
        if fx in el and fy in el:
            mu, mv = to_model(old, el[fx], el[fy])
            x, y = to_sheet(place, mu + shift[0], mv + shift[1])
            el[fx], el[fy] = round(x, 4), round(y, 4)
            texts.append((mu + shift[0], mv + shift[1]))
    toward = texts[0] if texts else None
    for key, fx, fy in ATTACH.get(kind, ()):
        a = anchors.get(key)
        if a is None or fx not in el:
            if fx in el and fy in el and a is None:
                mu, mv = to_model(old, el[fx], el[fy])
                x, y = to_sheet(place, mu, mv)
                el[fx], el[fy] = round(x, 4), round(y, 4)
            continue
        mu, mv = point_of(a, toward)
        x, y = to_sheet(place, mu, mv)
        el[fx], el[fy] = round(x, 4), round(y, 4)
    if kind == 'center_mark' and anchors.get('c') and anchors['c'].get('r'):
        el['r'] = round(float(anchors['c']['r']) * place['s'], 4)
    if kind == 'dim' and el.get('measure') in ('diameter', 'radius') and anchors.get('p1'):
        el['r'] = round(float(anchors['p1'].get('r') or 0.0) * place['s'], 4)
    if kind == 'dim' and (el.get('measure') or 'linear') == 'linear' and _has_cond(anchors):
        ends = cond_points(el)
        if ends:
            (el['x1'], el['y1']), (el['x2'], el['y2']) = (tuple(round(c, 4) for c in to_sheet(place, *p))
                                                          for p in ends)
    if kind == 'dim' and el.get('measure') == 'angle':
        _write_angle(el, place)


# ---------------------------------------------------------------- arc conditions (SOLIDWORKS Center / Min / Max)
ARC_CONDS = ('center', 'min', 'max')


def _has_cond(anchors):
    return any(a.get('cond') in ('min', 'max') and a.get('kind') in ROUND_KINDS + ('center',)
               for a in anchors.values())


def cond_points(el):
    """The model points a distance dimension measures between when an end is a circle or arc measured to its
    near (min) or far (max) side instead of its centre: the centre moved by its radius along the direction the
    dimension measures (across for horizontal, up for vertical, centre to centre for aligned). None when an
    anchor is missing."""
    anchors = el.get('anchors') or {}
    p1, p2 = anchors.get('p1'), anchors.get('p2')
    if not p1 or not p2:
        return None
    c1 = (float(p1['u']), float(p1['v']))
    c2 = (float(p2['u']), float(p2['v']))
    orient = el.get('orient') or 'aligned'
    if orient == 'h':
        d = (1.0 if c2[0] >= c1[0] else -1.0, 0.0)
    elif orient == 'v':
        d = (0.0, 1.0 if c2[1] >= c1[1] else -1.0)
    else:
        L = math.hypot(c2[0] - c1[0], c2[1] - c1[1])
        if L < 1e-12:
            return c1, c2
        d = ((c2[0] - c1[0]) / L, (c2[1] - c1[1]) / L)

    def moved(c, a, toward):
        cond = a.get('cond')
        r = float(a.get('r') or 0.0)
        if cond not in ('min', 'max') or r <= 0 or a.get('kind') not in ROUND_KINDS + ('center',):
            return c
        k = r if (cond == 'min') == toward else -r
        return (c[0] + k * d[0], c[1] + k * d[1])
    return moved(c1, p1, True), moved(c2, p2, False)


# ---------------------------------------------------------------- angle dimensions (two lines)
def _line_dir(a):
    (ax, ay), (bx, by) = a['a'], a['b']
    L = math.hypot(bx - ax, by - ay)
    return ((bx - ax) / L, (by - ay) / L) if L > 1e-12 else None


def line_cross(a1, a2):
    """Where the lines through two edge anchors cross (model units), or None when they are parallel."""
    d1, d2 = _line_dir(a1), _line_dir(a2)
    if d1 is None or d2 is None:
        return None
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-9:
        return None
    (px, py), (qx, qy) = a1['a'], a2['a']
    t = ((qx - px) * d2[1] - (qy - py) * d2[0]) / den
    return (px + t * d1[0], py + t * d1[1])


def angle_sector(c, d1, d2, toward):
    """The angle between two lines through c with directions d1, d2 that holds the direction `toward` (a vector
    from c): (start angle, sweep), radians, counter-clockwise. The four rays +-d1, +-d2 cut the plane into four
    sectors; the pointer side picks one, as in SOLIDWORKS."""
    rays = sorted(math.atan2(y, x) % (2 * math.pi) for x, y in (d1, (-d1[0], -d1[1]), d2, (-d2[0], -d2[1])))
    phi = math.atan2(toward[1], toward[0]) % (2 * math.pi)
    for i in range(4):
        a0 = rays[i]
        a1 = rays[(i + 1) % 4] + (2 * math.pi if i == 3 else 0.0)
        p = phi if phi >= a0 else phi + 2 * math.pi
        if a0 <= p <= a1:
            return a0, a1 - a0
    return rays[0], rays[1] - rays[0]


def angle_value(el, place=None):
    """Degrees an angle dimension shows, from its two model edges and its side (bis, model direction)."""
    anchors = el.get('anchors') or {}
    p1, p2 = anchors.get('p1'), anchors.get('p2')
    if not p1 or not p2 or p1.get('lost') or p2.get('lost'):
        return None
    d1, d2 = _line_dir(p1), _line_dir(p2)
    if d1 is None or d2 is None or abs(d1[0] * d2[1] - d1[1] * d2[0]) < 1e-9:
        return None
    bis = el.get('bis') or [d1[0] + d2[0], d1[1] + d2[1]]
    _a0, sweep = angle_sector((0.0, 0.0), d1, d2, bis)
    return round(math.degrees(sweep), 6)


def set_angle_side(el, place, x, y):
    """Pick the angle's side from a sheet point (where the text goes, or where the pointer was locked)."""
    anchors = el.get('anchors') or {}
    c = line_cross(anchors['p1'], anchors['p2'])
    if c is None:
        return
    u, v = to_model(place, x, y)
    d1, d2 = _line_dir(anchors['p1']), _line_dir(anchors['p2'])
    a0, sweep = angle_sector(c, d1, d2, (u - c[0], v - c[1]))
    mid = a0 + sweep / 2.0
    el['bis'] = [round(math.cos(mid), 6), round(math.sin(mid), 6)]


def _write_angle(el, place):
    """Sheet fields of an angle dimension: cx, cy (where the lines cross) and each edge's ends (ends)."""
    anchors = el.get('anchors') or {}
    p1, p2 = anchors.get('p1'), anchors.get('p2')
    if not p1 or not p2:
        return
    c = line_cross(p1, p2)
    if c is None:
        return
    el['cx'], el['cy'] = (round(v, 4) for v in to_sheet(place, *c))
    el['ends'] = [[round(v, 4) for v in to_sheet(place, *a['a']) + to_sheet(place, *a['b'])] for a in (p1, p2)]


def reanchor(doc):
    """Bring every bound annotation to its view's placement now (after a drag, a scale change or new lines).
    Annotations whose view is gone or has no lines stay where they are. Returns the ids moved."""
    moved = follow_parents(doc)
    views = views_of(doc)
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            b = el.get('bind')
            if not b or el.get('type') not in ATTACH:
                continue
            hit = views.get(b.get('view'))
            if hit is None:
                continue
            place = view_place(doc, hit[0], hit[1])
            if place is None:
                continue
            if el.get('link') and hit[1].get('kind') == 'exploded':     # a balloon there goes by its part, not by a line (partpick.rejoin)
                el.pop('anchors', None)
            dirty = any('u0' in a for a in (el.get('anchors') or {}).values())
            if _same(b, place) and not dirty:
                continue
            old = {'cx': float(b['cx']), 'cy': float(b['cy']), 's': float(b['s']),
                   'uc': float(b['uc']), 'vc': float(b['vc'])}
            _write(el, place, old)
            el['bind'] = _snapshot(place)
            moved.append(el.get('id'))
    return moved


def follow_parents(doc):
    """Detail circles and section cut lines are drawn on their parent view in sheet mm: keep them on the same
    model spot when the parent moves, changes scale or is drawn again (ADR-135). Each keeps the parent's placement
    it was drawn for in el['pbind']. Returns the ids moved."""
    views = views_of(doc)
    moved = []
    for vid, (sheet, el) in views.items():
        if el.get('kind') not in ('detail', 'section') or not el.get('parent'):
            continue
        hit = views.get(el['parent'])
        if hit is None:
            continue
        place = view_place(doc, hit[0], hit[1])
        if place is None:
            continue
        b = el.get('pbind')
        if not b or b.get('view') != place['view']:
            el['pbind'] = _snapshot(place)
            continue
        if _same(b, place):
            continue
        old = {k: float(b[k]) for k in ('cx', 'cy', 's', 'uc', 'vc')}

        def move(x, y):
            return to_sheet(place, *to_model(old, x, y))
        d = el.get('detail')
        if el.get('kind') == 'detail' and d:
            if d.get('boundary') == 'circle' and 'cx' in d:
                d['cx'], d['cy'] = (round(c, 4) for c in move(d['cx'], d['cy']))
                d['r'] = round(float(d['r']) * place['s'] / old['s'], 4)
            if d.get('points'):
                d['points'] = [[round(c, 4) for c in move(*p)] for p in d['points']]
        if el.get('kind') == 'section' and el.get('cut'):
            el['cut'] = [[round(c, 4) for c in move(*p)] for p in el['cut']]
        el['pbind'] = _snapshot(place)
        moved.append(vid)
    return moved


def unbind_view(doc, view_id):
    """A view was deleted: its annotations keep their sheet spots and become plain sheet annotations."""
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if (el.get('bind') or {}).get('view') == view_id:
                el.pop('bind', None)
                el.pop('anchors', None)


# ---------------------------------------------------------------- true size
def view_basis(place):
    """(toward, right, up) of a view's lines, or None when it is not known."""
    geom = place['geom']
    if geom.get('basis'):
        return tuple(tuple(map(float, v)) for v in geom['basis'])
    from .project import basis_of, is_view_name
    name = geom.get('name')
    if name and is_view_name(name):
        return basis_of(name)
    return None


NO_SIZE = ('no sizes on a 3D view: give the size in a view that looks straight at its feature (front, top or side view, '
           'a section, or a detail of one)')


AT_AN_ANGLE = 'this view shows that round edge at an angle: give its size in a view that looks straight at it (an auxiliary view or a section)'


def is_pictorial(place):
    """True for a view that does not look along a model axis (isometric, trimetric, most exploded views, and a detail of
    one). It takes no size, by the program or by hand (handbuilt-cad DRAWING-RULES 49, ADR-302). A section looks straight
    at its own cut, whichever way it is cut, and an auxiliary view at its own face (ADR-305), so neither is ever one."""
    basis = view_basis(place)
    if basis is None or place['geom'].get('section') or place['geom'].get('name') == 'auxiliary':
        return False
    toward = basis[0]
    return max(abs(c) for c in toward) < 0.9999


def axis_length(basis, du, dv, max_deg=6.0):
    """(model length, axis) of a sheet-plane step (du, dv) that runs along a projected model axis, or None.
    A step k along model axis i shows as k * (right[i], up[i]); its model length is |k|."""
    _t, r, up = basis
    best = None
    L = math.hypot(du, dv)
    if L < 1e-12:
        return None
    for i in range(3):
        au, av = r[i], up[i]
        n = math.hypot(au, av)
        if n < 1e-6:
            continue
        cosv = abs(du * au + dv * av) / (L * n)
        ang = math.degrees(math.acos(max(-1.0, min(1.0, cosv))))
        if ang <= max_deg and (best is None or ang < best[0]):
            best = (ang, abs(du * au + dv * av) / (n * n), 'XYZ'[i])
    return (best[1], best[2]) if best else None


def measure(doc, sheet, el):
    """True model size a bound dimension shows, or None for a dimension that is not bound (or is lost)."""
    anchors = el.get('anchors') or {}
    b = el.get('bind')
    if not b or not anchors:
        return None
    m = el.get('measure') or 'linear'
    if m in ('diameter', 'radius'):
        a = anchors.get('p1')
        if not a or not a.get('r'):
            return None
        r = float(a['r'])   # an ellipse's long half-axis is the true radius of a circle seen at an angle
        return round(2 * r if m == 'diameter' else r, 6)
    if m == 'chamfer':
        return el.get('leg')
    if m == 'angle':
        return angle_value(el)
    p1, p2 = anchors.get('p1'), anchors.get('p2')
    if not p1 or not p2:
        return None
    if _has_cond(anchors):
        (u1, v1), (u2, v2) = cond_points(el)
    else:
        (u1, v1), (u2, v2) = (float(p1['u']), float(p1['v'])), (float(p2['u']), float(p2['v']))
    du, dv = u2 - u1, v2 - v1
    views = views_of(doc)
    hit = views.get(b.get('view'))
    place = view_place(doc, hit[0], hit[1]) if hit else None
    if place is not None and is_pictorial(place):
        found = axis_length(view_basis(place), du, dv)
        return round(found[0], 6) if found else None
    orient = el.get('orient') or 'aligned'
    if orient == 'h':
        return round(abs(du), 6)
    if orient == 'v':
        return round(abs(dv), 6)
    return round(math.hypot(du, dv), 6)


def feature_test(doc, el):
    """Which feature of the model a bound dimension measures: the test of a typed size's place (units, ADR-295), or None."""
    from .units import along, in_view
    anchors, hit = el.get('anchors') or {}, views_of(doc).get((el.get('bind') or {}).get('view'))
    p1, p2 = anchors.get('p1'), anchors.get('p2')
    place = view_place(doc, hit[0], hit[1]) if hit and p1 else None
    basis = view_basis(place) if place else None
    if basis is None or is_pictorial(place):
        return None
    if (el.get('measure') or 'linear') in ('diameter', 'radius'):
        return in_view(basis, float(p1['u']), float(p1['v']))
    if not p2 or _has_cond(anchors) or (el.get('measure') or 'linear') != 'linear':
        return None
    (u1, v1), (u2, v2) = ((float(p['u']), float(p['v'])) for p in (p1, p2))
    du, dv = {'h': (1.0, 0.0), 'v': (0.0, 1.0)}.get(el.get('orient'), (u2 - u1, v2 - v1))
    run = math.hypot(du, dv)
    if run < 1e-9:
        return None
    du, dv = du / run, dv / run
    return along([du * r + dv * u for r, u in zip(basis[1], basis[2])], u1 * du + v1 * dv, u2 * du + v2 * dv)


# ---------------------------------------------------------------- model change
def _corner_match(old_dirs, new_dirs, tol=2.0):
    if not old_dirs:
        return True
    for d in old_dirs:
        if not any(min(abs(d - n), 360.0 - abs(d - n)) <= tol for n in new_dirs):
            return False
    return True


def _was_there(old_idx, what, item, tol):
    """True when the old lines already had this geometry at this spot: it is another feature that stayed, never
    the moved one."""
    if old_idx is None:
        return False
    if what == 'p':
        pu, pv = item
        return any(old_idx.points[i][2] == 'vertex' and math.hypot(old_idx.points[i][0] - pu,
                                                                     old_idx.points[i][1] - pv) <= tol
                   for i in old_idx.near(pu, pv, tol, 'p'))
    if what == 'r':
        return any(math.hypot(old_idx.rounds[i]['c'][0] - item['c'][0], old_idx.rounds[i]['c'][1] - item['c'][1])
                   <= tol and abs(old_idx.rounds[i]['r'] - item['r']) <= tol
                   for i in old_idx.near(item['c'][0], item['c'][1], tol, 'r'))
    a, b = item['a'], item['b']
    mu, mv = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
    for i in old_idx.near(mu, mv, tol + math.hypot(b[0] - a[0], b[1] - a[1]) / 2.0, 'e'):
        e = old_idx.edges[i]
        if ((math.hypot(e['a'][0] - a[0], e['a'][1] - a[1]) <= tol and math.hypot(e['b'][0] - b[0], e['b'][1] - b[1]) <= tol)
                or (math.hypot(e['a'][0] - b[0], e['a'][1] - b[1]) <= tol
                    and math.hypot(e['b'][0] - a[0], e['b'][1] - a[1]) <= tol)):
            return True
    return False


def find_again(anchor, idx, old_size=None, old_idx=None):
    """(new anchor, 'kept' | 'moved') for an anchor in a view drawn again from a changed model, or (anchor, 'lost').

    kept: the same geometry is where it was. moved: the same kind of geometry (a corner with the same edges
    leaving it, a circle of the same size, an edge in the same direction) is the nearest one within a quarter of
    the view's size, and no other is nearly as near. With the old lines (old_idx), geometry that was already
    there before the change belongs to another feature and is never taken as the moved one: a filled hole is
    lost, not moved onto its neighbour."""
    kind = anchor.get('kind')
    u, v = float(anchor['u']), float(anchor['v'])
    size = max(idx.size, old_size or 0.0)
    exact = size * 1e-5 + 1e-4
    reach = size * SEARCH_FRAC
    same_spot = size * 1e-4 + 1e-3
    out = dict(anchor)
    out.pop('lost', None)

    def pick(cands, what=None):
        cands = [c for c in cands if c[0] <= exact or what is None
                 or not _was_there(old_idx, what, c[2] if len(c) > 2 else c[1], same_spot)]
        cands.sort(key=lambda c: c[0])
        if not cands:
            return None
        if cands[0][0] <= exact:
            return cands[0][1], 'kept'
        if len(cands) > 1 and cands[1][0] < cands[0][0] * 1.15 + exact:
            return None   # two just as near: not sure which
        return cands[0][1], 'moved'

    if kind == 'vertex':
        cands = []
        for i in idx.near(u, v, reach, 'p'):
            pu, pv, pk, _info = idx.points[i]
            if pk != 'vertex':
                continue
            d = math.hypot(pu - u, pv - v)
            if d > reach:
                continue
            if d > exact and not _corner_match(anchor.get('dirs'), idx.corner_dirs(pu, pv, idx.size * 1e-4 + 1e-6)):
                continue
            cands.append((d, (pu, pv)))
        got = pick(cands, 'p')
        if got:
            (pu, pv), how = got
            out['u'], out['v'] = round(pu, 5), round(pv, 5)
            return out, how
    elif kind in ('center',) + ROUND_KINDS:
        r = float(anchor.get('r') or 0.0)
        same_r, same_c = [], []
        for i in idx.near(u, v, reach, 'r'):
            rr = idx.rounds[i]
            if kind == 'circle' and rr['kind'] not in ('circle', 'arc'):       # a 'center' may be any round's (ADR-290)
                continue
            if kind in ('arc', 'ellipse') and rr['kind'] != kind:
                continue
            d = math.hypot(rr['c'][0] - u, rr['c'][1] - v)
            if d > reach:
                continue
            if abs(rr['r'] - r) <= max(1e-3, 1e-4 * r):
                same_r.append((d, rr))
            elif d <= exact:
                same_c.append((d, rr))
        got = pick(same_r, 'r') or pick(same_c)
        if got:
            rr, how = got
            if how == 'kept' and abs(rr['r'] - r) > max(1e-3, 1e-4 * r):
                how = 'moved'   # same centre, new size (a hole drilled bigger)
            out['u'], out['v'], out['r'] = round(rr['c'][0], 5), round(rr['c'][1], 5), round(rr['r'], 5)
            for k in ('a0', 'a1', 'rx', 'ry', 'rot'):
                if k in rr:
                    out[k] = round(rr[k], 5)
            return out, how
    elif kind == 'edge':
        a, b = anchor['a'], anchor['b']
        d0 = _dir_deg(b[0] - a[0], b[1] - a[1])
        cands = []
        for i in idx.near(u, v, reach, 'e'):
            e = idx.edges[i]
            de = _dir_deg(e['b'][0] - e['a'][0], e['b'][1] - e['a'][1])
            if min(abs(de - d0), 180.0 - abs(de - d0)) > 2.0:
                continue
            d, t = _seg_distance(e['a'], e['b'], u, v)
            if d <= reach:
                cands.append((d, (e, t), e))
        got = pick(cands, 'e')
        if got:
            (e, t), how = got
            out['a'], out['b'] = [round(x, 5) for x in e['a']], [round(x, 5) for x in e['b']]
            out['u'] = round(e['a'][0] + t * (e['b'][0] - e['a'][0]), 5)
            out['v'] = round(e['a'][1] + t * (e['b'][1] - e['a'][1]), 5)
            out['t'] = round(t, 5)
            return out, how
    else:  # a bare point: still on some line?
        tol = size * 2e-3 + 1e-3
        if idx.nearest_edge(u, v, tol) or idx.nearest_round(u, v, tol) or idx.nearest_point(u, v, tol):
            return out, 'kept'
    lost = dict(anchor)
    lost['lost'] = True
    return lost, 'lost'


def _overall_again(doc, el, old, new, scale, geom=None):
    """An automatic overall size (`ad-w`, `ad-h`, `ad-d`, sheet2d.autodims) measures the view's outline: its ends go
    to the same sides of the new outline, each at the drawn edge nearest the dimension line (autodims.edge_point,
    ADR-218), and the size it prints is measured again (ADR-183). A size the engineer typed stays, and the dimension
    line keeps its distance from the view. None when it is not one, or when the engineer has put an end somewhere
    else."""
    p1, p2 = (el.get('anchors') or {}).get('p1'), (el.get('anchors') or {}).get('p2')
    if not str(el.get('id')).startswith('ad-') or not p1 or not p2 or el.get('value') in (None, ''):
        return None
    tol = SNAP_MM / scale + 1e-3          # `bind` puts an end on a line that is this close to the corner
    upright = el.get('orient') == 'v'
    axis, cross, lo = ('v', 'u', 2) if upright else ('u', 'v', 0)
    off = float(el.get('offset') or 10.0)
    side = ('left' if off >= 0 else 'right') if upright else ('above' if off >= 0 else 'below')
    low = side in ('left', 'below')
    c0 = 0 if upright else 2              # where the cross axis starts in an extent
    old_far, new_far = old[c0 + (0 if low else 1)], new[c0 + (0 if low else 1)]
    pick = min if low else max
    # how far out the dimension line is from the view, model units (canvas.dimension_layout's offset rule)
    line = pick(float(p1[cross]), float(p2[cross])) + (-1.0 if upright else 1.0) * off / scale
    out, moved = {}, False
    from .autodims import edge_point, overall_text
    for key, a in (('p1', p1), ('p2', p2)):
        i = min((lo, lo + 1), key=lambda i: abs(float(a[axis]) - old[i]))
        if abs(float(a[axis]) - old[i]) > tol:
            return None
        at = {axis: round(new[i], 5), cross: round(float(a[cross]) + new_far - old_far, 5)}
        if geom is not None:
            pt = edge_point(geom, 'v' if upright else 'h', 'min' if i == lo else 'max', side, scale)
            at = {'u': round(pt[0], 5), 'v': round(pt[1], 5)}
        moved = moved or abs(new[i] - old[i]) > 1e-3
        out[key] = dict(at, kind='point', u0=a['u'], v0=a['v'])       # u0, v0: reanchor writes it again
    ends = pick(out['p1'][cross], out['p2'][cross])
    el['offset'] = round((-1.0 if upright else 1.0) * (line + new_far - old_far - ends) * scale, 4) or el['offset']
    from .units import from_mm, places_text, shown_units
    units = shown_units(doc.properties)
    decimals = 1 if (el.get('tol') or {}).get('kind') == 'ref' else 2      # as autodims.overall_dims prints them
    said = str(el['value'])         # the old size at its own decimals, which the model may have typed for the old size only
    if places_text(from_mm(old[lo + 1] - old[lo], units), len(said.partition('.')[2])).lstrip('0') == said.lstrip('0'):
        el['value'] = overall_text(geom, el.get('orient'), new[lo:lo + 2], units, decimals)
    el['anchors'] = out
    return 'moved' if moved else 'kept'


def reattach(doc, view_id, old_size=None, old_idx=None):
    """Find every anchor on view `view_id` again in its new lines (call after the view is drawn again from a
    changed model). Returns {'kept': [ids], 'moved': [ids], 'lost': [ids]}; lost anchors are flagged."""
    views = views_of(doc)
    report = {'kept': [], 'moved': [], 'lost': []}
    hit = views.get(view_id)
    if hit is None:
        return report
    place = view_place(doc, hit[0], hit[1])
    if place is None:
        return report
    idx = snap_index(place['geom'])
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if (el.get('bind') or {}).get('view') != view_id:
                continue
            how = _overall_again(doc, el, old_idx.extent, idx.extent, place['s'], place['geom']) \
                if old_idx is not None else None
            if how:
                report[how].append(el.get('id'))
                continue
            worst = 'kept'
            anchors = el.get('anchors') or {}
            for key, a in list(anchors.items()):
                new, how = find_again(a, idx, old_size, old_idx)
                if how != 'lost':
                    new['u0'], new['v0'] = a['u'], a['v']   # the text follows a moved anchor (_write)
                anchors[key] = new
                if how == 'lost' or (how == 'moved' and worst == 'kept'):
                    worst = how
            report[worst].append(el.get('id'))
    return report


def lost_annotations(doc):
    """[(element, sheet, [anchor keys])] for every annotation with an anchor that lost its geometry."""
    out = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            keys = [k for k, a in (el.get('anchors') or {}).items() if a.get('lost')]
            if keys:
                out.append((el, sheet, keys))
    return out


NAMES = {'dim': 'dimension', 'hole': 'hole callout', 'balloon': 'balloon', 'note_flag': 'note flag',
         'center_mark': 'center mark', 'weld': 'weld symbol'}


def anchor_warnings(doc):
    from .model import item_of
    return ['%s %s lost its model geometry after the model changed: pick it again or delete it'
            % (NAMES.get(el.get('type'), el.get('type')), el.get('id')) for el, _s, _k in lost_annotations(doc)] + \
        ['The balloon for BOM item %s points at a part that does not show in its view: put one on another view or delete it'
         % item_of(doc, el.get('bom_key')) for sheet in doc.sheets for el in sheet.get('elements') or []
         if el.get('type') == 'balloon' and el.get('off')]
