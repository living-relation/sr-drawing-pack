"""The dimension style (ADR-218, handbuilt-cad DRAWING-RULES 62; Daniel 2026-12-22): the value in the middle of a broken
dimension line, extension lines one small gap off the measured edge and just past the arrows, overall sizes on the side
where their extension lines cross the fewest drawn lines, and the projection box under the tolerance block."""
import pytest

from sheet2d import autodims as AD
from sheet2d.canvas import ARROW_L, DIM_EXT, DIM_GAP, DIM_TEXT_GAP, Sheet, dimension_layout, dimension_text_box, draw_dimension
from sheet2d.formats import PROJECTION_H, block_rects, default_template, draw_template


def _lines(sh):
    return [tuple(it[1]) for it in sh.items if it[0] == 'pl' and len(it[1]) == 2]


def test_the_value_sits_in_the_middle_of_a_broken_line():
    sh = Sheet()
    el = {'x1': 20, 'y1': 40, 'x2': 80, 'y2': 40, 'orient': 'h', 'offset': 12}
    draw_dimension(sh, el, '60.0')
    lay = dimension_layout(el, '60.0')
    assert lay['inside'] and lay['text'] == (50.0, 52.0)
    text = next(it for it in sh.items if it[0] == 'tx')
    assert (text[1], text[2], text[7]) == (50.0, 52.0, 0)
    w = lay['size'][0]
    left, right = [(p, q) for p, q in _lines(sh) if p[1] == q[1] == 52.0]
    assert left == ((20.0, 52.0), (pytest.approx(50 - w / 2 - DIM_TEXT_GAP), 52.0))
    assert right == ((pytest.approx(50 + w / 2 + DIM_TEXT_GAP), 52.0), (80.0, 52.0))
    box = dimension_text_box(el, '60.0', 0.0)
    assert box[0] == pytest.approx(50 - w / 2) and box[2] == pytest.approx(50 + w / 2) and box[1] < 52.0 < box[3]


def test_extension_lines_start_one_gap_off_the_edge_and_end_just_past_the_arrows():
    # every extension line starts the same small distance from its measured point, so none touches the part
    for el in ({'x1': 20, 'y1': 40, 'x2': 80, 'y2': 55, 'orient': 'h', 'offset': 12},
               {'x1': 20, 'y1': 40, 'x2': 35, 'y2': 90, 'orient': 'v', 'offset': -9}):
        lay = dimension_layout(el, '1')
        for (p, q), (x, y) in zip(lay['ext'], ((el['x1'], el['y1']), (el['x2'], el['y2']))):
            along = abs(p[1] - y) if el['orient'] == 'h' else abs(p[0] - x)
            assert along == pytest.approx(DIM_GAP)
            line = lay['a'][1] if el['orient'] == 'h' else lay['a'][0]
            assert abs((q[1] if el['orient'] == 'h' else q[0]) - line) == pytest.approx(DIM_EXT)
    assert DIM_GAP == DIM_EXT == DIM_TEXT_GAP == 1.0        # handbuilt-cad EXT_GAP, EXT_OVER, TEXT_GAP


def test_a_value_too_long_for_its_line_goes_past_the_far_end_with_the_arrows_outside():
    sh = Sheet()
    el = {'x1': 20, 'y1': 40, 'x2': 26, 'y2': 40, 'orient': 'h', 'offset': 12}
    draw_dimension(sh, el, '6.00 \u00b10.05')
    lay = dimension_layout(el, '6.00 \u00b10.05')
    assert not lay['inside'] and lay['text'][1] == 52.0
    assert lay['text'][0] - lay['size'][0] / 2 == pytest.approx(26 + 4.0 + 2 * DIM_TEXT_GAP)
    tips = sorted(it[1][0][0] for it in sh.items if it[0] == 'tri')
    assert tips == [20.0, 26.0] and 6.0 <= 2.0 * ARROW_L + 1.0 + 2 * DIM_TEXT_GAP


def test_a_vertical_value_is_level_and_the_line_breaks_round_its_height():
    el = {'x1': 30, 'y1': 20, 'x2': 30, 'y2': 80, 'orient': 'v', 'offset': 10}
    lay = dimension_layout(el, '60.0')
    assert lay['inside'] and lay['text'] == (20.0, 50.0) and lay['gap'] == pytest.approx(lay['size'][1] / 2 + DIM_TEXT_GAP)


