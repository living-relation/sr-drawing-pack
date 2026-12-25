"""Real solids that answer the few Fusion API calls SR Fastener makes when it reads a hole, for tests without Fusion.

Shapes are built with OCP in centimetres, as Fusion keeps them. One body is one solid. Differences from Fusion that would
matter are taken out: the seam line of a closed cylinder is no edge here. The edge of no length at a cone's tip is one, as
Fusion keeps it (seen in work Fusion on 2026-12-24): isDegenerate, with no curve and no evaluator."""
import math
import types

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
from OCP.BRepTools import BRepTools
from OCP.GeomAbs import (GeomAbs_Circle, GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Ellipse, GeomAbs_Plane, GeomAbs_Torus)
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_IN, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Pnt2d, gp_Trsf, gp_Vec


class V:
    """Point3D and Vector3D."""

    def __init__(self, x, y, z, point=False):
        self.x, self.y, self.z, self.point = float(x), float(y), float(z), point

    def _set(self, v):
        self.x, self.y, self.z = v
        return True

    def xyz(self):
        return (self.x, self.y, self.z)

    def copy(self):
        return V(self.x, self.y, self.z, self.point)

    def asPoint(self):
        return V(self.x, self.y, self.z, True)

    def normalize(self):
        n = math.sqrt(self.dotProduct(self))
        return self._set([a / n for a in self.xyz()])

    def scaleBy(self, k):
        return self._set([a * k for a in self.xyz()])

    def translateBy(self, o):
        return self._set([a + b for a, b in zip(self.xyz(), o.xyz())])

    add = translateBy

    def dotProduct(self, o):
        return sum(a * b for a, b in zip(self.xyz(), o.xyz()))

    def crossProduct(self, o):
        a, b = self.xyz(), o.xyz()
        return V(a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])

    def vectorTo(self, o):
        return V(*[b - a for a, b in zip(self.xyz(), o.xyz())])

    def distanceTo(self, o):
        return math.dist(self.xyz(), o.xyz())

    def transformBy(self, m):
        x, y, z = self.xyz()
        return self._set([r[0] * x + r[1] * y + r[2] * z + (r[3] if self.point else 0.0) for r in m.r[:3]])


