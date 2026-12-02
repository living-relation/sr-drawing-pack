"""Per-view display modes (ADR-074): shaded with edges, hidden lines removed, hidden lines visible (dashed),
wireframe; draft or high quality; tangent edges visible, hidden or dashed. Stored per view in the .srdrawing."""
import json
import math

import pytest

from sheet2d.commands import execute
from sheet2d.project import project_view


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _mesh_box(x, y, z, sx, sy, sz, style='vis'):
    p = [
        (x, y, z), (x + sx, y, z), (x + sx, y + sy, z), (x, y + sy, z),
        (x, y, z + sz), (x + sx, y, z + sz), (x + sx, y + sy, z + sz), (x, y + sy, z + sz),
    ]
    quads = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (3, 7, 6, 2), (0, 4, 7, 3), (1, 2, 6, 5))
    tris = []
    for a, b, c, d in quads:
        tris.append((a, b, c))
        tris.append((a, c, d))
    edges = [([p[i], p[j]], style) for i, j in (
        (0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))]
    return ('mesh', p, tris, edges, [])


def _wall_and_box():
    """A wall in front (y = -5..-3) and a smaller box behind it (u 20..30, v 0..10)."""
    return [_mesh_box(-10, -5, -10, 80, 2, 40), _mesh_box(20, 10, 0, 10, 10, 10)]


def _xs(lines):
    return [p[0] for ln in lines for p in ln.get('pts') or []]


def _by_style(view, style):
    return [ln for ln in view['lines'] if ln['style'] == style]


# ---- the mesh engine (the views SR Drawing makes from the Fusion read) ----

def test_hidden_lines_visible_draws_the_box_behind_the_wall_dashed():
    plain = project_view(_wall_and_box(), 'front', buf_w=400, buf_h=300)
    dashed = project_view(_wall_and_box(), 'front', buf_w=400, buf_h=300, style='hidden_dashed')
    assert _by_style(plain, 'hid') == []
    hid = _by_style(dashed, 'hid')
    assert hid, 'the box behind the wall is drawn with dashed lines'
    xs = _xs(hid)
    assert min(xs) >= 19.0 and max(xs) <= 31.0  # only the hidden box, never the wall
    # The visible lines are the same lines the hidden-lines-removed view draws.
    assert sorted(len(ln['pts']) for ln in _by_style(dashed, 'vis')) == \
        sorted(len(ln['pts']) for ln in _by_style(plain, 'vis'))
    assert dashed['style'] == 'hidden_dashed' and plain['style'] == 'visible'


def test_wireframe_draws_every_edge_solid():
    plain = project_view(_wall_and_box(), 'front', buf_w=400, buf_h=300)
    wire = project_view(_wall_and_box(), 'front', buf_w=400, buf_h=300, style='wireframe')
    assert _by_style(wire, 'hid') == []
    inside = [ln for ln in _by_style(wire, 'vis') if all(19.0 <= p[0] <= 31.0 for p in ln['pts'])]
    assert inside, 'the box behind the wall is drawn solid'
    assert not [ln for ln in _by_style(plain, 'vis') if all(19.0 <= p[0] <= 31.0 for p in ln['pts'])]


def test_shaded_with_edges_has_a_shaded_picture_under_the_same_lines():
    plain = project_view(_wall_and_box(), 'front', buf_w=200, buf_h=150)
    shaded = project_view(_wall_and_box(), 'front', buf_w=200, buf_h=150, style='shaded')
    assert plain.get('shade') is None
    pic = shaded['shade']
    w, h = pic['w'], pic['h']
    assert len(pic['rgb']) == 3 * w * h and len(pic['alpha']) == w * h
    assert 0 in pic['alpha'] and 255 in pic['alpha']  # the model is shaded, the paper around it is not
    u0, u1, v0, v1 = pic['extent']
    assert u0 < -9.0 and u1 > 69.0 and v0 < -9.0 and v1 > 29.0  # the picture covers the wall
    assert len(shaded['lines']) == len(plain['lines'])


