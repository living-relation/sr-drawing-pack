"""Small parts draw their outline by SIZE, not by name (ADR-114). The name rule stays for the explode planner."""
import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.IFSelect import IFSelect_ReturnStatus
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFApp import XCAFApp_Application
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from sheet2d.engines import get_engine
from vieweng.xq import _is_small, small_part_pct


def _write_named(path, parts):
    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    app.NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    for shape, name in parts:
        label = tool.AddShape(shape, False)
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
    writer = STEPCAFControl_Writer()
    writer.Transfer(doc, STEPControl_AsIs)
    assert writer.Write(path) == IFSelect_ReturnStatus.IFSelect_RetDone


def _holed(x):
    axis = gp_Ax2(gp_Pnt(x, 0, 0), gp_Dir(0, 0, 1))
    head = BRepPrimAPI_MakeCylinder(axis, 5.0, 8.0).Shape()
    socket = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 0, 5), gp_Dir(0, 0, 1)), 2.0, 4.0).Shape()
    return BRepAlgoAPI_Cut(head, socket).Shape()


def _holed_big(x, scale):
    axis = gp_Ax2(gp_Pnt(x, 0, 0), gp_Dir(0, 0, 1))
    head = BRepPrimAPI_MakeCylinder(axis, 5.0 * scale, 8.0 * scale).Shape()
    socket = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 0, 5 * scale), gp_Dir(0, 0, 1)), 2.0 * scale,
                                      4.0 * scale).Shape()
    return BRepAlgoAPI_Cut(head, socket).Shape()


def test_small_is_by_size_only():
    screw = _holed(0)  # 10 mm across
    assert _is_small(screw, 10.5)
    assert not _is_small(screw, 9.5)
    assert not _is_small(screw, 0)
    assert small_part_pct(None) == 2.0
    assert small_part_pct(0) == 0.0
    with pytest.raises(ValueError):
        small_part_pct(-1)


def test_a_small_part_draws_its_outline_whatever_its_name(tmp_path):
    """Under 2% of the model's longest side: outline only, even named 'USB connector'. A big part named
    'ball screw' keeps its inner circles."""
    step = tmp_path / 'parts.step'
    plate = BRepPrimAPI_MakeBox(gp_Pnt(-40, 200, -80), gp_Pnt(560, 300, -60)).Shape()  # 600 mm long: cutoff 12
    _write_named(str(step), [(_holed(0), 'USB connector'), (_holed_big(100, 4.0), 'Ball screw SFU1605'),
                             (plate, 'plate')])
    views, _timing = get_engine('xq').project_views(('top',), step=str(step), mode='exact')
    circles = [line for line in views['top']['lines'] if line['kind'] == 'circle']
    small = [line for line in circles if line['c'][0] < 20]
    big = [line for line in circles if 50 < line['c'][0] < 150]
    assert small and all(line['r'] > 3.5 for line in small)
    assert any(line['r'] < 9.0 for line in big)
    assert views['top']['small_pct'] == 2.0
    off, _timing = get_engine('xq').project_views(('top',), step=str(step), mode='exact', small_pct=0)
    small = [line for line in off['top']['lines'] if line['kind'] == 'circle' and line['c'][0] < 20]
    assert any(line['r'] < 3.5 for line in small)


def _radii(view):
    return sorted(round(line['r'], 2) for line in view['lines'] if line['kind'] in ('circle', 'arc') and line['r'] < 30)


def test_quick_outline_matches_exact_on_a_screw(tmp_path):
    step = tmp_path / 'wide.step'
    plate = BRepPrimAPI_MakeBox(gp_Pnt(-40, -40, -80), gp_Pnt(500, 300, 0)).Shape()
    _write_named(str(step), [(_holed(0), 'M3 SHCS'), (plate, 'plate')])  # 10 mm part, 540 mm plate
    engine = get_engine('xq')
    exact, _t = engine.project_views(('top',), step=str(step), mode='exact')
    quick, _t = engine.project_views(('top',), step=str(step), mode='quick')
    assert _radii(exact['top']) == _radii(quick['top'])
    assert _radii(quick['top']) and all(r > 3.5 for r in _radii(quick['top']))


def _poly_length(line):
    pts = line.get('pts') or []
    total = 0.0
    for a, b in zip(pts, pts[1:]):
        total += ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    return total


def test_a_handle_bar_keeps_its_side_lines(tmp_path):
    axis = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0))
    bar = BRepPrimAPI_MakeCylinder(axis, 4.0, 80.0).Shape()
    step = tmp_path / 'bar.step'
    _write_named(str(step), [(bar, 'handle bar')])
    for mode in ('exact', 'quick'):
        views, _timing = get_engine('xq').project_views(('front',), step=str(step), mode=mode)
        long = [line for line in views['front']['lines'] if line['kind'] == 'poly' and _poly_length(line) > 40]
        assert long, mode


def test_the_silhouette_test_does_not_loop_every_screw():
    import time
    import numpy as np
    from vieweng.xq import _outer_silhouettes
    grid = np.zeros((64, 64), np.uint8)
    grid[16:48, 16:48] = 1
    masks = [(np.array([i * 20.0, 0.0]), 0.2, grid) for i in range(40)]
    segs = np.random.default_rng(0).random((20000, 2, 2)) * 800
    started = time.perf_counter()
    keep = _outer_silhouettes(segs, masks)
    elapsed = time.perf_counter() - started
    assert keep.shape == (20000,)
    assert elapsed < 0.5


def test_a_handle_in_front_of_a_screw_keeps_its_whole_edge(tmp_path):
    """The AOI's handle lost a third of its lower edge: a screw inside the box lay behind it (ADR-196)."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    bar = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), 4.0, 80.0).Shape()
    wall = BRepPrimAPI_MakeBox(gp_Pnt(-120, 10, -90), 320.0, 3.0, 180.0).Shape()
    screws = [(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 30, -4), gp_Dir(0, 1, 0)), 2.0, 3.0).Shape(), 'SHCS_M2x3')
              for x in range(4, 80, 4)]
    step = tmp_path / 'handle.step'
    _write_named(str(step), [(bar, 'handle bar'), (wall, 'wall')] + screws)
    for mode in ('exact', 'quick'):
        views, _timing = get_engine('xq').project_views(('front',), step=str(step), mode=mode)
        for z in (-4.0, 4.0):
            seen = sum(abs(b[0] - a[0]) for line in views['front']['lines'] if line['kind'] == 'poly'
                       for a, b in zip(line['pts'], line['pts'][1:]) if abs(a[1] - z) < 0.2 and abs(b[1] - z) < 0.2)
            assert seen > 78.0, (mode, z, seen)
