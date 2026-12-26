"""ADR-201: a new assembly drawing gets its exploded view by itself, with a balloon on every BOM item."""
import threading

import pytest

from sheet2d.commands import execute
from sheet2d.model import DrawingDocument, item_of
from test_background_views import _wait
from test_exploded_views import _boxes_step, _variant
from test_part_balloons import _session


@pytest.fixture(scope='module')
def boxes(tmp_path_factory):
    return _boxes_step(str(tmp_path_factory.mktemp('fe') / 'boxes.step'))


def _new(boxes, tmp_path, monkeypatch):
    from drawing_editor.first_explode import WANTED
    ses = _session(boxes, tmp_path, monkeypatch)
    ses.doc['properties'][WANTED] = True
    ses.explode.start(wait=True)
    return ses


def _plan(ses, *variants):
    return ses.command('explode_plan', {'plan': {'version': 1, 'model': 'k', 'parts': 3, 'variants': list(variants)}})


def _balloons(ses):
    doc = DrawingDocument.from_dict(ses.doc)
    return sorted(item_of(doc, el['bom_key']) for el in doc.sheets[-1]['elements'] if el['type'] == 'balloon')


def test_it_comes_on_its_own_sheet_as_one_undo_step(boxes, tmp_path, monkeypatch):
    ses = _new(boxes, tmp_path, monkeypatch)
    got = _plan(ses, _variant(), dict(_variant(), id='parts'))
    assert got['added'] == 'Sheet 2' and len(ses.doc['sheets']) == 2
    view = next(el for el in ses.doc['sheets'][1]['elements'] if el['type'] == 'view')
    assert view['label'] == 'Exploded view' and view['explode']['variant'] == 'parts' and 'first' not in view
    assert _balloons(ses) == [1, 2, 3] and ses.scene()['sheet_checks'] == []
    assert all(el['link'] for el in ses.doc['sheets'][1]['elements'] if el['type'] == 'balloon')
    ses.command('undo')
    assert len(ses.doc['sheets']) == 1
    ses.command('redo')
    assert _balloons(ses) == [1, 2, 3] and _plan(ses, _variant()).get('added') is None         # never a second one


def test_the_assembled_view_loses_the_balloons_the_exploded_view_has(boxes, tmp_path, monkeypatch):
    # Daniel 2026-12-22 (ADR-218): no item balloons on the first 3D view unless there is no other place for them
    ses = _new(boxes, tmp_path, monkeypatch)
    keys = [row['key'] for row in ses.doc['bom']]
    first = ses.doc['sheets'][0]['elements']
    first += [{'id': 'b%d' % i, 'type': 'balloon', 'bom_key': key, 'view': 'v_trimetric', 'auto': True,
               'x': 60 + 20 * i, 'y': 200, 'ax': 60 + 20 * i, 'ay': 180} for i, key in enumerate(keys)]
    first.append({'id': 'own', 'type': 'balloon', 'bom_key': keys[0], 'view': 'v_trimetric', 'x': 40, 'y': 150, 'ax': 45, 'ay': 140})
    _plan(ses, _variant(), dict(_variant(), id='parts'))
    assert _balloons(ses) == [1, 2, 3]                  # on the exploded view
    assert [el['id'] for el in ses.doc['sheets'][0]['elements'] if el['type'] == 'balloon'] == ['own']
    ses.command('undo')                                 # one step with the exploded view
    assert len([el for el in ses.doc['sheets'][0]['elements'] if el['type'] == 'balloon']) == len(keys) + 1