def test_tangent_edges_visible_hidden_or_dashed():
    part = [_mesh_box(0, 0, 0, 40, 20, 10, style='thin')]
    shown = project_view(part, 'front', buf_w=200, buf_h=150, tangent='visible')
    gone = project_view(part, 'front', buf_w=200, buf_h=150, tangent='hidden')
    dashed = project_view(part, 'front', buf_w=200, buf_h=150, tangent='dashed')
    assert _by_style(shown, 'thin')
    assert gone['lines'] == []
    assert _by_style(dashed, 'thin') == [] and len(_by_style(dashed, 'tand')) == len(_by_style(shown, 'thin'))


def test_unknown_display_values_are_refused():
    with pytest.raises(ValueError):
        project_view(_wall_and_box(), 'front', style='hidden')
    with pytest.raises(ValueError):
        project_view(_wall_and_box(), 'front', tangent='partial')


# ---- the drawing: one command sets mode, quality and tangent edges per view ----

def _one_view_doc(key='dm:front', style=None):
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    clear_view_geometry(key.split(':')[0] + ':')
    view = {'name': 'front', 'extent': (0, 10, 0, 10),
            'lines': [{'kind': 'poly', 'pts': [(0, 0), (10, 0)], 'style': 'vis'},
                      {'kind': 'poly', 'pts': [(0, 5), (10, 5)], 'style': 'thin'}]}
    if style:
        view['style'] = style
    register_view_geometry(key, view)
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=100, y=100, w=40, h=40, geom=key)
    return doc


def test_set_view_style_takes_quality_and_tangent_edges_too():
    doc = _one_view_doc()
    doc, out = _go(doc, 'set_view_style', id='v1', style='shaded', quality='draft', tangent='dashed')
    el = doc['sheets'][0]['elements'][0]
    assert (el['style'], el['quality'], el['tangent']) == ('shaded', 'draft', 'dashed')
    assert out == {'id': 'v1', 'style': 'shaded', 'quality': 'draft', 'tangent': 'dashed', 'update_needed': True}
    doc, out = _go(doc, 'set_view_style', id='v1', style='visible', quality='high', tangent='visible')
    assert out['update_needed'] is False
    doc, out = _go(doc, 'set_view_style', id='v1', tangent='hidden')  # one setting alone keeps the others
    el = doc['sheets'][0]['elements'][0]
    assert (el['style'], el['quality'], el['tangent']) == ('visible', 'high', 'hidden')
    for bad in ({'style': 'hidden'}, {'quality': 'ultra'}, {'tangent': 'partial'}):
        with pytest.raises(ValueError):
            _go(doc, 'set_view_style', id='v1', **bad)


def test_the_four_modes_are_offered_in_order_with_their_names():
    from sheet2d.engines import QUALITIES, TANGENTS, VIEW_STYLES, mode_label
    assert VIEW_STYLES == ('shaded', 'visible', 'hidden_dashed', 'wireframe')
    assert QUALITIES == ('draft', 'high') and TANGENTS == ('visible', 'hidden', 'dashed')
    assert mode_label('visible') == 'Hidden lines removed'
    assert mode_label('hidden_dashed') == 'Hidden lines visible'
    assert mode_label('shaded') == 'Shaded with edges'


# ---- what the sheet prints ----

def _shaded_doc():
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    clear_view_geometry('sd:')
    view = project_view(_wall_and_box(), 'front', buf_w=120, buf_h=90, style='shaded')
    register_view_geometry('sd:front', view)
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'place_view', id='v1', sheet='s1', x=100, y=100, w=80, h=50, geom='sd:front', style='shaded')
    return doc


