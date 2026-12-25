"""The angled flats of a bent part, as equations: what a size on the formed views says about each (ADR-318).

Port of handbuilt-cad `drawing/angled.py` (read-only source, ADR-009; DRAWING-RULES 80). `sheet2d.angledflat` solves them.

A bent flat that is not square to X, Y or Z is fixed by its angle (the bend table has it), its place, and the place of its free end.
Thickness, radius and angles are known, so every place a size can go to is one linear equation in those unknowns:

    'c0', 'c1' ...   how far each flat stands from the origin, along its own normal
    'e0', 'e1' ...   how far each free end reaches, along its flat

    angled_flats(...)  ->  {} when every flat is square to an axis, else
    {'square': [c], 'flats': [c], 'ends': [[e, c]],     the flats a square size fixes, the angled ones, and their free ends
     'free': [row],                                     what a fold flat onto itself says with no size
     'pts': [{'kind', 'k', 'x', 'p', 'row', 'along', 'legs'}]}

A point of `pts` is a place a size can go to: at `x` along axis `k` (0 | 1 | 2), `row` = {unknown: factor}. Its kind: 'end' a corner of a
free end, 'top' the outermost point of a bend along k, 'meet' the sharp corner the two outside faces of a bend (`legs`: where each stops)
would make, 'start' a place on a bend no size is added to, though one that is there counts.
"""
import math

import numpy as np

TOL = 0.01
FAR = 135.0         # past this bend angle (degrees) the two faces meet too far off the part to size to
CLOSE = 0.05        # mm: a size this close to a face or a corner is that one's, not a bend line's


class _Flats:
    def __init__(self, t):
        self.t, self.planes, self.ends, self.pts, self.free = t, [], [], [], []

    def plane(self, f):
        """The number of the flat a face is one side of: its normal, and where the middle of the sheet stands along it."""
        n = f.n * np.sign(next(x for x in f.n if abs(x) > 1e-6))
        c = float((f.o - f.n * self.t / 2) @ n)
        for i, (m, d) in enumerate(self.planes):
            if m @ n > 1 - 1e-9 and abs(c - d) < TOL:
                return i
        self.planes.append((n, c))
        return len(self.planes) - 1

    def put(self, kind, k, p, row, along, legs=()):
        self.pts.append({'kind': kind, 'k': k, 'x': float(p[k]), 'p': _list(p), 'row': row, 'along': _list(along), 'legs': [_list(q) for q in legs]})

    def end(self, f, edge, d, bent, edge_of):
        """The free end of a flat, across from the bend (along d) it hangs on by this edge. bent: its edges that bend on."""
        m = np.cross(f.n, d)
        m = m / np.linalg.norm(m)
        if float((f.o - edge_of(f.edges[edge]).at(.5)) @ m) < 0:
            m = -m
        pts = [(edge_of(e).at(q), i) for i, e in enumerate(f.edges) for q in (0, .5, 1)]
        top = max(float(p @ m) for p, _i in pts)
        at = [(p, i) for p, i in pts if abs(float(p @ m) - top) < 1e-3]
        if any(i in bent for _p, i in at):              # it bends on from there: the next flat's place says it
            return
        a = self.plane(f)
        i = next((i for i, (b, w, r) in enumerate(self.ends) if a == b and w @ m > 1 - 1e-9 and abs(r - top) < 1.5 * self.t), None)
        if i is None:
            self.ends.append((a, m, top))
            i = len(self.ends) - 1
        n, p = self.planes[a][0], np.mean([p for p, _i in at], axis=0)
        for k in range(3):
            if abs(d[k]) < 1e-6:
                self.put('end', k, p, {'c%d' % a: float(n[k]), 'e%d' % i: float(m[k])}, d)

    def bend(self, g, f, h):
        """The places on a bend's face g between the flat faces f and h: where it starts and stops, its outermost point along an
        axis, and where the two faces would meet."""
        a, b = self.plane(f), self.plane(h)
        s = -1.0 if g.concave else 1.0
        u, v = s * f.n, s * h.n
        na, nb = self.planes[a][0], self.planes[b][0]
        if a == b or abs(na @ nb) > 1 - 1e-6:
            if a != b:
                self.free.append({'c%d' % a: 1.0, 'c%d' % b: -float(np.sign(na @ nb))})     # folded flat onto itself: the radius says it
            return
        c = g.c + float((g.mid - g.c) @ g.d) * g.d
        turned = np.linalg.inv(np.array([na, nb, g.d]))
        turn = math.acos(np.clip(u @ v, -1, 1))
        lo, hi, meet = c + g.r * u, c + g.r * v, c + g.r * (u + v) / (1 + u @ v)
        for k in range(3):
            if abs(g.d[k]) > 1e-6:
                continue
            row = {'c%d' % a: float(turned[k, 0]), 'c%d' % b: float(turned[k, 1])}
            for kind, p in [('start', lo), ('start', hi), ('meet' if s > 0 and math.degrees(turn) <= FAR else 'start', meet)]:
                self.put(kind, k, p, row, g.d, (lo, hi))
            for way in (1.0, -1.0):
                w = way * np.eye(3)[k]
                x, y = math.acos(np.clip(u @ w, -1, 1)), math.acos(np.clip(w @ v, -1, 1))
                if abs(x + y - turn) < 1e-6 and min(x, y) > 1e-3:
                    self.put('top' if s > 0 else 'start', k, c + g.r * w, row, g.d, (lo, hi))


def _list(p):
    return [float(x) for x in p]


def angled_flats(faces, near, t, skins, bends, edge_of):
    """The equations (see the top of this file). faces: `unfold._Face` list; near: its `_Near`; t: the sheet's thickness; skins: the
    numbers of the flat faces of the sheet; bends: of the bend faces; edge_of: `unfold._Edge`."""
    square = lambda n: max(abs(n)) > 1 - 1e-6
    if all(square(faces[i].n) for i in skins):
        return {}
    got, skins = _Flats(t), set(skins)
    touch = lambda i: {n: j for n, e in enumerate(faces[i].edges) for j in near.find(e) if j in bends and abs(float(faces[j].d @ faces[i].n)) < 1e-6}
    of = {i: touch(i) for i in sorted(skins)}
    for j in sorted(bends):
        on = {i: n for i in of for n, b in of[i].items() if b == j}
        for i, n in on.items():
            got.end(faces[i], n, faces[j].d, of[i], edge_of)
        rows = list(on)
        for a in range(len(rows)):
            for b in range(a):
                got.bend(faces[j], faces[rows[b]], faces[rows[a]])
    real = [(k, float(faces[i].o[k])) for i in skins for k in range(3) if abs(faces[i].n[k]) > 1 - 1e-6]
    real += [(q['k'], q['x']) for q in got.pts if q['kind'] in ('end', 'top')]
    flats = ['c%d' % i for i, (n, _c) in enumerate(got.planes) if not square(n)]
    pts = [q for q in got.pts if any(c in q['row'] for c in flats) and not (
        q['kind'] == 'start' and any(k == q['k'] and 1e-3 < abs(x - q['x']) < CLOSE for k, x in real))]
    used = {v for q in pts for v in q['row']}
    return {'square': ['c%d' % i for i, (n, _c) in enumerate(got.planes) if square(n)], 'flats': [c for c in flats if c in used],
            'ends': [['e%d' % i, 'c%d' % e[0]] for i, e in enumerate(got.ends) if 'c%d' % e[0] in flats and 'e%d' % i in used],
            'free': got.free, 'pts': pts}
