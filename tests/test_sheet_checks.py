"""ADR-190: the Checks tab names what does not fit, in the engineer's words, and never on a fresh, clean sheet."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _session(views):
    from drawing_editor.session import Session
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    doc = execute(DrawingDocument().to_dict(), 'add_sheet', {'size': 'B'})['document']
    sheet = doc['sheets'][0]['id']
    for ident, x, y, w, h in views:
        doc = execute(doc, 'place_view', {'sheet': sheet, 'id': ident, 'x': x, 'y': y, 'w': w, 'h': h,
                                          'label': ident[2:].upper(), 'kind': 'standard'})['document']
    return Session(doc)


def test_views_apart_are_no_problem():
    assert _session([('v_front', 40, 120, 60, 40), ('v_right', 130, 120, 60, 40)]).scene()['sheet_checks'] == []


def test_views_on_top_of_each_other_are_named_and_can_be_picked():
    got = _session([('v_front', 40, 120, 60, 40), ('v_right', 80, 130, 60, 40)]).scene()['sheet_checks']
    assert [c['text'] for c in got] == ['RIGHT is on top of FRONT']
    assert got[0]['id'] == 'v_right' and got[0]['kind'] == 'view'


def test_frames_that_only_just_meet_are_fine():
    assert _session([('v_front', 40, 120, 60, 40), ('v_right', 99, 120, 60, 40)]).scene()['sheet_checks'] == []


def test_a_view_on_the_title_block_or_over_the_border_is_named():
    texts = [c['text'] for c in _session([('v_front', 340, 20, 60, 40), ('v_top', 2, 120, 60, 40)]).scene()['sheet_checks']]
    assert 'FRONT is on the title block' in texts and 'TOP runs over the border' in texts


def test_a_click_on_a_check_finds_the_item():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, '..', 'SRDrawing', 'drawing_editor', 'static', 'editor.js'), encoding='utf-8') as f:
        js = f.read()
    assert 'function goTo(c)' in js and 'scene.sheet_checks' in js


def test_a_dimension_on_a_hidden_line_is_listed_and_one_on_a_visible_line_is_not():
    # ADR-206, Daniel 2026-12-22: "Dims must only be placed in views where the feature can clearly be seen"
    from sheet2d import anchors as A
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument, find_element
    from sheet2d.viewsheet import clear_view_geometry, register_view_geometry
    from drawing_editor.session import Session
    lines = [{'kind': 'poly', 'pts': [[0, 0], [80, 0], [80, 40], [0, 40]], 'closed': True, 'style': 'vis'},
             {'kind': 'poly', 'pts': [[30, 0], [30, 40]], 'style': 'hid'},
             {'kind': 'poly', 'pts': [[50, 0], [50, 40]], 'style': 'hid'}, {'kind': 'poly', 'pts': [[50, 0], [50, 40]], 'style': 'vis'},
             {'kind': 'circle', 'c': [20, 20], 'r': 5.0, 'style': 'hid'}, {'kind': 'circle', 'c': [65, 20], 'r': 5.0, 'style': 'vis'}]
    clear_view_geometry('hid:1')
    register_view_geometry('hid:1', {'name': 'top', 'extent': (0.0, 80.0, 0.0, 40.0), 'lines': lines})
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    for field, value in (('scale', '1:1'), ('units', 'mm')):
        doc = execute(doc, 'set_title', {'field': field, 'value': value})['document']
    doc = execute(doc, 'place_view', {'id': 'v_top', 'sheet': 's1', 'x': 100, 'y': 150, 'w': 80, 'h': 40, 'geom': 'hid:1'})['document']
    d = DrawingDocument.from_dict(doc)
    place = A.view_place(d, *find_element(d, 'v_top'))

    def at(u, v):
        x, y = A.to_sheet(place, u, v)
        return {'x': x, 'y': y}
    for ident, picks in (('edge', [at(0, 10), at(30, 10)]), ('both', [at(0, 10), at(50, 10)]),
                         ('round', [at(25, 20)]), ('seen', [at(70, 20)])):
        doc = execute(doc, 'smart_dimension', {'id': ident, 'picks': picks, 'at': at(40, 55)})['document']
    got = [c for c in Session(doc).scene()['sheet_checks'] if 'hidden line' in c['text']]
    assert [c['id'] for c in got] == ['edge', 'round']
    assert got[0]['text'] == 'Dimension 30 is on a hidden line: use a view that shows it'


def test_a_part_drawing_lists_text_that_names_what_goes_in_a_feature():
    """handbuilt-cad DRAWING-RULES 105, 106: a feature is named by its shape, never by the wire or part in it."""
    from drawing_editor.sheetchecks import naming_words
    from sheet2d.commands import execute
    assert naming_words('Slot for the relay coil wires, ground lug') == ['RELAY', 'COIL', 'WIRES', 'GROUND', 'LUG']
    assert naming_words('LONG SLOT, END A, positive stop, wireframe, neglect') == []
    ses = _session([('v_front', 40, 120, 60, 40)])
    sheet = ses.doc['sheets'][0]['id']
    ses.doc = execute(ses.doc, 'add_note', {'text': 'CHECK BY FITTING THE MATING PART'})['document']
    ses.doc = execute(ses.doc, 'place_dimension', {'sheet': sheet, 'id': 'd1', 'x1': 40, 'y1': 120, 'x2': 100, 'y2': 120,
                                                 'offset': -8, 'orient': 'h', 'value': '60'})['document']
    ses.doc = execute(ses.doc, 'set_dimension_text', {'sheet': sheet, 'id': 'd1', 'after': 'CABLE SLOT'})['document']
    texts = [c['text'] for c in ses.scene()['sheet_checks']]
    assert any(t.startswith('Note "CHECK BY FITTING') and 'says BY FITTING, MATING PART:' in t for t in texts)
    hit = [c for c in ses.scene()['sheet_checks'] if 'CABLE' in c['text']]
    assert len(hit) == 1 and hit[0]['id'] == 'd1' and hit[0]['text'].endswith('not by what goes in it')
    ses.doc['bom'] = [{'key': 'k1', 'item': 1, 'qty': 1, 'pn': 'P-1', 'desc': 'CABLE CLAMP'}]      # an assembly may name them
    assert not [c for c in ses.scene()['sheet_checks'] if 'says' in c['text']]


def test_the_naming_list_takes_a_projects_own_words(monkeypatch):
    """handbuilt-cad rule 105's local.toml names: naming_words_add adds, naming_words_ok allows (ADR-234)."""
    from drawing_editor.sheetchecks import NAMING_WORDS, naming_list, naming_words
    from sheet2d import settings
    from sheet2d.commands import execute
    assert naming_list({}) == list(NAMING_WORDS)
    own = {'drawing': {'naming_words_add': ['spool pin'], 'naming_words_ok': ['Strap']}}
    words = naming_list(own)
    assert naming_words('STRAP SLOT, SPOOL  PIN HOLE, CABLE', words) == ['SPOOL PIN', 'CABLE']
    ses = _session([('v_front', 40, 120, 60, 40)])
    ses.doc = execute(ses.doc, 'add_note', {'text': 'STRAP SLOT'})['document']
    assert [c for c in ses.scene()['sheet_checks'] if 'says STRAP' in c['text']]
    monkeypatch.setattr(settings, 'read_local', lambda *a: own)
    assert not [c for c in ses.scene()['sheet_checks'] if 'says' in c['text']]