def test_a_shaded_view_prints_its_picture_under_its_lines():
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    canvas = render_sheets(DrawingDocument.from_dict(_shaded_doc()))[0]
    kinds = [it[0] for it in canvas.items]
    assert 'sh' in kinds
    first_line = next(i for i, it in enumerate(canvas.items) if it[0] == 'pl' and it[2] == 'vis')
    assert kinds.index('sh') < first_line  # the picture first, the lines over it


def test_shaded_picture_goes_into_the_pdf_and_the_screen_but_not_the_dxf(tmp_path):
    from drawing_editor import exports
    from sheet2d.scene import build_scene
    doc = _shaded_doc()
    pdf = tmp_path / 'd.pdf'
    exports.export_pdf(doc, str(pdf))
    assert pdf.read_bytes().count(b'/Subtype /Image') >= 1
    assert 'data:image/png;base64,' in build_scene(doc)['svg']
    out = exports.export_dxf(doc, str(tmp_path / 'd.dxf'))
    assert out['pictures_left_out'] >= 1  # DXF gets lines only
    assert 'VISIBLE' in (tmp_path / 'd.dxf').read_text(encoding='ascii')


def test_hidden_and_dashed_tangent_lines_print_dashed():
    from sheet2d.canvas import STY
    assert STY['hid'][1] and STY['tand'][1]
    from drawing_editor.exports import LAYERS
    assert LAYERS['tand'] == 'TANGENT_DASHED'


# ---- the .srdrawing file keeps every view's mode, quality, tangent setting and picture ----

def test_drawing_file_keeps_display_settings_and_the_shaded_picture(tmp_path):
    from sheet2d import drawingfile
    from sheet2d.viewsheet import clear_view_geometry, view_geometry
    doc = _shaded_doc()
    doc, _ = _go(doc, 'set_view_style', id='v1', quality='draft', tangent='dashed')
    before = dict(view_geometry('sd:front')['shade'])
    path = tmp_path / 'PRT-0007.srdrawing'
    drawingfile.write_drawing_file(str(path), doc)
    raw = json.loads(path.read_text(encoding='utf-8'))
    el = raw['document']['sheets'][0]['elements'][0]
    assert (el['style'], el['quality'], el['tangent']) == ('shaded', 'draft', 'dashed')
    rec = raw['views']['sd:front']
    assert rec['style'] == 'shaded' and rec['shade']['png'] and len(rec['shade']['extent']) == 4
    clear_view_geometry('sd:')
    drawingfile.read_drawing_file(str(path))
    after = view_geometry('sd:front')['shade']
    assert (after['w'], after['h'], after['rgb'], after['alpha']) == \
        (before['w'], before['h'], before['rgb'], before['alpha'])


# ---- the editor: switch a view's display and its lines are made again ----

def test_editor_switches_a_view_to_hidden_lines_visible_and_back():
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_view_sheet, view_geometry
    parts = _wall_and_box()
    doc, _report = build_view_sheet(parts, 'WALL', key='ed')
    ses = Session(doc, parts=parts)
    ses.command('set_view_display', {'id': 'v_front', 'style': 'hidden_dashed'})
    geom = view_geometry('ed:front')
    assert geom['style'] == 'hidden_dashed' and any(ln['style'] == 'hid' for ln in geom['lines'])
    frame = next(f for f in ses.scene()['frames'] if f['id'] == 'v_front')
    assert (frame['style'], frame['quality'], frame['tangent']) == ('hidden_dashed', 'high', 'hidden')  # ADR-078
    ses.command('undo')  # puts the old lines back with the old display
    assert view_geometry('ed:front')['style'] == 'visible'
    assert not any(ln['style'] == 'hid' for ln in view_geometry('ed:front')['lines'])
    ses.command('set_view_display', {'id': 'v_front', 'style': 'hidden_dashed'})
    ses.command('set_view_display', {'id': 'v_front', 'style': 'visible'})
    assert not any(ln['style'] == 'hid' for ln in view_geometry('ed:front')['lines'])


