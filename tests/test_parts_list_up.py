"""An assembly's BOM is a parts list on top of the title block: header on top, item 1 under it, as high as 25 mm under
the rev log, and the views keep clear of it (ADR-221, ADR-346, handbuilt-cad DRAWING-RULES 102a)."""
import json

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


def _texts(sheet):
    return {i[3]: i[2] for i in sheet.items if i[0] == 'tx'}


def test_the_header_is_on_top_and_item_1_right_under_it():
    doc = _placed(4)['document']
    piece = piece_geometry(doc, 's1')[0]
    assert piece['anchor'] == 'above_title' and piece['header']['y1'] == piece['y1']
    rows = piece['rows']
    assert [r['item'] for r in rows] == [1, 2, 3, 4]
    assert abs(rows[0]['y1'] - piece['header']['y0']) < 1e-6
    assert all(abs(a['y0'] - b['y1']) < 1e-6 for a, b in zip(rows, rows[1:]))      # later items below
    assert abs(rows[-1]['y0'] - piece['y0']) < 1e-6
    assert abs(piece['x1'] - piece['x0'] - sum(BOM_COLS)) < 1e-6   # the full columns, right edge on the frame


def test_a_long_list_reads_down_on_every_sheet_and_says_where_it_goes_on():
    drawing = DrawingDocument.from_dict(_placed(166, continue_sheets=True)['document'])
    segments, sheets = layout_bom(drawing)['segments'], render_sheets(drawing)
    first, said = segments[0], _texts(sheets[0])
    names = [t for t in said if t.startswith('Part ')]
    assert said['ITEM'] > said[names[0]] and names == sorted(names) == sorted(names, key=lambda t: -said[t])
    assert first['bottom'] < said['BOM CONTINUED ON SHEET 2'] < said[names[-1]]                # under the last row, above the title block
    assert 'Part %03d' % len(names) in _texts(sheets[1])            # the next item opens the next sheet
    for number, (sheet, own) in enumerate(zip(drawing.sheets, sheets), 1):
        notes = [t for t in _texts(own) if t.startswith('BOM CONTINUED')]
        assert notes == (['BOM CONTINUED ON SHEET %d' % (number + 1)] if number < len(sheets) else [])
    assert 'BOM CONTINUED ON SHEET 2' not in _texts(render_sheets(DrawingDocument.from_dict(_placed(3)['document']))[0])


def test_a_saved_drawing_keeps_its_order_until_a_rebuild(tmp_path):
    """ADR-346, ADR-330: a file of an earlier version says nothing about the order, and its list read upward."""
    from sheet2d.commands import take_new_words
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    from sheet2d.savedwords import ORDER, older
    path = str(tmp_path / 'a.srdrawing')

    def rows(doc):
        return [round(r['y0'], 3) for r in piece_geometry(doc, 's1')[0]['rows']]
    new = _placed(166, continue_sheets=True)['document']
    write_drawing_file(path, new)
    assert 'words' not in read_drawing_file(path)['document']
    with open(path, encoding='utf-8') as handle:
        data = json.load(handle)
    assert data['words'].pop(ORDER) == ['down']
    for words in (data['words'], None):             # the version before this one, and one that kept no words yet
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(dict(data, words=words), handle)
        old = read_drawing_file(path)['document']
        assert rows(old) == sorted(rows(old)) and older(old)
        said = _texts(render_sheets(DrawingDocument.from_dict(old))[0])
        assert said['ITEM'] < said['Part 000'] < said['Part 001'] and not [t for t in said if 'CONTINUED ON' in t]
        write_drawing_file(path, old)               # saved again and opened again: the same
        assert rows(read_drawing_file(path)['document']) == rows(old)
        drawing = DrawingDocument.from_dict(old)
        take_new_words(drawing)
        assert rows(drawing.to_dict()) == rows(new) == sorted(rows(new), reverse=True)


def test_a_full_last_sheet_gets_another_one_when_the_list_takes_more_room():
    from sheet2d.commands import _continue_bom_sheets, take_new_words
    from sheet2d.savedwords import ORDER
    drawing = DrawingDocument.from_dict(dict(_placed(150)['document'], words={ORDER: ['down', 'up', True]}))
    _continue_bom_sheets(drawing)
    assert len(drawing.sheets) == 2
    take_new_words(drawing)
    assert len(drawing.sheets) == 3 and layout_bom(drawing)['overflow'] == []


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


def _three_views(tag, wide, high, deep):
    from sheet2d.commands import execute
    from sheet2d.viewsheet import register_view_geometry
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    for name, w, h in (('front', wide, high), ('top', wide, deep), ('right', deep, high)):
        key = register_view_geometry('fit-%s:%s' % (tag, name), {'name': name, 'extent': (0.0, float(w), 0.0, float(h)), 'lines': []})
        doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_' + name, 'x': 30, 'y': 80, 'w': w, 'h': h, 'geom': key})['document']
    return execute(doc, 'set_sheet_scale', {'sheet': 's1', 'scale': '1:1'})['document']


