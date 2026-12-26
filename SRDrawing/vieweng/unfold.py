"""The blank and the bend list of a bent sheet metal part, unfolded from its exact faces (ADR-268).

Port of handbuilt-cad `drawing/unfold.py` (read-only source, ADR-009; DRAWING-RULES 86a). Plain OCP and numpy.

    unfold(solid, k)  ->  {'loops', 'bends', 't', 'radii', 'warnings'}     lengths in model mm, the blank's own plane

`loops` and `bends` are what Fusion's flat pattern gives (`fusion_read._flat_facts`), each bend with its own inside radius 'r'.

1. Thickness: a ray from every flat face through the metal; the thickness most of the area has is the sheet's.
2. From the largest flat face that looks up (the top view's side; none does: the largest one), walk over every smooth joint: flat
   face, bend, flat face. A bend is a cylinder with a second one on the same axis one thickness away. Once per skin.
3. Each face is laid flat at the neutral fibre: a bend of angle A takes A (R + K t). Lines stay lines, circles stay circles.
4. Checks: both skins give one outline, the blank does not overlap itself, and the skins cover the solid's whole volume.
   Anything else raises UnfoldError with the reason: a blank is never guessed.
"""
import math

import numpy as np

from .angled import angled_flats

TOL = 0.01              # mm: thickness and coaxial match, and how closely two walks must agree
SMOOTH = math.cos(math.radians(1.0))        # normals this close: a tangent joint
WIDE = 0.1              # mm: the two skins' outlines may differ by a sliver up to this wide
VOLUME = 0.003          # share of the solid's volume the unfold may miss (small edge breaks, shallow marks)


class UnfoldError(ValueError):
    """The bent model cannot be unfolded reliably; the message says why and where."""


def _at(p):
    return '(' + ', '.join('%.1f' % x for x in p) + ')'


def _xyz(p):
    return np.array([p.X(), p.Y(), p.Z()], float)


def _shapes(shape, what):
    from OCP import TopAbs
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    to, out = _cast(TopoDS, what), []
    ex = TopExp_Explorer(shape, getattr(TopAbs, 'TopAbs_' + what.upper()))
    while ex.More():
        out.append(to(ex.Current()))
        ex.Next()
    return out


class _Edge:
    def __init__(self, e):
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.GCPnts import GCPnts_AbscissaPoint
        from OCP.GeomAbs import GeomAbs_Line
        self.e, self.c = e, BRepAdaptor_Curve(e)
        self.t0, self.t1 = self.c.FirstParameter(), self.c.LastParameter()
        self.line = self.c.GetType() == GeomAbs_Line
        length = getattr(GCPnts_AbscissaPoint, 'Length_s', None) or GCPnts_AbscissaPoint.Length
        self.length = length(self.c)

    def at(self, q):
        return _xyz(self.c.Value(self.t0 + (self.t1 - self.t0) * q))