def test_a_projected_view_that_reuses_lines_says_which_display_they_have():
    from drawing_editor import links
    from sheet2d.viewsheet import build_view_sheet
    parts = _wall_and_box()
    doc, _report = build_view_sheet(parts, 'WALL', key='pr')
    from drawing_editor.session import Session
    ses = Session(doc, parts=parts)
    ses.command('set_view_display', {'id': 'v_top', 'style': 'wireframe'})
    doc, made = links.project_view(ses.doc, 'v_front', 'top')  # a second top view, from the top view's lines
    _s, child = links.find_view(doc, made)
    assert child['geom'] == next(e for e in links.views(doc['sheets'][0]) if e['id'] == 'v_top')['geom']
    assert child['style'] == 'wireframe'


def test_draft_quality_uses_a_coarser_depth_picture():
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_view_sheet, view_geometry
    parts = _wall_and_box()
    doc, _report = build_view_sheet(parts, 'WALL', key='dq')
    ses = Session(doc, parts=parts)
    high = view_geometry('dq:front')['px_per_model_mm']
    ses.command('set_view_display', {'id': 'v_front', 'quality': 'draft'})
    draft = view_geometry('dq:front')
    assert draft['quality'] == 'draft' and draft['px_per_model_mm'] < high * 0.75


def test_sharper_reprojection_keeps_the_view_display():
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_view_sheet, view_geometry
    parts = _wall_and_box()
    doc, _report = build_view_sheet(parts, 'WALL', key='sk')
    ses = Session(doc, parts=parts)
    ses.command('set_view_display', {'id': 'v_front', 'style': 'wireframe', 'tangent': 'dashed'})
    ses.command('set_view_scale', {'id': 'v_front', 'scale': '4:1'})
    geom = view_geometry('sk:front')
    assert (geom['style'], geom['tangent']) == ('wireframe', 'dashed')


def test_without_the_model_a_change_that_needs_new_lines_is_refused():
    from drawing_editor.session import Session
    doc = _one_view_doc('nm:front', style='visible')
    ses = Session(doc)
    with pytest.raises(ValueError, match='model'):
        ses.command('set_view_display', {'id': 'v1', 'style': 'wireframe'})
    assert ses.doc['sheets'][0]['elements'][0].get('style', 'visible') == 'visible' and not ses.can_undo()


def test_without_the_model_tangent_edges_still_switch_between_solid_and_dashed():
    from drawing_editor.session import Session
    from sheet2d.viewsheet import view_geometry
    doc = _one_view_doc('nt:front', style='visible')
    ses = Session(doc)
    ses.command('set_view_display', {'id': 'v1', 'tangent': 'dashed'})
    assert [ln['style'] for ln in view_geometry('nt:front')['lines']] == ['vis', 'tand']
    ses.command('set_view_display', {'id': 'v1', 'tangent': 'hidden'})
    assert [ln['style'] for ln in view_geometry('nt:front')['lines']] == ['vis']


# ---- the exact-line engine (XQ) offers the same modes ----

def _holed_block(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    box = BRepPrimAPI_MakeBox(40.0, 30.0, 20.0).Shape()
    hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20.0, 30.0, 10.0), gp_Dir(0.0, -1.0, 0.0)), 4.0, 15.0).Shape()
    shape = BRepAlgoAPI_Cut(box, hole).Shape()
    step = tmp_path / 'block.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def test_xq_hidden_lines_visible_draws_the_hidden_hole_dashed(tmp_path):
    from sheet2d.engines import get_engine
    step = _holed_block(tmp_path)
    eng = get_engine('xq')
    vis, _t = eng.project_views(('front',), step=step, mode='quick')
    hid, _t = eng.project_views(('front',), step=step, mode='quick', styles={'front': 'hidden_dashed'})
    assert hid['front']['style'] == 'hidden_dashed'
    dashed = [ln for ln in hid['front']['lines'] if ln['style'] == 'hid']
    assert dashed, 'the blind hole behind the front face is drawn dashed'
    for ln in dashed:
        for p in ln.get('pts') or [ln['c']]:
            assert 14.0 <= p[0] <= 26.0  # only the hole, around x = 20
    assert len([ln for ln in hid['front']['lines'] if ln['style'] != 'hid']) == len(vis['front']['lines'])


