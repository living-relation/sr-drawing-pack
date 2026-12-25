"""Slots and cut-outs in a sheet metal blank: what each one is, and the places a shop needs to cut it (handbuilt-cad DRAWING-RULES 81a, its
`drawing/cutouts.py`; ADR-308). A round hole is not handled here (`sheetmetal._circle_of`).

read(edges) -> {
    'kind'      'slot' (round ends) or 'shape' (all else, a rectangle too)
    'c'         the centre that places a slot, None for a shape
    'w', 'h'    a slot's width and overall length
    'lean'      degrees a slot leans from level, None when it is level or upright
    'at'        [(x | None, y | None)] the points ordinates place it by; None: that place is not needed
    'anchors'   ([(x, y, centre)], [(y, x, centre)]) where the lines of those ordinates meet it, across and up (rule 62a); centre: on a centre mark
    'radii'     [(radius, a point on the arc)] of a shape
    'centers'   [(centre, radius)] of a shape's arcs that are no rounded corner
    'sharp'     a rounded corner between angled sides is placed as if sharp
    'meet'      [(point, point)] thin lines that carry its two sides on to that corner
    'odd'       it has a side that is no arc and no straight line, so no size can give it
    'poly'      points along its edge}
"""
import math

TOL = 2e-3              # mm: the same point, line, centre or radius
LEVEL = 0.005           # degrees


