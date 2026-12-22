"""ADR-175: quicker hole reading and detail views give exactly what the slower ways give."""
import random

import pytest


@pytest.fixture(scope='module')
def part(tmp_path_factory):
    """A 200 x 60 x 20 block with a row of holes, a ball-nosed pocket and a tilted hole; and its STEP."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeTorus
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    shape = BRepPrimAPI_MakeBox(200.0, 60.0, 20.0).Shape()
    tools = [BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20, z), gp_Dir(0, 0, 1)), 3.0, 30.0).Shape()
             for x, z in ((15, -5), (30, 8), (100, -5), (185, 12))]
    tools.append(BRepPrimAPI_MakeSphere(gp_Pnt(60, 40, 20), 8.0).Shape())
    tools.append(BRepPrimAPI_MakeTorus(gp_Ax2(gp_Pnt(150, 30, 20), gp_Dir(0, 0, 1)), 12.0, 3.0).Shape())
    tools.append(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(120, 45, -5), gp_Dir(0.3, 0, 1)), 2.0, 40.0).Shape())
    for tool in tools:
        shape = BRepAlgoAPI_Cut(shape, tool).Shape()
    step = tmp_path_factory.mktemp('part') / 'block.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return shape, str(step)


def test_inside_answers_as_the_solid_classifier_does(part):
    from vieweng.inside import Inside, classify
    from vieweng.xq import _solid_list
    solid = _solid_list(part[0])[0]
    inside = Inside(solid, 0.01)
    rng = random.Random(3)
    points = [(rng.uniform(-10, 210), rng.uniform(-10, 70), rng.uniform(-10, 30)) for _ in range(300)]
    points += [(15, 20, 10), (30, 20, 7.99), (30, 20, 8.02), (0, 0, 0), (100, 30, 20), (100, 30, 20.02), (100, 30, 19.98)]
    assert [inside(p) for p in points] == [classify(solid, p, 0.01) for p in points]
    assert inside.asked < 60        # the classifier is the exception


@pytest.mark.parametrize('view,center,style', [
    ('top', (30, 20), 'visible'), ('top', (0, 0), 'visible'), ('front', (100, 10), 'hidden_dashed'),
    ('trimetric', None, 'visible')])
def test_a_detail_view_has_the_lines_it_has_with_every_edge_drawn(part, view, center, style, tmp_path, monkeypatch):
    from sheet2d.detail import clip_lines
    from sheet2d.project import _basis
    from vieweng import xq
    basis = _basis(view)
    if center is None:
        center = tuple(sum(a * b for a, b in zip((60, 40, 20), axis)) for axis in basis[1:])
    window = {'center': center, 'ext': (16.8, 16.8), 'scale': 4.0}

    def draw(folder):
        monkeypatch.setenv('SRDP_CACHE', str(tmp_path / folder))
        xq._BUILD_MEMO.clear()
        lines = xq.render_detail(part[1], basis, window, quality='high', style=style)[0]['lines']
        return len(lines), clip_lines(lines, {'boundary': 'circle', 'center': center, 'r': 8.0})
    some, quick = draw('quick')
    monkeypatch.setattr(xq, '_near_rects', lambda *a: None)
    monkeypatch.setattr(xq, '_near_window', lambda lines, *a: lines)
    every, slow = draw('slow')
    assert slow and quick == slow
    assert some < every or view == 'front'      # the front view has three lines, all near


def test_points_far_from_the_places_asked_for_change_no_answer():
    import numpy as np
    from vieweng.tidy import _Hash
    rng = np.random.default_rng(5)
    pts = rng.uniform(-40, 60, (20000, 2))
    asked = np.vstack([rng.uniform(-40, 60, (30, 2)), [(-40, 60), (61, -41)]])
    every, some = _Hash(pts, 1.5), _Hash(pts, 1.5, asked=asked)
    assert len(some.order) < len(every.order) / 2
    for p in asked:
        assert every.near(p).tolist() == some.near(p).tolist()
