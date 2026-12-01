"""Golden check of the exact-line (XQ) views against the model itself.

Every drawn line must lie on the model: on a projected edge or on the outline of a round face. Every drawn circle,
arc or ellipse must be a real round edge of the model, with its center and size. And the edges a drawing must show
are there. The golden assembly holds the cases that went wrong on the AOI model (RESEARCH 2026-11-27): a short piece
of a big arc seen edge-on (drawn once as a long stray line across the whole diameter) and a copy turned 180 degrees
(drawn once as a moved copy, a hole circle where the model has none).
"""
import math

import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

import numpy as np  # noqa: E402
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.GCPnts import GCPnts_AbscissaPoint  # noqa: E402
from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cylinder, GeomAbs_Plane  # noqa: E402
from OCP.IFSelect import IFSelect_ReturnStatus  # noqa: E402
from OCP.STEPCAFControl import STEPCAFControl_Writer  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer  # noqa: E402
from OCP.TCollection import TCollection_ExtendedString  # noqa: E402
from OCP.TDataStd import TDataStd_Name  # noqa: E402
from OCP.TDocStd import TDocStd_Document  # noqa: E402
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402
from OCP.TopLoc import TopLoc_Location  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402
from OCP.XCAFApp import XCAFApp_Application  # noqa: E402
from OCP.XCAFDoc import XCAFDoc_DocumentTool  # noqa: E402
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402

from sheet2d.engines import get_engine  # noqa: E402
from sheet2d.engines.curves import arc_points  # noqa: E402
from sheet2d.project import _basis  # noqa: E402

VIEWS = ('top', 'front', 'right', 'trimetric')
ON_MODEL_MM = 0.15        # a drawn point farther than this from every model line is a stray line
ROUND_MM = 0.1            # a drawn circle's center and radius must match a real round edge this closely


def _cast(name):
    return getattr(TopoDS, name + '_s', None) or getattr(TopoDS, name)


def _xyz(p):
    return np.array([p.X(), p.Y(), p.Z()], float)


# ---- the model's own lines --------------------------------------------------------------------------------------

def _model_lines(shapes, toward):
    """3D point runs of every edge and of the outline of every round face seen along `toward`, and the round edges.

    Faces are planes and cylinders only, so the outline of a round face is its straight side lines where the
    surface turns away from the viewer. Any other face type stops the test: the check would not be complete.
    """
    runs, circles = [], []
    toward = np.array(toward, float)
    for shape in shapes:
        explorer = TopExp_Explorer(shape, TopAbs_EDGE)
        while explorer.More():
            curve = BRepAdaptor_Curve(_cast('Edge')(explorer.Current()))
            u0, u1 = curve.FirstParameter(), curve.LastParameter()
            length = GCPnts_AbscissaPoint.Length_s(curve)
            count = max(2, int(length / 0.2) + 1)
            runs.append(np.array([_xyz(curve.Value(u0 + (u1 - u0) * k / (count - 1))) for k in range(count)]))
            if curve.GetType() == GeomAbs_Circle:
                circ = curve.Circle()
                circles.append((_xyz(circ.Location()), _xyz(circ.Axis().Direction()), circ.Radius()))
            explorer.Next()
        explorer = TopExp_Explorer(shape, TopAbs_FACE)
        while explorer.More():
            surface = BRepAdaptor_Surface(_cast('Face')(explorer.Current()))
            kind = surface.GetType()
            explorer.Next()
            if kind == GeomAbs_Plane:
                continue
            assert kind == GeomAbs_Cylinder, 'golden model may only have planes and cylinders'
            cyl = surface.Cylinder()
            pos = cyl.Position()
            loc, axis = _xyz(pos.Location()), _xyz(pos.Direction())
            xdir, ydir = _xyz(pos.XDirection()), _xyz(pos.YDirection())
            side = np.cross(axis, toward)
            if np.linalg.norm(side) < 1e-9:
                continue                                    # seen end-on: its outline is its round edges
            side /= np.linalg.norm(side)
            umin, umax = surface.FirstUParameter(), surface.LastUParameter()
            vmin, vmax = surface.FirstVParameter(), surface.LastVParameter()
            for normal in (side, -side):
                u = math.atan2(normal @ ydir, normal @ xdir)
                u = umin + (u - umin) % (2.0 * math.pi)
                if u <= umax + 1e-9:
                    base = loc + cyl.Radius() * normal
                    runs.append(np.array([base + axis * v for v in np.linspace(vmin, vmax, 50)]))
    return runs, circles