def test_the_names_given_to_distances_are_read_too():
    from sheet2d.model import DrawingDocument
    from drawing_editor.sheetchecks import naming_checks
    doc = DrawingDocument.from_dict({'sheets': [{'id': 'dims', 'elements': [
        {'id': 'pd_front', 'type': 'part_dims', 'view': 'v', 'edits': [{'axis': 'u', 'at': 5.0, 'name': 'WIRE SLOT'}]}]}]})
    assert [t for _s, _e, t in naming_checks(doc) if 'says WIRE:' in t]


def test_balloons_that_touch_are_named_by_item_and_corners_that_meet_are_not():
    """ADR-238: their circles count, not the squares round them, and an id with spaces in it is no name for anything."""
    from sheet2d.commands import execute
    ses = _session([('v_front', 40, 120, 60, 40)])
    sheet = ses.doc['sheets'][0]['id']
    ses.doc = execute(ses.doc, 'load_bom_components', {'components': [
        {'component_name': n, 'description': n, 'part_number': n, 'qty': 1} for n in ('A 1', 'B 2')]})['document']
    keys = [row['key'] for row in ses.doc['bom']]

    def texts(dx, dy):
        for key, x, y in ((keys[0], 150, 200), (keys[1], 150 + dx, 200 + dy)):
            ses.doc = execute(ses.doc, 'place_balloon', {'sheet': sheet, 'id': 'ab-' + key + ' v1', 'bom_key': key, 'x': x, 'y': y,
                                                       'ax': 70, 'ay': 140, 'view': 'v_front'})['document']
        return [c['text'] for c in ses.scene()['sheet_checks'] if ' touches ' in c['text']]
    assert texts(8, 8) == []            # their squares meet, the circles are 11.3 apart
    assert texts(6, 6) == ['Balloon 2 touches balloon 1']