class _Side:
    """One side, walked from p to q: a line, an arc (centre c, radius r, sweep in radians, + is counterclockwise) or another curve."""
    def __init__(self, kind, p, q, c=None, r=None, sweep=0.0, pts=()):
        self.kind, self.p, self.q, self.c, self.r, self.sweep, self.pts = kind, tuple(p), tuple(q), c, r, sweep, list(pts)

    def back(self):
        return _Side(self.kind, self.q, self.p, self.c, self.r, -self.sweep, self.pts[::-1])

    def on(self, t):
        a = math.atan2(self.p[1] - self.c[1], self.p[0] - self.c[0]) + self.sweep * t
        return (self.c[0] + self.r * math.cos(a), self.c[1] + self.r * math.sin(a))

    def points(self):
        """Points along it, its end left out."""
        if self.kind == 'curve':
            return self.pts[:-1]
        if self.kind == 'line':
            return [self.p]
        n = max(2, int(abs(self.sweep) / math.radians(2)))
        return [self.on(i / n) for i in range(n)]

    def way(self, end):
        """The direction of travel at its start (0) or its end (1)."""
        if self.kind == 'arc':
            x, y = self.q if end else self.p
            s = 1.0 if self.sweep > 0 else -1.0
            d = (-(y - self.c[1]) * s, (x - self.c[0]) * s)
        elif self.kind == 'curve':
            a, b = self.pts[-2:] if end else self.pts[:2]
            d = _sub(b, a)
        else:
            d = _sub(self.q, self.p)
        n = max(math.hypot(*d), 1e-12)
        return (d[0] / n, d[1] / n)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _turn(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _sides(edges):
    """The sides in order round the opening, whichever way each edge was made; pieces of one line or one arc are joined."""
    todo = []
    for e in edges:
        if e['kind'] == 'line':
            todo.append(_Side('line', e['a'], e['b']))
        elif e['kind'] == 'arc':
            p, q = ((e['c'][0] + e['r'] * math.cos(a), e['c'][1] + e['r'] * math.sin(a)) for a in (e['a0'], e['a1']))
            todo.append(_Side('arc', p, q, tuple(e['c']), e['r'], e['a1'] - e['a0']))
        else:
            todo.append(_Side('curve', e['pts'][0], e['pts'][-1], pts=[tuple(p) for p in e['pts']]))
    out = [todo.pop(0)]
    while todo:
        at = out[-1].q
        i, turned = min(((i, t) for i in range(len(todo)) for t in (0, 1)), key=lambda k: math.dist(todo[k[0]].q if k[1] else todo[k[0]].p, at))
        side = todo.pop(i)
        out.append(side.back() if turned else side)
    i = 0
    while len(out) > 1 and i < len(out):
        j = (i + 1) % len(out)
        one = _joined(out[i], out[j])
        if one:
            out[i] = one
            del out[j]
            i = max(0, i - 1 - (j < i))
        else:
            i += 1
    return out


def _joined(a, b):
    if a.kind == b.kind == 'line' and abs(_turn(a.way(1), _sub(b.q, a.p))) < TOL and _dot(a.way(1), b.way(0)) > 0:
        return _Side('line', a.p, b.q)
    if a.kind == b.kind == 'arc' and math.dist(a.c, b.c) < TOL and abs(a.r - b.r) < TOL and a.sweep * b.sweep > 0:
        return _Side('arc', a.p, b.q, a.c, a.r, a.sweep + b.sweep)
    return None


def _meet(a, b):
    """Where two straight sides would meet, or None."""
    d, e = a.way(1), b.way(0)
    k = _turn(d, e)
    if abs(k) <= 1e-3:
        return None
    t = _turn(_sub(b.p, a.p), e) / k
    return (a.p[0] + d[0] * t, a.p[1] + d[1] * t)


def long_ends(q):
    """Both ends of a slot."""
    p = max(q['poly'], key=lambda p: math.dist(p, q['c']))
    return p, (2 * q['c'][0] - p[0], 2 * q['c'][1] - p[1])


def lean(d):
    """Degrees a direction leans from level, 0 to 90; None when it is level or upright."""
    a = abs(math.degrees(math.atan2(d[1], d[0]))) % 180
    a = min(a, 180 - a)
    return None if min(a, 90 - a) < LEVEL else a


def read(edges):
    sides = _sides(edges)
    arcs, lines = [s for s in sides if s.kind == 'arc'], [s for s in sides if s.kind == 'line']
    out = {'kind': 'shape', 'c': None, 'w': None, 'h': None, 'lean': None, 'at': [], 'radii': [], 'centers': [], 'sharp': False, 'meet': [],
           'odd': any(s.kind == 'curve' for s in sides), 'poly': [p for s in sides for p in s.points()]}
    if len(sides) == 4 and len(arcs) == len(lines) == 2 and sides[0].kind != sides[1].kind and abs(arcs[0].r - arcs[1].r) < TOL and \
            all(abs(abs(s.sweep) - math.pi) < 1e-3 for s in arcs) and arcs[0].sweep * arcs[1].sweep > 0:
        a, b = arcs[0].c, arcs[1].c
        c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        w = 2 * arcs[0].r
        return dict(out, kind='slot', c=c, w=w, h=math.dist(a, b) + w, lean=lean(_sub(b, a)), at=[c], anchors=([c + (True,)], [c[::-1] + (True,)]))
    smooth = lambda a, b: _dot(a.way(1), b.way(0)) > 1 - 1e-5
    corners, fillets = [], []
    for i, s in enumerate(sides):
        a, b = sides[i - 1], sides[(i + 1) % len(sides)]
        if s.kind == 'arc' and a.kind == b.kind == 'line' and smooth(a, s) and smooth(s, b) and abs(s.sweep) < math.radians(179) and _meet(a, b):
            corners.append(_meet(a, b))
            fillets.append(s)
            if any(min(abs(v) for v in q.way(1)) > 1e-6 for q in (a, b)):
                out['sharp'] = True
                out['meet'] += [(a.q, corners[-1]), (b.p, corners[-1])]
    rounds = [s for s in arcs if s not in fillets]
    for a, b in zip(sides, sides[1:] + sides[:1]):
        if a in fillets or b in fillets or smooth(a, b) and 'curve' not in (a.kind, b.kind):
            continue
        p = list(a.q)
        straight = b if a in rounds else a
        if (a in rounds) != (b in rounds) and straight.kind == 'line':
            d = straight.way(1)
            free = next((k for k in (0, 1) if abs(d[1 - k]) < 1e-6), None)
            if free is not None:
                p[free] = None              # the arc and that side's own place say where it ends
        corners.append(tuple(p))
    out['at'] = corners + [s.c for s in rounds]
    out['radii'] = [(s.r, s.on(.5)) for s in fillets + rounds]
    out['centers'] = [(s.c, s.r) for s in rounds]
    if out['odd']:                          # at least how far it reaches
        out['at'] += [tuple(f(p[k] for p in out['poly']) for k in (0, 1)) for f in (min, max)]
    out['anchors'] = tuple(_anchors(out, lines, k) for k in (0, 1))
    return out


def _anchors(cut, lines, k):
    """[(place, where on the other axis, on a centre mark)]. A level or upright side gives both its ends, so that the line meets the side
    itself, not the sharp corner it was cut from."""
    out = []
    for p in cut['at']:
        if p[k] is None:
            continue
        side = [q[1 - k] for s in lines if abs(s.p[k] - s.q[k]) < TOL and abs(s.p[k] - p[k]) < TOL for q in (s.p, s.q)]
        if any(p == c for c, _r in cut['centers']):
            out.append((p[k], p[1 - k], True))
        elif side:
            out += [(p[k], q, False) for q in side]
        elif cut['odd'] or p[1 - k] is None:        # how far a curve reaches: its own point there
            out.append((p[k], min(cut['poly'], key=lambda q: abs(q[k] - p[k]))[1 - k], False))
        else:
            out.append((p[k], p[1 - k], False))
    return out


def edge_toward(poly, c, to):
    """Where the straight line from c to a point outside first leaves the shape: where a leader's arrow ends."""
    best = None
    d = _sub(to, c)
    for p, q in zip(poly, poly[1:] + poly[:1]):
        e = _sub(q, p)
        k = _turn(d, e)
        if abs(k) > 1e-12:
            t, u = _turn(_sub(p, c), e) / k, _turn(_sub(p, c), d) / k
            if t > 0 and -1e-9 <= u <= 1 + 1e-9 and (best is None or t < best):
                best = t
    return (c[0] + d[0] * best, c[1] + d[1] * best) if best is not None else c


def inside(poly):
    """A point inside the shape: its middle, or the middle of the longest level cut through it."""
    c = tuple((min(p[k] for p in poly) + max(p[k] for p in poly)) / 2 for k in (0, 1))
    xs = sorted(p[0] + (c[1] - p[1]) * (q[0] - p[0]) / (q[1] - p[1]) for p, q in zip(poly, poly[1:] + poly[:1]) if (p[1] > c[1]) != (q[1] > c[1]))
    spans = [(b - a, a, b) for a, b in zip(xs[::2], xs[1::2])]
    if not spans or any(a < c[0] < b for _n, a, b in spans):
        return c
    _n, a, b = max(spans)
    return ((a + b) / 2, c[1])
