"""Stray-line fixes (ADR-119): true fits, smooth bodies, the cleanup pass, S-bend sampling, view-set-free builds,
parallel views."""
import math
import os

import pytest


@pytest.fixture
def xq():
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from vieweng import xq as mod
    return mod


def _poly(pts, style='vis'):
    return {'kind': 'poly', 'pts': [tuple(p) for p in pts], 'style': style, 'closed': False}


def _circle(c, r, style='vis'):
    return {'kind': 'circle', 'c': c, 'r': r, 'style': style}


# --- strict fits: a curve never moves a line -----------------------------------------------------------------

def test_a_true_arc_is_kept(xq):
    pts = [(10 * math.cos(a), 10 * math.sin(a)) for a in [i * 0.05 for i in range(21)]]
    arc = {'kind': 'arc', 'c': (0.0, 0.0), 'r': 10.0, 'a0': 0.0, 'a1': 1.0, 'style': 'vis'}
    assert xq._true_fit(arc, pts, 'vis', 0.01, 0.01)['kind'] == 'arc'


def test_an_arc_that_bends_away_from_its_chain_becomes_a_polyline(xq):
    # A wavy chain: a circle through it misses the wave by far more than one pixel.
    pts = [(10 * math.cos(a) + 0.4 * math.sin(8 * a), 10 * math.sin(a)) for a in [i * 0.05 for i in range(21)]]
    arc = {'kind': 'arc', 'c': (0.0, 0.0), 'r': 10.0, 'a0': 0.0, 'a1': 1.0, 'style': 'vis'}
    out = xq._true_fit(arc, pts, 'vis', 0.01, 0.01)
    assert out['kind'] == 'poly'


# --- smooth bodies (o-rings) draw as outline only --------------------------------------------------------------

