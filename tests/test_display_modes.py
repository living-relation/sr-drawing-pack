"""Per-view display modes (ADR-074, ADR-164): shaded with edges, shaded, hidden lines removed, hidden lines visible
(dashed), wireframe; draft or high quality. Tangent edges have no setting: always drawn, always dashed, except in the
shaded mode, which prints no lines. Stored per view in the .srdrawing."""
import json
import math

import pytest

from sheet2d.commands import execute


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _wall_and_box_step(tmp_path):
    """A wall in front (y = -5..-3) and a smaller box behind it (x 20..30, z 0..10), as a STEP file."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRep import BRep_Builder
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopoDS import TopoDS_Compound
    from OCP.gp import gp_Pnt
    comp = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(comp)
    builder.Add(comp, BRepPrimAPI_MakeBox(gp_Pnt(-10, -5, -10), gp_Pnt(70, -3, 30)).Shape())
    builder.Add(comp, BRepPrimAPI_MakeBox(gp_Pnt(20, 10, 0), gp_Pnt(30, 20, 10)).Shape())
    step = tmp_path / 'wall_box.step'
    writer = STEPControl_Writer()
    writer.Transfer(comp, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def _step_session(tmp_path, key):
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_step_sheet
    step = _wall_and_box_step(tmp_path)
    doc, _report = build_step_sheet(step, 'WALL', key=key, mode='quick')
    return Session(doc, step=step)


def _xs(lines):
    return [p[0] for ln in lines for p in ln.get('pts') or []]


def _by_style(view, style):
    return [ln for ln in view['lines'] if ln['style'] == style]


# ---- the drawing: one command sets mode and quality per view ----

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


def test_set_view_style_takes_quality_too():
    doc = _one_view_doc()
    doc['sheets'][0]['elements'][0]['tangent'] = 'hidden'    # an older drawing's setting
    doc, out = _go(doc, 'set_view_style', id='v1', style='shaded', quality='draft')
    el = doc['sheets'][0]['elements'][0]
    assert (el['style'], el['quality']) == ('shaded', 'draft') and 'tangent' not in el
    assert out == {'id': 'v1', 'style': 'shaded', 'quality': 'draft', 'followed': [],
                   'redraw': ['v1'], 'update_needed': True}
    doc, out = _go(doc, 'set_view_style', id='v1', style='visible', quality='high')
    assert out['update_needed'] is False
    doc, out = _go(doc, 'set_view_style', id='v1', quality='draft')  # one setting alone keeps the other
    el = doc['sheets'][0]['elements'][0]
    assert (el['style'], el['quality']) == ('visible', 'draft')
    for bad in ({'style': 'hidden'}, {'quality': 'ultra'}):
        with pytest.raises(ValueError):
            _go(doc, 'set_view_style', id='v1', **bad)


def test_the_modes_are_offered_in_order_with_their_names():
    from sheet2d.engines import DEFAULT_DISPLAY, QUALITIES, VIEW_STYLES, mode_label
    assert VIEW_STYLES == ('shaded', 'shaded_plain', 'visible', 'hidden_dashed', 'wireframe')
    assert [mode_label(m) for m in VIEW_STYLES] == ['Shaded with edges', 'Shaded', 'Hidden lines removed',
                                                    'Hidden lines visible', 'Wireframe']
    assert QUALITIES == ('draft', 'high')
    assert DEFAULT_DISPLAY['style'] == 'visible'      # hidden lines never turn on by themselves


# ---- what the sheet prints ----

def _shaded_doc():
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    clear_view_geometry('sd:')
    shade = {'w': 2, 'h': 2, 'rgb': bytes([200, 200, 200] * 4), 'alpha': bytes([255] * 4),
             'extent': (0.0, 10.0, 0.0, 10.0)}
    view = {'name': 'front', 'extent': (0, 10, 0, 10), 'style': 'shaded', 'shade': shade,
            'lines': [{'kind': 'poly', 'pts': [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)], 'style': 'vis'}]}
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


def test_shaded_picture_goes_into_the_pdf_and_the_screen(tmp_path):
    from drawing_editor import exports
    from sheet2d.scene import build_scene
    doc = _shaded_doc()
    pdf = tmp_path / 'd.pdf'
    exports.export_pdf(doc, str(pdf))
    assert pdf.read_bytes().count(b'/Subtype /Image') >= 1
    assert 'data:image/png;base64,' in build_scene(doc)['svg']


def _printed(doc):
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    return render_sheets(DrawingDocument.from_dict(doc))[0].items


@pytest.mark.parametrize('style', ['shaded', 'visible', 'hidden_dashed', 'wireframe'])
def test_tangent_edges_print_dashed_in_every_mode_with_lines(style):
    from sheet2d.canvas import STY
    doc = _one_view_doc(style=style)
    doc['sheets'][0]['elements'][0]['style'] = style
    mine = [it for it in _printed(doc) if it[0] == 'pl' and it[2] == 'tan']
    assert len(mine) == 1 and STY['tan'][1] and STY['hid'][1] and STY['tan'][1] != STY['hid'][1]


def test_a_hidden_tangent_edge_and_an_older_files_dashed_one_print_the_same_dash():
    from sheet2d.viewsheet import view_geometry
    doc = _one_view_doc()
    view_geometry('dm:front')['lines'] += [
        {'kind': 'poly', 'pts': [(0, 7), (10, 7)], 'style': 'hid', 'tangent': True},
        {'kind': 'poly', 'pts': [(0, 9), (10, 9)], 'style': 'tand'}]
    assert len([it for it in _printed(doc) if it[0] == 'pl' and it[2] == 'tan']) == 3


def test_tangent_edges_on_each_other_print_as_one_dashed_line():
    from sheet2d.viewsheet import merge_tangent_lines
    def seg(a, b, y, style='thin'):
        return {'kind': 'poly', 'style': style, 'pts': [(a, y), (b, y)]}
    lines = [seg(0, 80, 12), seg(80, 0.3, 12), seg(60, 90, 12), seg(100, 110, 12), seg(0, 80, 13), seg(0, 80, 12, 'vis')]
    out = merge_tangent_lines(lines, 1.0)
    assert sorted((ln['style'], ln['pts'][0], ln['pts'][1]) for ln in out) == [
        ('thin', (0, 12), (90, 12)), ('thin', (0, 13), (80, 13)), ('thin', (100, 12), (110, 12)),
        ('vis', (0, 12), (80, 12))]


def test_a_cut_faces_hatch_stays_solid():
    from sheet2d.viewsheet import draw_view_lines
    from sheet2d.canvas import Sheet
    from sheet2d.section import hatch_lines
    square = {'loops': [[(0, 0), (40, 0), (40, 40), (0, 40), (0, 0)]]}
    assert hatch_lines([square], 1.0)
    sh = Sheet()
    draw_view_lines(sh, {'x': 0, 'y': 0, 'w': 50, 'h': 50}, {'lines': [], 'extent': (0, 40, 0, 40), 'hatch': [square]}, 1)
    assert {it[2] for it in sh.items if it[0] == 'pl'} == {'thin'}


def test_shaded_prints_the_picture_and_no_lines():
    doc = _shaded_doc()
    with_edges = _printed(doc)
    doc['sheets'][0]['elements'][0]['style'] = 'shaded_plain'
    plain = _printed(doc)
    assert any(it[0] == 'sh' for it in plain)
    assert len([it for it in with_edges if it[0] == 'pl']) == len([it for it in plain if it[0] == 'pl']) + 1


# ---- the .srdrawing file keeps every view's mode, quality and picture ----

def test_drawing_file_keeps_display_settings_and_the_shaded_picture(tmp_path):
    from sheet2d import drawingfile
    from sheet2d.viewsheet import clear_view_geometry, view_geometry
    doc = _shaded_doc()
    doc, _ = _go(doc, 'set_view_style', id='v1', quality='draft')
    before = dict(view_geometry('sd:front')['shade'])
    path = tmp_path / 'PRT-0007.srdrawing'
    drawingfile.write_drawing_file(str(path), doc)
    raw = json.loads(path.read_text(encoding='utf-8'))
    el = raw['document']['sheets'][0]['elements'][0]
    assert (el['style'], el['quality']) == ('shaded', 'draft')
    rec = raw['views']['sd:front']
    assert rec['style'] == 'shaded' and rec['shade']['png'] and len(rec['shade']['extent']) == 4
    clear_view_geometry('sd:')
    drawingfile.read_drawing_file(str(path))
    after = view_geometry('sd:front')['shade']
    assert (after['w'], after['h'], after['rgb'], after['alpha']) == \
        (before['w'], before['h'], before['rgb'], before['alpha'])


# ---- the editor: switch a view's display and its lines are made again ----

def test_editor_switches_a_view_to_hidden_lines_visible_and_back(tmp_path):
    from sheet2d.viewsheet import view_geometry
    ses = _step_session(tmp_path, 'ed')
    ses.command('set_view_display', {'id': 'v_front', 'style': 'hidden_dashed'})
    geom = view_geometry('ed:front')
    assert geom['style'] == 'hidden_dashed' and any(ln['style'] == 'hid' for ln in geom['lines'])
    frame = next(f for f in ses.scene()['frames'] if f['id'] == 'v_front')
    assert frame['style'] == 'hidden_dashed'
    ses.command('undo')  # puts the old lines back with the old display
    assert view_geometry('ed:front')['style'] == 'visible'
    assert not any(ln['style'] == 'hid' for ln in view_geometry('ed:front')['lines'])
    ses.command('set_view_display', {'id': 'v_front', 'style': 'hidden_dashed'})
    ses.command('set_view_display', {'id': 'v_front', 'style': 'visible'})
    assert not any(ln['style'] == 'hid' for ln in view_geometry('ed:front')['lines'])


def test_a_projected_view_that_reuses_lines_says_which_display_they_have(tmp_path):
    from drawing_editor import links
    ses = _step_session(tmp_path, 'pr')
    ses.command('break_link', {'id': 'v_top'})
    ses.command('set_view_display', {'id': 'v_top', 'style': 'wireframe'})
    doc, made = links.project_view(ses.doc, 'v_front', 'top')  # a second top view, from the top view's lines
    _s, child = links.find_view(doc, made)
    assert child['geom'] == next(e for e in links.views(doc['sheets'][0]) if e['id'] == 'v_top')['geom']
    assert child['style'] == 'wireframe'


def test_draft_quality_uses_a_coarser_depth_picture(tmp_path):
    from sheet2d.viewsheet import view_geometry
    ses = _step_session(tmp_path, 'dq')
    ses.command('set_view_display', {'id': 'v_front', 'quality': 'high'})
    high = view_geometry('dq:front')['px_per_model_mm']
    ses.command('set_view_display', {'id': 'v_front', 'quality': 'draft'})
    draft = view_geometry('dq:front')
    assert draft['quality'] == 'draft' and draft['px_per_model_mm'] < high * 0.75


def test_a_view_scale_change_keeps_the_view_display(tmp_path):
    from sheet2d.viewsheet import view_geometry
    ses = _step_session(tmp_path, 'sk')
    ses.command('set_view_display', {'id': 'v_front', 'style': 'wireframe'})
    ses.command('set_view_scale', {'id': 'v_front', 'scale': '4:1'})
    geom = view_geometry('sk:front')
    assert geom['style'] == 'wireframe'


def test_without_the_model_a_change_that_needs_new_lines_is_refused():
    from drawing_editor.session import Session
    doc = _one_view_doc('nm:front', style='visible')
    ses = Session(doc)
    with pytest.raises(ValueError, match='model'):
        ses.command('set_view_display', {'id': 'v1', 'style': 'wireframe'})
    assert ses.doc['sheets'][0]['elements'][0].get('style', 'visible') == 'visible' and not ses.can_undo()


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


def test_xq_shaded_views_have_a_picture_and_keep_their_tangent_edges(tmp_path):
    from sheet2d.engines import get_engine
    step = _filleted_block(tmp_path)
    eng = get_engine('xq')
    plain, _t = eng.project_views(('front',), step=step, mode='quick')
    for mode in ('shaded', 'shaded_plain'):
        view = eng.project_views(('front',), step=step, mode='quick', styles={'front': mode})[0]['front']
        pic = view['shade']
        assert len(pic['rgb']) == 3 * pic['w'] * pic['h'] and 0 in pic['alpha'] and 255 in pic['alpha']
        u0, u1, v0, v1 = pic['extent']
        assert u0 <= 0.5 and u1 >= 29.5 and v0 <= 0.5 and v1 >= 15.5  # the picture covers the block
        assert len([ln for ln in view['lines'] if ln['style'] == 'thin']) == \
            len([ln for ln in plain['front']['lines'] if ln['style'] == 'thin']) > 0
    assert plain['front']['shade'] is None


def test_xq_quality_is_per_view(tmp_path):
    from sheet2d.engines import get_engine
    step = _holed_block(tmp_path)
    views, _t = get_engine('xq').project_views(('front', 'top'), step=step, mode='exact',
                                               qualities={'top': 'draft'})
    assert views['front']['quality'] == 'high' and views['top']['quality'] == 'draft'
    assert views['top']['px_per_model_mm'] <= views['front']['px_per_model_mm']


def test_refresh_views_redraws_a_view_whose_mode_changed(tmp_path):
    from sheet2d.viewsheet import build_step_sheet, refresh_views, view_geometry
    step = _holed_block(tmp_path)
    doc, _report = build_step_sheet(step, 'BLOCK', key='rq', mode='quick')
    doc, _out = _go(doc, 'place_view', id='v_top', link=None)        # a view of its own (ADR-209)
    doc, _out = _go(doc, 'set_view_style', id='v_top', style='wireframe')
    assert refresh_views(doc, step) == ['v_top']
    assert view_geometry('rq:top')['style'] == 'wireframe'
    assert view_geometry('rq:top')['quality'] == 'draft'  # a quick build stays draft quality
    assert refresh_views(doc, step) == []
