"""ADR-135 (Daniel X6a, 2026-12-12): dimensions and notes tied to the model, the smart dimension tool, units from
the model with an alternate unit per dimension, and views updated in place when the model changes."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d import anchors as A  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.features import chamfer, hole_note, iso_thread  # noqa: E402
from sheet2d.model import DrawingDocument, document_warnings, find_element  # noqa: E402
from sheet2d.project import basis_of  # noqa: E402
from sheet2d.render import dimension_text, render_sheets  # noqa: E402
from sheet2d.units import alt_text, drawing_units_for, step_length_unit  # noqa: E402
from sheet2d.viewsheet import clear_view_geometry, register_view_geometry  # noqa: E402

# A plate 80 x 40 seen from the top, a hole of r 5 at (20, 20) and one of r 3 at (60, 20).
PLATE = [
    {'kind': 'poly', 'pts': [[0, 0], [80, 0], [80, 40], [0, 40]], 'closed': True, 'style': 'vis'},
    {'kind': 'circle', 'c': [20, 20], 'r': 5.0, 'style': 'vis'},
    {'kind': 'circle', 'c': [60, 20], 'r': 3.0, 'style': 'vis'},
]


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _plate(key, lines=PLATE, extent=(0.0, 80.0, 0.0, 40.0)):
    clear_view_geometry(key)
    register_view_geometry(key, {'name': 'top', 'extent': extent, 'lines': lines})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_title', field='scale', value='1:1')
    doc, _ = _go(doc, 'set_title', field='units', value='mm')   # the default is inches; these checks use mm
    doc, _ = _go(doc, 'place_view', id='v_top', sheet='s1', x=100, y=100, w=80, h=40, geom=key)
    return doc


def _sheet_pt(doc, u, v, view='v_top'):
    d = DrawingDocument.from_dict(doc)
    sheet, el = find_element(d, view)
    return A.to_sheet(A.view_place(d, sheet, el), u, v)


def _text(doc, dim_id):
    d = DrawingDocument.from_dict(doc)
    sheet, el = find_element(d, dim_id)
    return dimension_text(d, sheet, el)


def _el(doc, el_id):
    return find_element(DrawingDocument.from_dict(doc), el_id)[1]


def test_a_dimension_keeps_its_true_value_and_follows_its_view_at_another_scale():
    doc = _plate('xd:scale')
    x, y = _sheet_pt(doc, 40, 0)   # on the bottom edge
    doc, res = _go(doc, 'smart_dimension', id='d1', picks=[{'x': x, 'y': y}] * 2, at={'x': x, 'y': y - 10})
    assert res['id'] == 'd1'
    assert _text(doc, 'd1') == '80.0'
    before = _el(doc, 'd1')
    doc, _ = _go(doc, 'set_view_scale', id='v_top', scale='2:1')
    assert _text(doc, 'd1') == '80.0'                         # the old bug read 40 here
    after = _el(doc, 'd1')
    v = _el(doc, 'v_top')
    assert abs((after['x2'] - after['x1']) - 2 * (before['x2'] - before['x1'])) < 1e-6
    cx = v['x'] + v['w'] / 2.0
    assert abs(after['x1'] - (cx - 40 * 2)) < 1e-6          # still on the plate's corner, drawn at 2:1
    doc, _ = _go(doc, 'move_view', id='v_top', x=200, y=60)
    moved, v = _el(doc, 'd1'), _el(doc, 'v_top')
    assert abs(moved['x1'] - (v['x'] + v['w'] / 2.0 - 80)) < 1e-6
    assert abs(moved['y1'] - (v['y'] + v['h'] / 2.0 - 40)) < 1e-6


def test_old_sheet_point_dimensions_are_bound_to_the_view_they_touch():
    doc = _plate('xd:bind')
    x1, y1 = _sheet_pt(doc, 0, 40)
    x2, y2 = _sheet_pt(doc, 80, 40)
    doc, _ = _go(doc, 'place_dimension', id='d1', sheet='s1', view='v_top', x1=x1, y1=y1, x2=x2, y2=y2, orient='h', offset=8)
    assert set(_el(doc, 'd1')['anchors']) == {'p1', 'p2'}
    doc, _ = _go(doc, 'set_view_scale', id='v_top', scale='1:2')
    assert _text(doc, 'd1') == '80.0'


def test_smart_dimension_names_a_circle_a_diameter_and_two_circles_a_centre_distance():
    doc = _plate('xd:round')
    x, y = _sheet_pt(doc, 25, 20)                           # on the r 5 rim
    snap = execute(doc, 'snap_at', {'x': x, 'y': y})['result']['hit']
    assert snap['kind'] == 'circle' and snap['feature'] == 'diameter'
    doc, _ = _go(doc, 'smart_dimension', id='d1', picks=[{'x': x, 'y': y}], at={'x': x + 15, 'y': y + 15})
    assert _text(doc, 'd1') == '⌀10.0'
    assert any(el.get('type') == 'center_mark' for el in doc['sheets'][0]['elements'])
    a = _sheet_pt(doc, 20, 20)
    b = _sheet_pt(doc, 60, 20)
    doc, _ = _go(doc, 'smart_dimension', id='d2', picks=[{'x': a[0], 'y': a[1]}, {'x': b[0], 'y': b[1]}],
                 at={'x': (a[0] + b[0]) / 2, 'y': a[1] + 30})
    assert _el(doc, 'd2')['orient'] == 'h'
    assert _text(doc, 'd2') == '40.0'


def test_a_model_hole_gets_its_iso_callout_with_vector_symbols():
    doc = _plate('xd:hole')
    toward, right, up = basis_of('top')
    centre = [20 * r + 20 * u for r, u in zip(right, up)]
    feats = {'holes': [{'dir': list(toward), 'center': centre, 'dia': 10.0, 'through': True, 'depth': None,
                        'rmax': 8.0, 'cbore': [16.0, 6.5], 'fcbore': None, 'csk': None, 'thread': None}]}
    x, y = _sheet_pt(doc, 25, 20)
    doc, res = _go(doc, 'smart_dimension', id='h1', picks=[{'x': x, 'y': y}], at={'x': x + 20, 'y': y + 20},
                   features=feats)
    assert res['lines'] == ['⌀10.0 THRU', '⌴ ⌀16.0 ↧ 6.5']
    page = render_sheets(DrawingDocument.from_dict(doc))[0]
    texts = ' '.join(str(it[3]) for it in page.items if it[0] == 'tx')
    assert '⌴' not in texts and 'CBORE' not in texts       # the symbol is drawn as lines, not a missing glyph


def test_hole_notes_threads_countersinks_and_inch_units():
    assert iso_thread(6.0, 1.0, True) == 'M6x1 - 6H'
    assert iso_thread(10.0, 1.5, False) == 'M10x1.5 - 6g'
    rec = {'dia': 5.0, 'through': False, 'depth': 15.0,
           'thread': {'major': 6.0, 'pitch': 1.0, 'length': 12.0, 'through': False}}
    assert hole_note(rec) == ['M6x1 - 6H ↧ 12.0', '⌀5.0 ↧ 15.0']
    assert hole_note({'dia': 6.6, 'through': True, 'csk': [12.4, 90]}, count=4) == ['4X ⌀6.6 THRU', '⌵ ⌀12.4 X 90°']
    assert hole_note({'dia': 6.6, 'through': True, 'cbore': [11, 6.5]}, 'in') == ['⌀.260 THRU', '⌴ ⌀.433 ↧ .256']


def test_a_45_degree_corner_cut_is_a_chamfer_note():
    lines = [{'kind': 'poly', 'pts': [[0, 0], [78, 0], [80, 2], [80, 40], [0, 40]], 'closed': True, 'style': 'vis'}]
    doc = _plate('xd:chamfer', lines)
    d = DrawingDocument.from_dict(doc)
    sheet, el = find_element(d, 'v_top')
    place = A.view_place(d, sheet, el)
    hit = A.snap(place, 79.0, 1.0, 0.5, prefer='edge')
    got = chamfer(A.snap_index(place['geom']), hit, 'mm')
    assert got and abs(got['leg'] - 2.0) < 1e-6 and abs(got['angle'] - 45.0) < 1e-6
    x, y = _sheet_pt(doc, 79.0, 1.0)
    doc, _ = _go(doc, 'smart_dimension', id='c1', picks=[{'x': x, 'y': y, 'prefer': 'edge'}],
                 at={'x': x + 10, 'y': y - 10})
    assert _text(doc, 'c1') == 'C2.0'


def test_units_come_from_the_model_and_a_dimension_can_show_an_alternate_unit(tmp_path):
    step = tmp_path / 'inch.step'
    step.write_text("#10=(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));\n"
                    "#11=(CONVERSION_BASED_UNIT('INCH',#12)LENGTH_UNIT()NAMED_UNIT(#13));\n")
    assert step_length_unit(str(step)) == 'in'
    assert drawing_units_for('InchDistanceUnits') == 'in'
    assert drawing_units_for('cm') == 'mm'
    assert drawing_units_for(None) is None
    assert alt_text(25.4, 'in') == '[1.000]'
    doc = _plate('xd:units')
    doc, res = _go(doc, 'set_drawing_units', units='inch', source='step')
    assert res == {'units': 'in', 'from': 'step'}
    x, y = _sheet_pt(doc, 40, 0)
    doc, _ = _go(doc, 'smart_dimension', id='d1', picks=[{'x': x, 'y': y}] * 2, at={'x': x, 'y': y - 10})
    assert _text(doc, 'd1') == '3.15'                       # 80 mm in inches, 2 places (ADR-221)
    doc, _ = _go(doc, 'set_dimension_units', id='d1', alt_units='mm')
    assert _text(doc, 'd1') == '3.15 [80.0]'
    doc, _ = _go(doc, 'set_dimension_units', id='d1', alt_units=None)
    assert _text(doc, 'd1') == '3.15'
    for kind, says in (('sheet_metal', '3.150'), ('weldment', '3.15')):     # sheet metal keeps 3 places (ADR-279)
        assert _text(dict(doc, properties=dict(doc['properties'], **{kind: {}})), 'd1') == says
    doc, _ = _go(doc, 'set_drawing_units', units='furlongs', source='step')
    assert any('length unit could not be read' in w for w in document_warnings(DrawingDocument.from_dict(doc)))


def test_a_changed_model_keeps_moves_and_loses_annotations_by_their_geometry():
    doc = _plate('xd:change')
    pick = lambda u, v: dict(zip('xy', _sheet_pt(doc, u, v)))  # noqa: E731
    doc, _ = _go(doc, 'smart_dimension', id='d_len', picks=[pick(40, 0)] * 2, at={'x': 140, 'y': 85})
    doc, _ = _go(doc, 'smart_dimension', id='d_big', picks=[pick(25, 20)], at={'x': 90, 'y': 160})
    doc, _ = _go(doc, 'smart_dimension', id='d_small', picks=[pick(63, 20)], at={'x': 200, 'y': 160})
    d = DrawingDocument.from_dict(doc)
    sheet, el = find_element(d, 'v_top')
    old_idx = A.snap_index(A.view_place(d, sheet, el)['geom'])
    # the new model: the r 5 hole moved 4 mm along X, the r 3 hole filled; a new r 3 hole far off on the left
    register_view_geometry('xd:change', {'name': 'top', 'extent': (0.0, 80.0, 0.0, 40.0), 'lines': [
        PLATE[0], {'kind': 'circle', 'c': [24, 20], 'r': 5.0, 'style': 'vis'},
        {'kind': 'circle', 'c': [8, 32], 'r': 3.0, 'style': 'vis'}]})
    report = A.reattach(d, 'v_top', 80.0, old_idx)
    assert 'd_len' in report['kept']
    assert 'd_big' in report['moved']
    assert 'd_small' in report['lost']
    A.reanchor(d)
    assert dimension_text(d, sheet, find_element(d, 'd_big')[1]) == '⌀10.0'
    assert any('d_small lost its model geometry' in w for w in document_warnings(d))


def test_a_filled_hole_is_not_moved_onto_its_neighbour():
    lines = PLATE + [{'kind': 'circle', 'c': [60, 32], 'r': 3.0, 'style': 'vis'}]
    doc = _plate('xd:fill', lines)
    x, y = _sheet_pt(doc, 63, 20)
    doc, _ = _go(doc, 'smart_dimension', id='d1', picks=[{'x': x, 'y': y}], at={'x': 220, 'y': 160})
    d = DrawingDocument.from_dict(doc)
    sheet, el = find_element(d, 'v_top')
    old_idx = A.snap_index(A.view_place(d, sheet, el)['geom'])
    register_view_geometry('xd:fill', {'name': 'top', 'extent': (0.0, 80.0, 0.0, 40.0),
                                       'lines': [PLATE[0], PLATE[1], lines[3]]})
    report = A.reattach(d, 'v_top', 80.0, old_idx)
    assert 'd1' in report['lost'] and 'd1' not in report['moved']


def test_dragging_a_dimension_moves_its_text_and_keeps_its_model_points():
    doc = _plate('xd:drag')
    x, y = _sheet_pt(doc, 40, 0)
    doc, _ = _go(doc, 'smart_dimension', id='d1', picks=[{'x': x, 'y': y}] * 2, at={'x': x, 'y': y - 10})
    before = _el(doc, 'd1')
    doc, _ = _go(doc, 'move_annotation', id='d1', x=x, y=y - 25)
    after = _el(doc, 'd1')
    assert after['offset'] == -25.0 and after['anchors'] == before['anchors']
    assert _text(doc, 'd1') == '80.0'


def test_the_editor_session_dimensions_with_one_undo_step_and_snaps_without_one():
    from drawing_editor.session import Session
    ses = Session(_plate('xd:ses'))
    x, y = _sheet_pt(ses.doc, 40, 0)
    hit = ses.command('snap_at', {'x': x, 'y': y})['hit']
    assert hit['feature'] == 'edge' and hit['alone'] is False and not ses.can_undo()
    ses.command('smart_dimension', {'picks': [{'x': x, 'y': y}] * 2, 'at': {'x': x, 'y': y - 10}})
    scene = ses.scene()
    assert [d['text'] for d in scene['dimensions']] == ['80.0'] and scene['dimensions'][0]['box']
    assert scene['model_checks'] == [] and scene['model_changed'] is False
    ses.command('undo')
    assert ses.scene()['dimensions'] == []
