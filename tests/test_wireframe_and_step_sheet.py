"""Wireframe view style (all edges, solid, no hiding) and the STEP-to-sheet builder with the XQ engine."""
import json

import pytest

from sheet2d.commands import execute
from vieweng.xq import _view_style


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def test_view_style_defaults_to_visible_and_checks_its_value():
    assert _view_style('top', None) == 'visible'
    assert _view_style('top', 'wireframe') == 'wireframe'
    assert _view_style('top', {'top': 'wireframe'}) == 'wireframe'
    assert _view_style('front', {'top': 'wireframe'}) == 'visible'
    with pytest.raises(ValueError):
        _view_style('top', 'hidden')
    with pytest.raises(ValueError):
        _view_style('top', {'top': 'dashed'})


def test_set_view_style_records_the_style_and_says_when_lines_need_an_update():
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    clear_view_geometry('ws:')
    register_view_geometry('ws:front', {'name': 'front', 'extent': (0, 10, 0, 10), 'style': 'visible',
                                        'lines': [{'kind': 'poly', 'pts': [(0, 0), (10, 0)], 'style': 'vis'}]})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=10, y=80, w=40, h=40, geom='ws:front')
    doc, out = _go(doc, 'set_view_style', id='v1', style='wireframe')
    assert out == {'id': 'v1', 'style': 'wireframe', 'quality': 'high', 'followed': [],
                   'redraw': ['v1'], 'update_needed': True}
    doc, out = _go(doc, 'set_view_style', id='v1', style='visible')
    assert out['update_needed'] is False and doc['sheets'][0]['elements'][0]['style'] == 'visible'
    with pytest.raises(ValueError):
        _go(doc, 'set_view_style', id='v1', style='hidden')


def test_polylines_drop_points_that_add_nothing():
    pytest.importorskip('numpy')
    import math
    from vieweng.xq import _simplify
    straight = [(i * 0.01, 2.0 * i * 0.01) for i in range(1001)]
    assert _simplify(straight, 0.001) == [straight[0], straight[-1]]
    arc = [(10 * math.cos(t / 400.0), 10 * math.sin(t / 400.0)) for t in range(629)]
    thin = _simplify(arc, 0.002)
    assert 10 < len(thin) < 200 and thin[0] == arc[0] and thin[-1] == arc[-1]
    for x, y in arc:  # every dropped point is within tol of the kept chain
        assert min(_seg_dist((x, y), a, b) for a, b in zip(thin[:-1], thin[1:])) <= 0.002 + 1e-9
    square = [(0, 0), (0.5, 0), (1, 0), (1, 0.5), (1, 1), (0, 1), (0, 0)]
    assert _simplify(square, 0.01) == [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
    assert _simplify([(0, 0), (1, 1)], 0.1) == [(0, 0), (1, 1)]
    from vieweng.xq import _simplify_many
    import numpy as np
    many = _simplify_many([np.array(straight), np.array(arc), np.array(square, float), np.array([(0, 0), (1, 1)])],
                          0.002)
    assert [tuple(p) for p in many[0]] == [straight[0], straight[-1]]
    assert [tuple(p) for p in many[1]] == [tuple(p) for p in _simplify(np.array(arc), 0.002)]
    assert len(many[2]) == 5 and len(many[3]) == 2


def _seg_dist(p, a, b):
    import math
    ax, ay = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / ((ax * ax + ay * ay) or 1e-30)))
    return math.hypot(p[0] - a[0] - t * ax, p[1] - a[1] - t * ay)