class _Face:
    """What the walk needs to know about one face of the solid."""
    def __init__(self, f):
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.BRepTools import BRepTools
        from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Sphere, GeomAbs_Torus
        from OCP.TopAbs import TopAbs_REVERSED
        self.f, self.s, self.t = f, BRepAdaptor_Surface(f), None
        self.kind = {GeomAbs_Plane: 'plane', GeomAbs_Cylinder: 'cylinder', GeomAbs_Torus: 'torus',
                     GeomAbs_Sphere: 'sphere'}.get(self.s.GetType(), 'curved')
        self.sign = -1.0 if f.Orientation() == TopAbs_REVERSED else 1.0
        self.wires = [_shapes(w, 'Edge') for w in _shapes(f, 'Wire')]
        outer = (getattr(BRepTools, 'OuterWire_s', None) or BRepTools.OuterWire)(f)
        self.outer = next(i for i, w in enumerate(_shapes(f, 'Wire')) if w.IsSame(outer))
        self.edges = [e for w in self.wires for e in w]
        self.area = _area(f)
        if self.kind == 'plane':
            pl = self.s.Plane()
            n = _xyz(pl.Axis().Direction())
            self.n = n * self.sign * (1.0 if pl.Position().Direct() else -1.0)
            self.o = self.inside()
        elif self.kind == 'cylinder':
            c = self.s.Cylinder()
            self.c, self.d, self.r = _xyz(c.Axis().Location()), _xyz(c.Axis().Direction()), c.Radius()
            q = _xyz(self.s.Value((self.s.FirstUParameter() + self.s.LastUParameter()) / 2,
                                  (self.s.FirstVParameter() + self.s.LastVParameter()) / 2))
            self.mid, self.concave = q, float(np.dot(self._geo_normal(q), self.out(q))) < 0

    def out(self, p):
        w = p - self.c
        w = w - np.dot(w, self.d) * self.d
        return w / np.linalg.norm(w)

    def _geo_normal(self, p):
        from OCP.BRepGProp import BRepGProp_Face
        from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
        from OCP.gp import gp_Pnt, gp_Vec
        from OCP.BRep import BRep_Tool
        surf = (getattr(BRep_Tool, 'Surface_s', None) or BRep_Tool.Surface)(self.f)
        near = GeomAPI_ProjectPointOnSurf(gp_Pnt(*map(float, p)), surf)
        uv = near.LowerDistanceParameters()
        u, v = uv[-2:] if isinstance(uv, (tuple, list)) else (uv.U, uv.V)
        q, n = gp_Pnt(), gp_Vec()
        BRepGProp_Face(self.f).Normal(u, v, q, n)       # the face's own direction included
        n = _xyz(n)
        size = np.linalg.norm(n)
        return n / size if size > 1e-12 else n

    def normal(self, p):
        """The solid's outward normal at a point of the face."""
        if self.kind == 'plane':
            return self.n
        if self.kind == 'cylinder':
            return self.out(p) * (-1.0 if self.concave else 1.0)
        return self._geo_normal(p)

    def has(self, p, tol=1e-4):
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
        from OCP.gp import gp_Pnt
        d = BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, p))).Vertex(), self.f)
        return d.IsDone() and d.Value() <= tol

    def inside(self):
        """A point well inside a flat face, never in one of its holes: the middle of the longest stretch of metal on a few lines."""
        x = np.cross(self.n, [1, 0, 0] if abs(self.n[0]) < .9 else [0, 1, 0])
        x /= np.linalg.norm(x)
        y = np.cross(self.n, x)
        o = _Edge(self.edges[0]).at(0)
        segs = []
        for e in self.edges:
            e = _Edge(e)
            n = 1 if e.line else 24
            pts = [((e.at(i / n) - o) @ x, (e.at(i / n) - o) @ y) for i in range(n + 1)]
            segs += list(zip(pts, pts[1:]))
        lo, hi = min(p[1] for s in segs for p in s), max(p[1] for s in segs for p in s)
        best = (-1.0, None)
        for q in (.5, .31, .69, .13, .87, .04, .96):
            v = lo + (hi - lo) * q
            cuts = sorted(a[0] + (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1]) for a, b in segs if (a[1] > v) != (b[1] > v))
            for u0, u1 in zip(cuts[::2], cuts[1::2]):
                if u1 - u0 > 1.05 * best[0]:
                    best = (u1 - u0, o + x * (u0 + u1) / 2 + y * v)
        return best[1] if best[1] is not None else o

    def coaxial(self, g):
        w = g.c - self.c
        return abs(abs(np.dot(self.d, g.d)) - 1) < 1e-6 and np.linalg.norm(w - np.dot(w, self.d) * self.d) < TOL

    def same_cylinder(self, g):
        return g.kind == self.kind == 'cylinder' and self.coaxial(g) and abs(self.r - g.r) < TOL and self.concave == g.concave


def _area(shape):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    got = GProp_GProps()
    (getattr(BRepGProp, 'SurfaceProperties_s', None) or BRepGProp.SurfaceProperties)(shape, got)
    return got.Mass()


def _solid_volume(shape):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    got = GProp_GProps()
    (getattr(BRepGProp, 'VolumeProperties_s', None) or BRepGProp.VolumeProperties)(shape, got)
    return got.Mass()


# ---------------------------------------------------------------- where a face lands on the blank
class _Flat:
    """A flat face's place on the blank: p -> o2 + M (p - o3)."""
    def __init__(self, o3, o2, M):
        self.o3, self.o2, self.M = o3, o2, M

    def __call__(self, p):
        return self.o2 + self.M @ (p - self.o3), self.M


