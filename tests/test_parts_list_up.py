"""An assembly's BOM is a parts list on top of the title block: header at the bottom, item 1 above it, growing up to
25 mm under the rev log, and the views keep clear of it (ADR-221, handbuilt-cad DRAWING-RULES 102a)."""
from sheet2d.canvas import BOM_COLS, revlog_rect
from sheet2d.commands import execute
from sheet2d.model import BOM_REV_ROOM, DrawingDocument, layout_bom
from sheet2d.render import render_sheets
from sheet2d.revs import table_rows
from sheet2d.scene import piece_geometry
from sheet2d.viewsheet import REGION, arrange, auto_scales, parts_list_rect, parts_list_room


def _components(n):
    return [{'description': 'Part %03d' % i, 'part_number': '', 'qty': 1} for i in range(n)]


def _placed(n, **more):
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    args = dict({'sheet': 's1', 'components': _components(n), 'anchor': 'above_title'}, **more)
    return execute(doc, 'bom_from_components', args)


def test_the_header_is_at_the_bottom_and_item_1_just_above_it():
    doc = _placed(4)['document']
    piece = piece_geometry(doc, 's1')[0]
    assert piece['up'] and piece['anchor'] == 'above_title'
    assert piece['header']['y0'] == piece['y0']                    # the header row is the table's bottom
    rows = piece['rows']
    assert [r['item'] for r in rows] == [1, 2, 3, 4]
    assert abs(rows[0]['y0'] - piece['header']['y1']) < 1e-6       # item 1 sits on the header
    assert all(a['y1'] <= b['y0'] + 1e-6 for a, b in zip(rows, rows[1:]))      # later items upward
    assert abs(rows[-1]['y1'] - piece['y1']) < 1e-6
    assert abs(piece['x1'] - piece['x0'] - sum(BOM_COLS)) < 1e-6   # the full columns, right edge on the frame


def test_it_prints_with_the_column_heads_under_the_rows():
    drawing = DrawingDocument.from_dict(_placed(3)['document'])
    items = render_sheets(drawing)[0].items
    text = {i[3]: i[2] for i in items if i[0] == 'tx'}
    assert text['ITEM'] < text['Part 000'] < text['Part 001'] < text['Part 002']


def test_it_stops_under_the_rev_log_and_the_rest_goes_to_bom_sheets():
    res = _placed(166, continue_sheets=True)
    drawing = DrawingDocument.from_dict(res['document'])
    layout = layout_bom(drawing)
    first = layout['segments'][0]
    rev = revlog_rect(table_rows([]), y1=279.4 - 10.0)
    assert first['rows'] and first['ytop'] <= rev[1] - BOM_REV_ROOM + 1e-6
    assert res['result']['added_sheets'] and layout['overflow'] == []
    drawn = [k for seg in layout['segments'] for k in seg['rows']]
    assert len(drawn) == 166 and len(set(drawn)) == 166


def test_the_views_are_laid_out_clear_of_it():
    keep = parts_list_room(_components(9), draft=0)
    drawing = DrawingDocument.from_dict(_placed(9)['document'])
    assert keep == parts_list_rect(drawing, drawing.sheets[0])
    assert parts_list_room([]) is None
    extents = {'front': (0, 150, 0, 300), 'top': (0, 150, 0, 150), 'right': (0, 150, 0, 300),
               'trimetric': (0, 260, 0, 330)}
    rev = revlog_rect(table_rows([]))
    (s, _label), tri = auto_scales(extents, rev, keep=keep)
    scales = dict({n: s for n in ('front', 'top', 'right')}, trimetric=tri[0])
    plan = arrange(extents, scales, s, rev, keep=keep)
    assert plan['problems'] == []
    for x, y, w, h in plan['frames'].values():
        assert x + w <= keep[0] or y >= keep[3] or x >= keep[2] or y + h <= keep[1]
        assert x >= REGION[0] - 1e-6 and x + w <= REGION[2] + 1e-6
    # without the parts list the trimetric may use that corner
    free = arrange(extents, scales, s, rev)
    assert free['problems'] == []
