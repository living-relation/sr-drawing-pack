"""More sheets (continuation template), first-angle projection, detail view lines, projected-view links."""
import math

import pytest

from sheet2d.commands import execute
from sheet2d.formats import default_template
from sheet2d.model import DrawingDocument
from sheet2d.render import render_sheets
from sheet2d.viewsheet import arrange, clear_view_geometry, layout, register_view_geometry


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _texts(canvas):
    return [item[3] for item in canvas.items if item[0] == 'tx']


REV = (253.8, 240.0, 421.8, 263.8)
EXT = {'front': (0, 400, 0, 200), 'top': (0, 400, 0, 150), 'right': (0, 150, 0, 200),
       'trimetric': (0, 300, 0, 250)}


# --- sheets -----------------------------------------------------------------

def test_continuation_template_is_one_strip_with_only_the_spec_fields():
    full = {b['field'] for b in default_template('B')['boxes']}
    for size in ('A', 'B', 'D', 'A3'):
        boxes = default_template(size, continuation=True)['boxes']
        assert [b['field'] for b in boxes] == ['sheet1', 'logo', 'pn', 'rev', 'size_letter', 'scale', 'units', 'sheet']
        assert {(b['y'], b['h']) for b in boxes} == {(10.0, 10.0)}                       # one thin row (ADR-155)
        for left, right in zip(boxes, boxes[1:]):
            assert abs(left['x'] + left['w'] - right['x']) < 0.01
        assert abs(boxes[-1]['x'] + boxes[-1]['w'] - (default_template(size)['width'] - 10)) < 0.01
    cont = {b['field'] for b in boxes}
    assert 'material' in full and 'material' not in cont


def test_sheet_two_draws_the_continuation_block_and_no_rev_table():
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'add_sheet', id='s2')
    doc, _ = _go(doc, 'set_title', field='pn', value='ASY-0003')
    doc, _ = _go(doc, 'set_title', field='title', value='FRAME')
    doc, _ = _go(doc, 'set_title', field='rev', value='B')
    doc, _ = _go(doc, 'add_revision', rev='A', desc='Initial', by='DRG', date='01/11/26')
    doc, _ = _go(doc, 'add_revision', rev='B', desc='Holes moved', by='DRG', date='20/11/26')
    one, two = render_sheets(DrawingDocument.from_dict(doc))
    t1, t2 = _texts(one), _texts(two)
    assert 'MATERIAL' in t1 and 'REVISIONS' in ' '.join(t1)
    assert 'MATERIAL' not in t2 and 'REVISIONS' not in ' '.join(t2)
    for text in ('ASY-0003', 'B', '2 OF 2', 'PART / DWG NO.', 'COMPANY', 'SIZE', 'UNITS', 'SCALE',
                 'TOLERANCES: SEE SHEET 1'):
        assert text in t2
    assert 'FRAME' not in t2 and 'BLOCK TOLERANCE' not in t2 and 'BLOCK TOLERANCE' in t1
    assert '1 OF 2' in t1


def test_draw_frame_alone_uses_the_continuation_format_after_sheet_one():
    from sheet2d.canvas import Sheet, draw_frame
    one, two = Sheet(), Sheet()
    draw_frame(one, {'title': 'X'}, 1, 2)
    draw_frame(two, {'title': 'X'}, 2, 2)
    assert 'MATERIAL' in _texts(one) and 'MATERIAL' not in _texts(two)
    assert 'TOLERANCES: SEE SHEET 1' in _texts(two)


def test_the_strip_names_the_notes_only_when_they_are_on_sheet_one():
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'add_sheet', id='s2')
    doc, _ = _go(doc, 'place_notes', id='n1', sheet='s1', x=20, y=100)

    def sheets(d):
        return [_texts(s) for s in render_sheets(DrawingDocument.from_dict(d))]
    one, two = sheets(doc)
    assert 'NOTES:' not in one and 'TOLERANCES: SEE SHEET 1' in two      # no notes: no NOTES heading, none named
    doc, _ = _go(doc, 'add_note', text='DEBURR.')
    one, two = sheets(doc)
    assert 'NOTES:' in one and 'TOLERANCES + NOTES: SEE SHEET 1' in two
    doc, _ = _go(doc, 'place_notes', id='n2', sheet='s2', x=20, y=100)
    assert 'TOLERANCES: SEE SHEET 1' in sheets(doc)[1]                   # sheet 2 has its own notes (ADR-098)


