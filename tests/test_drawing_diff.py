"""ADR-319: what changed on a drawing since the released one takes a full rev letter, unless it is only layout or spelling."""
import copy

import pytest

from sheet2d import drawingdiff
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.partdims import readouts
from sheet_metal_sample import drawing, facts
from test_model_rule import _editor, _views_done, _width
from test_weldment import _weldment


def _says(then, now, same=True):
    then, now = (DrawingDocument.from_dict(copy.deepcopy(d)) for d in (then, now))
    return drawingdiff.reason_text(drawingdiff.compare(then, now, same), now.properties)


@pytest.fixture(scope='module')
def plate(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        ses = _editor(tmp_path_factory.mktemp('plate'), patch)
        ses.command('add_note', {'text': 'BLACK ANODIZE'})
        name = _width(ses)
        ses.command('set_dimension_tol', {'id': name, 'tol': {'kind': 'pm', 'value': 0.1}})
        yield ses, name


def _item(doc, name):
    return next(e for s in doc['sheets'] for e in s['elements'] if e['id'] == name)


def _dim(**kw):
    return lambda doc, name: _item(doc, name).update(kw)


def _props(**kw):
    return lambda doc, _name: doc['properties'].update(kw)


def _run(command, **args):
    def do(doc, name):
        got = execute(doc, command, {k: name if v == 'DIM' else v for k, v in args.items()})['document']
        doc.clear()
        doc.update(got)
    return do


def _moved(doc, name):
    el = _item(doc, name)
    el['off'] = (el.get('off') or 0) + 7
    for sheet in doc['sheets']:
        for e in sheet['elements']:
            if e.get('type') == 'view':
                e['x'] += 11


def _drop(doc, name):
    for sheet in doc['sheets']:
        sheet['elements'] = [e for e in sheet['elements'] if e['id'] != name]


TAP = {'a': [10, 10, 0], 'b': [10, 10, 15], 'dia': 5.0, 'major': 6.0, 'length': 10.0, 'designation': 'M6x1', 'class': '6H'}


@pytest.mark.parametrize('change,why', [
    (lambda doc, name: None, 'clerical'),
    (_moved, 'clerical'),
    (_dim(tol={'kind': 'pm', 'value': 0.05}), 'tolerance'),
    (_dim(tol=None), 'tolerance'),
    (_dim(tol={'kind': 'fit', 'fit': 'H7'}), 'tolerance'),
    (_drop, 'tolerance'),
    (_dim(tol={'kind': 'ref'}), 'tolerance'),
    (_dim(after='REAM'), 'note'),                        # nobody said yet what it means
    (_dim(after='4X'), 'note'),
    (_run('add_note', text='DEBURR ALL EDGES'), 'note'),
    (_run('add_note', text='SEAL WITH 2 COATS'), 'note'),
    (_run('set_process', text='PROCESS: MJF, PA12'), 'process'),
    (_props(tapped=[TAP]), 'thread'),
    (_props(studs=[]), 'clerical'),                      # the older drawing did not read them: nothing is known
], ids=['nothing', 'moved', 'other limits', 'no limits', 'a fit', 'size taken off', 'reference', 'word at a size', 'count at a size', 'new note',
        'new note with a number', 'process', 'new thread', 'outside threads read'])
def test_what_takes_a_letter(plate, change, why):
    ses, name = plate
    now = copy.deepcopy(ses.doc)
    change(now, name)
    assert _says(ses.doc, now) == why


def test_a_size_with_the_general_tolerance_is_layout_and_decimals_are_not(plate):
    ses, name = plate
    plain = copy.deepcopy(ses.doc)
    _item(plain, name).pop('tol')
    gone = copy.deepcopy(plain)
    _drop(gone, name)
    assert _says(plain, gone) == _says(gone, plain) == 'clerical'
    more = copy.deepcopy(plain)
    _item(more, name)['decimals'] = 3
    assert _says(plain, more) == 'tolerance'
    ref = copy.deepcopy(plain)
    _item(ref, name)['tol'] = {'kind': 'ref'}
    assert _says(plain, ref) == _says(ref, plain) == 'tolerance'          # a reference size is not checked


def test_a_zero_more_or_less_on_any_size_is_a_letter(plate):
    """ADR-326: the zeros pick the row of the tolerance block. One that does not show is no change."""
    ses, name = plate
    plain = copy.deepcopy(ses.doc)
    _item(plain, name).pop('tol')
    hole = next(e['id'] for s in plain['sheets'] for e in s['elements'] if e['type'] == 'hole')
    own = next(r['size'] for sheet in plain['sheets'] for r in readouts(DrawingDocument.from_dict(copy.deepcopy(plain)), sheet) if not r['hidden'])
    for ident in (name, hole, own):
        more = copy.deepcopy(plain)
        _run('set_dimension_units', id=ident, decimals=4)(more, None)
        assert _says(plain, more) == _says(more, plain) == 'tolerance', ident
        assert _says(more, copy.deepcopy(more)) == 'clerical'
        ref = copy.deepcopy(more)
        _run('set_dimension_tol', id=ident, tol={'kind': 'ref'})(ref, None)
        assert _says(ref, more) == 'tolerance'
    # decimals the size has anyway change nothing, and on a changed model only the asked decimals count, not the new size
    same = copy.deepcopy(plain)
    _item(same, name)['decimals'] = 1
    assert _says(plain, same) == 'clerical'
    more, grown = copy.deepcopy(plain), copy.deepcopy(plain)
    for doc in (more, grown):
        _item(doc, name)['decimals'] = 3
    for spot in _item(grown, name)['anchors'].values():
        spot['u'] = spot['u'] * 1.2
    assert _says(more, grown, same=False) == 'clerical'


def test_zeros_on_one_number_of_a_callout_are_a_letter():
    from test_added_zeros import P
    doc = P._plate('xd:diffzeros', P.PLATE)
    callout = {'type': 'hole', 'id': 'h1', 'x': 100, 'y': 100, 'ax': 80, 'ay': 80, 'count': 1,
               'feature': {'dia': 5.0, 'through': False, 'depth': 15.0, 'thread': {'designation': 'M6x1', 'class': '6H', 'length': 12.0, 'through': False}}}
    doc['sheets'][0]['elements'].append(callout)
    more = copy.deepcopy(doc)
    more['sheets'][0]['elements'][-1]['places'] = {'thread_depth': 2}
    assert _says(doc, more) == _says(more, doc) == 'tolerance'
    more['sheets'][0]['elements'][-1]['places'] = {'thread_depth': 0}
    assert _says(doc, more) == 'clerical'


def test_limits_typed_as_full_sizes_in_the_released_drawing_are_the_same_limits(plate):
    from sheet2d.modelrule import settle
    ses, name = plate
    then, now = copy.deepcopy(ses.doc), copy.deepcopy(ses.doc)
    _item(then, name)['tol'] = {'kind': 'limits', 'upper': 100.05, 'lower': 99.98}
    _item(now, name)['tol'] = {'kind': 'limits', 'plus': 0.05, 'minus': 0.02}
    then = DrawingDocument.from_dict(then)
    settle(then)
    now = DrawingDocument.from_dict(now)
    assert drawingdiff.compare(then, now) == {'reasons': [], 'words': []}


def test_on_a_changed_model_the_sizes_moved_and_that_is_no_changed_tolerance(plate):
    ses, name = plate
    now = copy.deepcopy(ses.doc)
    for spot in _item(now, name)['anchors'].values():
        spot['u'] = spot['u'] * 1.2
    assert _says(ses.doc, now) == 'tolerance' and _says(ses.doc, now, same=False) == 'clerical'


def test_a_size_with_its_own_tolerance_that_is_hidden(plate):
    ses, _name = plate
    doc = DrawingDocument.from_dict(copy.deepcopy(ses.doc))
    row = next(r for sheet in doc.sheets for r in readouts(doc, sheet) if not r['hidden'])
    row = {k: row[k] for k in ('id', 'axis', 'at', 'size')}
    size = row.pop('size')
    then, hidden = copy.deepcopy(ses.doc), copy.deepcopy(ses.doc)
    _run('part_dimensions', hidden=True, **row)(hidden, None)
    assert _says(then, hidden) == 'clerical'                # with the general tolerance it is layout
    _run('set_dimension_tol', id=size, tol={'kind': 'pm', 'value': 0.02})(then, None)
    assert _says(ses.doc, then) == 'tolerance'
    hidden = copy.deepcopy(then)
    _run('part_dimensions', hidden=True, **row)(hidden, None)
    assert _says(then, hidden) == 'tolerance'


def _hole_u(ses):
    return next(e for s in ses.doc['sheets'] for e in s['elements'] if e['type'] == 'hole')


def test_a_callout_that_goes_is_layout_unless_it_gives_a_thread(plate):
    ses, _name = plate
    hole = _hole_u(ses)['id']
    gone = copy.deepcopy(ses.doc)
    _drop(gone, hole)
    assert _says(ses.doc, gone) == 'clerical'
    then = copy.deepcopy(ses.doc)
    _item(then, hole)['feature']['thread'] = {'designation': 'M10x1.5', 'class': '6H', 'length': 10.0, 'through': True, 'major': 10.0}
    assert _says(then, gone) == _says(gone, then) == 'thread'       # the thread is nowhere else for the shop
    two = copy.deepcopy(then)
    two['sheets'][-1]['elements'].append(dict(_item(then, hole), id='again'))
    assert _says(then, two) == 'clerical'


def test_a_note_that_points_at_something_else(plate):
    ses, _name = plate
    key = ses.doc['notes'][-1]['key']
    edge = {'kind': 'edge', 'u': 0.0, 'v': 10.0, 'a': [0.0, 40.0], 'b': [0.0, 0.0], 't': 0.25}
    flag = {'id': 'f1', 'type': 'note_flag', 'note_key': key, 'x': 20, 'y': 20, 'ax': 27, 'ay': 160, 'anchors': {'a': edge},
            'bind': {'view': 'v_top', 'cx': 127.2, 'cy': 185.2, 's': 2.0, 'uc': 50.0, 'vc': 20.0}}
    then = copy.deepcopy(ses.doc)
    then['sheets'][0]['elements'].append(flag)
    slid = copy.deepcopy(then)
    _item(slid, 'f1').update(x=30, anchors={'a': dict(edge, v=30.0, t=.75, a=edge['b'], b=edge['a'])})
    assert _says(then, slid) == 'clerical'                           # the same edge
    other = copy.deepcopy(then)
    _item(other, 'f1')['anchors'] = {'a': {'kind': 'circle', 'u': 30.0, 'v': 20.0, 'r': 5.0}}
    more = copy.deepcopy(then)
    more['sheets'][0]['elements'].append(dict(copy.deepcopy(_item(other, 'f1')), id='f2'))
    assert [_says(then, d) for d in (other, more, ses.doc)] == ['note'] * 3


def test_a_toleranced_size_taken_to_another_side_of_a_hole(plate):
    ses, name = plate
    now = copy.deepcopy(ses.doc)
    _item(now, name)['anchors']['p2']['cond'] = 'max'
    assert _says(ses.doc, now) == 'tolerance'


@pytest.mark.parametrize('new,why', [
    (dict(TAP, designation='M6x0.75'), 'thread'), (dict(TAP, length=12.0), 'thread'), (dict(TAP, left=True), 'thread'),
    (dict(TAP, a=[20, 10, 0], b=[20, 10, 15]), 'thread'), (dict(TAP, **{'class': '5H'}), 'thread'),
    (dict(TAP, a=TAP['b'], b=TAP['a']), 'clerical'), (dict(TAP, starts='a'), 'clerical'), (dict(TAP, dia=5.0000001), 'clerical')])
def test_a_thread_changed_in_fusion(plate, new, why):
    ses, _name = plate
    for key in ('tapped', 'studs'):
        then, now = copy.deepcopy(ses.doc), copy.deepcopy(ses.doc)
        then['properties'][key], now['properties'][key] = [TAP], [new]
        assert _says(then, now) == why


@pytest.mark.parametrize('new,why', [
    (dict(TAP, a=[10, 10, 1], b=[10, 10, 16]), False), (dict(TAP, b=[10, 10, 16]), False),      # a thicker plate
    (dict(TAP, length=12.0), True), (dict(TAP, designation='M6x0.75'), True), (dict(TAP, left=True), True), (None, True)])
def test_a_changed_model_is_blamed_on_a_thread_only_when_the_thread_changed(plate, new, why):
    """Work Fusion, 2026-12-25: a plate that only got thicker said "A thread changed"."""
    ses, _name = plate
    then, now = copy.deepcopy(ses.doc), copy.deepcopy(ses.doc)
    then['properties']['tapped'], now['properties']['tapped'] = [TAP], [new] if new else []
    got = drawingdiff.compare(DrawingDocument.from_dict(then), DrawingDocument.from_dict(now), same_model=False)
    assert ('thread' in got['reasons']) is why


def test_an_outside_thread_nobody_wrote_down_is_said(plate):
    from sheet2d.modelrule import outside_threads
    ses, _name = plate
    doc = copy.deepcopy(ses.doc)
    doc['properties']['studs'] = [TAP, dict(TAP, a=[50, 10, 0])]
    assert outside_threads(DrawingDocument.from_dict(doc)) == [
        'The model has an outside thread, 2X M6x1 - 6H, that is not on the drawing yet: add a note with an arrow to it']
    doc['notes'][-1]['text'] = 'THREAD M6 X 1 - 6H, 2 PLACES'
    assert outside_threads(DrawingDocument.from_dict(doc)) == []
    doc['notes'][-1]['text'] = 'THREAD M6x1.25'                            # another thread than the model's: the note is wrong
    assert outside_threads(DrawingDocument.from_dict(doc))


def test_two_threads_that_change_places_are_a_change_and_another_order_is_not(plate):
    ses, _name = plate
    other = dict(TAP, designation='M6x0.75', a=[50, 10, 0], b=[50, 10, 15])
    swapped = [dict(TAP, designation='M6x0.75'), dict(other, designation='M6x1')]
    for now, why in (([other, TAP], 'clerical'), (swapped, 'thread')):
        a, b = copy.deepcopy(ses.doc), copy.deepcopy(ses.doc)
        a['properties']['tapped'], b['properties']['tapped'] = [TAP, other], now
        assert _says(a, b) == why


def test_an_assemblys_threads_are_its_parts_own(plate):
    ses, _name = plate
    now = copy.deepcopy(ses.doc)
    now['properties']['tapped'] = [TAP]
    now['bom'] = [{'key': 'r1', 'pn': 'PRT-1', 'qty': 1}, {'key': 'r2', 'pn': 'PRT-2', 'qty': 1}]
    assert _says(ses.doc, now) == 'clerical'
    now['properties']['weldment'] = {'on': True}
    assert 'thread' in _says(ses.doc, now)


def test_sheet_metal():
    then = drawing()
    assert _says(then, drawing()) == 'clerical'
    turned = facts()
    for loop in turned['flat']['loops']:
        loop['edges'] = loop['edges'][::-1]
    now = copy.deepcopy(then)
    now['properties']['sheet_metal']['facts'] = turned
    assert _says(then, now) == 'clerical'
    for change in ({'k': 0.41}, {'thickness': 3.0}):
        now = copy.deepcopy(then)
        now['properties']['sheet_metal']['facts'].update(change)
        assert 'flat' in _says(then, now)
    now = copy.deepcopy(then)
    bend = now['properties']['sheet_metal']['facts']['flat']['bends'][0]
    bend['up'] = not bend['up']
    assert 'flat' in _says(then, now)
    assert 'process' in _says(then, execute(then, 'sheet_metal', {'key': 'grain', 'value': 'x'})['document'])


DXF = '0\nSECTION\n2\nENTITIES\n%s0\nENDSEC\n0\nEOF\n'
LINE = '0\nLINE\n5\n%s\n8\n0\n10\n%s\n20\n0.0\n11\n%s\n21\n5.0\n'


def test_the_engineers_own_cut_file_sketch(tmp_path, monkeypatch):
    """The STEP holds no sketch: a changed one is what the machine cuts, on the same solid (ADR-311)."""
    from srdp_lifecycle.shopfiles import FROM_SKETCH, own_sketch

    def read(*lines, **kw):
        path = tmp_path / 'a.dxf'
        path.write_text(DXF % ''.join(LINE % row for row in lines))
        return {'dxf': {'path': str(path), 'from': kw.get('of', FROM_SKETCH % 'Cut file')}}
    one = own_sketch(read(('A1', '0.0', '10.0'), ('A2', '3.0', '4.0')))
    assert one and one == own_sketch(read(('F7', '3.0000001', '4.0'), ('F8', '-0.0', '10.0')))         # other handles, another order
    other = own_sketch(read(('A1', '0.0', '10.0'), ('A2', '3.0', '4.5')))
    assert other != one and own_sketch(read(of="the plate's outline in Fusion")) == '' and own_sketch({'dxf': {'why': 'no'}}) is None
    ses = _editor(tmp_path, monkeypatch)
    then = copy.deepcopy(ses.doc)
    for was, now, says in (('', one, 'flat'), (one, one, 'clerical'), (one, other, 'flat'), (one, '', 'flat'), ('', '', 'clerical')):
        ses.read_work['shop'] = {'dxf': {}}
        monkeypatch.setattr('srdp_lifecycle.shopfiles.own_sketch', lambda shop, now=now: now)
        then['properties']['cut_sketch'] = was
        ses._refresh_tapped()
        assert (ses.doc['properties'].get('cut_sketch') or '') == now and _says(then, ses.doc) == says


def test_a_typed_weld_process_or_quality_is_a_letter():
    then = execute(_weldment(), 'weldment', {'process': '135', 'quality': 'ISO 5817-C'})['document']
    assert _says(then, copy.deepcopy(then)) == 'clerical'
    for change in ({'process': '141'}, {'process': ''}, {'quality': 'ISO 5817-B'}, {'quality': ''}):
        assert _says(then, execute(then, 'weldment', change)['document']) == 'weld'
    own = execute(then, 'weldment', {'notes': True, 'note': 'sizes', 'text': 'FILLET SIZES z ARE LEG LENGTH. PREHEAT 100 C.'})['document']
    assert _says(then, own) == 'note'                       # the engineer's own words stay a note


def test_a_thread_that_moves_to_the_flat_pattern_sheet_is_the_same_thread():
    """ADR-304: a bent part's hole callouts left the formed views."""
    thread = {'designation': 'M6x1', 'class': '6H', 'length': 3.0, 'through': True}
    then, now = drawing(), drawing()
    then['sheets'][0]['elements'].append({'id': 'h1', 'type': 'hole', 'view': 'none', 'feature': {'dia': 5.0, 'through': True, 'thread': thread}})
    docs = [DrawingDocument.from_dict(d) for d in (then, now)]
    before = drawingdiff._called_threads(docs[0])
    assert before and not drawingdiff._called_threads(docs[1])
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr('sheet2d.sheetmetal.state', lambda props: {'holes': {'calls': [None, {'see': False, 'rec': {'thread': dict(thread)}}]}})
        assert drawingdiff._called_threads(docs[1]) == before


def test_the_answer_is_for_exactly_these_words(plate):
    ses, _name = plate
    now = copy.deepcopy(ses.doc)
    now['notes'][-1]['text'] = 'BLACK ANODISE'
    change = drawingdiff.compare(*(DrawingDocument.from_dict(copy.deepcopy(d)) for d in (ses.doc, now)))
    assert change == {'reasons': [], 'words': [{'was': 'BLACK ANODIZE', 'now': 'BLACK ANODISE'}]}
    for meaning in drawingdiff.MEANINGS:
        drawingdiff.answer(now['properties'], change['words'], meaning)
        assert _says(ses.doc, now) == meaning
    now['notes'][-1]['text'] = 'RED ANODIZE'
    assert _says(ses.doc, now) == 'note'
    assert drawingdiff.reason_text(None, {}) == 'unknown'
    assert drawingdiff.sentence(['a tolerance', 'a note', 'the finish']) == 'A tolerance, a note and the finish'


def test_the_same_model_read_again_changes_nothing(tmp_path, monkeypatch):
    """A Rebuild, a save, another view scale and moved items: all of it is a decimal."""
    ses = _editor(tmp_path, monkeypatch)
    ses.command('add_note', {'text': 'BLACK ANODIZE'})
    name = _width(ses)
    ses.command('set_dimension_tol', {'id': name, 'tol': {'kind': 'limits', 'plus': 0.2, 'minus': 0.1}})
    then = copy.deepcopy(ses.doc)
    ses.command('save')
    ses = _editor(tmp_path, monkeypatch, mark='two')
    ses.command('update_views', {})
    _views_done(ses)
    assert _says(then, ses.doc) == 'clerical'
    front = next(e for e in ses.doc['sheets'][0]['elements'] if e.get('label') == 'FRONT')
    ses.command('set_view_scale', {'id': front['id'], 'scale': '1:1'})
    ses.command('drag_view', {'id': front['id'], 'dx': 12, 'dy': 5})
    ses.command('move_annotation', {'id': name, 'x': 90, 'y': 260})
    assert _says(then, ses.doc) == 'clerical'
