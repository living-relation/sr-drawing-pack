"""ADR-319: what changed on a drawing since the released one takes a full rev letter, unless it is only layout or spelling."""
import copy

import pytest

from sheet2d import drawingdiff
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet_metal_sample import drawing, facts
from test_model_rule import _editor, _width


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
