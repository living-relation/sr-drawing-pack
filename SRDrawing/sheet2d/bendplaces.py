"""Which places on a flat pattern depend on a bend (handbuilt-cad DRAWING-RULES 50a, ADR-326).

A size with a bend between its two ends is worked out from the bend allowance, so from the K factor. No feature of the model has it,
and it can still land on a round number. It prints the drawing's normal decimals, never "the model's own". Any other size on the
blank keeps the model's. Fusion works its flat pattern out the same way, so nothing differs when it comes from there; the shop file
keeps the exact shape.

A bend line cuts the blank in two. A different K factor moves everything on one side away from the other, square to the line. So a
size depends on a bend when its two ends move apart along it. Plain Python.
"""
import math

from . import gauges as G
from .units import worked

NEAR = 0.5          # mm: a bend line's end lies on the outline
MOVES = 0.01        # mm


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _on(loop, p):
    """(distance, where along the loop: corner number and part of its edge) of the loop's point nearest to p."""
    best = (math.inf, 0.0)
    for i, (a, b) in enumerate(zip(loop, loop[1:] + loop[:1])):
        d = (b[0] - a[0], b[1] - a[1])
        n = d[0] ** 2 + d[1] ** 2
        t = min(max(((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / n, 0.0), 1.0) if n > 1e-18 else 0.0
        best = min(best, (math.dist(p, (a[0] + t * d[0], a[1] + t * d[1])), i + t))
    return best


def _reach(loop, p, d):
    """Where the line from p along d meets the loop first."""
    hits = []
    for a, b in zip(loop, loop[1:] + loop[:1]):
        e, w = (b[0] - a[0], b[1] - a[1]), (a[0] - p[0], a[1] - p[1])
        n = _cross(d, e)
        if abs(n) > 1e-12 and -1e-9 <= _cross(w, d) / n <= 1 + 1e-9 and _cross(w, e) / n > -NEAR:
            hits.append(_cross(w, e) / n)
    t = min(hits, default=0.0)
    return (p[0] + t * d[0], p[1] + t * d[1])


def _split(loop, p, q):
    """The two parts of the area inside a loop, cut along the line from p to q."""
    i, j = _on(loop, p)[1], _on(loop, q)[1]
    if i > j:
        i, j, p, q = j, i, q, p
    one = [p] + [loop[n % len(loop)] for n in range(math.floor(i) + 1, math.floor(j) + 1)] + [q]
    return one, [q] + [loop[n % len(loop)] for n in range(math.floor(j) + 1, math.floor(i) + 1 + len(loop))] + [p]


def _area(loop):
    return abs(sum(_cross(a, b) for a, b in zip(loop, loop[1:] + loop[:1]))) / 2


def _off(loop, p):
    """How far p is outside a loop, 0 inside it."""
    from .sheetmetal import _inside
    return 0.0 if _inside(loop, p) else _on(loop, p)[0]


class _Bend:
    def __init__(self, st, b, loops):
        from .sheetmetal import bend_radius
        p, q = b['p0'], b['p1']
        L = max(math.dist(p, q), 1e-9)
        d = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
        self.at, self.n = p, (-d[1], d[0])
        self.wide = G.bend_allowance(b['angle'], bend_radius(st, b) or 0.0, st['t_mm'], st['k'])
        loop = next((lp for lp in loops if max(_on(lp, p)[0], _on(lp, q)[0]) < NEAR), None)
        inner = loop is not None and loop is not loops[0]           # a tab cut free inside the part
        if loop is None:                    # a hole on the line cuts it short: on to the outline
            loop, p, q = loops[0], _reach(loops[0], p, (-d[0], -d[1])), _reach(loops[0], q, d)
        one, two = _split(loop, p, q)
        self.flange = one if _area(one) <= _area(two) else two
        self.rest = None if inner else two if self.flange is one else one
        far = max((sum((a - b) * n for a, b, n in zip(c, p, self.n)) for c in self.flange), key=abs)
        if far < 0:                         # n points at the flange
            self.n = (-self.n[0], -self.n[1])
        self.span = [sum(a * b for a, b in zip(e, d)) for e in (p, q)]
        self.d = d

    def share(self, p):
        """How much of the bend lies between the fixed side and p: 0, 1, or a part of it on the bend itself."""
        off = sum((a - b) * n for a, b, n in zip(p, self.at, self.n))
        if abs(off) < self.wide / 2 and self.span[0] - NEAR < sum(a * b for a, b in zip(p, self.d)) < self.span[1] + NEAR:
            return 0.5 + off / self.wide
        own = _off(self.flange, p)
        if self.rest is None:
            return float(own < 1e-6)
        rest = _off(self.rest, p)
        return float(off > 0 if abs(own - rest) < 1e-6 else own < rest)        # both have the end of a notch cut past the bend line


def _bends(st):
    if '_bend_places' not in st:
        from .sheetmetal import loop_points
        loops = [st['blank']['poly']] + [loop_points(lp) for lp in st['blank']['cutouts']]
        st['_bend_places'] = [_Bend(st, b, loops) for b in st['bends']]
    return st['_bend_places']


def _moved(st, p, k):
    """How far the bends hold blank point p off the fixed side, across (0) or up (1)."""
    return sum(b.share(p) * b.n[k] * b.wide for b in _bends(st))


def worked_out(st, p, k):
    """True when the place of blank point p across (k 0) or up (1) from 0,0 depends on a bend."""
    if not st.get('bend_places') or not st['bends']:
        return False
    if '_zero' not in st:           # the metal the 0 line touches
        st['_zero'] = [{round(_moved(st, p, i), 3) for p in st['blank']['poly'] if p[i] < 0.02} for i in (0, 1)]
    return all(abs(_moved(st, p, k) - z) > MOVES for z in st['_zero'][k])


def crosses(st, p, q):
    """True when a size between two blank points depends on a bend."""
    return bool(st.get('bend_places')) and bool(st['bends']) and any(abs(_moved(st, p, k) - _moved(st, q, k)) > MOVES for k in (0, 1))


def units_at(st, p, k):
    """The drawing's units as the place of blank point p from 0,0 prints them."""
    return worked(st['units']) if worked_out(st, p, k) else st['units']


def units_between(st, p, q):
    """The drawing's units as a size from p to q prints them."""
    return worked(st['units']) if crosses(st, p, q) else st['units']


def dimension_units(doc, el, units):
    """The units a placed dimension prints in: those of a size that depends on a bend when it runs across one on the flat pattern."""
    from . import sheetmetal
    anchors, view = el.get('anchors') or {}, (el.get('bind') or {}).get('view')
    p, q = (anchors.get(k) for k in ('p1', 'p2'))
    st = sheetmetal.state(doc.properties) if p and q and (el.get('measure') or 'linear') == 'linear' else None
    if not st or not st['bend_places'] or not st['blank'] or not any(
            e.get('id') == view and e.get('kind') == 'flat' for sheet in doc.sheets for e in sheet.get('elements') or []):
        return units
    ends = [(float(a['u']), float(a['v'])) for a in (p, q)]
    ways = {'h': (0,), 'v': (1,)}.get(el.get('orient'), (0, 1))
    return worked(units) if st['bends'] and any(abs(_moved(st, ends[0], k) - _moved(st, ends[1], k)) > MOVES for k in ways) else units