def _frames(doc):
    return {e['id']: (e['x'], e['y'], e['x'] + e['w'], e['y'] + e['h']) for e in doc['sheets'][0]['elements'] if e['type'] == 'view'}


def _scale(doc):
    from sheet2d.model import DrawingDocument, sheet_scale
    drawing = DrawingDocument.from_dict(doc)
    return sheet_scale(drawing, drawing.sheets[0])


def test_a_new_sheet_size_lays_the_views_out_again():
    """ADR-222: the views take the new room; a smaller sheet steps the scale down only when they no longer fit."""
    from sheet2d.commands import execute
    doc = _three_views('a', 150, 60, 80)
    out = execute(doc, 'set_sheet_size', {'size': 'C'})
    assert out['result']['problems'] == [] and _scale(out['document']) == '1:1'
    top = _frames(out['document'])['v_top']
    assert top[3] > 279.4 - 16                      # uses the height a size B sheet does not have
    assert all(f[2] <= 558.8 - 16 and f[3] <= 431.8 - 16 for f in _frames(out['document']).values())
    small = execute(doc, 'set_sheet_size', {'size': 'A'})
    assert small['result']['problems'] == [] and _scale(small['document']) == '1:1.5'
    assert all(f[2] <= 279.4 - 16 and f[3] <= 215.9 - 16 for f in _frames(small['document']).values())
    same = execute(doc, 'set_sheet_size', {'size': 'B'})['document']        # no change of size: nothing moves
    assert _frames(same) == _frames(doc)


def test_a_new_sheet_size_carries_what_the_layout_does_not_place():
    """ADR-228: added views, notes and free tables keep their distance from the nearest corner of the sheet; a view
    linked to a view that moved goes with it; nothing is left outside the border."""
    from sheet2d.commands import execute
    from sheet2d.viewsheet import register_view_geometry
    doc = _three_views('c', 150, 60, 80)
    key = register_view_geometry('fit-c:left', {'name': 'left', 'extent': (0.0, 80.0, 0.0, 60.0), 'lines': []})
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_added', 'x': 330, 'y': 200, 'w': 80, 'h': 60, 'geom': key})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_child', 'x': 200, 'y': 80, 'w': 80, 'h': 60, 'geom': key,
                                      'link': {'parent': 'v_front', 'side': 'right', 'linked': True}})['document']
    doc = execute(doc, 'place_text_note', {'sheet': 's1', 'id': 'n_top', 'x': 380, 'y': 262, 'text': 'TOP RIGHT'})['document']
    doc = execute(doc, 'place_text_note', {'sheet': 's1', 'id': 'n_low', 'x': 20, 'y': 75, 'text': 'LOW LEFT'})['document']
    doc = execute(doc, 'place_notes', {'sheet': 's1', 'id': 'notes', 'x': 16, 'y': 60})['document']

    def spots(d):
        return {e['id']: (e['x'], e['y']) for e in d['sheets'][0]['elements'] if 'x' in e}
    was = spots(doc)
    out = execute(doc, 'set_sheet_size', {'size': 'C'})
    now = spots(out['document'])
    dw, dh = 558.8 - 431.8, 431.8 - 279.4
    assert now['v_added'] == (round(330 + dw, 4), round(200 + dh, 4))                      # top right corner
    assert now['n_top'] == (round(380 + dw, 4), round(262 + dh, 4))
    assert now['n_low'] == was['n_low'] and now['notes'] == was['notes']                   # bottom left corner
    front = (now['v_front'][0] - was['v_front'][0], now['v_front'][1] - was['v_front'][1])
    assert (round(now['v_child'][0] - was['v_child'][0], 3), round(now['v_child'][1] - was['v_child'][1], 3)) == (
        round(front[0], 3), round(front[1], 3))                                           # goes with its parent
    assert {'v_added', 'n_top'} <= set(out['result']['moved'])
    small = execute(out['document'], 'set_sheet_size', {'size': 'A'})['document']
    frames = _frames(small)
    assert frames['v_added'][2] <= 279.4 - 10 + 1e-6 and frames['v_added'][3] <= 215.9 - 10 + 1e-6
    assert all(x >= 10 - 1e-6 and y >= 10 - 1e-6 for x, y in spots(small).values())
    same = execute(doc, 'set_sheet_size', {'size': 'B'})
    assert spots(same['document']) == was and same['result']['moved'] == []


