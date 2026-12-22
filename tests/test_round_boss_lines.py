"""A round boss on a plate (PRT-0047, ADR-192): its side line reaches the plate, and the edge around its foot has no
breaks."""
import math

import pytest

IN = 25.4


@pytest.fixture
def lines(tmp_path, monkeypatch):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setenv('SRDP_VIEW_WORKERS', '1')
    from sheet2d.engines import get_engine
    from vieweng import xq

    def draw(view, half_width):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
        from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
        plate = BRepPrimAPI_MakeBox(gp_Pnt(-1.5 * IN, -half_width * IN, 0), 3 * IN, 2 * half_width * IN, 0.2 * IN).Shape()
        axis = gp_Ax2(gp_Pnt(-0.5 * IN, 0, 0), gp_Dir(0, 0, 1), gp_Dir(-1, 0, 0))
        boss = BRepPrimAPI_MakeCylinder(axis, 0.5 * IN, IN).Shape()
        step = tmp_path / ('boss-%s.step' % half_width)
        writer = STEPControl_Writer()
        writer.Transfer(BRepAlgoAPI_Fuse(plate, boss).Shape(), STEPControl_AsIs)
        assert writer.Write(str(step)) == 1
        views, _meta = get_engine('xq').project_views((view,), step=str(step), mode='exact')
        return views[view]['lines'], xq
    return draw


@pytest.mark.parametrize('half_width', [1.0, 1.052])       # at 1.052 the line stopped 1.5 mm short
def test_both_side_lines_of_a_boss_run_its_whole_height(lines, half_width):
    drawn, xq = lines('left', half_width)
    for side in (-0.5 * IN, 0.5 * IN):
        spans = sorted(sorted((float(a[1]), float(b[1]))) for line in drawn for a, b in zip(xq._pts_of(line), xq._pts_of(line)[1:])
                       if abs(a[0] - side) < 0.25 and abs(b[0] - side) < 0.25)
        at = 0.2 * IN
        for low, high in spans:
            assert low <= at + 0.1, 'a break in the side line at %.2f' % at
            at = max(at, high)
        assert at > IN - 0.1


def test_the_edge_around_a_boss_foot_has_no_breaks(lines):
    import numpy as np
    from sheet2d.project import _basis
    drawn, xq = lines('trimetric', 1.0)
    toward, right, up = (np.asarray(v, float) for v in _basis('trimetric'))
    ink = np.concatenate([xq._line_samples(line, 0.05) for line in drawn])
    angle = np.linspace(0, 2 * math.pi, 1500)
    out = np.c_[np.cos(angle), np.sin(angle), np.zeros(len(angle))]
    foot = (np.array([-0.5 * IN, 0, 0.2 * IN]) + 0.5 * IN * out)[out @ toward > 0.02]       # the side facing the reader
    paper = np.c_[foot @ right, foot @ up]
    off = np.array([np.hypot(*(ink - p).T).min() for p in paper])
    assert off.max() < 0.06
