"""Round edges come from the real circle, not a fit through straight pieces."""
import math

import pytest

from sheet2d.engines.curves import analytic_curve

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from sheet2d.engines import get_engine


def test_a_facing_circle_stays_a_circle_and_a_tilted_one_is_an_ellipse():
    origin = (0.0, 0.0, 0.0)
    xdir = (1.0, 0.0, 0.0)
    ydir = (0.0, 1.0, 0.0)
    facing = analytic_curve(origin, xdir, ydir, 5.0, 0.0, 2.0 * math.pi, (1, 0, 0), (0, 1, 0), 'vis')
    assert facing['kind'] == 'circle'
    assert abs(facing['r'] - 5.0) < 1e-9
    tilted = analytic_curve(
        origin, xdir, ydir, 5.0, 0.0, 2.0 * math.pi, (1, 0, 0), (0, 0.6, 0.8), 'vis')
    assert tilted['kind'] == 'ellipse'
    assert tilted['rx'] > tilted['ry'] > 0
    # Principal axes already at 30 degrees must not come out as 0.
    deg = math.radians(30)
    xdir = (4.0 * math.cos(deg), 4.0 * math.sin(deg), 0.0)
    ydir = (-1.5 * math.sin(deg), 1.5 * math.cos(deg), 0.0)
    turned = analytic_curve(origin, xdir, ydir, 1.0, 0.0, 2.0 * math.pi, (1, 0, 0), (0, 1, 0), 'vis')
    assert turned['kind'] == 'ellipse'
    assert abs((turned['rot'] - deg + math.pi / 2) % math.pi - math.pi / 2) < 1e-6
    partial = analytic_curve(origin, xdir, ydir, 1.0, 0.0, math.pi / 2, (1, 0, 0), (0, 1, 0), 'vis')
    # A tilted partial edge is not a circular arc.
    assert partial['kind'] == 'poly'
    quarter = analytic_curve(
        origin, (1, 0, 0), (0, 1, 0), 5.0, 0.0, math.pi / 2, (1, 0, 0), (0, 1, 0), 'vis')
    assert quarter['kind'] == 'arc'
    assert quarter['r'] == pytest.approx(5.0)
    assert abs(abs(quarter['a1'] - quarter['a0']) - math.pi / 2) < 1e-6


def test_a_cylinder_top_uses_the_real_radius(tmp_path):
    axis = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))
    shape = BRepPrimAPI_MakeCylinder(axis, 5.0, 12.0).Shape()
    step = tmp_path / 'cyl.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    views, _timing = get_engine('xq').project_views(('top', 'trimetric'), step=str(step), mode='exact')
    top = [line for line in views['top']['lines'] if line.get('analytic') and line['kind'] == 'circle']
    assert top
    assert abs(top[0]['r'] - 5.0) < 1e-6
    assert any(line.get('analytic') and line['kind'] == 'ellipse' for line in views['trimetric']['lines'])


def test_a_cut_circle_is_an_arc_not_a_polyline(tmp_path):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    cyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 5.0, 12.0).Shape()
    box = BRepPrimAPI_MakeBox(gp_Pnt(-10, -10, -1), gp_Pnt(0, 10, 20)).Shape()
    shape = BRepAlgoAPI_Cut(cyl, box).Shape()
    step = tmp_path / 'half.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    views, _timing = get_engine('xq').project_views(('top',), step=str(step), mode='exact')
    arcs = [line for line in views['top']['lines'] if line.get('analytic') and line['kind'] == 'arc']
    assert arcs
    assert abs(arcs[0]['r'] - 5.0) < 1e-4
    assert all(not (line['kind'] == 'circle' and abs(line['r'] - 5.0) < 0.1) for line in views['top']['lines'])