def test_items_on_sheet_two_may_use_the_room_the_full_blocks_took():
    from sheet2d.layoutcheck import layout_warnings
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'add_sheet', id='s2')
    for sheet, vid in (('s1', 'v1'), ('s2', 'v2')):
        doc, _ = _go(doc, 'place_view', id=vid, sheet=sheet, x=200, y=24, w=80, h=40, label='FRONT')
    doc, _ = _go(doc, 'place_view', id='v3', sheet='s2', x=300, y=15, w=80, h=40, label='TOP')
    found = layout_warnings(DrawingDocument.from_dict(doc))
    assert any('v1' in w for w in found) and not any('v2' in w for w in found)
    assert any('v3' in w and 'the title block' in w for w in found)


def test_all_sheets_share_one_size():
    doc, _ = _go(None, 'add_sheet', id='s1', size='B')
    doc, info = _go(doc, 'add_sheet', id='s2')
    assert info['size'] == 'B'
    with pytest.raises(ValueError):
        _go(doc, 'add_sheet', id='s3', size='D')
    doc, out = _go(doc, 'set_sheet_size', size='D')
    assert out == {'size': 'D', 'sheets': ['s1', 's2']}
    assert [s['size'] for s in doc['sheets']] == ['D', 'D']
    doc, info = _go(doc, 'add_sheet', id='s3')
    assert info['size'] == 'D'
    with pytest.raises(ValueError):
        _go(doc, 'set_sheet_size', size='Z9')


def test_check_warns_when_an_old_drawing_mixes_sizes():
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'add_sheet', id='s2')
    doc['sheets'][1]['size'] = 'A3'
    _doc, out = _go(doc, 'check')
    assert any('one sheet size' in w for w in out['warnings'])


# --- first angle ------------------------------------------------------------

def test_first_angle_puts_top_below_and_right_on_the_left():
    third = layout(EXT, REV)
    first = layout(EXT, REV, projection='first')
    f, t, r = (first['frames'][n] for n in ('front', 'top', 'right'))
    assert t[1] + t[3] < f[1]  # top below front
    assert r[0] + r[2] < f[0]  # right view left of front
    assert r[1] == pytest.approx(f[1]) and r[3] == pytest.approx(f[3])
    assert t[0] + t[2] / 2 == pytest.approx(f[0] + f[2] / 2)  # aligned on one column
    tf, tt = third['frames']['front'], third['frames']['top']
    assert tt[1] > tf[1] + tf[3]  # third angle unchanged: top above front
    s = {n: first['scale'] for n in ('front', 'top', 'right')}
    assert arrange({n: EXT[n] for n in s}, s, first['scale'], REV, projection='first')['problems'] == []


def test_projection_is_validated():
    with pytest.raises(ValueError):
        arrange(EXT, {n: 0.5 for n in EXT}, 0.5, REV, projection='second')
    doc, _ = _go(None, 'add_sheet', id='s1')
    with pytest.raises(ValueError):
        _go(doc, 'set_projection', projection='second')


def _view_doc(key):
    clear_view_geometry(key)
    for name, ext in EXT.items():
        box = [(ext[0], ext[2]), (ext[1], ext[2]), (ext[1], ext[3]), (ext[0], ext[3]), (ext[0], ext[2])]
        register_view_geometry('%s%s' % (key, name), {'name': name, 'extent': ext,
                                                     'lines': [{'kind': 'poly', 'pts': box, 'style': 'vis'}]})
    plan = layout(EXT, REV)
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_title', field='scale', value=plan['label'])
    for name in ('front', 'top', 'right'):
        x, y, w, h = plan['frames'][name]
        args = dict(id='v_' + name, sheet='s1', x=x, y=y, w=w, h=h, geom=key + name)
        if name != 'front':
            args['link'] = {'parent': 'v_front', 'side': name, 'linked': True}
        doc, _ = _go(doc, 'place_view', **args)
    return doc


