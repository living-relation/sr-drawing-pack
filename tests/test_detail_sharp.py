"""Detail views drawn sharp at their own scale (ADR-165, Daniel F7a 2026-12-21): the model is drawn again inside the
detail's boundary with mesh, edges and depth pixels sized for the detail's paper, in the same display as its parent,
and drawn again when its window, scale or the model changes. Never the parent's lines enlarged."""
import math

import pytest

from sheet2d.commands import execute
from sheet2d.model import DrawingDocument


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _plate_step(tmp_path):
    """A 100 x 10 x 40 plate (x, y, z) with a 2 mm hole through it along y at x 50, z 20."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    plate = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(100, 10, 40)).Shape()
    pin = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(50, -1, 20), gp_Dir(0, 1, 0)), 1.0, 12.0).Shape()
    shape = BRepAlgoAPI_Cut(plate, pin).Shape()
    step = tmp_path / 'plate.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def _rings(lines, r, tol=0.05):
    return [ln for ln in lines if ln['kind'] in ('circle', 'arc') and abs(ln['r'] - r) < tol]


def _doc(tmp_path, key, scale='4:1'):
    from sheet2d.viewsheet import clear_view_geometry, project_display, register_view_geometry, view_geometry
    step = _plate_step(tmp_path)
    clear_view_geometry(key)
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_title', field='scale', value='1:1')
    el = {'type': 'view', 'quality': 'high'}
    register_view_geometry(key + 'front', project_display(step, 'front', el))
    doc, _ = _go(doc, 'place_view', id='v_front', sheet='s1', x=60, y=120, w=100, h=40, geom=key + 'front')
    pgeom = view_geometry(key + 'front')
    hole = _rings(pgeom['lines'], 1.0)
    assert hole, 'the parent view shows the hole'
    u0, u1, v0, v1 = pgeom['extent']
    cu, cv = hole[0]['c']
    # 1:1, so sheet mm on the parent = model mm from the frame centre (110, 140).
    cx, cy = 110 + (cu - (u0 + u1) / 2.0), 140 + (cv - (v0 + v1) / 2.0)
    doc, _ = _go(doc, 'add_detail_view', id='v_det', sheet='s1', parent='v_front', x=250, y=110, w=60, h=60,
                 cx=cx, cy=cy, r=5, scale_mode='custom', scale=scale)
    return step, DrawingDocument.from_dict(doc), (cu, cv)


def _det(doc):
    return [e for e in doc.sheets[0]['elements'] if e['id'] == 'v_det'][0]


def test_a_detail_is_drawn_again_at_its_own_scale(tmp_path):
    from sheet2d.detailview import detail_out_of_date
    from sheet2d.viewsheet import refresh_details, view_geometry
    step, doc, (cu, cv) = _doc(tmp_path, 'ds1:')
    assert refresh_details(doc, step) == ['v_det']
    geom = view_geometry(_det(doc)['geom'])
    parent = view_geometry('ds1:front')
    # Depth pixels sized for 4:1 paper, not the parent's 1:1.
    assert geom['px_per_model_mm'] >= 3.5 * parent['px_per_model_mm']
    assert _rings(geom['lines'], 1.0), 'the hole, drawn as a true circle'
    # Only what is inside the 5 mm boundary.
    for ln in geom['lines']:
        pts = ln.get('pts') or [ln['c']]
        assert all(math.hypot(p[0] - cu, p[1] - cv) <= 5.0 + 1e-6 for p in pts)
    assert not detail_out_of_date(doc, _det(doc))
    assert refresh_details(doc, step) == []          # nothing changed: not drawn again


def test_the_printed_detail_shows_the_hole_four_times_bigger(tmp_path):
    from sheet2d.render import render_sheets
    from sheet2d.viewsheet import refresh_details
    step, doc, _c = _doc(tmp_path, 'ds2:')
    refresh_details(doc, step)
    sheet = render_sheets(doc)[0]
    fx, fy = 280.0, 140.0
    rings = [it[1] for it in sheet.items if it[0] == 'pl' and len(it[1]) > 10
             and all(250 <= x <= 310 and 110 <= y <= 170 for x, y in it[1])]
    radii = [max(math.hypot(x - fx, y - fy) for x, y in pts) for pts in rings]
    assert any(abs(r - 4.0) < 0.1 for r in radii)


def test_a_new_scale_or_window_draws_it_again(tmp_path):
    from sheet2d.detailview import detail_out_of_date
    from sheet2d.render import OUT_OF_DATE, render_sheets
    from sheet2d.viewsheet import refresh_details, view_geometry
    step, doc, _c = _doc(tmp_path, 'ds3:')
    refresh_details(doc, step)
    px4 = view_geometry(_det(doc)['geom'])['px_per_model_mm']
    d2, _ = _go(doc.to_dict(), 'add_detail_view', id='v_det', scale_mode='custom', scale='2:1')
    d2 = DrawingDocument.from_dict(d2)
    assert detail_out_of_date(d2, _det(d2))
    texts = [it[3] for it in render_sheets(d2)[0].items if it[0] == 'tx']
    assert OUT_OF_DATE in texts                      # never the 4:1 lines in a 2:1 frame
    assert refresh_details(d2, step) == ['v_det']
    assert view_geometry(_det(d2)['geom'])['px_per_model_mm'] < px4


def test_a_detail_takes_its_parents_display(tmp_path):
    from sheet2d.detailview import detail_display
    _step, doc, _c = _doc(tmp_path, 'ds4:')
    front = [e for e in doc.sheets[0]['elements'] if e['id'] == 'v_front'][0]
    front['style'] = 'hidden_dashed'
    assert detail_display(doc, _det(doc))[0] == 'hidden_dashed'
    _det(doc)['style'] = 'wireframe'                 # its own display wins
    assert detail_display(doc, _det(doc))[0] == 'wireframe'


def test_the_drawing_file_keeps_the_detail_lines(tmp_path):
    from sheet2d.detailview import detail_out_of_date
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    from sheet2d.viewsheet import clear_view_geometry, refresh_details, view_geometry
    step, doc, _c = _doc(tmp_path, 'ds5:')
    refresh_details(doc, step)
    key = _det(doc)['geom']
    lines = len(view_geometry(key)['lines'])
    path = str(tmp_path / 'plate.srdrawing')
    write_drawing_file(path, doc.to_dict(), step_path=step)
    clear_view_geometry('')
    opened = DrawingDocument.from_dict(read_drawing_file(path)['document'])
    assert len(view_geometry(key)['lines']) == lines and view_geometry(key)['clip']
    assert not detail_out_of_date(opened, _det(opened))


def test_a_model_change_draws_the_detail_again(tmp_path):
    from sheet2d.modelchange import update_views
    step, doc, _c = _doc(tmp_path, 'ds6:')
    from sheet2d.viewsheet import refresh_details
    refresh_details(doc, step)
    report = update_views(doc, step)
    assert 'v_det' in report['redrawn'] and 'v_det' not in report['waiting']


def test_a_detail_of_a_section_is_cut_and_drawn_at_its_scale(tmp_path):
    from vieweng.xq import render_section
    step = _plate_step(tmp_path)
    # Cut through the hole's axis, looking along -z: the hole shows as two lines 2 mm apart.
    whole, _t = render_section(step, (50, 5, 20), (0, 0, -1), (0, 1, 0))
    window = {'center': (50.0, 5.0), 'ext': (10.0, 10.0), 'scale': 4.0}
    near, _t = render_section(step, (50, 5, 20), (0, 0, -1), (0, 1, 0), window=window)
    assert near['px_per_model_mm'] >= 3.5 * whole['px_per_model_mm']
    assert near['hatch'], 'the cut faces are still hatched'