def _placed(ident, x, y, w, h, lines):
    from drawing_editor.session import Session
    from sheet2d.viewsheet import register_view_geometry
    ses = _session([(ident, x, y, w, h)])
    register_view_geometry('blk:' + ident, {'name': 'front', 'extent': (0.0, w, 0.0, h), 'lines': lines})
    view = ses.doc['sheets'][0]['elements'][0]
    view.update(geom='blk:' + ident, scale='1:1')
    ses.doc['properties'].update(scale='1:1', units='mm')      # so no SCALE line prints under it
    return Session(ses.doc)


def test_what_prints_on_the_title_block_stops_save_to_vault_and_an_empty_corner_does_not(tmp_path, monkeypatch):
    """ADR-289, handbuilt-cad DRAWING-RULES 13a: by the printed lines, not by the frame round them."""
    import pytest
    from drawing_editor.session import Session
    from drawing_editor.sheetchecks import on_blocks, overlap_stops
    from sheet2d.model import DrawingDocument
    found = lambda ses: [t for _s, _e, t in on_blocks(DrawingDocument.from_dict(ses.doc))]
    # the frame reaches into the title block (x 243.8 to 421.8, y 10 to 62), but the line runs over its empty corner
    clear = _placed('v_front', 220, 40, 60, 60, [{'kind': 'poly', 'pts': [[0, 30], [30, 60]], 'style': 'vis'}])
    assert found(clear) == []
    on = _placed('v_top', 220, 40, 60, 60, [{'kind': 'poly', 'pts': [[30, 0], [60, 10]], 'style': 'vis'}])
    assert found(on) == ['TOP is on the title block']
    monkeypatch.setenv('DRAWING_INITIALS', 'DG')
    ses = Session(on.doc, path=str(tmp_path / 'd.json'), work={'folder': str(tmp_path)})
    with pytest.raises(ValueError, match='TOP is on the title block. Move it clear'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert not ses.doc.get('revlog')        # a refused save writes no rev A
    scene = ses.scene()     # it still opens, says so in Checks and in the save window, and can be moved
    assert [c['text'] for c in scene['sheet_checks']].count('TOP is on the title block') == 1
    assert 'TOP is on the title block. Move it clear' in scene['vault']['blocked']
    ses.work['records'] = [{'id': 'r', 'name': 'PRT-0001 PLATE', 'part_number': 'PRT-0001', 'description': 'PLATE', 'material': 'Steel',
                            'is_root': True}]
    vault = ses.scene()['vault']
    assert vault['blocked'] == ['TOP is on the title block. Move it clear'] and not vault['fix_in_fusion']     # nothing to do in Fusion
    ses.work['records'][0]['description'] = ''
    assert ses.scene()['vault']['fix_in_fusion']
    assert overlap_stops([]) == []


def test_nothing_is_drawn_over_a_table_not_even_over_an_empty_cell():
    """ADR-336, handbuilt-cad DRAWING-RULES 13a: a table is solid; its own lines and words are not counted."""
    from drawing_editor.sheetchecks import on_blocks, overlap_stops
    from sheet2d.commands import execute
    from sheet2d.layoutcheck import bom_rect
    from sheet2d.model import DrawingDocument, layout_bom
    found = lambda doc: [t for _s, _e, t in on_blocks(DrawingDocument.from_dict(doc))]
    doc = _placed('v_top', 40, 120, 60, 60, [{'kind': 'poly', 'pts': [[0, 0], [60, 0], [60, 60]], 'style': 'vis'}]).doc
    sheet = doc['sheets'][0]['id']
    doc = execute(doc, 'load_bom_components', {'components': [{'component_name': 'A', 'part_number': 'A', 'qty': 1}]})['document']
    doc = execute(doc, 'place_bom', {'id': 'bom1', 'sheet': sheet, 'x1': 250, 'ytop': 200, 'max_height': 40})['document']
    x0, y0, x1, y1 = bom_rect(layout_bom(DrawingDocument.from_dict(doc))['segments'][0])
    assert found(doc) == []
    move = lambda x, y: execute(doc, 'move_view', {'id': 'v_top', 'x': x, 'y': y})['document']
    assert found(move(x1 - 60, y1 - 60)) == [] == found(move(x1 - 10, y0 - 20))       # a line along its edge; the view's empty corner over it
    on = found(move(x1 - 61, y0 - 30))                                              # one line down through the last, empty column
    assert on == ['TOP is on the BOM table'] and overlap_stops(on and [(None, None, on[0])]) == ['TOP is on the BOM table. Move it clear']
    note = execute(doc, 'place_text_note', {'sheet': sheet, 'id': 'n1', 'x': x1 - 12, 'y': (y0 + y1) / 2 + 1, 'paras': [{'runs': [{'t': 'SEE A'}]}]})['document']
    assert found(note) == ['Note SEE A is on the BOM table']


def test_a_leader_through_the_title_block_is_found_and_the_draft_band_is_not():
    from sheet2d.commands import execute
    from sheet2d.layoutcheck import printed_on_blocks
    from sheet2d.model import DrawingDocument
    ses = _session([('v_front', 40, 120, 60, 40)])
    doc = dict(ses.doc, draft=3)
    sheet = doc['sheets'][0]['id']
    band = execute(doc, 'place_view', {'sheet': sheet, 'id': 'v_band', 'x': 300, 'y': 64, 'w': 30, 'h': 20, 'label': 'BAND',
                                       'kind': 'standard'})['document']
    assert all((el or {}).get('id') != 'v_band' or names == [] for _s, el, _w, names in printed_on_blocks(DrawingDocument.from_dict(band)))
    note = execute(doc, 'add_note', {'text': 'BREAK EDGES'})['document']
    key = note['notes'][-1].get('key') or note['notes'][-1].get('id')
    flag = execute(note, 'place_note_flag', {'sheet': sheet, 'note_key': key, 'x': 330, 'y': 100, 'ax': 330, 'ay': 30})['document']
    assert [names for _s, el, _w, names in printed_on_blocks(DrawingDocument.from_dict(flag)) if el and el['type'] == 'note_flag'] == [['the title block']]


def test_a_balloon_line_over_the_bom_table_or_another_balloon_is_in_checks_and_follows_a_drag():
    """ADR-292, seen in work Fusion: a balloon dragged so that its line crosses the BOM table, and Checks said nothing."""
    from sheet2d.commands import execute
    from sheet2d.layoutcheck import bom_rect
    from sheet2d.model import DrawingDocument, layout_bom
    ses = _session([('v_front', 40, 120, 60, 40)])
    sheet = ses.doc['sheets'][0]['id']
    ses.doc = execute(ses.doc, 'load_bom_components', {'components': [
        {'component_name': n, 'description': n, 'part_number': n, 'qty': 1} for n in ('A 1', 'B 2')]})['document']
    for (ident, x, y, ax), row in zip((('b1', 30, 200, 60), ('b2', 90, 200, 90)), ses.doc['bom']):
        ses.doc = execute(ses.doc, 'place_balloon', {'sheet': sheet, 'id': ident, 'bom_key': row['key'], 'x': x, 'y': y,
                                                   'ax': ax, 'ay': 140, 'view': 'v_front'})['document']

    def said():
        return [c['text'] for c in ses.scene()['sheet_checks'] if 'line of balloon' in c['text']]
    assert said() == []
    ses.command('move_balloon', {'id': 'b1', 'x': 150, 'y': 200})
    assert said() == ['The line of balloon 2 runs over the line of balloon 1']
    ses.command('move_balloon', {'id': 'b1', 'x': 120, 'y': 260})
    assert said() == ['The line of balloon 1 runs over balloon 2']
    ses.doc = execute(ses.doc, 'place_bom', {'id': 'bom1', 'sheet': sheet, 'anchor': 'bottom_left'})['document']
    x0, y0, x1, y1 = bom_rect(layout_bom(DrawingDocument.from_dict(ses.doc))['segments'][0])
    ses.command('move_balloon', {'id': 'b1', 'x': (x0 + x1) / 2, 'y': y0 - 12 if y0 > 200 else y1 + 12, 'ax': (x0 + x1) / 2, 'ay': (y0 + y1) / 2})
    assert 'Balloon 1 is on the BOM table' in [c['text'] for c in ses.scene()['sheet_checks']] and not [t for t in said() if 'table' in t]
    ses.command('undo', {})
    assert said() == ['The line of balloon 1 runs over balloon 2']


@pytest.mark.parametrize('inside, says', [(1.4, False), (0.2, False), (-0.6, True)])
def test_a_notes_list_is_over_the_border_only_when_its_letters_are(inside, says):
    """Work Fusion, 2026-12-26: the last line ended 1.4 mm inside, and Checks said the list runs over the border."""
    from drawing_editor.agent import _notes_box
    from sheet2d.layoutcheck import printed_on_blocks
    from sheet2d.model import DrawingDocument
    ses = _session([])
    for text in ('FIRST NOTE.', 'A SECOND NOTE.'):
        ses.command('add_note', {'text': text})
    doc = DrawingDocument.from_dict(ses.doc)
    el = next(e for e in ses.doc['sheets'][0]['elements'] if e['type'] == 'notes')
    el['x'], el['y'] = 40.0, el['y'] - _notes_box(doc, el, doc.sheets[0])[1] + 10.0 + inside
    assert any('border' in c['text'] for c in ses.scene()['sheet_checks']) is says
    assert bool(printed_on_blocks(DrawingDocument.from_dict(ses.doc))) is says        # what stops Save to vault
