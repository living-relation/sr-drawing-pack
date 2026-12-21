"""First generation: a BOM that does not fit stops above the views and goes on to added sheets (ADR-085)."""
from sheet2d.commands import execute
from sheet2d.model import layout_bom, DrawingDocument


def _components(n):
    return [{'description': 'Part %03d' % i, 'part_number': '', 'qty': 1} for i in range(n)]


def _doc_with_front_view():
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    return execute(doc, 'place_view', {'id': 'v_front', 'sheet': 's1', 'x': 24.0, 'y': 120.0, 'w': 100.0,
                                       'h': 60.0, 'label': 'FRONT'})['document']


def test_every_row_is_drawn_on_added_sheets():
    res = execute(_doc_with_front_view(), 'bom_from_components',
                  {'sheet': 's1', 'components': _components(166), 'anchor': 'bottom_left', 'continue_sheets': True})
    doc, out = res['document'], res['result']
    assert out['overflow'] == []
    assert out['added_sheets'] and len(doc['sheets']) == 1 + len(out['added_sheets'])
    layout = layout_bom(DrawingDocument.from_dict(doc))
    drawn = [k for seg in layout['segments'] for k in seg['rows']]
    assert len(drawn) == 166 and len(set(drawn)) == 166


def test_sheet_one_table_stops_below_the_view_above_it():
    res = execute(_doc_with_front_view(), 'bom_from_components',
                  {'sheet': 's1', 'components': _components(166), 'anchor': 'bottom_left', 'continue_sheets': True})
    layout = layout_bom(DrawingDocument.from_dict(res['document']))
    first = layout['segments'][0]
    assert first['sheet'] == 's1' and first['rows']
    assert first['ytop'] <= 120.0 - 4.0 + 1e-6


def test_a_short_bom_adds_no_sheet():
    res = execute(_doc_with_front_view(), 'bom_from_components',
                  {'sheet': 's1', 'components': _components(5), 'anchor': 'bottom_left', 'continue_sheets': True})
    assert res['result']['added_sheets'] == [] and len(res['document']['sheets']) == 1


def test_without_continue_sheets_nothing_changes():
    res = execute(_doc_with_front_view(), 'bom_from_components',
                  {'sheet': 's1', 'components': _components(166), 'anchor': 'bottom_left'})
    assert len(res['document']['sheets']) == 1 and 'added_sheets' not in res['result']


def test_added_sheet_left_column_stays_above_the_strip():
    from sheet2d.formats import CONTINUATION_H
    from sheet2d.model import FRAME_MARGIN
    res = execute(_doc_with_front_view(), 'bom_from_components',
                  {'sheet': 's1', 'components': _components(166), 'anchor': 'bottom_left', 'continue_sheets': True})
    layout = layout_bom(DrawingDocument.from_dict(res['document']))
    for seg in layout['segments']:
        if seg['sheet'] != 's1' and seg['anchor'] == 'free' and seg['rows']:
            assert seg['bottom'] >= FRAME_MARGIN + CONTINUATION_H - 1e-6


def test_added_sheet_columns_do_not_overlap_each_other_or_the_title_area():
    from sheet2d.canvas import BOM_COLS
    from sheet2d.formats import CONTINUATION_H
    from sheet2d.model import FRAME_MARGIN
    res = execute(_doc_with_front_view(), 'bom_from_components',
                  {'sheet': 's1', 'components': _components(166), 'anchor': 'bottom_left', 'continue_sheets': True})
    layout = layout_bom(DrawingDocument.from_dict(res['document']))
    by_sheet = {}
    for seg in layout['segments']:
        if seg['sheet'] != 's1':
            assert seg['bottom'] >= FRAME_MARGIN + CONTINUATION_H - 1e-6
            by_sheet.setdefault(seg['sheet'], []).append(seg)
    for segs in by_sheet.values():
        assert len(segs) == 2
        left, right = sorted(segs, key=lambda s: s['x1'])
        assert left['x1'] <= right['x1'] - sum(BOM_COLS) + 1e-6