def test_set_projection_lays_the_views_out_again_and_marks_the_title_block():
    doc = _view_doc('fa:')
    doc, out = _go(doc, 'set_projection', projection='first')
    assert out['projection'] == 'first' and out['problems'] == []
    els = {e['id']: e for e in doc['sheets'][0]['elements']}
    assert els['v_top']['y'] + els['v_top']['h'] < els['v_front']['y']
    assert els['v_right']['x'] + els['v_right']['w'] < els['v_front']['x']
    assert els['v_top']['link'] == {'parent': 'v_front', 'side': 'bottom', 'linked': True}
    assert els['v_right']['link'] == {'parent': 'v_front', 'side': 'left', 'linked': True}
    texts = _texts(render_sheets(DrawingDocument.from_dict(doc))[0])
    assert '1ST ANGLE' in texts and '3RD ANGLE' not in texts
    doc, _ = _go(doc, 'set_projection', projection='third')
    texts = _texts(render_sheets(DrawingDocument.from_dict(doc))[0])
    assert '3RD ANGLE' in texts and '1ST ANGLE' not in texts
    els = {e['id']: e for e in doc['sheets'][0]['elements']}
    assert els['v_top']['link']['side'] == 'top' and els['v_right']['link']['side'] == 'right'


def _symbol(projection):
    from sheet2d.canvas import Sheet
    from sheet2d.formats import draw_template
    sh = Sheet()
    tpl = default_template('B')
    tpl['boxes'] = [b for b in tpl['boxes'] if b['field'] == 'angle']
    draw_template(sh, tpl, {'projection': projection}, 1, 1)
    cone = [it[1] for it in sh.items if it[0] == 'pl' and it[3] and len(it[1]) == 4][-1]
    circles = [it[1] for it in sh.items if it[0] == 'pl' and len(it[1]) > 20]
    cx = sum(p[0] for p in circles[0]) / len(circles[0])
    left = [p for p in cone if p[0] == min(q[0] for q in cone)]
    right = [p for p in cone if p[0] == max(q[0] for q in cone)]
    span = lambda pts: max(p[1] for p in pts) - min(p[1] for p in pts)  # noqa: E731
    return cx, span(left), span(right), max(p[0] for p in cone)


def test_projection_symbol_cone_points_toward_the_circles_only_in_third_angle():
    cx, left, right, cone_x = _symbol('third')
    assert cone_x < cx and right < left  # narrow end faces the circles
    cx, left, right, cone_x = _symbol('first')
    assert cone_x < cx and right > left  # narrow end faces away


# --- projected-view links ---------------------------------------------------

FREE = {'parent': None, 'side': None, 'linked': False}


def test_deleting_a_parent_frees_its_projected_children():
    doc = _view_doc('pl:')
    assert {e['id']: e.get('link') for e in doc['sheets'][0]['elements']}['v_top']['parent'] == 'v_front'
    doc, out = _go(doc, 'delete_view', id='v_front')
    assert out['removed'] is True and sorted(out['freed']) == ['v_right', 'v_top']
    assert all(e['link'] == FREE for e in doc['sheets'][0]['elements'])


def test_link_is_checked_and_null_frees_the_view():
    doc = _view_doc('own:')
    for bad in ({'parent': 'v_top', 'side': 'top'}, {'parent': 'nope', 'side': 'top'},
                {'parent': 'v_front', 'side': 'up'}, 'v_front'):
        with pytest.raises(ValueError):
            _go(doc, 'place_view', id='v_top', link=bad)
    doc, _ = _go(doc, 'place_view', id='v_top', link=None)
    assert {e['id']: e for e in doc['sheets'][0]['elements']}['v_top']['link'] == FREE


# --- detail view lines ------------------------------------------------------