class _Bend:
    """A bend's place on the blank: entered at o3 (o2 on the blank) going along a3, tangent to the cylinder."""
    def __init__(self, face, ri, o3, o2, a3, d2, a2, rn):
        self.face, self.ri, self.o3, self.o2, self.a3, self.d2, self.a2, self.rn = face, ri, o3, o2, a3, d2, a2, rn
        self.w = face.out(o3)

    def angle(self, p):
        """How far round the bend a point is from the line it was entered on (radians, 0 at that line)."""
        q = self.face.out(p)
        a = math.atan2(float(np.dot(q, self.a3)), float(np.dot(q, self.w)))
        return a if a > -.2 else a + 2 * math.pi

    def __call__(self, p):
        th, d3 = self.angle(p), self.face.d
        across = math.cos(th) * self.a3 - math.sin(th) * self.w          # the tangent, th further round
        return (self.o2 + float(np.dot(p - self.o3, d3)) * self.d2 + th * self.rn * self.a2,
                np.outer(self.d2, d3) + np.outer(self.a2, across))


def _thickness(faces, solid):
    """Sets .t of every flat face (the metal behind a point in it) and returns the sheet's: the one most of the area has."""
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
    ray = IntCurvesFace_ShapeIntersector()
    ray.Load(solid, 1e-6)
    area = []
    for g in faces:
        if g.kind != 'plane':
            continue
        ray.PerformNearest(gp_Lin(gp_Pnt(*map(float, g.o)), gp_Dir(*map(float, -g.n))), 1e-4, 1e6)
        if ray.IsDone() and ray.NbPnt():
            g.t = ray.WParameter(1)
            area.append((g.t, g.area))
    if not area:
        raise UnfoldError('the model has no flat faces')
    best = max(area, key=lambda a: sum(s for t, s in area if abs(t - a[0]) < TOL))[0]
    same = [(t, s) for t, s in area if abs(t - best) < TOL]
    return sum(t * s for t, s in same) / sum(s for _, s in same)


# ---------------------------------------------------------------- the walk over one skin
def _walk(start, place, faces, near, t, k):
    """{face index: place} for every face joined smoothly to the start face, and [(point, face index)] where a flat face
    ends on something not square to it (a chamfer, a rounded edge, a slanted cut, a countersink)."""
    got, todo, slant = {start: place}, [start], []
    while todo:
        i = todo.pop(0)
        f, pf = faces[i], got[i]
        for shape in f.edges:
            e = _Edge(shape)
            q = e.at(.5)
            nf = f.normal(q)
            for j in near.find(shape):
                if j == i:
                    continue
                g = faces[j]
                c = float(np.dot(nf, g.normal(q)))
                if c < SMOOTH:
                    if abs(c) > .02 and f.kind == 'plane':
                        slant.append((pf(q)[0], j))
                    continue
                pg = _enter(f, pf, g, e, q, faces, t, k)
                if pg is None:                           # a small round on the edge of the sheet
                    slant.append((pf(q)[0], j))
                elif j not in got:
                    got[j] = pg
                    todo.append(j)
                elif np.linalg.norm(got[j](q)[0] - pg(q)[0]) > 10 * TOL:
                    raise UnfoldError('the sheet closes on itself near %s (a tube or a welded box): it has no single blank' % _at(q))
    return got, slant


def _enter(f, pf, g, e, q, faces, t, k):
    """Where face g lands, entered from face f over their smooth joint e; None when g is only a rounded edge."""
    q2, M = pf(q)
    if g.kind == 'plane':
        return _Flat(q, q2, M)
    if g.kind == 'cylinder':
        if f.same_cylinder(g):
            return pf
        if any(h.kind == 'cylinder' and h is not g and g.coaxial(h) and h.concave != g.concave and
               abs(abs(h.r - g.r) - t) < TOL and (h.r > g.r) == g.concave for h in faces):
            a, b = e.at(0), e.at(1)
            run = b - a
            if not e.line or np.linalg.norm(np.cross(run / np.linalg.norm(run), g.d)) > 1e-3:
                raise UnfoldError('the bend near %s does not start on a straight line' % _at(q))
            a3 = np.cross(g.normal(q), g.d)
            a3 /= np.linalg.norm(a3)
            if _side(g, a, b, a3) < 0:
                a3 = -a3
            ri = g.r if g.concave else g.r - t
            return _Bend(g, ri, q, q2, a3, M @ g.d, M @ a3, ri + k * t)
        if g.r < .99 * t:
            return None
        raise UnfoldError('the curved face near %s is not a bend of even thickness' % _at(q))
    if g.kind in ('torus', 'sphere'):
        r = g.s.Torus().MinorRadius() if g.kind == 'torus' else g.s.Sphere().Radius()
        if r < .99 * t:
            return None
    raise UnfoldError('the sheet is formed near %s (an emboss, louver, extruded hole or cone), and only straight bends can be '
                      'unfolded' % _at(q))