def test_an_overall_size_goes_where_its_extension_lines_cross_the_fewest_lines():
    # an L shape: the step's edges lie under the top, so the width goes below; nothing differs left to right
    box = (0.0, 100.0, 0.0, 60.0)
    segs = [((0, 0), (100, 0)), ((100, 0), (100, 30)), ((100, 30), (40, 30)), ((40, 30), (40, 60)), ((40, 60), (0, 60)),
            ((0, 60), (0, 0))]
    geom = {'lines': [{'pts': [list(p), list(q)], 'layer': 'vis'} for p, q in segs], 'extent': box}
    pts = AD._drawn_points(geom)
    ends = [AD.edge_point(geom, 'h', end, side, 0.0, pts) for side in ('below', 'above') for end in ('min', 'max')]
    assert ends[0] == pytest.approx((0.0, 0.0)) and ends[1] == pytest.approx((100.0, 0.0))
    assert ends[2] == pytest.approx((0.0, 60.0)) and ends[3][0] == pytest.approx(100.0) and ends[3][1] <= 30.0
    below = AD.ext_score(geom, 'h', 'below', ends[0], ends[1], 1.0, AD._segments(geom))
    above = AD.ext_score(geom, 'h', 'above', ends[2], ends[3], 1.0, AD._segments(geom))
    assert below < above


def test_a_plain_box_with_a_side_drawn_a_hair_aslant_has_no_crossing():
    """Three small boxes of the AOI were listed: the test looked back into the view from its own bottom corner (ADR-252)."""
    box = (313.488, 326.488, 23.784, 36.484)
    pts = [(326.486, 36.484), (326.488, 23.784), (313.488, 23.784), (313.488, 36.484), (326.486, 36.484)]
    segs = list(zip(pts, pts[1:]))
    low = [(313.488, 23.784), (326.488, 23.784)]
    assert AD.ext_score({'extent': box}, 'h', 'below', *low, 0.2, segs)[0] == 0
    assert AD.ext_score({'extent': box}, 'h', 'above', *low, 0.2, segs)[0] > 0


def test_flat_views_give_a_stamp_size_3d_view_room():
    """A 353 x 91.5 mm panel filled sheet 1 at 1:1 and its 3D view got 1:10, 25 mm wide (AOI-065; ADR-252)."""
    from sheet2d.viewsheet import STAMP_MM, auto_scales
    rev = (308.0, 256.0, 420.0, 268.0)
    panel = {'front': (0, 353, 0, 91.5), 'top': (0, 353, 0, 1.5), 'right': (0, 1.5, 0, 91.5), 'trimetric': (0, 250, 0, 206)}
    sheet, tri = auto_scales(panel, rev)
    assert sheet[1] == '1:1.5' and 250 * tri[0] > STAMP_MM
    # a part whose 3D view is big enough keeps the largest scale
    block = {'front': (0, 60, 0, 40), 'top': (0, 60, 0, 50), 'right': (0, 50, 0, 40), 'trimetric': (0, 80, 0, 70)}
    flat = {n: block[n] for n in ('front', 'top', 'right')}
    assert auto_scales(block, rev)[0] == auto_scales(flat, rev)[0]


def test_the_projection_box_closes_the_tolerance_block():
    for size in ('B', 'D', 'A3', 'A'):
        tpl = default_template(size)
        boxes = {b['id']: b for b in tpl['boxes']}
        tol, angle, source = boxes['tol'], boxes['angle'], boxes['source']
        k = tol['w'] / 92.0
        assert angle['x'] == tol['x'] and angle['w'] == tol['w'] and angle['h'] == pytest.approx(PROJECTION_H * k, abs=1e-3)
        assert angle['y'] + angle['h'] == pytest.approx(tol['y'], abs=1e-3) and angle['y'] == source['y']
        assert source['x'] + source['w'] == pytest.approx(boxes['logo']['x'] + boxes['logo']['w'], abs=1e-3)   # full width
        rects = dict(block_rects(tpl))
        assert rects['the tolerance block'][1] == angle['y'] and rects['the tolerance block'][2] == pytest.approx(source['x'], abs=1e-3)
    for projection, words in (('third', '3RD ANGLE'), ('first', '1ST ANGLE')):
        sh = Sheet()
        tpl = default_template('B')
        draw_template(sh, tpl, {'projection': projection, 'units': 'in'}, 1, 1)
        angle = next(b for b in tpl['boxes'] if b['id'] == 'angle')
        text = next(it for it in sh.items if it[0] == 'tx' and it[3] == words)
        assert angle['x'] < text[1] < angle['x'] + angle['w'] and text[2] == pytest.approx(angle['y'] + angle['h'] / 2)
        assert text[4] == 3.2                                # the title block's value size
        circles = [it for it in sh.items if it[0] == 'pl' and len(it[1]) == 49 and angle['y'] < it[1][0][1] < angle['y'] + angle['h']]
        assert len(circles) == 2 and angle['x'] < circles[0][1][0][0] < text[1]