def _detail_doc(scale='2:1'):
    clear_view_geometry('dl:')
    lines = [
        {'kind': 'poly', 'pts': [(0.0, 0.0), (100.0, 0.0)], 'style': 'vis'},      # through the detail circle
        {'kind': 'circle', 'c': (50.0, 0.0), 'r': 2.0, 'style': 'vis'},          # wholly inside
        {'kind': 'poly', 'pts': [(0.0, 40.0), (100.0, 40.0)], 'style': 'vis'},    # outside
    ]
    register_view_geometry('dl:front', {'name': 'front', 'extent': (0.0, 100.0, 0.0, 40.0), 'lines': lines})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_title', field='scale', value='1:1')
    doc, _ = _go(doc, 'place_view', id='v_front', sheet='s1', x=50, y=100, w=100, h=40, geom='dl:front')
    # Parent frame centre (100, 120) is model (50, 20); the circle sits on model (50, 0), r 10.
    doc, _ = _go(doc, 'add_detail_view', id='v_det', sheet='s1', parent='v_front', x=250, y=100, w=60, h=60,
                 cx=100, cy=100, r=10, scale_mode='custom', scale=scale)
    return doc


def test_detail_view_draws_the_parent_lines_inside_the_circle_enlarged():
    doc = _detail_doc('2:1')
    sheet = render_sheets(DrawingDocument.from_dict(doc))[0]
    frame_cx, frame_cy = 280.0, 130.0
    inside = []
    for item in sheet.items:
        if item[0] != 'pl' or item[2] != 'vis':
            continue
        pts = item[1]
        if all(250 <= x <= 310 and 100 <= y <= 160 for x, y in pts):
            inside.append(pts)
    # The through line, clipped to the circle and doubled: 20 mm model -> 40 mm on paper.
    flat = [p for p in inside if len(p) == 2]
    assert len(flat) == 1
    (x0, y0), (x1, y1) = flat[0]
    assert abs(x1 - x0) == pytest.approx(40.0, abs=1e-6)
    assert y0 == pytest.approx(frame_cy) and min(x0, x1) == pytest.approx(frame_cx - 20.0)
    # The small circle is kept whole, radius doubled.
    rings = [p for p in inside if len(p) > 10]
    assert len(rings) == 1
    r = max(math.hypot(x - frame_cx, y - frame_cy) for x, y in rings[0])
    assert r == pytest.approx(4.0, rel=1e-3)
    # Nothing from the line outside the circle (model y = 40 would land at y = 210).
    assert not any(any(abs(y - 210.0) < 1 for _x, y in item[1]) for item in sheet.items if item[0] == 'pl')


def test_detail_follows_its_scale():
    doc = _detail_doc('4:1')
    sheet = render_sheets(DrawingDocument.from_dict(doc))[0]
    # 20 mm of model at 4:1 is 80 mm, centred on the detail frame (x 280, y 130).
    flat = [it[1] for it in sheet.items if it[0] == 'pl' and it[2] == 'vis' and len(it[1]) == 2
            and all(abs(y - 130.0) < 1e-6 and 230 <= x <= 330 for x, y in it[1])]
    assert len(flat) == 1 and abs(flat[0][1][0] - flat[0][0][0]) == pytest.approx(80.0, abs=1e-6)


def test_clip_handles_arcs_and_profiles():
    from sheet2d.detail import clip_lines
    arc = {'kind': 'arc', 'c': (0.0, 0.0), 'r': 5.0, 'a0': 0.0, 'a1': math.pi, 'style': 'thin'}
    whole = clip_lines([arc], {'boundary': 'circle', 'center': (0.0, 0.0), 'r': 10.0})
    assert whole == [arc]
    half = clip_lines([arc], {'boundary': 'circle', 'center': (5.0, 0.0), 'r': 3.0})
    assert half and all(math.hypot(x - 5.0, y) <= 3.0 + 1e-6 for ln in half for x, y in ln['pts'])
    assert all(ln['style'] == 'thin' for ln in half)
    square = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    line = {'kind': 'poly', 'pts': [(-5.0, 0.0), (5.0, 0.0)], 'style': 'vis'}
    out = clip_lines([line], {'boundary': 'profile', 'points': square})
    assert len(out) == 1
    xs = [p[0] for p in out[0]['pts']]
    assert min(xs) == pytest.approx(-1.0, abs=0.05) and max(xs) == pytest.approx(1.0, abs=0.05)