def _segments_2d(runs, right, up):
    segs = []
    for run in runs:
        flat = np.stack([run @ right, run @ up], axis=1)
        segs.append(np.stack([flat[:-1], flat[1:]], axis=1))
    return np.concatenate(segs)


def _distance(points, segs):
    """Distance from each point to the nearest segment."""
    a, b = segs[:, 0], segs[:, 1]
    ab = b - a
    den = np.maximum((ab * ab).sum(axis=1), 1e-18)
    out = np.empty(len(points))
    for i, p in enumerate(points):
        t = np.clip(((p - a) * ab).sum(axis=1) / den, 0.0, 1.0)
        near = a + ab * t[:, None]
        out[i] = np.sqrt(((near - p) ** 2).sum(axis=1)).min()
    return out


# ---- the drawn lines --------------------------------------------------------------------------------------------

def _drawn_points(line):
    kind = line['kind']
    if kind == 'circle':
        (cx, cy), r = line['c'], line['r']
        return np.array([(cx + r * math.cos(t), cy + r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 73)])
    if kind == 'arc':
        return np.array(arc_points(line, 72))
    if kind == 'ellipse':
        (cx, cy), rx, ry, rot = line['c'], line['rx'], line['ry'], line['rot']
        c, s = math.cos(rot), math.sin(rot)
        return np.array([(cx + rx * math.cos(t) * c - ry * math.sin(t) * s,
                          cy + rx * math.cos(t) * s + ry * math.sin(t) * c) for t in np.linspace(0, 2 * math.pi, 73)])
    pts = [np.array(p, float) for p in line.get('pts') or []]
    out = []
    for p, q in zip(pts, pts[1:]):
        steps = max(1, int(np.linalg.norm(q - p) / 0.2))
        out.extend(p + (q - p) * k / steps for k in range(steps))
    out.extend(pts[-1:])
    return np.array(out).reshape(-1, 2)


def _is_real_round_edge(line, circles, toward, right, up):
    """A drawn circle, arc or ellipse matches a round model edge: same center, same size, facing the same way."""
    cx, cy = line['c']
    for center, axis, r in circles:
        if math.hypot(center @ right - cx, center @ up - cy) > ROUND_MM:
            continue
        facing = abs(axis @ np.array(toward, float))
        if line['kind'] in ('circle', 'arc'):
            if facing > 0.99 and abs(line['r'] - r) <= ROUND_MM:
                return True
        elif abs(line['rx'] - r) <= ROUND_MM and abs(line['ry'] - r * facing) <= ROUND_MM:
            return True
    return False


def assert_only_model_lines(views, shapes):
    """No stray line and no circle the model does not have, in every view."""
    problems = []
    for name, view in views.items():
        toward, right, up = (np.array(v, float) for v in _basis(name))
        runs, circles = _model_lines(shapes, toward)
        segs = _segments_2d(runs, right, up)
        for line in view['lines']:
            if line['kind'] in ('circle', 'arc', 'ellipse') and not _is_real_round_edge(line, circles, toward,
                                                                                         right, up):
                problems.append((name, 'circle not in the model', line['kind'], tuple(np.round(line['c'], 2)),
                                 round(line.get('r') or line.get('rx'), 2)))
                continue
            pts = _drawn_points(line)
            if not len(pts):
                continue
            far = _distance(pts, segs)
            if far.max() > ON_MODEL_MM:
                worst = pts[int(far.argmax())]
                problems.append((name, 'stray line', line['kind'], tuple(np.round(worst, 2)),
                                 round(float(far.max()), 2)))
    assert not problems, problems


def assert_shows(view, name, points3d, tol=ON_MODEL_MM):
    """Each 3D point that must show in this view lies on a drawn line."""
    _toward, right, up = (np.array(v, float) for v in _basis(name))
    drawn = [_drawn_points(line) for line in view['lines']]
    segs = np.concatenate([np.stack([p[:-1], p[1:]], axis=1) for p in drawn if len(p) > 1])
    flat = np.array([(np.array(p) @ right, np.array(p) @ up) for p in points3d])
    missed = [tuple(points3d[i]) for i, d in enumerate(_distance(flat, segs)) if d > tol]
    assert not missed, (name, missed)


# ---- golden models ----------------------------------------------------------------------------------------------