def test_a_view_that_prints_out_of_date_is_said_and_stops_save_to_vault(boxes, tmp_path, monkeypatch):
    # ADR-114: an assembly went to the test vault with a blank second sheet, and nothing said so
    ses = _new(boxes, tmp_path, monkeypatch)
    _plan(ses, _variant(), dict(_variant(), id='parts'))
    assert ses.scene()['sheet_checks'] == []
    view = next(el for el in ses.doc['sheets'][1]['elements'] if el['type'] == 'view')
    was, view['explode'] = view['explode'], dict(view['explode'], step='an older model', paths={})
    line = 'Exploded view (sheet 2) prints "Out of date", not the model'
    first = ses.scene()['sheet_checks'][0]
    assert (first['text'], first['id'], first['rebuild']) == (line, view['id'], True)
    ses.work = {'records': [], 'part_number': 'ASY-0001'}
    monkeypatch.setattr(ses, '_save_client', lambda a: None)
    monkeypatch.setattr(ses, '_not_checked_out', lambda client, item: None)
    monkeypatch.setattr(ses, 'model_checks', lambda: [])
    monkeypatch.setattr(ses, 'model_unknown', lambda: False)
    with pytest.raises(ValueError, match='Not saved to the vault: Exploded view .sheet 2. prints "Out of date"'):
        ses._save_to_vault({})
    view['explode'] = was
    assert 'rebuild' not in str(ses.scene()['sheet_checks'])


def test_a_part_file_with_a_new_name_leaves_the_exploded_view_as_it_is(boxes, tmp_path, monkeypatch):
    # ADR-123: renaming one linked file blanked the exploded view of an assembly in the test vault
    from sheet2d.drawingfile import model_fingerprint, step_fingerprint
    from sheet2d.render import out_of_date
    ses = _new(boxes, tmp_path, monkeypatch)
    ses.source = {'step_name': 'boxes.step', 'step_sha256': step_fingerprint(boxes), 'model_sha256': model_fingerprint(boxes)}
    _plan(ses, _variant(), dict(_variant(), id='parts'))

    def views():
        doc = DrawingDocument.from_dict(ses.doc)
        return doc, [el for el in doc.sheets[1]['elements'] if el['type'] == 'view']
    view = next(el for el in ses.doc['sheets'][1]['elements'] if el['type'] == 'view')
    view['explode'].update(edited={'0': ses.explode.copy['names'][0]})
    ses.command('place_text_note', {'text': 'KEEP', 'x': 40, 'y': 60})
    old = ses.explode.copy['names'][0]
    with open(boxes, encoding='utf-8') as handle:
        text = handle.read()
    renamed = tmp_path / 'renamed.step'
    renamed.write_text(text.replace("'%s'" % old, "'Motor new'"), encoding='utf-8')
    ses.step = str(renamed)
    ses._follow_model()
    assert not ses.model_changed()
    ses.explode.start(wait=True)
    doc, (el,) = views()
    assert el['explode']['step'] == step_fingerprint(str(renamed)) and not out_of_date(doc, el) and ses.views.linked_due(doc) == []
    assert ses.scene()['explode']['stale'] == [] and 'rebuild' not in str(ses.scene()['sheet_checks'])
    # the engineer's edits follow the part under its new name, for the next change of the model
    _plan(ses, _variant(), dict(_variant(), id='parts'))
    assert views()[1][0]['explode']['edited'] == {'0': 'Motor new'}
    for step in ('undo', 'redo'):
        ses.command(step)
        doc, (el,) = views()
        assert not out_of_date(doc, el) and ses.views.linked_due(doc) == [], step


def test_a_sub_assembly_view_finds_its_plan_again_under_another_id(boxes, tmp_path, monkeypatch):
    ses = _new(boxes, tmp_path, monkeypatch)
    one, two = dict(_variant(), id='g:a', label='Exploded: Motor', partIds=['p0', 'p1']), dict(_variant(), id='g:b', label='Exploded: Rail', partIds=['p2'])
    _plan(ses, _variant(), one, two)
    old = dict(ses.explode._explode('g:a'), variant='g:gone')
    assert ses.explode._again(old)['variant'] == 'g:a'                                  # by its name
    assert ses.explode._again(dict(old, label='Exploded: Motor new'))['variant'] == 'g:a'  # by its parts
    assert ses.explode._again(dict(old, variant='parts'))['variant'] == 'all'
    with pytest.raises(ValueError):
        ses.explode._again(dict(old, label='Exploded: Pump', shown=[7, 8]))


def test_one_part_or_an_older_drawing_gets_none(boxes, tmp_path, monkeypatch):
    ses = _new(boxes, tmp_path, monkeypatch)
    assert 'added' not in _plan(ses, dict(_variant(), paths=[['p0', []]])) and len(ses.doc['sheets']) == 1
    ses = _session(boxes, tmp_path, monkeypatch)
    ses.explode.start(wait=True)
    assert 'added' not in _plan(ses, _variant()) and len(ses.doc['sheets']) == 1