def _holed_block(tmp_path):
    """A block with a blind hole from the back face: the hole is hidden in the front view."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    box = BRepPrimAPI_MakeBox(40.0, 30.0, 20.0).Shape()
    # Front view looks along +y (toward = -y), so a hole drilled from y = 30 into y = 15 is behind the front face.
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20.0, 30.0, 10.0), gp_Dir(0.0, -1.0, 0.0)), 4.0, 15.0).Shape()
    shape = BRepAlgoAPI_Cut(box, hole).Shape()
    step = tmp_path / 'block.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def _circles(view):
    return [ln for ln in view['lines'] if ln['kind'] == 'circle']


def test_wireframe_shows_edges_the_visible_view_hides(tmp_path):
    from sheet2d.engines import get_engine
    step = _holed_block(tmp_path)
    engine = get_engine('xq')
    vis, _t = engine.project_views(('front',), step=step, mode='quick')
    wire, _t = engine.project_views(('front',), step=step, mode='quick', styles={'front': 'wireframe'})
    assert vis['front']['style'] == 'visible' and wire['front']['style'] == 'wireframe'
    assert _circles(vis['front']) == []  # the hole is behind the front face
    assert len(_circles(wire['front'])) == 2  # both hole rims, drawn solid
    assert all(ln['style'] in ('vis', 'thin', 'ctr') for ln in wire['front']['lines'])
    # Visible: the outline's edges join into one chain. Wireframe: each straight edge stays its own line.
    assert any(ln['kind'] == 'poly' and len(ln['pts']) > 2 for ln in vis['front']['lines'])
    assert all(len(ln['pts']) == 2 for ln in wire['front']['lines'] if ln['kind'] == 'poly')


def test_step_sheet_keeps_polylines_thin(tmp_path):
    """A straight outline keeps its corners, not one point per depth pixel (hundreds on this block)."""
    from sheet2d.engines import get_engine
    step = _holed_block(tmp_path)
    views, _t = get_engine('xq').project_views(('front', 'top'), step=step, mode='exact')
    polys = [ln for v in views.values() for ln in v['lines'] if ln['kind'] == 'poly']
    assert polys and max(len(ln['pts']) for ln in polys) <= 20


def test_step_sheet_writes_a_drawing_file_that_opens_without_the_step(tmp_path):
    from sheet2d import drawingfile
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry, view_geometry
    step = _holed_block(tmp_path)
    doc, report = build_step_sheet(step, 'BLOCK', key='stp', mode='quick', projection='first',
                                   styles={'right': 'wireframe'})
    assert report['problems'] == [] and report['seconds'] < 120
    assert doc['properties']['projection'] == 'first'
    els = {e['id']: e for e in doc['sheets'][0]['elements'] if e['type'] == 'view'}
    assert els['v_top']['link'] == {'parent': 'v_front', 'side': 'bottom', 'linked': True}
    assert els['v_right']['link'] == {'parent': 'v_front', 'side': 'left', 'linked': True}
    assert 'link' not in els['v_front'] and 'link' not in els['v_trimetric']
    assert els['v_right']['style'] == 'wireframe' and els['v_front'].get('style', 'visible') == 'visible'
    assert els['v_top']['y'] + els['v_top']['h'] < els['v_front']['y']
    path = tmp_path / 'PRT-0001.srdrawing'
    drawingfile.write_drawing_file(str(path), doc, step_path=step)
    raw = json.loads(path.read_text(encoding='utf-8'))
    assert raw['source']['step_sha256'] == drawingfile.step_fingerprint(step)
    assert raw['views']['stp:right']['style'] == 'wireframe'
    clear_view_geometry('stp:')
    opened = drawingfile.read_drawing_file(str(path))
    assert view_geometry('stp:front')['lines']
    sheets = render_sheets(DrawingDocument.from_dict(opened['document']))
    assert len(sheets) == 1


def test_refresh_views_redraws_a_view_whose_style_changed(tmp_path):
    from sheet2d.viewsheet import build_step_sheet, refresh_views, view_geometry
    step = _holed_block(tmp_path)
    doc, _report = build_step_sheet(step, 'BLOCK', key='rf', mode='quick')
    assert _circles(view_geometry('rf:front')) == []
    doc, _out = _go(doc, 'set_view_style', id='v_front', style='wireframe')
    redone = refresh_views(doc, step)
    assert sorted(redone) == ['v_front', 'v_right', 'v_top']       # its children follow (ADR-209)
    assert len(_circles(view_geometry('rf:front'))) == 2
    assert refresh_views(doc, step) == []