def test_xq_hidden_edge_right_behind_a_visible_edge_is_not_drawn_twice(tmp_path):
    """A block notched along the bottom on its front and on its back: from the front, the back notch's edge lies
    exactly behind the front notch's visible edge, so in real life it cannot be seen as a dashed line."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from sheet2d.engines import get_engine
    shape = BRepPrimAPI_MakeBox(40.0, 30.0, 20.0).Shape()
    for y0 in (0.0, 25.0):
        shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeBox(gp_Pnt(-1.0, y0 - 1.0, -1.0), 42.0, 6.0, 11.0).Shape()).Shape()
    step = tmp_path / 'notched.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    views, _t = get_engine('xq').project_views(('front',), step=str(step), mode='quick',
                                               styles={'front': 'hidden_dashed'})
    assert [ln for ln in views['front']['lines'] if ln['style'] == 'hid'] == []


def _filleted_block(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    box = BRepPrimAPI_MakeBox(30.0, 20.0, 16.0).Shape()
    fillet = BRepFilletAPI_MakeFillet(box)
    fillet.Add(2.0, TopoDS.Edge(TopExp_Explorer(box, TopAbs_EDGE).Current()))
    step = tmp_path / 'fillet.step'
    writer = STEPControl_Writer()
    writer.Transfer(fillet.Shape(), STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def test_xq_shaded_view_has_a_picture_and_tangents_can_be_dashed(tmp_path):
    from sheet2d.engines import get_engine
    step = _filleted_block(tmp_path)
    eng = get_engine('xq')
    plain, _t = eng.project_views(('front',), step=step, mode='quick', tangents=True)
    views, _t = eng.project_views(('front',), step=step, mode='quick', styles={'front': 'shaded'},
                                  tangents={'front': 'dashed'})
    view = views['front']
    pic = view['shade']
    assert len(pic['rgb']) == 3 * pic['w'] * pic['h'] and 0 in pic['alpha'] and 255 in pic['alpha']
    u0, u1, v0, v1 = pic['extent']
    assert u0 <= 0.5 and u1 >= 29.5 and v0 <= 0.5 and v1 >= 15.5  # the picture covers the block
    assert not any(ln['style'] == 'thin' for ln in view['lines'])
    assert len([ln for ln in view['lines'] if ln['style'] == 'tand']) == \
        len([ln for ln in plain['front']['lines'] if ln['style'] == 'thin']) > 0
    assert view['tangent'] == 'dashed' and plain['front']['shade'] is None


def test_xq_quality_is_per_view(tmp_path):
    from sheet2d.engines import get_engine
    step = _holed_block(tmp_path)
    views, _t = get_engine('xq').project_views(('front', 'top'), step=step, mode='exact',
                                               qualities={'top': 'draft'})
    assert views['front']['quality'] == 'high' and views['top']['quality'] == 'draft'
    assert views['top']['px_per_model_mm'] <= views['front']['px_per_model_mm']


def test_refresh_views_redraws_a_view_whose_quality_or_tangent_changed(tmp_path):
    from sheet2d.viewsheet import build_step_sheet, refresh_views, view_geometry
    step = _holed_block(tmp_path)
    doc, _report = build_step_sheet(step, 'BLOCK', key='rq', mode='quick')
    doc, _out = _go(doc, 'set_view_style', id='v_top', tangent='dashed')
    assert refresh_views(doc, step) == ['v_top']
    assert view_geometry('rq:top')['tangent'] == 'dashed'
    assert view_geometry('rq:top')['quality'] == 'draft'  # a quick build stays draft quality
    assert refresh_views(doc, step) == []