def test_a_plan_that_failed_is_said_and_nothing_waits_for_it(boxes, tmp_path, monkeypatch):
    from drawing_editor import first_explode
    ses = _new(boxes, tmp_path, monkeypatch)
    assert first_explode.waiting(ses) == ['the exploded view']
    ses.command('explode_plan', {'error': 'out of memory'})
    assert first_explode.waiting(ses) == [] and ses.scene()['explode']['error']


def _shown(ses):
    """[(sheet index, caption, BOM items on its balloons)] of every exploded view, in sheet order."""
    from sheet2d.model import item_of
    doc = DrawingDocument.from_dict(ses.doc)
    return [(i, el['label'], sorted(int(item_of(doc, b['bom_key'])) for b in sheet['elements']
                                    if b['type'] == 'balloon' and b.get('view') == el['id']))
            for i, sheet in enumerate(ses.doc['sheets']) for el in sheet['elements']
            if el['type'] == 'view' and el.get('kind') == 'exploded']


def test_a_big_machine_gets_as_many_views_as_it_takes_for_a_balloon_on_every_item(boxes, tmp_path, monkeypatch):
    # ADR-205: too many items for one view are split over neighbouring stretches, never left without a balloon
    from drawing_editor import first_explode
    ses = _new(boxes, tmp_path, monkeypatch)
    monkeypatch.setattr(first_explode, 'MOST', 2)
    _plan(ses, _variant(), dict(_variant(), id='parts'))
    got = _shown(ses)
    assert sorted(i for _n, _label, items in got for i in items) == [1, 2, 3]
    assert [label for _n, label, _items in got] == ['Exploded view, 1 of 2', 'Exploded view, 2 of 2']
    assert len({n for n, _label, _items in got}) == 2 and ses.scene()['sheet_checks'] == []
    ses.command('undo')
    assert len(ses.doc['sheets']) == 1                  # all of them are one step


def test_of_two_views_on_one_sheet_the_box_prints_the_first_ones_scale_and_the_other_its_own(boxes, tmp_path, monkeypatch):
    from drawing_editor import first_explode, links
    from sheet2d.annotate import view_caption
    from sheet2d.model import find_element, sheet_scale
    ses = _new(boxes, tmp_path, monkeypatch)
    keys = [row['key'] for row in ses.doc['bom']]
    monkeypatch.setattr(first_explode, '_views', lambda _ses: [
        {'variant': 'all', 'items': keys[2:], 'hide': [0, 1], 'label': 'PIN', 'half': 0},
        {'variant': 'all', 'items': keys[:2], 'hide': [], 'label': 'MACHINE', 'half': 1, 'joins': True}])
    _plan(ses, _variant())
    doc = DrawingDocument.from_dict(ses.doc)
    small, big = [el for el in ses.doc['sheets'][1]['elements'] if el['type'] == 'view']
    drawn, box = links.shown_scales(ses.doc), sheet_scale(doc, doc.sheets[1])
    said = [any('SCALE' in t for t in view_caption(find_element(doc, v['id'])[1], box)) for v in (small, big)]
    assert drawn[small['id']] == box != drawn[big['id']] and said == [False, True]          # ADR-332
    assert [i for _n, _label, items in _shown(ses) for i in items] == [3, 1, 2] and ses.scene()['sheet_checks'] == []


def test_a_subassembly_gets_its_own_view_and_two_small_ones_share_a_sheet():
    from drawing_editor import first_explode
    views = [{'id': n, 'items': [1] * size, 'hide': [], 'half': None} for n, size in (('a', 5), ('big', 30), ('b', 5), ('c', 5))]
    got = first_explode._halves(views)
    assert [(v['id'], v['half']) for v in got] == [('a', 0), ('b', 1), ('big', None), ('c', None)]


