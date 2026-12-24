"""Is a point inside a solid? Asked at both ends of every hole and thread (ADR-175)."""
import math


def classify(solid, p, tol):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN
    from OCP.gp import gp_Pnt
    return BRepClass3d_SolidClassifier(solid, gp_Pnt(*p), tol).State() == TopAbs_IN


# Leaning a little off the axes, so a ray seldom runs along a wall or through an edge.
RAYS = tuple(tuple(c / math.sqrt(1.0 + 0.11 ** 2 + 0.07 ** 2) for c in ray) for ray in (
    (1.0, 0.11, 0.07), (-1.0, 0.07, 0.11), (0.07, 1.0, 0.11), (0.11, -1.0, 0.07), (0.11, 0.07, 1.0), (0.07, 0.11, -1.0)))
RAY_NEAR_MM = 0.05      # a face this close to the point: the solid classifier decides
FILM_MM = 0.001         # thinner than this is no metal: two faces of a real flange lie 0.00015 mm apart across its tapped hole (2026-12-24)
RAY_GRAZE = 0.02        # a ray this nearly along a face (cosine to its normal) has no clear crossing


class Inside(object):
    """Is a point inside this solid? The same answer as `classify`, sooner: OCC's classifier shoots its ray at every
    free-form thread face of the part (0.3 s a point on FH-201). Here two rays, the ones that meet the fewest such faces,
    count the faces they cross. When they do not agree, or a crossing is not clean (near an edge, along a wall, close to
    the point), the classifier decides."""

    def __init__(self, solid, tol):
        from OCP.Bnd import Bnd_Box
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.BRepBndLib import BRepBndLib
        from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane
        from OCP.TopAbs import TopAbs_FACE
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        from .xq import _cast
        import numpy as np
        self.lines = {}
        self.solid, self.tol, self.faces, self.testers, self.asked = solid, tol, [], {}, 0
        explorer = TopExp_Explorer(solid, TopAbs_FACE)
        while explorer.More():
            face = _cast(TopoDS, 'Face')(explorer.Current())
            explorer.Next()
            box = Bnd_Box()
            BRepBndLib.Add_s(face, box, False)
            if box.IsVoid():
                continue
            lo, hi = box.CornerMin(), box.CornerMax()
            surface = BRepAdaptor_Surface(face)
            easy = surface.GetType() in (GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone)
            self.faces.append((face, surface, 1 if easy else 100, (lo.X(), lo.Y(), lo.Z()), (hi.X(), hi.Y(), hi.Z())))
        self.low = np.array([f[3] for f in self.faces]).reshape(-1, 3)        # the faces' boxes
        self.high = np.array([f[4] for f in self.faces]).reshape(-1, 3)

    def __call__(self, p):
        rays = []
        for ray in RAYS:
            met = self._meets(p, ray)
            rays.append((sum(self.faces[i][2] for i in met), ray, met))
        rays.sort(key=lambda r: r[0])
        try:
            said = [self._count(p, ray, met) for _cost, ray, met in rays[:2]]
            if None not in said and said[0] == said[1] and not self._close(p):
                return said[0]
        except Exception:  # noqa: BLE001 - a face OCC cannot test: the classifier decides
            pass
        self.asked += 1
        return classify(self.solid, p, self.tol)

    def _meets(self, p, ray):
        """The faces whose box, grown by RAY_NEAR_MM, the ray from p meets. No part of the ray is zero (RAYS)."""
        import numpy as np
        a, b = (self.low - RAY_NEAR_MM - p) / ray, (self.high + RAY_NEAR_MM - p) / ray
        near, far = np.minimum(a, b).max(axis=1), np.maximum(a, b).min(axis=1)
        return [int(i) for i in np.nonzero(np.maximum(near, 0.0) <= far)[0]]

    def _near(self, lo, hi, pad):
        """The faces whose box, grown by pad, reaches the box lo to hi."""
        return [self.faces[i] for i in ((self.low - pad <= hi) & (self.high + pad >= lo)).all(axis=1).nonzero()[0]]

    def cuts(self, p, d, t0, t1):
        """[(t, face)] in order: where the straight line p + t d crosses the solid's faces from t0 to t1. Exact, so metal of any
        thickness is found."""
        from OCP.IntCurvesFace import IntCurvesFace_Intersector
        from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
        line = gp_Lin(gp_Pnt(*p), gp_Dir(*d))
        ends = [[p[k] + t * d[k] for k in range(3)] for t in (t0, t1)]
        out = []
        for face, *_rest in self._near([min(c) for c in zip(*ends)], [max(c) for c in zip(*ends)], 1e-3):
            tester = self.lines.get(id(face)) or self.lines.setdefault(id(face), IntCurvesFace_Intersector(face, 1e-6))      # slow to make on a face with many holes
            tester.Perform(line, float(t0), float(t1))
            if tester.IsDone():
                out += [(tester.WParameter(k), face) for k in range(1, tester.NbPnt() + 1)]
        return sorted(out, key=lambda c: c[0])

    def metal(self, p, d, t0, t1, air=False):
        """True when solid metal lies anywhere on the line from t0 to t1. air: its start is known to be outside, so the
        line is outside up to the first face it crosses."""
        at = [t for t, _face in self.cuts(p, d, t0, t1)]
        at = ([] if air else [t0]) + at + [t1]
        return any(b - a > FILM_MM and self(tuple(p[k] + (a + b) / 2.0 * d[k] for k in range(3))) for a, b in zip(at, at[1:]))

    def _close(self, p):
        """True when a face may lie within RAY_NEAR_MM of p."""
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        from OCP.gp import gp_Pnt
        near = self._near(p, p, RAY_NEAR_MM)
        if any(f[2] > 1 for f in near):
            return True
        point = BRepBuilderAPI_MakeVertex(gp_Pnt(*p)).Vertex()
        for f in near:
            gap = BRepExtrema_DistShapeShape(point, f[0])
            if not gap.IsDone() or gap.Value() < RAY_NEAR_MM:
                return True
        return False

    def _count(self, p, ray, met):
        """True inside (an odd number of faces crossed), False outside, None when a crossing is not clean."""
        from OCP.BRepLProp import BRepLProp_SLProps
        from OCP.IntCurvesFace import IntCurvesFace_Intersector
        from OCP.TopAbs import TopAbs_IN
        from OCP.gp import gp_Dir, gp_Lin, gp_Pnt
        line = gp_Lin(gp_Pnt(*p), gp_Dir(*ray))
        crossed = 0
        for i in met:
            tester = self.testers.get(i)
            if tester is None:
                tester = self.testers[i] = IntCurvesFace_Intersector(self.faces[i][0], 1e-4)
            tester.Perform(line, -RAY_NEAR_MM, 1e12)
            if not tester.IsDone():
                return None
            for k in range(1, tester.NbPnt() + 1):
                if tester.State(k) != TopAbs_IN or tester.WParameter(k) < RAY_NEAR_MM:
                    return None
                at = BRepLProp_SLProps(self.faces[i][1], tester.UParameter(k), tester.VParameter(k), 1, 1e-9)
                if not at.IsNormalDefined():
                    return None
                n = at.Normal()
                if abs(n.X() * ray[0] + n.Y() * ray[1] + n.Z() * ray[2]) < RAY_GRAZE:
                    return None
                crossed += 1
        return crossed % 2 == 1