def test_an_overall_size_that_crosses_lines_on_either_side_is_listed():
    """handbuilt-cad DRAWING-RULES 62 `dim_crossings` (ADR-221): only when neither side is clear."""
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    from sheet2d.viewsheet import register_view_geometry
    import generate_sheet
    line = {'kind': 'poly', 'style': 'vis'}
    # a plate with a rib across its middle: an end on the rib has the plate's edge under it and over it
    pts = [((0, 0), (100, 0)), ((100, 0), (100, 60)), ((100, 60), (0, 60)), ((0, 60), (0, 0)), ((0, 30), (100, 30))]
    key = register_view_geometry('cross:front', {'name': 'front', 'extent': (0.0, 100.0, 0.0, 60.0),
                                                 'lines': [dict(line, pts=list(p)) for p in pts]})
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_front', 'x': 100, 'y': 100, 'w': 100, 'h': 60, 'geom': key})['document']
    doc = generate_sheet.place_overall_dims(doc, True)
    width = next(e for e in doc['sheets'][0]['elements'] if e.get('id') == 'ad-w')
    assert width['offset'] < 0                                                # below the view
    width['anchors'] = {'p1': {'u': 0.0, 'v': 0.0}, 'p2': {'u': 100.0, 'v': 0.0}}
    assert AD.crossing_overalls(DrawingDocument.from_dict(doc)) == []          # from the bottom corners: clear
    for k in ('p1', 'p2'):
        width['anchors'][k]['v'] = 30.0                                       # both ends moved up onto the rib
    hits = AD.crossing_overalls(DrawingDocument.from_dict(doc))
    assert [el['id'] for _s, el in hits] == ['ad-w']


def _view_doc(pts, extent, name):
    from sheet2d.commands import execute
    from sheet2d.viewsheet import register_view_geometry
    key = register_view_geometry(name + ':front', {'name': 'front', 'extent': extent,
                                                   'lines': [{'kind': 'poly', 'style': 'vis', 'pts': [list(a), list(b)]} for a, b in zip(pts, pts[1:] + pts[:1])]})
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    w, h = extent[1] - extent[0], extent[3] - extent[2]
    return execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_front', 'x': 100, 'y': 100, 'w': w, 'h': h, 'geom': key})['document']


CROSS = [(0, 40), (30, 40), (30, 0), (70, 0), (70, 40), (100, 40), (100, 60), (70, 60), (70, 100), (30, 100), (30, 60), (0, 60)]


def test_two_extension_lines_may_cross_and_a_dimension_line_may_not():
    """handbuilt-cad DRAWING-RULES 62, its PR 243 (ADR-323): arms wider than the foot, so the lines of the width run down past where the
    lines of the height start."""
    import generate_sheet
    from sheet2d.canvas import dimension_layout
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    doc = generate_sheet.place_overall_dims(_view_doc(CROSS, (0.0, 100.0, 0.0, 100.0), 'arms'), True)
    dims = {e['id']: e for e in doc['sheets'][0]['elements'] if e['type'] == 'dim'}
    met = AD._met(*(dimension_layout(dims[k], '0')['ext'] for k in ('ad-h', 'ad-w')))
    assert met == 1 and dims['ad-w']['offset'] < 0 < dims['ad-h']['offset']           # below and left, and they do cross, once
    dims['ad-h']['anchors'] = {'p1': {'u': 30.0, 'v': 0.0}, 'p2': {'u': 30.0, 'v': 100.0}}
    dims['ad-w']['anchors'] = {'p1': {'u': 0.0, 'v': 40.0}, 'p2': {'u': 100.0, 'v': 40.0}}
    assert AD.crossing_overalls(DrawingDocument.from_dict(doc)) == []
    for i, x in enumerate((95.0, 205.0)):                    # a dimension line in the way on the left, then on the right too
        doc = execute(doc, 'place_dimension', {'sheet': 's1', 'id': 'mine%d' % i, 'x1': 150, 'y1': 90, 'x2': 150, 'y2': 130, 'orient': 'v',
                                               'offset': 150 - x, 'value': '40.0', 'exact': True})['document']
        assert [el['id'] for _s, el in AD.crossing_overalls(DrawingDocument.from_dict(doc))] == ['ad-h'] * i


def test_the_side_with_fewer_crossed_extension_lines_goes_before_the_shorter_run():
    """The width is below. On the right the height runs less beside the part, but crosses one of the width's lines."""
    from sheet2d.model import DrawingDocument
    z = [(0, 0), (60, 0), (60, 80), (100, 80), (100, 100), (70, 100), (0, 20)]
    d = DrawingDocument.from_dict(_view_doc(z, (0.0, 100.0, 0.0, 100.0), 'zed'))
    both = {a['id']: a for a in AD.overall_dims(d, d.sheets[0], reference=False)}
    assert both['ad-w']['offset'] < 0 < both['ad-h']['offset']
    front = AD._view(d, d.sheets[0], 'v_front')
    alone = AD._overall('ad-h', front, 'v', ('left', 'right'), 100.0, 2, None, 'mm', (), None)
    assert alone['offset'] < 0                               # on its own it goes on the right
