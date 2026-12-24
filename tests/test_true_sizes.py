"""Overall sizes come from the true model, not from sampled lines (found on live Fusion parts 2026-12-21, ADR-160)."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing'))


def _write(shape, path):
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    writer.Write(str(path))
    return str(path)


def _sizes(step):
    from sheet2d.engines import get_engine
    views, _timing = get_engine('xq').project_views(('front', 'top', 'right'), step=step, mode='exact')
    return {n: (v['extent'][1] - v['extent'][0], v['extent'][3] - v['extent'][2]) for n, v in views.items()}


def test_arc_box_has_the_points_even_steps_miss():
    from sheet2d.engines.curves import arc_box
    clip = {'c': (0.0, 0.0), 'r': 8.0, 'a0': math.radians(50), 'a1': math.radians(310)}
    want = (-8.0, -8.0, 8.0 * math.cos(math.radians(50)), 8.0)
    assert arc_box(clip) == pytest.approx(want)
    assert arc_box(dict(clip, a0=clip['a1'], a1=clip['a0'])) == pytest.approx(want)     # drawn the other way round
    low = {'c': (1.0, 2.0), 'r': 3.0, 'a0': -0.4, 'a1': 0.3}
    assert arc_box(low) == pytest.approx((1 + 3 * math.cos(-0.4), 2 + 3 * math.sin(-0.4), 4.0, 2 + 3 * math.sin(0.3)))


def test_round_parts_have_their_true_overall_size():
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import tempfile
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf
    turn = gp_Trsf()
    turn.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 0.7)     # no seam or mesh corner on an axis
    with tempfile.TemporaryDirectory() as tmp:
        for shape, across, high in ((BRepPrimAPI_MakeCylinder(151.3, 40.0).Shape(), 302.6, 40.0),
                                    (BRepPrimAPI_MakeSphere(97.7, 0.0, math.pi / 2).Shape(), 195.4, 97.7)):
            got = _sizes(_write(BRepBuilderAPI_Transform(shape, turn, True).Shape(), os.path.join(tmp, 'round.step')))
            assert got['front'] == pytest.approx((across, high), abs=1e-3)
            assert got['right'] == pytest.approx((across, high), abs=1e-3)
            assert got['top'] == pytest.approx((across, across), abs=1e-3)


def test_a_chamfer_outside_a_boss_is_no_countersink():
    pytest.importorskip('OCP')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from vieweng.holes import analyze, callout

    def at(z):
        return gp_Ax2(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1))
    boss = BRepAlgoAPI_Fuse(BRepPrimAPI_MakeCylinder(at(0), 12.7, 24.4).Shape(),
                            BRepPrimAPI_MakeCone(at(24.4), 12.7, 11.7, 1.0).Shape()).Shape()
    bored = BRepAlgoAPI_Cut(boss, BRepPrimAPI_MakeCylinder(at(-1), 6.35, 30.0).Shape()).Shape()
    holes = analyze(bored)
    assert len(holes) == 1 and callout(holes[0])['rec']['csk'] is None
    sunk = BRepAlgoAPI_Cut(bored, BRepPrimAPI_MakeCone(at(22.4), 6.35, 9.35, 3.0).Shape()).Shape()
    csk = callout(analyze(sunk)[0])['rec']['csk']           # a real one is still found
    assert csk and csk[1] == pytest.approx(90.0)
    for deg in (60, 82, 100, 110, 120):         # 100 and wider were left off with no warning (work Fusion, 2026-12-24; ADR-280)
        out = 6.35 + 3.0 * math.tan(math.radians(deg / 2))
        wide = BRepAlgoAPI_Cut(BRepPrimAPI_MakeCylinder(at(0), 25.0, 25.4).Shape(), BRepPrimAPI_MakeCylinder(at(-1), 6.35, 30.0).Shape()).Shape()
        csk = callout(analyze(BRepAlgoAPI_Cut(wide, BRepPrimAPI_MakeCone(at(22.4), 6.35, out, 3.0).Shape()).Shape())[0])['rec']['csk']
        assert csk == (pytest.approx(2 * out, abs=.01), pytest.approx(deg))