class Matrix:
    def __init__(self, rows=None):
        self.r = [list(row) for row in rows] if rows else [[float(i == j) for j in range(4)] for i in range(4)]

    def copy(self):
        return Matrix(self.r)

    def setWithCoordinateSystem(self, o, x, y, z):
        cols = [v.xyz() for v in (x, y, z, o)]
        self.r = [[cols[j][i] for j in range(4)] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]

    def getAsCoordinateSystem(self):
        x, y, z, o = [V(*[self.r[i][j] for i in range(3)]) for j in range(4)]
        return o.asPoint(), x, y, z

    @property
    def translation(self):
        return V(*[self.r[i][3] for i in range(3)])

    def transformBy(self, o):
        self.r = [[sum(o.r[i][k] * self.r[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

    def invert(self):
        t = [[self.r[j][i] for j in range(3)] for i in range(3)]
        p = [self.r[i][3] for i in range(3)]
        self.r = [t[i] + [-sum(t[i][k] * p[k] for k in range(3))] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]
        return True


class List:
    def __init__(self, items):
        self._items = list(items)

    count = property(lambda self: len(self._items))

    def item(self, i):
        return self._items[i]

    def __iter__(self):
        return iter(self._items)


def _p(q):
    return V(q.X(), q.Y(), q.Z(), True)


def _d(q):
    return V(q.X(), q.Y(), q.Z())


_SURFACES = {GeomAbs_Plane: ('plane', 'Plane'), GeomAbs_Cylinder: ('cylinder', 'Cylinder'), GeomAbs_Cone: ('cone', 'Cone'),
             GeomAbs_Torus: ('torus', 'Torus')}


class Face:
    def __init__(self, body, shape, number):
        self.body, self.shape, self.tempId = body, shape, number
        self.nativeObject, self.assemblyContext = None, None
        self.surface = a = BRepAdaptor_Surface(shape, True)
        kind, call = _SURFACES.get(a.GetType(), ('nurbs', None))
        self.geometry = g = types.SimpleNamespace(surfaceType=kind)
        if call:
            axis = getattr(a, call)().Axis()
            g.origin, g.axis = _p(axis.Location()), _d(axis.Direction())
            if kind == 'cylinder':
                g.radius = a.Cylinder().Radius()
        self.evaluator = types.SimpleNamespace(
            getNormalAtPoint=self._normal_at, getParameterAtPoint=lambda p: (True, self._uv(p)),
            getPointAtParameter=lambda uv: (True, _p(a.Value(*uv))))
        self.edges = None       # filled in by Body

    def __eq__(self, other):
        return self is other

    __hash__ = object.__hash__

    def _uv(self, p):
        from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
        return GeomAPI_ProjectPointOnSurf(gp_Pnt(*p.xyz()), BRep_Tool.Surface_s(self.shape)).LowerDistanceParameters()

    def _normal_at(self, p):
        u, v = self._uv(p)
        q, du, dv = gp_Pnt(), gp_Vec(), gp_Vec()
        self.surface.D1(u, v, q, du, dv)
        n = du.Crossed(dv)
        if n.Magnitude() < 1e-12:
            return False, V(0, 0, 0)
        n.Normalize()
        n = _d(n)
        if self.shape.Orientation() == TopAbs_REVERSED:
            n.scaleBy(-1)
        return True, n

    @property
    def pointOnFace(self):
        u0, u1, v0, v1 = BRepTools.UVBounds_s(self.shape)
        for i in range(1, 40):
            for j in range(1, 40):
                u, v = u0 + (u1 - u0) * (i * 0.618034 % 1), v0 + (v1 - v0) * j / 40.0
                if BRepClass_FaceClassifier(self.shape, gp_Pnt2d(u, v), 1e-9).State() == TopAbs_IN:
                    return _p(self.surface.Value(u, v))
        raise ValueError('no point on this face')


class Edge:
    isDegenerate = False

    def __init__(self, body, shape):
        self.body, self.shape = body, shape
        self.nativeObject, self.assemblyContext = None, None
        self.curve = c = BRepAdaptor_Curve(shape)
        self.geometry = types.SimpleNamespace(kind=c.GetType() == GeomAbs_Ellipse and 'ellipse' or 'other')
        if c.GetType() == GeomAbs_Circle:
            k = c.Circle()
            full = abs(c.LastParameter() - c.FirstParameter() - 2 * math.pi) < 1e-9
            self.geometry = types.SimpleNamespace(kind='circle' if full else 'arc', center=_p(k.Location()),
                                                  normal=_d(k.Axis().Direction()), radius=k.Radius())
        self.evaluator = types.SimpleNamespace(
            getParameterExtents=lambda: (True, c.FirstParameter(), c.LastParameter()),
            getPointAtParameter=lambda t: (True, _p(c.Value(t))), getParameterAtPoint=self._nearest)
        self.faces = None       # filled in by Body


    def _nearest(self, p):
        from OCP.GeomAPI import GeomAPI_ProjectPointOnCurve
        c = self.curve
        near = GeomAPI_ProjectPointOnCurve(gp_Pnt(*p.xyz()), BRep_Tool.Curve_s(self.shape, 0.0, 1.0), c.FirstParameter(), c.LastParameter())
        return near.NbPoints() > 0, near.LowerDistanceParameter() if near.NbPoints() else 0.0


class TipEdge:
    """What Fusion keeps at the tip of a cone."""
    isDegenerate, geometry, evaluator, nativeObject, assemblyContext = True, None, None, None, None

    def __init__(self, body, shape):
        self.body, self.shape = body, shape


class Body:
    """A solid with Fusion's faces and edges. `component` is whatever the test wants as its parent component."""

    def __init__(self, shape, component=None):
        self.shape = shape
        self.parentComponent = component or types.SimpleNamespace(
            entityToken='part', attributes=types.SimpleNamespace(itemByName=lambda g, n: None),
            features=types.SimpleNamespace(holeFeatures=[], threadFeatures=[]))
        faces, edges = [], []
        walk = TopExp_Explorer(shape, TopAbs_FACE)
        while walk.More():
            face = Face(self, TopoDS.Face(walk.Current()), len(faces) + 1)
            mine, inner = [], TopExp_Explorer(face.shape, TopAbs_EDGE)
            while inner.More():
                e = TopoDS.Edge(inner.Current())
                inner.Next()
                if BRep_Tool.IsClosed_s(e, face.shape) and not BRep_Tool.Degenerated_s(e):
                    continue
                edge = next((x for x in edges if x.shape.IsSame(e)), None)
                if edge is None:
                    edge = (TipEdge if BRep_Tool.Degenerated_s(e) else Edge)(self, e)
                    edge.of = []
                    edges.append(edge)
                if face not in edge.of:
                    edge.of.append(face)
                if edge not in mine:
                    mine.append(edge)
            face.edges = List(mine)
            faces.append(face)
            walk.Next()
        for edge in edges:
            edge.faces = List(edge.of)
        self.faces, self.edges = List(faces), List(edges)


def near(bodies, p, reach):
    """Component.findBRepUsingPoint for faces."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    at = BRepBuilderAPI_MakeVertex(gp_Pnt(*p.xyz())).Vertex()
    return List([f for b in bodies for f in b.faces if BRepExtrema_DistShapeShape(at, f.shape).Value() <= reach])


def patch(monkeypatch, *modules):
    """Point the adsk names these add-in modules use at the classes above."""
    cast = lambda *kinds: types.SimpleNamespace(cast=lambda g: g if getattr(g, 'kind', None) in kinds else None)
    kinds = {'PlaneSurfaceType': 'plane', 'CylinderSurfaceType': 'cylinder', 'ConeSurfaceType': 'cone',
             'TorusSurfaceType': 'torus'}
    names = {'Circle3D': cast('circle'), 'Arc3D': cast('arc'), 'SurfaceTypes': types.SimpleNamespace(**kinds),
             'Point3D': types.SimpleNamespace(create=lambda x, y, z: V(x, y, z, True)),
             'Vector3D': types.SimpleNamespace(create=V), 'Matrix3D': types.SimpleNamespace(create=Matrix)}
    for module in modules:
        for name, value in names.items():
            monkeypatch.setattr(module.adsk.core, name, value, raising=False)
        monkeypatch.setattr(module.adsk.fusion, 'BRepEntityTypes', types.SimpleNamespace(BRepFaceEntityType='face'), raising=False)


# ---------- shapes, mm in, cm inside. The top face of a plate is z = 0 and the metal is below it. ----------

def _solid(shape):
    walk = TopExp_Explorer(shape, TopAbs_SOLID)
    return walk.Current()


def plate(thick, size=40.0, top=0.0):
    return BRepPrimAPI_MakeBox(gp_Pnt(-size / 20, -size / 20, (top - thick) / 10), gp_Pnt(size / 20, size / 20, top / 10)).Shape()


def rod(dia, z0, z1, dia1=None, x=0.0):
    """A cylinder from z0 up to z1, or a cone when dia1 (the diameter at z1) differs."""
    ax = gp_Ax2(gp_Pnt(x / 10, 0, z0 / 10), gp_Dir(0, 0, 1))
    if dia1 is None or dia1 == dia:
        return BRepPrimAPI_MakeCylinder(ax, dia / 20, (z1 - z0) / 10).Shape()
    return BRepPrimAPI_MakeCone(ax, dia / 20, dia1 / 20, (z1 - z0) / 10).Shape()


def cut(shape, *tools):
    for t in tools:
        shape = BRepAlgoAPI_Cut(shape, t).Shape()
    return _solid(shape)


def join(shape, *tools):
    for t in tools:
        shape = BRepAlgoAPI_Fuse(shape, t).Shape()
    return _solid(shape)


def tilt(shape, degrees=30.0, move=(3.0, -2.0, 5.0)):
    turn, shift = gp_Trsf(), gp_Trsf()
    turn.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 2, 0.5)), math.radians(degrees))
    shift.SetTranslation(gp_Vec(*move))
    return BRepBuilderAPI_Transform(shape, shift.Multiplied(turn), True).Shape()


def helix_groove(minor, major, pitch, z0, z1):
    """The V cut of a modeled inside thread: a triangle swept along a helix from z0 up to z1."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire
    from OCP.BRepLib import BRepLib
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipeShell
    from OCP.Geom import Geom_CylindricalSurface
    from OCP.Geom2d import Geom2d_Line
    from OCP.gp import gp_Ax3, gp_Dir2d
    r, turns = minor / 20, (z1 - z0) / pitch
    wall = Geom_CylindricalSurface(gp_Ax3(gp_Pnt(0, 0, z0 / 10), gp_Dir(0, 0, 1)), r)
    slope = math.hypot(2 * math.pi, pitch / 10)
    line = Geom2d_Line(gp_Pnt2d(0, 0), gp_Dir2d(2 * math.pi, pitch / 10))
    spine = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(line, wall, 0.0, turns * slope).Edge()).Wire()
    BRepLib.BuildCurves3d_s(spine)
    half, inside = 0.42 * pitch / 10, 0.05 * minor / 20
    tooth = BRepBuilderAPI_MakePolygon()
    for x, dz in ((r - inside, -half), (major / 20, -0.06 * pitch / 10), (major / 20, 0.06 * pitch / 10), (r - inside, half)):
        tooth.Add(gp_Pnt(x, 0, z0 / 10 + dz))
    tooth.Close()
    pipe = BRepOffsetAPI_MakePipeShell(spine)
    pipe.SetMode(gp_Dir(0, 0, 1))
    pipe.Add(tooth.Wire())
    pipe.Build()
    pipe.MakeSolid()
    solid = TopoDS.Solid(pipe.Shape())
    BRepLib.OrientClosedSolid_s(solid)
    return solid