def test_a_lone_view_too_large_for_the_new_sheet_steps_down_and_is_centred():
    """ADR-231: an exploded view's sheet has no front, top and right views to lay out; its view takes the largest
    standard scale that fits above the title block and sits in the middle of that room."""
    from drawing_editor import links
    from sheet2d.commands import execute
    from sheet2d.viewsheet import register_view_geometry
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    key = register_view_geometry('fit-lone:x', {'name': 'exploded', 'extent': (0.0, 300.0, 0.0, 150.0), 'lines': []})
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_x', 'x': 60, 'y': 90, 'w': 300, 'h': 150, 'geom': key})['document']
    doc = execute(doc, 'set_sheet_scale', {'sheet': 's1', 'scale': '1:1'})['document']
    same, ids = links.fit_lone_views(links.ensure_links(doc))
    assert _scale(same) == '1:1' and _frames(same)['v_x'][2] - _frames(same)['v_x'][0] == 300    # fits size B: scale kept
    small = execute(links.ensure_links(doc), 'set_sheet_size', {'size': 'A'})['document']
    small, ids = links.fit_lone_views(small)
    x0, y0, x1, y1 = _frames(small)['v_x']
    assert ids == ['v_x'] and _scale(small) == '1:1.5'
    assert (round(x1 - x0, 3), round(y1 - y0, 3)) == (200.0, 100.0)
    assert x0 >= 16 and x1 <= 279.4 - 16 and y0 >= 75 and y1 <= 215.9 - 16
    assert abs((x0 + x1) / 2 - 279.4 / 2) < 0.01


def test_a_cut_list_taller_than_the_bom_moves_the_views_off_it():
    """Ninth look in work Fusion, 2026-12-24: marked as welded, the right view ran into the cut list (ADR-283)."""
    from sheet2d.commands import execute
    from sheet2d.viewsheet import register_view_geometry
    names = ['TUBE %d' % i for i in range(8)]
    rows = [{'component_name': n, 'description': n, 'material': 'Steel, A500 Grade B', 'qty': 1} for n in names]
    cuts = {n: {'length': 100.0 + i, 'angles': [0.0, 45.0], 'shape': 'square_tube', 'dims': [38.1, 38.1, 3.048]} for i, n in enumerate(names)}
    doc = _three_views('w', 150, 60, 60)
    key = register_view_geometry('fit-w:trimetric', {'name': 'trimetric', 'extent': (0.0, 60.0, 0.0, 50.0), 'lines': []})
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v_trimetric', 'x': 300, 'y': 180, 'w': 60, 'h': 50, 'geom': key})['document']
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows, 'anchor': 'above_title'})['document']
    doc = execute(doc, 'set_sheet_scale', {'sheet': 's1', 'scale': '1:1'})['document']

    def table(d):
        d = DrawingDocument.from_dict(d)
        return parts_list_rect(d, d.sheets[0])

    def hits(d):
        r = table(d)
        return [n for n, f in _frames(d).items() if f[0] < r[2] and r[0] < f[2] and f[1] < r[3] and r[1] < f[3]]
    right = next(e for e in doc['sheets'][0]['elements'] if e['id'] == 'v_right')
    right.update(x=table(doc)[0] + 5.0, y=table(doc)[3] + 1.0)
    assert hits(doc) == []
    out = execute(doc, 'weldment', {'on': True, 'cuts': cuts})['document']
    assert table(out)[3] > table(doc)[3] + 1.0 and hits(out) == []
    right.update(x=table(out)[0] - 65.0)            # clear of the taller list too: the engineer's places stay
    kept = _frames(execute(doc, 'weldment', {'on': True, 'cuts': cuts})['document'])
    assert hits(doc) == [] and kept == _frames(doc)


def test_the_trimetric_keeps_its_room_beside_a_tall_table():
    """Eleventh look in work Fusion, 2026-12-24: moved off a cut list, the trimetric touched the right view (ADR-283)."""
    from sheet2d.viewsheet import BESIDE
    rev = revlog_rect(table_rows([]))
    beside = 0
    for front in range(60, 200, 20):
        for deep in (30, 60, 90):
            for tri in (60, 80, 100, 120):
                for top in (None, 80.0, 120.0, 150.0):
                    extents = {'front': (0, front, 0, 80), 'top': (0, front, 0, deep), 'right': (0, deep, 0, 80), 'trimetric': (0, tri, 0, tri * .8)}
                    keep = None if top is None else (239.8, 62.0, 421.8, top)
                    plan = arrange(extents, dict.fromkeys(extents, 1.0), 1.0, rev, keep=keep)
                    if plan['problems']:
                        continue
                    r, t = plan['frames']['right'], plan['frames']['trimetric']
                    aside = t[0] - (r[0] + r[2])
                    above = t[1] - (r[1] + r[3])
                    assert aside >= BESIDE - .02 or above >= BESIDE - .02, (front, deep, tri, top, aside, above)
                    beside += aside >= BESIDE - .02
    assert beside > 20
