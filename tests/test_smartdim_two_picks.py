"""ADR-137 (Daniel 2026-12-13): the smart dimension tool picks like SOLIDWORKS Smart Dimension. A hole, circle,
arc or chamfer shows its own dimension on the first pick; a plain edge, corner or point waits for a second pick;
two picks make a distance (hole centre to centre, hole from a corner, wall or point, edge to edge, arc
conditions centre / min / max) or an angle between two lines, its side picked by the pointer; a live preview
changes nothing."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest  # noqa: E402

from sheet2d import anchors as A  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.layoutcheck import element_box  # noqa: E402
from sheet2d.model import DrawingDocument, find_element  # noqa: E402
from sheet2d.render import dimension_text, render_sheets  # noqa: E402
from sheet2d.scene import build_scene  # noqa: E402
from sheet2d.viewsheet import clear_view_geometry, register_view_geometry  # noqa: E402

# A plate seen from the top: bottom 80 long, right side slanted from (80, 0) up to (60, 40), top 60 long, left
# side upright. Holes r 5 at (20, 20) and r 3 at (50, 20); a quarter arc r 4 round (10, 30).
PLATE = [
    {'kind': 'poly', 'pts': [[0, 0], [80, 0], [60, 40], [0, 40]], 'closed': True, 'style': 'vis'},
    {'kind': 'circle', 'c': [20, 20], 'r': 5.0, 'style': 'vis'},
    {'kind': 'circle', 'c': [50, 20], 'r': 3.0, 'style': 'vis'},
    {'kind': 'arc', 'c': [10, 30], 'r': 4.0, 'a0': 0.0, 'a1': 1.5707963, 'style': 'vis'},
]


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


@pytest.fixture
def plate():
    key = 'tp:plate'
    clear_view_geometry(key)
    register_view_geometry(key, {'name': 'top', 'extent': (0.0, 80.0, 0.0, 40.0), 'lines': PLATE})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_title', field='scale', value='1:1')
    doc, _ = _go(doc, 'set_title', field='units', value='mm')   # the default is inches; these checks use mm
    doc, _ = _go(doc, 'place_view', id='v_top', sheet='s1', x=100, y=100, w=80, h=40, geom=key)
    return doc


def _pt(doc, u, v, **extra):
    d = DrawingDocument.from_dict(doc)
    sheet, el = find_element(d, 'v_top')
    x, y = A.to_sheet(A.view_place(d, sheet, el), u, v)
    return dict(extra, x=x, y=y)


def _text(doc, el_id):
    d = DrawingDocument.from_dict(doc)
    sheet, el = find_element(d, el_id)
    return dimension_text(d, sheet, el)


def _el(doc, el_id):
    return find_element(DrawingDocument.from_dict(doc), el_id)[1]


def test_a_plain_edge_or_corner_alone_makes_nothing(plate):
    for spot in ((40, 0), (0, 0)):
        with pytest.raises(ValueError, match='pick a second item'):
            _go(plate, 'smart_dimension', picks=[_pt(plate, *spot)], at=_pt(plate, 40, -10))
    hit = _go(plate, 'snap_at', **_pt(plate, 40, 0))[1]['hit']
    assert hit['feature'] == 'edge' and hit['alone'] is False
    hit = _go(plate, 'snap_at', **_pt(plate, 25, 20))[1]['hit']
    assert hit['feature'] == 'diameter' and hit['alone'] is True


def test_the_same_edge_twice_is_its_length(plate):
    doc, _ = _go(plate, 'smart_dimension', id='d1', picks=[_pt(plate, 40, 0)] * 2, at=_pt(plate, 40, -10))
    assert _text(doc, 'd1') == '80.0'


def test_a_hole_alone_shows_its_own_dimension_and_its_centre_counts_as_the_hole(plate):
    doc, res = _go(plate, 'smart_dimension', id='d1', picks=[_pt(plate, 25, 20)], at=_pt(plate, 35, 35))
    assert res['measure'] == 'diameter' and _text(doc, 'd1') == '⌀10.0'
    doc, res = _go(doc, 'smart_dimension', id='d2', picks=[_pt(plate, 50, 20)], at=_pt(plate, 70, 35))
    assert _text(doc, 'd2') == '⌀6.0'           # a click on the centre of the small hole
    doc, res = _go(doc, 'smart_dimension', id='d3', picks=[_pt(plate, 12.83, 32.83)], at=_pt(plate, 18, 38))
    assert res['measure'] == 'radius' and _text(doc, 'd3') == 'R4.0'


def test_hole_centre_to_centre_and_hole_position_from_a_corner_and_a_wall(plate):
    a, b = _pt(plate, 25, 20), _pt(plate, 50, 23)
    doc, res = _go(plate, 'smart_dimension', id='cc', picks=[a, b], at=_pt(plate, 35, 50))
    assert res['orient'] == 'h' and _text(doc, 'cc') == '30.0'
    # hole from the bottom-left corner: text below makes it horizontal, text to the left vertical
    doc, _ = _go(doc, 'smart_dimension', id='hx', picks=[_pt(plate, 0, 0), a], at=_pt(plate, 10, -12))
    doc, _ = _go(doc, 'smart_dimension', id='hy', picks=[_pt(plate, 0, 0), a], at=_pt(plate, -12, 10))
    assert (_el(doc, 'hx')['orient'], _text(doc, 'hx')) == ('h', '20.0')
    assert (_el(doc, 'hy')['orient'], _text(doc, 'hy')) == ('v', '20.0')
    # hole from the bottom wall: square to the wall
    doc, _ = _go(doc, 'smart_dimension', id='hw', picks=[a, _pt(plate, 30, 0)], at=_pt(plate, -12, 10))
    assert (_el(doc, 'hw')['orient'], _text(doc, 'hw')) == ('v', '20.0')


def test_arc_conditions_centre_min_and_max_like_solidworks(plate):
    a, b = _pt(plate, 25, 20, cond='min'), _pt(plate, 47, 20, cond='min')
    doc, _ = _go(plate, 'smart_dimension', id='mn', picks=[a, b], at=_pt(plate, 35, 50))
    assert _text(doc, 'mn') == '22.0'                   # 30 - 5 - 3, the gap between the holes
    doc, res = _go(doc, 'set_arc_condition', id='mn', end='p1', cond='max')
    doc, res = _go(doc, 'set_arc_condition', id='mn', end='p2', cond='max')
    assert _text(doc, 'mn') == '38.0'                   # 30 + 5 + 3
    doc, res = _go(doc, 'set_arc_condition', id='mn', end='p2', cond='center')
    assert _text(doc, 'mn') == '35.0'
    el = _el(doc, 'mn')
    assert abs((el['x2'] - el['x1']) - 35.0) < 1e-6   # the extension lines sit on the far side of the big hole
    # a hole's near side to the wall
    doc, _ = _go(doc, 'smart_dimension', id='wm', picks=[_pt(plate, 25, 20, cond='min'), _pt(plate, 30, 0)],
                 at=_pt(plate, -12, 10))
    assert _text(doc, 'wm') == '15.0'
    with pytest.raises(ValueError, match='not on a circle'):
        _go(doc, 'set_arc_condition', id='wm', end='p2', cond='min')
    scene = build_scene(doc, 's1')
    ends = {d['id']: d['arc_ends'] for d in scene['dimensions']}
    assert ends['mn'] == {'p1': 'max', 'p2': 'center'} and ends['wm'] == {'p1': 'min'}


def test_two_lines_that_are_not_parallel_make_an_angle_on_the_pointer_side(plate):
    bottom, slant = _pt(plate, 60, 0), _pt(plate, 70, 20)
    doc, res = _go(plate, 'smart_dimension', id='an', picks=[bottom, slant], at=_pt(plate, 68, 6))
    assert res['measure'] == 'angle' and _text(doc, 'an') == '63.4°'
    doc, _ = _go(doc, 'smart_dimension', id='ob', picks=[bottom, slant], at=_pt(plate, 92, 6))
    assert _text(doc, 'ob') == '116.6°'
    # the left side and the bottom: square
    doc, _ = _go(doc, 'smart_dimension', id='sq', picks=[_pt(plate, 0, 20), bottom], at=_pt(plate, 8, 8))
    assert _text(doc, 'sq') == '90°'
    # dragging the text across a line measures the side it is now on
    doc, _ = _go(doc, 'move_annotation', id='an', **_pt(plate, 92, 6))
    assert _text(doc, 'an') == '116.6°'
    # it follows its view at another scale, value unchanged, and draws on the sheet and in the checks
    before = _el(doc, 'an')
    doc, _ = _go(doc, 'set_view_scale', id='v_top', scale='2:1')
    after = _el(doc, 'an')
    assert _text(doc, 'an') == '116.6°' and (after['cx'], after['cy']) != (before['cx'], before['cy'])
    d = DrawingDocument.from_dict(doc)
    assert render_sheets(d)[0].items
    assert element_box(d, find_element(d, 'an')[1]) is not None


def test_parallel_lines_are_a_distance_not_an_angle(plate):
    doc, res = _go(plate, 'smart_dimension', id='gap', picks=[_pt(plate, 40, 0), _pt(plate, 30, 40)],
                   at=_pt(plate, -12, 20))
    assert res['measure'] == 'linear' and _text(doc, 'gap') == '40.0'


def test_the_live_preview_draws_and_changes_nothing(plate):
    from drawing_editor.session import Session
    ses = Session(plate)
    a = _pt(plate, 25, 20)
    got = ses.command('smart_preview', {'picks': [a], 'at': _pt(plate, 35, 35)})
    assert '<' in got['svg'] and got['measure'] == 'diameter' and got['text'] == '⌀10.0'
    got = ses.command('smart_preview', {'picks': [a, _pt(plate, 50, 23)], 'at': _pt(plate, 35, 50)})
    assert got['svg'] and got['text'] == '30.0' and got['orient'] == 'h'
    got = ses.command('smart_preview', {'picks': [a, _pt(plate, 50, 23)], 'at': _pt(plate, 35, 50), 'orient': 'v'})
    assert got['orient'] == 'v'                       # orientation locked by the editor (right-click)
    got = ses.command('smart_preview', {'picks': [_pt(plate, 40, 0)], 'at': _pt(plate, 40, -10)})
    assert got['svg'] == '' and 'second item' in got['wait']
    assert not ses.can_undo() and ses.scene()['dimensions'] == []


def test_a_corner_on_the_frame_edge_is_picked_from_just_outside_it(plate):
    x, y = _pt(plate, 0, 0)['x'], _pt(plate, 0, 0)['y']     # the plate's corner is the frame's corner
    hit = _go(plate, 'snap_at', x=x - 0.4, y=y - 0.4)[1]['hit']
    assert hit and hit['kind'] == 'vertex'
