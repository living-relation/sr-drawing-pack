"""Bent sheet metal solids for the unfold tests, made with OCP: T 1.5, inside radius 2.0, K .4."""
import math

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism
from OCP.GC import GC_MakeArcOfCircle
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec

T, R, K = 1.5, 2.0, .4


def ba(deg, r=R, t=T, k=K):
    return math.radians(deg) * (r + k * t)


def _wire(runs, at):
    made = BRepBuilderAPI_MakeWire()
    for run in runs:
        p = [gp_Pnt(*at(q)) for q in run]
        made.Add(BRepBuilderAPI_MakeEdge(p[0], p[1]).Edge() if len(p) == 2 else
                 BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(*p).Value()).Edge())
    return made.Wire()


def _pushed(wire, v):
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(wire).Face(), gp_Vec(*v)).Shape()


def cut(a, *tools):
    for b in tools:
        a = BRepAlgoAPI_Cut(a, b).Shape()
    return a


def join(a, *more):
    for b in more:
        a = BRepAlgoAPI_Fuse(a, b).Shape()
    one = ShapeUpgrade_UnifySameDomain(a, True, True, True)
    one.Build()
    return one.Shape()


def box(x, y, z, w, d, h):
    return BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), w, d, h).Shape()


def drill(x, y, r, z=-10.0, h=60.0):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1)), r, h).Shape()


def sink(x, y, r, big, z, h):
    return BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1)), r, big, h).Shape()


def plate(pts):
    made = BRepBuilderAPI_MakePolygon()
    for x, y in pts:
        made.Add(gp_Pnt(x, y, 0))
    made.Close()
    return _pushed(made.Wire(), (0, 0, T))


def strip(segs, w=40.0, t=T, r=R):
    """A strip bent along Y: segs = [length, angle, length, angle ...], a positive angle bends up. The first length lies on
    z = 0 and starts at x = 0. r: the inside radius of every bend, or a list with one for each."""
    each = list(r) if isinstance(r, (list, tuple)) else [r] * len(segs)
    x = z = a = 0.0
    low, top = [], []
    for i, s in enumerate(segs):
        d = (math.cos(a), math.sin(a))
        n = (-d[1], d[0])
        if i % 2 == 0:
            q = (x + s * d[0], z + s * d[1])
            low.append([(x, z), q])
            top.append([(p[0] + t * n[0], p[1] + t * n[1]) for p in ((x, z), q)])
            x, z = q
        else:
            g, A, r = (1 if s > 0 else -1), math.radians(s), each[i // 2]
            rl, ru = (r + t, r) if g > 0 else (r, r + t)
            c = (x + g * rl * n[0], z + g * rl * n[1])
            for out, q in ((low, rl), (top, ru)):
                out.append([(c[0] + g * q * math.sin(a + f * A), c[1] - g * q * math.cos(a + f * A)) for f in (0, .5, 1)])
            a += A
            x, z = low[-1][-1]
    runs = low + [[low[-1][-1], top[-1][-1]]] + [run[::-1] for run in top[::-1]] + [[top[0][0], low[0][0]]]
    return _pushed(_wire(runs, lambda p: (p[0], 0.0, p[1])), (0, w, 0))


def flange(p0, p1, h, deg=90.0, up=True):
    """A bend and a flange h long on the edge p0-p1 of a base plate (z 0 to T), outward to the right of p0 -> p1."""
    L = math.dist(p0, p1)
    ux, uy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
    a, s = math.radians(deg), 1 if up else -1
    cz = R + T if up else -R

    def P(r, f):
        return (r * math.sin(f * a), cz - s * r * math.cos(f * a))

    def far(p):
        return (p[0] + h * math.cos(a), p[1] + s * h * math.sin(a))
    o, i = [P(R + T, f) for f in (0, .5, 1)], [P(R, f) for f in (1, .5, 0)]
    runs = [o, [o[2], far(o[2])], [far(o[2]), far(i[0])], [far(i[0]), i[0]], i, [i[2], o[0]]]
    return _pushed(_wire(runs, lambda p: (p0[0] + uy * p[0], p0[1] - ux * p[0], p[1])), (ux * L, uy * L, 0))


def tray():
    """A plate with an up flange that a notch cuts in two, a flange at 45 degrees in plan bent 60, and a down flange."""
    s = join(plate([(0, 0), (120, 0), (120, 50), (90, 80), (0, 80)]), flange((0, 0), (120, 0), 25),
             flange((120, 50), (90, 80), 20, 60), flange((0, 80), (0, 4), 18, 90, False))
    return cut(s, box(54, -12, -1, 12, 14, 60), *[drill(x, y, 3, -1, 5) for x, y in ((20, 20), (20, 60), (80, 60))])
