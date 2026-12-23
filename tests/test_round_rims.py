"""A tilted round edge is drawn smooth and right up to the outline (ADR-261)."""
import math

import numpy as np
import pytest

from sheet2d.engines.curves import analytic_curve

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from sheet2d.engines import get_engine
from vieweng.xq import _line_samples

TILT = math.radians(24.5)       # the screws of the fuel hanger lie about this far off the view


def _view(shape, tmp_path, name='right'):
    step = tmp_path / 'part.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    views, _ = get_engine('xq').project_views((name,), step=str(step), styles={name: 'visible'}, qualities={name: 'high'})
    return views[name]['lines']


def _screw():
    """A socket head screw seen from its tip, tilted: shank 4 mm, head 7 mm."""
    way = gp_Dir(math.cos(TILT), 0, math.sin(TILT))
    shank = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), way), 2.0, 12.0).Shape()
    head = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-4 * math.cos(TILT), 0, -4 * math.sin(TILT)), way), 3.5, 4.0).Shape()
    return BRepAlgoAPI_Fuse(shank, head).Shape()


def _points(line):
    return np.asarray(line['pts'], float)


def test_a_partly_seen_oval_has_no_corners():
    curve = analytic_curve((0, 0, 0), (1, 0, 0), (0, 1, 0), 5.0, 0.0, math.pi, (1, 0, 0), (0, 0.4, 0.9), 'vis')
    assert curve['kind'] == 'poly'
    steps = np.diff(_points(curve), axis=0)
    turn = np.abs(np.diff(np.unwrap(np.arctan2(steps[:, 1], steps[:, 0]))))
    assert np.degrees(turn).max() < 6.0       # it was 14 degrees at the tight end


def _off(lines, wanted):
    """How far the drawn lines leave the wanted points, at the worst one."""
    drawn = np.vstack([np.asarray(_line_samples(line, 0.01))[:, :2] for line in lines])
    return max(float(np.hypot(*(drawn - point).T).min()) for point in wanted)


def _rim(radius, back, tilt, start=0.0):
    """Points on a round edge lying `back` mm along an axis turned `tilt` off the view."""
    u = np.linspace(start, 2.0 * math.pi, 361)
    return np.c_[radius * np.cos(u), back * math.sin(tilt) + radius * math.cos(tilt) * np.sin(u)]


def test_the_rear_rim_of_a_screw_head_reaches_its_outline(tmp_path):
    # Its lower half is in view, right up to both side lines. It stopped 0.1 mm short of them.
    assert _off(_view(_screw(), tmp_path), _rim(3.5, -4.0, TILT, math.pi)) < 0.02


@pytest.mark.parametrize('degrees', (5, 20, 86))
def test_a_turned_round_edge_keeps_its_true_size(tmp_path, degrees):
    # Up to 23 degrees it was drawn as a circle of the mean size, from 85.5 on as a flat line: 0.1 to 0.7 mm off here.
    tilt = math.radians(degrees)
    way = gp_Dir(math.cos(tilt), 0, math.sin(tilt))
    disc = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), way), 10.0, 6.0).Shape()
    lines = _view(disc, tmp_path)
    assert _off(lines, _rim(10.0, 6.0, tilt)) < 0.015
    assert not any(line['kind'] == 'circle' for line in lines)


def test_the_far_rim_of_a_hole_stays_inside_its_near_rim(tmp_path):
    plate = BRepPrimAPI_MakeBox(gp_Pnt(-30, -20, 0), gp_Pnt(30, 20, 3)).Shape()
    drill = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, -1), gp_Dir(0, 0, 1)), 5.0, 5.0).Shape()
    lines = _view(BRepAlgoAPI_Cut(plate, drill).Shape(), tmp_path, 'trimetric')
    near = next(l for l in lines if l['kind'] == 'ellipse')
    cos, sin = math.cos(near['rot']), math.sin(near['rot'])
    far = [_points(l) - np.asarray(near['c'], float) for l in lines if l['kind'] == 'poly' and len(l['pts']) > 8]
    far = [p for p in far if np.hypot(*p.T).max() < 7.0]
    assert far, 'the far rim shows through the hole'
    for p in far:
        a, b = p @ (cos, sin) / near['rx'], p @ (-sin, cos) / near['ry']
        assert np.hypot(a, b).max() < 1.02
