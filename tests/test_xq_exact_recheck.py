"""Exact re-check of the samples the depth picture is unsure of (ADR-125): a line a hair behind a face is hidden,
a line on an outline stays, and views stay the same where nothing is in doubt."""
import math

import pytest


@pytest.fixture
def xq():
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from vieweng import xq as mod
    return mod


@pytest.fixture
def cache(tmp_path, monkeypatch, xq):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setenv('SRDP_VIEW_WORKERS', '1')
    monkeypatch.setattr(xq, '_BUILD_MEMO', {})


def _slab_step(path):
    """A thin slab (z 7 to 8) over a base plate (z 0 to 6): the slab's underside is a face a hair above anything
    placed just under it."""
    from OCP.BRep import BRep_Builder
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopoDS import TopoDS_Compound
    from OCP.gp import gp_Pnt
    both = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(both)
    builder.Add(both, BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(60, 40, 6)).Shape())
    builder.Add(both, BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 7), gp_Pnt(50, 30, 8)).Shape())
    writer = STEPControl_Writer()
    writer.Transfer(both, STEPControl_AsIs)
    assert writer.Write(str(path)) == 1
    return str(path)


def _ready(xq, shape, view='top', px=0.02):
    import numpy as np
    from OCP.gp import gp_Dir
    from sheet2d.project import _basis
    ex = xq._Exact(shape, 0.02)
    toward, right, up = [np.asarray(v, float) for v in _basis(view)]
    ex.view = (toward, right, up)
    ex.flat_tris = {}
    return ex, toward, gp_Dir(*toward)


def test_a_point_a_hair_under_a_face_is_hidden_and_one_beside_it_is_not(xq):
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    slab = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 7), gp_Pnt(50, 30, 8)).Shape()
    ex, toward, along = _ready(xq, slab)
    every = np.arange(len(ex.faces))
    assert ex._hidden(np.array([30.0, 20.0, 6.9]), every, along, 1e-3, toward)       # 0.1 mm under the slab
    assert not ex._hidden(np.array([50.05, 20.0, 6.9]), every, along, 1e-3, toward)  # just past its side


def test_a_curved_face_a_hair_above_hides_but_its_own_edge_is_not_hidden_by_it(xq):
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    # A rod lying along x: seen from the top, its round side is a curved face over the points under it.
    rod = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), 3.0, 40.0).Shape()
    ex, toward, along = _ready(xq, rod)
    every = np.arange(len(ex.faces))
    assert ex._hidden(np.array([20.0, 0.0, -3.1]), every, along, 1e-3, toward)  # 0.1 mm under the rod
    # A point on the rod's end rim at the top: on the rod's own faces, nothing over it.
    assert not ex._hidden(np.array([40.0, 0.0, 3.0]), every, along, 1e-3, toward)


def test_a_graze_does_not_hide(xq):
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Lin, gp_Pnt
    rod = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), 3.0, 40.0).Shape()
    ex, toward, along = _ready(xq, rod)
    side = [i for i in range(len(ex.faces)) if ex._kind(i)[0] == 'axis'][0]
    # Straight up past the rod's widest point, a hair inside it: the ray only grazes the round side.
    assert not ex._ray_hits(side, gp_Lin(gp_Pnt(20.0, 2.9999, -1.0), along), 1e-3)
    # Straight up through the middle: a real crossing.
    assert ex._ray_hits(side, gp_Lin(gp_Pnt(20.0, 0.0, -5.0), along), 1e-3)


def test_the_recheck_only_trims_hairs_off_corners(tmp_path, cache, xq, monkeypatch):
    # A slab over a plate has nothing a hair behind a face: the re-check may only trim a sample or two where an edge
    # runs into an outline corner (the depth picture's 3 x 3 pixel test lets those through).
    step = _slab_step(tmp_path / 'slab.step')
    names = ('front', 'top', 'right', 'trimetric')
    with_check, _t = xq.XqEngine().project_views(names, step=step, mode='exact')
    monkeypatch.setattr(xq, '_exact_for', lambda box, shape, defl: None)
    monkeypatch.setattr(xq, '_BUILD_MEMO', {})
    without, _t = xq.XqEngine().project_views(names, step=step, mode='exact')
    for n in names:
        a = sum(xq._length(line) for line in with_check[n]['lines'])
        b = sum(xq._length(line) for line in without[n]['lines'])
        px = 1.0 / without[n]['px_per_model_mm']
        assert b - 20 * px <= a <= b + 1e-9


def test_a_draft_view_is_not_rechecked(tmp_path, cache, xq):
    step = _slab_step(tmp_path / 'slab.step')
    views, _t = xq.XqEngine().project_views(('trimetric',), step=step, mode='quick')
    assert 'exact_checked' not in views['trimetric']


def test_a_face_seen_edge_on_and_a_hole_wall_down_its_axis_hide_nothing(xq):
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    ex = xq._Exact(BRepPrimAPI_MakeBox(10.0, 10.0, 10.0).Shape(), 0.01)
    down = np.array([0.0, 0.0, 1.0])
    edge_on = [i for i in range(len(ex.faces)) if ex._edge_on(i, down)]
    assert len(edge_on) == 4  # the four side walls of the box
    cyl = xq._Exact(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 3.0, 5.0).Shape(), 0.01)
    assert any(cyl._edge_on(i, down) for i in range(len(cyl.faces)))


def test_near_triangles_measures_the_distance_to_a_triangle_side(xq):
    import numpy as np
    tri = np.array([[[0.0, 0.0, 0.0], [10.0, 0.0, 0.0], [0.0, 10.0, 0.0]]])
    assert abs(xq._near_triangles(np.array([5.0, -2.0, 0.0]), tri) - 2.0) < 1e-9
    assert abs(xq._near_triangles(np.array([0.0, 0.0, 3.0]), tri) - 3.0) < 1e-9


def test_the_triangle_grid_finds_the_triangles_under_a_point(xq):
    import numpy as np
    rng = np.random.default_rng(1)
    lo = rng.uniform(0, 100, (500, 2))
    hi = lo + rng.uniform(0.1, 3, (500, 2))
    grid = xq._TriGrid(lo, hi, 0.0)
    for r, u in rng.uniform(0, 100, (50, 2)):
        want = set(np.nonzero((lo[:, 0] <= r) & (hi[:, 0] >= r) & (lo[:, 1] <= u) & (hi[:, 1] >= u))[0])
        assert want <= set(grid.at(r, u).tolist())


def test_a_hair_off_a_plane_sits_on_it(xq):
    """A sample within the touch band of a flat face's plane (a part seated on another part's face, FH-200 front)
    is not hidden by that face; outside the band the plane hides as before."""
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    # The slab's underside alone, as where a seated part's own face meets another part's face.
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    slab = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 7), gp_Pnt(50, 30, 8)).Shape()
    explorer = TopExp_Explorer(slab, TopAbs_FACE)
    under = None
    while explorer.More():
        from OCP.TopoDS import TopoDS
        face = xq._cast(TopoDS, 'Face')(explorer.Current())
        lo, hi = xq._bbox(face)
        if abs(hi[2] - 7) < 1e-3 and abs(lo[2] - 7) < 1e-3:
            under = face
        explorer.Next()
    ex, toward, along = _ready(xq, under)
    every = np.arange(len(ex.faces))
    ex.touch = 0.02
    assert not ex._hidden(np.array([30.0, 20.0, 6.99]), every, along, 1e-3, toward)  # seated against the underside
    assert ex._hidden(np.array([30.0, 20.0, 6.9]), every, along, 1e-3, toward)       # 0.1 mm under it