def test_items_no_view_shows_get_one_of_their_own_with_one_piece_each():
    from drawing_editor import first_explode
    plan = {'variants': [{'id': 'all', 'paths': [['p%d' % i, []] for i in range(6)]},
                         {'id': 'g:1', 'label': 'Gearbox:1', 'paths': [['p%d' % i, []] for i in (2, 3, 4)]}]}
    boxes = [((0, 0, 0), (10, 10, 10))] * 5 + [((0, 0, 0), (9, 9, 9))]
    got = first_explode._rest(plan, {'k3': 3, 'k5': 5}, boxes)
    assert [(v['variant'], v['items'], v['hide'], v['half'], v['row'], v['rest']) for v in got] == [
        ('g:1', ['k3'], [0, 1, 2, 4, 5], None, 1, 1), ('all', ['k5'], [0, 1, 2, 3, 4], None, 0, 1)]
    assert 'gearbox' in got[0]['label'].lower() and got[0]['label'].endswith('other parts')
    got = first_explode._rest(plan, {'k2': 2, 'k3': 3}, boxes[:3] + [((0, 0, 0), (0.1, 0.1, 0.1))] + boxes[4:])
    assert [v['items'] for v in got] == [['k2'], ['k3']]        # a speck beside a big part is on its own


def test_a_caption_moves_below_the_balloons_that_would_sit_on_it():
    from sheet2d.layoutcheck import caption_box
    from sheet2d.commands import execute
    doc = execute(DrawingDocument().to_dict(), 'add_sheet', {'size': 'B'})['document']
    doc = execute(doc, 'place_view', {'sheet': doc['sheets'][0]['id'], 'id': 'v', 'x': 100, 'y': 120, 'w': 60, 'h': 40,
                                      'label': 'EXPLODED: A LONG NAME', 'kind': 'exploded'})['document']
    before = caption_box(*_view_v(doc))
    doc['sheets'][0]['elements'][0]['caption_drop'] = 20.0
    after = caption_box(*_view_v(doc))
    assert [round(b - a, 3) for a, b in zip(before, after)] == [0, -20, 0, -20]


def _view_v(doc):
    from sheet2d.model import find_element
    drawing = DrawingDocument.from_dict(doc)
    return (drawing,) + tuple(find_element(drawing, 'v'))


def test_lines_from_the_background_bring_the_balloons_also_after_an_undo(boxes, tmp_path, monkeypatch):
    ses, lock = _new(boxes, tmp_path, monkeypatch), threading.Lock()
    with lock:
        ses.views.start(lock)
    try:
        with lock:
            _plan(ses, _variant())
            ses.command('place_text_note', {'text': 'MEANWHILE', 'x': 60, 'y': 60})
        _wait(ses, lock)
        assert _balloons(ses) == [1, 2, 3]
        with lock:
            ses.command('undo')                                 # to before the lines came in: the same balloons
        assert _balloons(ses) == [1, 2, 3] and not ses.views.busy()
    finally:
        ses.views.stop()


def test_a_rev_marker_never_sits_in_an_empty_bom_cell():
    from sheet2d.revmarks import _Grid
    from sheet2d.sample import build_sample
    doc = DrawingDocument.from_dict(build_sample() if isinstance(build_sample(), dict) else build_sample().to_dict())
    from sheet2d.render import render_sheets
    x0, y0, x1, y1 = render_sheets(doc)[0].tables[0]
    grid = _Grid(doc, doc.sheets[0])
    assert not any(grid.free((x, y, x + 0.5, y + 0.5)) for x in range(int(x0) + 1, int(x1) - 1, 3)
                   for y in range(int(y0) + 1, int(y1) - 1, 2))