def _write_step(path, shape):
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(path)) == 1


def _plate():
    """40 x 20 x 4 plate with one hole near the +X end."""
    plate = BRepPrimAPI_MakeBox(40, 20, 4).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(32, 10, -1), gp_Dir(0, 0, 1)), 3.0, 6.0).Shape()
    return BRepAlgoAPI_Cut(plate, hole).Shape()


def _tab():
    """40 x 20 x 4 tab whose +X end is a short piece of a radius 30 arc (about 39 degrees)."""
    block = BRepPrimAPI_MakeBox(gp_Pnt(0, -10, 0), 40, 20, 4).Shape()
    round_end = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(10, 0, -1), gp_Dir(0, 0, 1)), 30.0, 6.0).Shape()
    return BRepAlgoAPI_Common(block, round_end).Shape()


def _golden_assembly(path):
    """Plate, the same plate turned 180 degrees and moved 60 along Y, and the tab 30 to -Y and 10 up.

    Returns the placed shapes, the way the model really sits."""
    turned = gp_Trsf()
    turned.SetRotation(gp_Ax1(gp_Pnt(20, 10, 0), gp_Dir(0, 0, 1)), math.pi)
    move = gp_Trsf()
    move.SetTranslation(gp_Vec(0, 60, 0))
    turned = move.Multiplied(turned)
    lift = gp_Trsf()
    lift.SetTranslation(gp_Vec(0, -30, 10))
    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    app.NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    top = tool.NewShape()
    TDataStd_Name.Set_s(top, TCollection_ExtendedString('Golden'))
    placed = []
    for name, shape, trsfs in (('Bracket plate', _plate(), [gp_Trsf(), turned]), ('Round tab', _tab(), [lift])):
        proto = tool.AddShape(shape, False)
        TDataStd_Name.Set_s(proto, TCollection_ExtendedString(name))
        for trsf in trsfs:
            tool.AddComponent(top, proto, TopLoc_Location(trsf))
            placed.append(shape.Moved(TopLoc_Location(trsf)))
    tool.UpdateAssemblies()
    writer = STEPCAFControl_Writer()
    writer.Transfer(doc, STEPControl_AsIs)
    assert writer.Write(str(path)) == IFSelect_ReturnStatus.IFSelect_RetDone
    return placed


def _circle_points(cx, cy, z, r, n=16, a0=0.0, a1=2 * math.pi):
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n), z)
            for k in range(n + 1)]


# ---- tests ------------------------------------------------------------------------------------------------------

def test_a_cylinder_draws_only_its_own_lines(tmp_path):
    radius = 5.0
    shape = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), radius, 12.0).Shape()
    step = tmp_path / 'cyl.step'
    _write_step(step, shape)
    views, _timing = get_engine('xq').project_views(VIEWS, step=str(step), mode='exact')
    assert_only_model_lines(views, [shape])
    assert_shows(views['top'], 'top', _circle_points(0, 0, 12, radius))
    # Front: the two side outlines of the round face and the top and bottom edges.
    assert_shows(views['front'], 'front', [(-5, 0, 6), (5, 0, 6), (0, 0, 0), (0, 0, 12)])


@pytest.mark.parametrize('mode', ['exact', 'quick'])
def test_golden_assembly_has_no_stray_lines_or_fake_circles(tmp_path, mode):
    step = tmp_path / 'golden.step'
    shapes = _golden_assembly(step)
    views, _timing = get_engine('xq').project_views(VIEWS, step=str(step), mode=mode)
    assert_only_model_lines(views, shapes)
    half = math.asin(10.0 / 30.0)
    # Top: both holes where they really are (the turned copy's at x = 8), and the tab's arc end.
    assert_shows(views['top'], 'top', _circle_points(32, 10, 4, 3.0) + _circle_points(8, 70, 4, 3.0)
                 + _circle_points(10, -30, 14, 30.0, 8, -half, half) + [(0, 0, 4), (40, 80, 4), (0, -40, 14)])
    # Front: plate and tab outlines, and the side line where the tab's round end turns away.
    assert_shows(views['front'], 'front', [(20, 0, 0), (20, 0, 4), (20, 0, 10), (20, 0, 14), (40, 0, 12)])
    # Right: each part's outline; the tab's arc end is seen edge-on, as wide as the tab only.
    assert_shows(views['right'], 'right', [(40, 10, 4), (40, 70, 0), (40, -30, 14), (40, -30, 10)])