def _side(g, a, b, a3):
    """Over 0 when face g lies on the a3 side of the line a-b on its cylinder, under 0 on the other side."""
    vote, h = 0, min(.02, .05 / g.r)                    # a small step round the bend
    for s in (.1, .3, .5, .7, .9):
        p = a + s * (b - a)
        w = g.out(p)
        c = p - g.r * w
        for sg in (1, -1):
            vote += sg * g.has(c + g.r * (math.cos(h) * w + sg * math.sin(h) * a3))
    return vote


# ---------------------------------------------------------------- laying a face flat
def _circle(p):
    """(centre x, y, radius) when the points lie on one circle, else None."""
    mid = p.mean(0)
    q = p - mid
    x = np.linalg.lstsq(np.c_[2 * q, np.ones(len(q))], (q ** 2).sum(1), rcond=None)[0]
    r2 = x[2] + x[0] ** 2 + x[1] ** 2
    if r2 <= 0 or r2 > 1e8:
        return None
    r = math.sqrt(r2)
    off = np.abs(np.hypot(q[:, 0] - x[0], q[:, 1] - x[1]) - r).max()
    return (x[0] + mid[0], x[1] + mid[1], r) if off < 2e-3 else None


def _curve(e, place):
    """One edge laid flat: (kind, points, circle)."""
    n = 2 if e.line and isinstance(place, _Flat) else max(9, min(400, int(e.length / .1) + 1))
    p = np.array([place(e.at(i / (n - 1)))[0] for i in range(n)])
    run = p[-1] - p[0]
    L = np.linalg.norm(run)
    if L > 1e-7 and np.abs((p - p[0]) @ np.array([-run[1], run[0]]) / L).max() < 2e-3:
        return 'line', p[[0, -1]], None
    c = _circle(p)
    if c is not None:
        return ('circle' if L < 1e-5 else 'arc'), p, c
    return 'spline', p, None


def _pnt(q):
    from OCP.gp import gp_Pnt
    return gp_Pnt(float(q[0]), float(q[1]), 0.0)