def test_an_edge_right_below_a_nearer_edge_is_not_drawn_across_the_face(tmp_path):
    """handbuilt-cad 0084: a board edge that lines up with a lid's slot must not show on the lid beside the slot."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from sheet2d.engines import get_engine
    lid = BRepAlgoAPI_Cut(BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 20), 100, 100, 5).Shape(),
                          BRepPrimAPI_MakeBox(gp_Pnt(30, 45, 19), 40, 10, 7).Shape()).Shape()
    path = str(tmp_path / 'lid.step')
    tp.write_step(path, [(lid, 'Lid'), (BRepPrimAPI_MakeBox(gp_Pnt(10, 45, 0), 80, 30, 5).Shape(), 'Board')])
    lines = get_engine('xq').project_views(('top',), step=path, mode='exact')[0]['top']['lines']
    inside = [p for line in lines for p in line.get('pts') or [] if 1 < p[0] < 99 and 1 < p[1] < 99]
    assert inside and all(29.9 < p[0] < 70.1 and 44.9 < p[1] < 55.1 for p in inside)


def test_a_balloon_no_exploded_view_has_moves_to_the_front_view_before_the_assembled_one(boxes, tmp_path, monkeypatch):
    # ADR-227 (handbuilt-cad rule 26): one automatic balloon per item; a leftover goes to front, top or right first
    from drawing_editor import first_explode, links
    ses = _session(boxes, tmp_path, monkeypatch)
    for name in ('trimetric', 'front'):
        made = ses.command('place_model_view', {'view': name, 'x': 120.0 if name == 'front' else 280.0, 'y': 150.0})
        links.find_view(ses.doc, made['id'])[1]['id'] = 'v_' + name
    plate, block, pin = [row['key'] for row in ses.doc['bom']]
    first = ses.doc['sheets'][0]['elements']
    first += [{'id': 'b%d' % i, 'type': 'balloon', 'bom_key': key, 'view': 'v_trimetric', 'auto': True,
               'x': 250 + 20 * i, 'y': 230, 'ax': 280 + 5 * i, 'ay': 170} for i, key in enumerate((plate, block, pin))]
    first += [{'id': 'f0', 'type': 'balloon', 'bom_key': plate, 'view': 'v_front', 'auto': True, 'x': 90, 'y': 200, 'ax': 110, 'ay': 150},
              {'id': 'own', 'type': 'balloon', 'bom_key': block, 'view': 'v_trimetric', 'x': 330, 'y': 200, 'ax': 290, 'ay': 170},
              {'id': 'x0', 'type': 'balloon', 'bom_key': plate, 'view': 'v_exploded', 'x': 40, 'y': 40, 'ax': 45, 'ay': 45},
              {'id': 'x1', 'type': 'balloon', 'bom_key': block, 'view': 'v_exploded', 'x': 60, 'y': 40, 'ax': 65, 'ay': 45}]
    doc = first_explode.off_the_assembled_view(ses.doc, ses.step)
    got = {el['id']: el for el in doc['sheets'][0]['elements'] if el['type'] == 'balloon'}
    on = sorted((el['view'], el['bom_key']) for el in got.values() if el.get('auto'))
    assert on == [('v_front', pin)]                     # the pin's only balloon, off the 3D view; no second one of the others
    assert {'own', 'x0', 'x1'} <= set(got)              # the engineer's own and the exploded view's stay
    moved = next(el for el in got.values() if el.get('auto'))
    assert moved['link']['view'] == 'v_front' and ses.step and moved['link']['solid'] == 2
    view = links.find_view(doc, 'v_front')[1]
    assert view['x'] <= moved['ax'] <= view['x'] + view['w'] and view['y'] <= moved['ay'] <= view['y'] + view['h']
    # nothing shows it straight on (no flat view): it stays on the assembled view
    ses.doc['sheets'][0]['elements'] = [el for el in first if el.get('id') != 'v_front' and el.get('view') != 'v_front']
    doc = first_explode.off_the_assembled_view(ses.doc, ses.step)
    assert sorted((el['view'], el['bom_key']) for el in doc['sheets'][0]['elements']
                  if el['type'] == 'balloon' and el.get('auto')) == [('v_trimetric', pin)]


def test_the_wish_for_the_first_exploded_view_survives_the_next_command():
    # Found in work Fusion, 2026-12-22: the DATE box is filled after the wish is set, and a command dropped the wish,
    # so a new assembly drawing made from Fusion never got its exploded view.
    import generate_sheet
    from drawing_editor.first_explode import WANTED
    from sheet2d.commands import execute
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc['properties'][WANTED] = True
    assert generate_sheet.sign_drawn(doc, initials='DG')['properties'].get(WANTED) is True
    assert execute(doc, 'set_title', {'field': 'title', 'value': 'FRAME'})['document']['properties'].get(WANTED) is True