def test_a_chain_that_folds_back_along_an_arc_is_not_a_near_full_circle():
    """Two edges on one round edge, joined end to end, run out and back: never one arc drawn the long way
    round (the stray AOI circles, 2026-12-09)."""
    import math
    from sheet2d.engines.curves import fit_arc
    out = [(32.0 * math.cos(a), 32.0 * math.sin(a)) for a in [math.radians(d) for d in range(82, 45, -1)]]
    back = [(32.0 * math.cos(a), 32.0 * math.sin(a)) for a in [math.radians(d) for d in range(46, 136)]]
    forth = [(32.0 * math.cos(a), 32.0 * math.sin(a)) for a in [math.radians(d) for d in range(135, 89, -1)]]
    assert fit_arc(out + back + forth, 0.05) is None
    one = fit_arc(back, 0.05)
    assert one and abs(abs(one['a1'] - one['a0']) - math.radians(89)) < 0.02


def test_a_tilted_holes_oval_does_not_stretch_the_view(tmp_path):
    """The oval is tall in the front view and was measured as if it lay on its side: a 62.93 wide foot with a slanted
    end printed 63.79 (FH-204, 2026-12-23)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.gp import gp_Vec
    # A bar 40 wide with a 60 degree face at its left end (seen from above), and a 4.7 hole square to that face.
    outline = BRepBuilderAPI_MakePolygon()
    for x, y in ((0, 0), (40, 0), (40, 20), (20 * math.tan(math.radians(20)), 20)):
        outline.Add(gp_Pnt(x, y, 0))
    outline.Close()
    bar = BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(outline.Wire()).Face(), gp_Vec(0, 0, 12)).Shape()
    lean = math.radians(20)
    into = gp_Dir(math.cos(lean), -math.sin(lean), 0)
    start = gp_Pnt(3.0 * math.tan(lean) - 5 * math.cos(lean), 3.0 + 5 * math.sin(lean), 6)
    shape = BRepAlgoAPI_Cut(bar, BRepPrimAPI_MakeCylinder(gp_Ax2(start, into), 2.35, 15.0).Shape()).Shape()
    step = tmp_path / 'foot.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    views, _timing = get_engine('xq').project_views(('back', 'front', 'left'), step=str(step), mode='exact')
    # The slanted face shows its hole as an oval from the back and from the left.
    for name, wide in (('front', 40.0), ('back', 40.0), ('left', 20.0)):
        u0, u1, v0, v1 = views[name]['extent']
        assert (round(u1 - u0, 3), round(v1 - v0, 3)) == (wide, 12.0), name


def test_a_turned_ellipse_is_boxed_as_it_lies():
    from vieweng.xq import _pts_of
    line = {'kind': 'ellipse', 'c': (10.0, 20.0), 'rx': 5.0, 'ry': 1.0, 'rot': math.pi / 2}
    assert [tuple(round(v, 9) for v in p) for p in _pts_of(line)] == [(9.0, 15.0), (11.0, 25.0)]
    line['rot'] = math.pi / 4
    (u0, v0), (u1, v1) = _pts_of(line)
    assert round(u1 - u0, 6) == round(v1 - v0, 6) == round(2 * math.sqrt(13.0), 6)


def test_an_outer_edge_is_moved_onto_the_model_from_either_side(tmp_path):
    """A line drawn on to meet its neighbour can pass the model, and a rounded rim can stop short of it."""
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from vieweng.xq import _Exact, _to_true_edge
    exact = _Exact(BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(40, 10, 16)).Shape())
    right, up = np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0])

    def drawn(high, wide):
        return [{'kind': 'poly', 'style': 'vis', 'pts': [(0.0, 0.0), (wide, 0.0), (wide, 8.0), (20.0, high), (0.0, 16.0)]}]
    lines, sides = _to_true_edge(drawn(16.06, 39.97), exact, right, up, 0.05, 0.1)
    assert {k: round(v, 6) for k, v in sides.items()} == {1: 40.0, 3: 16.0}
    assert [tuple(round(v, 5) for v in p) for p in lines[0]['pts']] == [(0, 0), (40, 0), (40, 8), (20, 16), (0, 16)]
    # Far past or far short is not a drawing error: something else is there, or a part was left out of the view.
    before = drawn(17.0, 39.0)
    lines, sides = _to_true_edge(before, exact, right, up, 0.05, 0.1)
    assert lines == before and not sides