def _make(kind, p, c):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.gp import gp_Ax2, gp_Circ, gp_Dir
    if kind == 'line':
        return BRepBuilderAPI_MakeEdge(_pnt(p[0]), _pnt(p[-1])).Edge()
    if kind == 'circle':
        return BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(_pnt(c), gp_Dir(0, 0, 1)), c[2])).Edge()
    if kind == 'arc':
        from OCP.GC import GC_MakeArcOfCircle
        return BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(_pnt(p[0]), _pnt(p[len(p) // 2]), _pnt(p[-1])).Value()).Edge()
    from OCP.GeomAPI import GeomAPI_Interpolate
    from OCP.collections import HArray1_gp_Pnt
    pts = list(p[::max(1, len(p) // 24)][:-1]) + [p[-1]]
    row = HArray1_gp_Pnt(1, len(pts))
    for i, q in enumerate(pts, 1):
        row.SetValue(i, _pnt(q))
    fit = GeomAPI_Interpolate(row, False, 1e-7)
    fit.Perform()
    return BRepBuilderAPI_MakeEdge(fit.Curve()).Edge()


def _lay(g, place):
    """One face laid on the blank, looking at the viewer."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeWire
    from OCP.ShapeFix import ShapeFix_Face
    from OCP.gp import gp_Dir, gp_Pln, gp_Pnt
    wires = []
    for shapes in [g.wires[g.outer]] + [w for i, w in enumerate(g.wires) if i != g.outer]:
        left = [_curve(_Edge(e), place) for e in shapes]
        chain, turned = [left.pop(0)], False
        while left:                                      # end to end, whatever the edges' order and direction
            end = chain[-1][1][-1]
            i, flip = min(((i, fl) for i in range(len(left)) for fl in (0, 1)),
                          key=lambda c: np.linalg.norm(left[c[0]][1][-c[1]] - end))
            kind, p, c = left[i]
            p = p[::-1] if flip else p
            if np.linalg.norm(p[0] - end) > 1e-2:
                if len(chain) == 1 and not turned:       # the first edge may point the other way
                    chain[0], turned = (chain[0][0], chain[0][1][::-1], chain[0][2]), True
                    continue
                raise UnfoldError('the outline of the face near %s does not close' % _at(_Edge(g.edges[0]).at(0)))
            left.pop(i)
            chain.append((kind, p, c))
        made = BRepBuilderAPI_MakeWire()
        for i, (kind, p, c) in enumerate(chain):
            if len(chain) > 1:
                p = p.copy()
                p[0] = chain[i - 1][1][-1]
            made.Add(_make(kind, p, c))
        if not made.IsDone():
            raise UnfoldError('the outline of the face near %s does not close' % _at(_Edge(g.edges[0]).at(0)))
        wires.append(made.Wire())
    face = BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), wires[0], True)
    for w in wires[1:]:
        face.Add(w)
    fix = ShapeFix_Face(face.Face())
    fix.FixOrientation()                                 # a hole's wire runs the other way round
    fix.Perform()
    return fix.Face()


def _fuse(shapes):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
    from OCP.collections import List_TopoDS_Shape
    if len(shapes) == 1:
        return shapes[0]
    op, first, rest = BRepAlgoAPI_Fuse(), List_TopoDS_Shape(), List_TopoDS_Shape()
    first.Append(shapes[0])
    for one in shapes[1:]:
        rest.Append(one)
    op.SetArguments(first)
    op.SetTools(rest)
    op.SetFuzzyValue(1e-4)
    op.Build()
    if not op.IsDone():
        raise UnfoldError('the unfolded faces do not join into one blank')
    one = ShapeUpgrade_UnifySameDomain(op.Shape(), True, True, False)
    one.SetLinearTolerance(1e-4)
    one.Build()
    return one.Shape()


def _over(a, b, what):
    from OCP import BRepAlgoAPI
    return getattr(BRepAlgoAPI, 'BRepAlgoAPI_' + what)(a, b).Shape()


def _perimeter(face):
    return sum(_Edge(e).length for e in _shapes(face, 'Edge'))


def _wide(shape):
    """The faces of a region wider than WIDE (slivers from rounding drop out)."""
    return [f for f in _shapes(shape, 'Face') if 2 * _area(f) / max(_perimeter(f), 1e-9) > WIDE]


def _middle(face):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    got = GProp_GProps()
    (getattr(BRepGProp, 'SurfaceProperties_s', None) or BRepGProp.SurfaceProperties)(face, got)
    return _xyz(got.CentreOfMass())[:2]


# ---------------------------------------------------------------- unfold
class _Near:
    """Which faces meet at an edge."""
    def __init__(self, faces):
        self.rows = {}
        for i, f in enumerate(faces):
            for e in f.edges:
                self.rows.setdefault(hash(e), []).append((e, i))

    def find(self, edge):
        return sorted({i for e, i in self.rows.get(hash(edge), ()) if e.IsSame(edge)})


def _hole_places(got, faces, lo, holes):
    """[{'rec': the hole, 'n': the way the shown side looks at it from, 'c': its middle on the blank}], in the order of `holes`. c is
    None, and n one of its two ends, for a hole that is round on no flat face of the shown skin (it runs over a bend), or on two:
    nobody can tell where it is."""
    out = []
    for h in holes:
        d, c = np.array(h['dir'], float), np.array(h['center'], float)
        off = lambda p: np.linalg.norm(p - c - float((p - c) @ d) * d)
        round_on = []
        for i, place in got.items() if h.get('through') else ():
            f = faces[i]
            if f.kind != 'plane' or abs(abs(float(f.n @ d)) - 1) > 1e-6:
                continue
            for e in map(_Edge, f.edges):
                far = [off(e.at(k / 8.0)) for k in range(9)]
                if max(far) - min(far) < TOL and np.linalg.norm(e.at(0.0) - e.at(1.0)) < TOL:
                    round_on.append((i, f.n, place(c + float((f.o - c) @ d) * d)[0] - lo))
        one = len({i for i, _n, _p in round_on}) == 1
        out.append({'rec': h, 'n': [float(x) for x in (round_on[0][1] if one else d)],
                    'c': [round(float(x), 5) for x in round_on[0][2]] if one else None})
    return out


def _bend_faces(faces, t):
    """The numbers of the faces of the bends: a cylinder with a second one on its axis, one thickness away."""
    round_ = [i for i, f in enumerate(faces) if f.kind == 'cylinder']
    return {i for i in round_ if any(j != i and faces[i].coaxial(faces[j]) and abs(abs(faces[j].r - faces[i].r) - t) < TOL for j in round_)}


def _bent_sizes(faces, near, t):
    """The sizes only bending makes, so the formed part's views must give them (handbuilt-cad DRAWING-RULES 80): how far each bent flat
    reaches from its bend ('end') and where it stands ('face'). [{'what', 'along': the bend's direction, 'any': [[axis 0 | 1 | 2, place
    along it, a point there]]}]: one of `any` given is enough, a flat has two faces; the one on the outside of the part comes first. Only
    what is square to X, Y or Z: `angled` has the rest."""
    axis = lambda v: next((k for k in range(3) if abs(abs(v[k]) - 1) < 1e-6), None)
    mid = np.mean([f.o for f in faces if f.kind == 'plane'], axis=0)
    bends, out = _bend_faces(faces, t), []

    def put(what, at, turn, along, k, points):
        old = next((o for o in out if o['what'] == what and o['k'] == k and o['turn'] @ turn > 1 - 1e-6 and np.linalg.norm(o['at'] - at) < 1.5 * t), None)
        if old is None:
            old = {'what': what, 'k': k, 'at': at, 'turn': turn, 'along': [float(x) for x in along], 'any': []}
            out.append(old)
        old['any'] += [[k, float(p[k]), [float(x) for x in p]] for p in points if not any(abs(q[1] - p[k]) < TOL for q in old['any'])]
        old['any'].sort(key=lambda q: -round(abs(q[1] - mid[k]), 6))
    for i, f in enumerate(faces):
        if f.kind != 'plane' or f.t is None or abs(f.t - t) > TOL:
            continue
        bent = {}
        for n, e in enumerate(f.edges):
            for j in near.find(e):
                if j in bends and abs(float(faces[j].d @ f.n)) < 1e-6:
                    bent[n] = faces[j]
        if not bent:
            continue
        pts = [(_Edge(e).at(q), n) for n, e in enumerate(f.edges) for q in (0, .5, 1)]
        for n, g in bent.items():
            m = np.cross(f.n, g.d)
            m = m / np.linalg.norm(m)
            if float((f.o - _Edge(f.edges[n]).at(.5)) @ m) < 0:
                m = -m
            top = max(float(p @ m) for p, _n in pts)
            end = [(p, q) for p, q in pts if abs(float(p @ m) - top) < 1e-3]
            if any(q in bent for _p, q in end):          # it bends on from there: the next flat's place says it
                continue
            p = np.mean([p for p, _q in end], axis=0)
            k = axis(m)
            if k is not None:
                put('end', p, m, g.d, k, [p])
        k = axis(f.n)
        if k is not None:
            put('face', f.o, np.abs(f.n), next(iter(bent.values())).d, k, [f.o, f.o - t * f.n])
    return [{k: v for k, v in o.items() if k in ('what', 'along', 'any')} for o in out]


def unfold(solid, k, holes=()):
    """The blank and its bends of a bent sheet metal solid (see the top of this file). k: the K factor. holes: the model's, as
    `features3d.model_features` gives them, to say where each lands."""
    sols = _shapes(solid, 'Solid')
    if len(sols) != 1:
        raise UnfoldError('the model has %d solid bodies; a bent part is one' % len(sols))
    solid = sols[0]
    faces = [_Face(f) for f in _shapes(solid, 'Face')]
    near = _Near(faces)
    t = _thickness(faces, solid)
    skins = [i for i, f in enumerate(faces) if f.t is not None and abs(f.t - t) < TOL]
    up = [i for i in skins if faces[i].n[2] > SMOOTH] or skins
    big = max(faces[i].area for i in up)                 # the main face; of equals, the lowest, then the leftmost
    base = min((i for i in up if faces[i].area > .99 * big), key=lambda i: tuple(np.round(faces[i].o[[2, 0, 1]], 2)))
    n = faces[base].n
    if n[2] > SMOOTH:
        M = np.array([[1., 0, 0], [0, 1, 0]])            # as the top view shows it
    else:
        x = np.cross([0, 0, 1], n) if np.hypot(n[0], n[1]) > 1e-6 else np.array([1., 0, 0])
        x = x / np.linalg.norm(x)
        M = np.array([x, np.cross(n, x)])
    o = faces[base].o
    under = _under(faces, base, t)
    sides = [_walk(i, _Flat(o, M @ o, M), faces, near, t, k) for i in (base, under)]
    laid = [{i: _lay(faces[i], pl) for i, pl in got.items()} for got, _ in sides]
    whole = [_fuse(list(s.values())) for s in laid]
    for s, one in zip(laid, whole):
        extra = sum(_area(f) for f in s.values()) - _area(one)
        if extra > .02 * WIDE * _perimeter(one) + 1e-4 * _area(one):
            raise UnfoldError('the blank would overlap itself')
    _whole_part(solid, sides, faces, t, skins)
    pts = np.array([q for one in whole for e in _shapes(one, 'Edge') for q in _points(_Edge(e))])
    lo = pts.min(0)                                      # places are named from the blank's bottom-left corner
    warn = _compare(sides, laid, whole, t, lo)
    blank = _fuse(whole) if warn else whole[0]           # where the skins differ the blank keeps the most metal
    got = _shapes(blank, 'Face')
    if len(got) != 1:
        raise UnfoldError('the unfolded faces do not join into one blank')
    bends = _bends(sides[0][0], faces, got[0])
    radii = {}
    for b in bends:
        b['p0'], b['p1'] = ([round(float(x), 5) for x in np.asarray(p) - lo] for p in (b['p0'], b['p1']))
        radii[round(b['r'], 3)] = radii.get(round(b['r'], 3), 0) + 1
    return {'loops': _loops(got[0], lo), 'bends': bends, 't': round(t, 5), 'top': bool(n[2] > SMOOTH),
            'radii': sorted(radii, key=lambda r: (-radii[r], r)), 'warnings': warn, 'holes': _hole_places(sides[0][0], faces, lo, holes),
            'sizes': _bent_sizes(faces, near, t), 'angled': angled_flats(faces, near, t, skins, _bend_faces(faces, t), _Edge)}


def _points(e, n=24):
    return [e.at(i / n)[:2] for i in range(n + 1)]


def _under(faces, base, t):
    """The face on the other side of the sheet from the base."""
    b = faces[base]
    p = b.o - t * b.n
    for i, g in enumerate(faces):
        if g.kind == 'plane' and np.dot(g.n, b.n) < -SMOOTH and abs(np.dot(g.o - p, b.n)) < TOL and g.has(p, TOL):
            return i
    raise UnfoldError('the main face has no matching face under it')


def _whole_part(solid, sides, faces, t, skins):
    """The metal the walk covers must be the whole part: a sharp corner, an emboss or a welded-on piece is left out of it."""
    est = 0.0
    for got, _ in sides:
        for i in got:
            g = faces[i]
            est += g.area * t * (1 if g.kind == 'plane' else ((g.r + t / 2) if g.concave else (g.r - t / 2)) / g.r) / 2
    volume = _solid_volume(solid)
    if abs(est - volume) <= VOLUME * volume:
        return
    seen = set(sides[0][0]) | set(sides[1][0])
    left = [faces[i] for i in skins if i not in seen and faces[i].area > 4 * t * t]
    where = ', first near %s' % _at(max(left, key=lambda g: g.area).o) if left else ''
    raise UnfoldError('%.1f%% of the metal is not reached over smooth bends%s: a bend modeled as a sharp corner, a formed or added '
                      'feature, or uneven thickness' % (100 * abs(est - volume) / volume, where))


def _compare(sides, laid, whole, t, lo):
    """Warnings where the two skins differ on a flat face; UnfoldError where they differ in a bend or on both faces' edges."""
    (_, sa), (_, sb) = sides
    for p, i in sa:
        if any(np.linalg.norm(p - q) < t for q, j in sb if j != i):      # one face cut through at a slant is seen below
            raise UnfoldError('edges are rounded or chamfered on both faces (first at %s on the flat): the blank size cannot be read '
                              'from the faces; take the edge breaks off the model' % _at(p - lo))
    zones = [laid[s][i] for s in (0, 1) for i, pl in sides[s][0].items() if isinstance(pl, _Bend)]
    warn = []
    for d in _wide(_over(whole[0], whole[1], 'Cut')) + _wide(_over(whole[1], whole[0], 'Cut')):
        at = _at(_middle(d) - lo)
        if any(_wide(_over(d, z, 'Common')) for z in zones):
            raise UnfoldError('a cut through the bend at %s on the flat is not square to the sheet: its two faces give different '
                              'outlines' % at)
        warn.append('one face is cut back more than the other (a countersink, counterbore, pocket or slanted edge) at %s on the '
                    'flat; the blank keeps the full metal there' % at)
    return warn


def _bends(got, faces, blank):
    """The bend list from the top skin: one entry per press stroke, numbered by the drawing."""
    raw = []
    for i, pl in got.items():
        if not isinstance(pl, _Bend):
            continue
        g = faces[i]
        pts = [_Edge(e).at(q) for e in g.edges for q in (0, .25, .5, .75, 1)]
        s = [float(np.dot(p - pl.o3, g.d)) for p in pts]
        th = max(pl.angle(p) for p in pts)
        mid = pl.o2 + th / 2 * pl.rn * pl.a2                 # the bend line runs down the middle of the bend zone
        p0, p1 = mid + min(s) * pl.d2, mid + max(s) * pl.d2
        if tuple(np.round(p1, 3)) < tuple(np.round(p0, 3)):
            p0, p1 = p1, p0
        raw.append({'p0': p0, 'p1': p1, 'up': bool(pl.face.concave), 'angle': round(math.degrees(th), 3), 'r': round(pl.ri, 4)})
    out = []
    for b in sorted(raw, key=lambda b: tuple(np.round(b['p0'], 3))):
        for m in out:                                    # one line cut by a notch with no metal in it is one stroke
            d = (m['p1'] - m['p0']) / np.linalg.norm(m['p1'] - m['p0'])
            w, v = b['p0'] - m['p0'], b['p1'] - b['p0']
            if (m['up'] == b['up'] and abs(m['angle'] - b['angle']) < .02 and abs(m['r'] - b['r']) < TOL and
                    abs(d[0] * w[1] - d[1] * w[0]) < TOL and abs(d[0] * v[1] - d[1] * v[0]) < TOL and
                    (np.dot(b['p0'] - m['p1'], d) < TOL or not _metal(blank, m['p1'], b['p0']))):
                if np.dot(b['p1'] - m['p1'], d) > 0:
                    m['p1'] = b['p1']
                break
        else:
            out.append(b)
    for b in out:                                        # exactly square lines stay exactly square
        for a in (0, 1):
            if abs(b['p0'][a] - b['p1'][a]) < 1e-3:
                b['p1'][a] = b['p0'][a]
    return out


def _metal(blank, a, b):
    """True when some of the line between two points of the blank runs over metal."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    if np.linalg.norm(b - a) < TOL:
        return False
    run = _over(BRepBuilderAPI_MakeEdge(_pnt(a), _pnt(b)).Edge(), blank, 'Common')
    return sum(_Edge(e).length for e in _shapes(run, 'Edge')) > TOL


def _loops(face, lo):
    """The outline and cutouts as `fusion_read._edge_2d` writes them."""
    f = _Face(face)
    out = []
    for i, shapes in enumerate(f.wires):
        edges = []
        for e in map(_Edge, shapes):
            kind, p, c = _curve(e, _Flat(np.zeros(3), -lo, np.eye(2, 3)))
            at = [[round(float(x), 5) for x in q] for q in p]
            if kind == 'line':
                edges.append({'kind': 'line', 'a': at[0], 'b': at[-1]})
            elif kind == 'spline':
                step = max(1, len(at) // 32)
                edges.append({'kind': 'curve', 'pts': at[::step] + ([] if (len(at) - 1) % step == 0 else [at[-1]])})
            else:
                centre = [round(float(c[0]), 5), round(float(c[1]), 5)]
                if kind == 'circle':
                    edges.append({'kind': 'circle', 'c': centre, 'r': round(c[2], 5)})
                    continue
                a0, am, a1 = (math.atan2(q[1] - c[1], q[0] - c[0]) for q in (p[0], p[len(p) // 2], p[-1]))
                turn = 2 * math.pi
                a1 = a0 + (a1 - a0) % turn if (am - a0) % turn <= (a1 - a0) % turn else a0 - (a0 - a1) % turn
                edges.append({'kind': 'arc', 'c': centre, 'r': round(c[2], 5), 'a0': round(a0, 8), 'a1': round(a1, 8)})
        out.append({'outer': i == f.outer, 'edges': edges})
    return out


def unfold_step(step, k):
    """{'flat': {'loops', 'bends'}, 'radii', 'warnings', 'holes': `_hole_places`, 'bores', 'sizes': `_bent_sizes`, 'angled': `angled_flats`} of a part's STEP file, or
    {'error': why it cannot be unfolded, 'holes', 'bores'}, whose holes have no place."""
    from .features3d import model_features
    from .xq import _hash, load_shape
    shape = load_shape(step, _hash(step))[0]
    found = model_features(step)
    lost = {'holes': _hole_places({}, [], 0, found['holes']), 'bores': found['bores']}
    try:
        got = unfold(shape, float(k), found['holes'])
    except UnfoldError as e:
        return dict(lost, error=str(e))
    except Exception as e:  # noqa: BLE001 - a broken face in the model: the drawing says so and asks for Fusion's flat pattern
        return dict(lost, error='its faces could not be read (%s)' % type(e).__name__)
    return dict({k: got[k] for k in ('radii', 'warnings', 'top', 'holes', 'sizes', 'angled')}, bores=found['bores'],
                flat={'loops': got['loops'], 'bends': got['bends']})