def _cord(points, r):
    """A bent round cord made of straight pieces and balls at the joints, like an o-ring from a mesh-made model."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    shape = BRepPrimAPI_MakeSphere(gp_Pnt(*points[0]), r).Shape()
    for p, q in zip(points, points[1:]):
        d = [q[i] - p[i] for i in range(3)]
        n = math.sqrt(sum(v * v for v in d))
        cyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p), gp_Dir(*d)), r, n).Shape()
        shape = BRepAlgoAPI_Fuse(shape, cyl).Shape()
        shape = BRepAlgoAPI_Fuse(shape, BRepPrimAPI_MakeSphere(gp_Pnt(*q), r).Shape()).Shape()
    return shape


def test_a_segmented_cord_is_a_smooth_body_but_a_box_or_one_rod_is_not(xq):
    # An o-ring cord made of patches: faces meet smoothly and none is flat. A box: flat faces, sharp edges.
    # A plain rounded rod (3 faces) is a real part shape and keeps its tangent edges (ADR-084).
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    bent = [(20 * math.cos(a), 20 * math.sin(a), 0.0) for a in [i * 0.3 for i in range(6)]]
    assert xq._is_smooth_body(_cord(bent, 2.0))
    assert not xq._is_smooth_body(_cord([(0.0, 0.0, 0.0), (0.0, 0.0, 20.0)], 2.0))
    assert not xq._is_smooth_body(BRepPrimAPI_MakeBox(10.0, 10.0, 10.0).Shape())


# --- cleanup pass ----------------------------------------------------------------------------------------------

def test_a_repeated_line_is_drawn_once(xq):
    line = [(0.0, 0.0), (10.0, 0.0)]
    out = xq._clean_lines([_poly(line), _poly(line), _poly([(0.0, 0.0), (0.0, 10.0)])], 0.01)
    assert len(out) == 2


def test_a_repeated_circle_is_drawn_once_but_a_counterbore_keeps_both_rings(xq):
    px = 0.05
    same = xq._clean_lines([_circle((0.0, 0.0), 4.0), _circle((0.0, 0.0), 4.0)], px)
    assert len(same) == 1
    # Two real rings 0.03 mm apart (under a pixel): both stay.
    rings = xq._clean_lines([_circle((0.0, 0.0), 4.10), _circle((0.0, 0.0), 4.13)], px)
    assert len(rings) == 2


def test_a_short_stub_with_a_free_end_is_dropped(xq):
    px = 0.01
    wall = _poly([(0.0, -5.0), (0.0, 5.0)])
    stub = _poly([(0.0, 0.0), (0.05, 0.0)], style='thin')  # 5 px, one end on the wall, one end in the air
    out = xq._clean_lines([wall, stub], px)
    assert out == [wall]


def test_a_short_line_between_two_lines_stays(xq):
    px = 0.01
    a = _poly([(0.0, -5.0), (0.0, 5.0)])
    b = _poly([(0.1, -5.0), (0.1, 5.0)])
    rung = _poly([(0.0, 0.0), (0.1, 0.0)])
    assert len(xq._clean_lines([a, b, rung], px)) == 3


# --- S-bend sampling --------------------------------------------------------------------------------------------

def test_an_s_bend_is_sampled_within_the_deflection(xq):
    import numpy as np
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.GeomAPI import GeomAPI_PointsToBSpline
    from OCP.collections import Array1_gp_Pnt as TColgp_Array1OfPnt
    from OCP.gp import gp_Pnt
    xs = [i * 0.5 for i in range(41)]
    ys = [1.5 * math.tanh(2.0 * (x - 10.0)) for x in xs]  # flat, a sharp S, flat
    arr = TColgp_Array1OfPnt(1, len(xs))
    for i, (x, y) in enumerate(zip(xs, ys)):
        arr.SetValue(i + 1, gp_Pnt(x, y, 0.0))
    edge = BRepBuilderAPI_MakeEdge(GeomAPI_PointsToBSpline(arr).Curve()).Edge()
    curve = BRepAdaptor_Curve(edge)
    defl = 0.01
    pts = xq._deflect_points(curve, defl)
    # Every point of the true curve is within defl of the sampled polyline.
    u0, u1 = curve.FirstParameter(), curve.LastParameter()
    worst = 0.0
    for k in range(2001):
        p = curve.Value(u0 + (u1 - u0) * k / 2000.0)
        q = np.array([p.X(), p.Y(), p.Z()])
        a, b = pts[:-1], pts[1:]
        d = b - a
        t = np.clip(((q - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-30), 0, 1)
        worst = max(worst, float(np.min(np.linalg.norm(a + t[:, None] * d - q, axis=1))))
    assert worst <= 1.5 * defl


# --- on demand and parallel views -------------------------------------------------------------------------------

def _plate_step(path):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    plate = BRepPrimAPI_MakeBox(60.0, 40.0, 8.0).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(30.0, 20.0, -1.0), gp_Dir(0, 0, 1)), 6.0, 10.0).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(BRepAlgoAPI_Cut(plate, hole).Shape(), STEPControl_AsIs)
    assert writer.Write(str(path)) == 1
    return str(path)


@pytest.fixture
def cache(tmp_path, monkeypatch, xq):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setattr(xq, '_BUILD_MEMO', {})


def test_adding_one_view_reuses_the_build(tmp_path, cache, xq):
    step = _plate_step(tmp_path / 'plate.step')
    xq.XqEngine().project_views(('front', 'top', 'right'), step=step, mode='quick')
    _views, timing = xq.XqEngine().project_views(('trimetric',), step=step, mode='quick')
    assert timing['build_cached'] is True


def test_views_in_parallel_match_views_one_by_one(tmp_path, cache, xq, monkeypatch):
    step = _plate_step(tmp_path / 'plate.step')
    names = ('front', 'top', 'trimetric')
    monkeypatch.setenv('SRDP_VIEW_REUSE', '0')  # draw both times; a reused view would prove nothing
    monkeypatch.setenv('SRDP_VIEW_WORKERS', '1')
    one, _t = xq.XqEngine().project_views(names, step=step, mode='quick')
    monkeypatch.setenv('SRDP_VIEW_WORKERS', '2')
    monkeypatch.setattr(xq, 'PARALLEL_MIN_TRIS', 0)
    many, timing = xq.XqEngine().project_views(names, step=step, mode='quick')
    assert timing.get('view_workers') == 2
    for n in names:
        assert sorted(map(repr, one[n]['lines'])) == sorted(map(repr, many[n]['lines']))
