"""The engineer's own tolerance and words on every kind of size (ADR-295): none until typed, and the number stays the model's."""
import pytest

import bent_parts as B
from drawing_editor.session import Session
from drawing_editor.sheetchecks import sheet_checks
from sheet2d.commands import execute
from test_part_dimensions import _drawing, _hole
from test_unfold import _drawing as _metal, _step


def _plate():
    many = [_hole(10.0 + 6 * i, 50.0, 4.0) for i in range(5)]
    return Session(_drawing('own', holes=many + [_hole(100.0, 15.0, 4.0), _hole(20.0, 15.0, 6.6)]))


def _open(ses, sheet):
    ses.command('set_sheet', {'sheet': sheet})
    return ses


def _size(ses, name):
    return next(s for s in ses.scene()['sizes'] if name in s['id'])


@pytest.mark.parametrize('name, part, plain, want', [
    ('|slot|', 'length', 'SLOT 6.0 X 18.0', 'SLOT 6.0 X 18.0 ±0.03'), ('|boss|', 'size', '⌀18.0', '⌀18.0 ±0.03'),
    ('x:d_top|16', 'size', '16.0', '16.0 ±0.03'), ('size:d_top', 'size', '⌀4.0 THRU', '⌀4.0 ±0.03 THRU'),
    ('pd_top|u|45', 'size', 'EDGE 45.0', 'EDGE 45.0 ±0.03')])
def test_a_size_the_dimensions_sheet_writes_takes_a_tolerance(name, part, plain, want):
    ses = _open(_plate(), 'dims')
    size = _size(ses, name)
    assert size['text'] == plain and all(p['tol'] is None for p in size['parts'])
    out = ses.command('set_dimension_tol', {'id': size['id'], 'part': part, 'tol': {'kind': 'pm', 'value': .03}})
    assert out['text'] == want and _size(ses, name)['text'] == want
    ses.command('set_dimension_tol', {'id': size['id'], 'part': part, 'tol': None})
    assert _size(ses, name)['text'] == plain
    assert not any('own' in e for s in ses.doc['sheets'] for e in s['elements'])        # nothing left behind


def test_the_flat_pattern_takes_tolerances_and_words(tmp_path):
    ses = _open(Session(_metal(tmp_path, B.tray())), 'flat')
    for name, tol, want in (('below|42', {'kind': 'pm', 'value': .05}, '42.1 ±0.05'), ('|angle|20', {'kind': 'pm', 'value': .5}, '90° ±0.5°'),
                            ('bend_radius|20', {'kind': 'dev', 'plus': .2, 'minus': 0}, 'R2.0 +0.2/-0'), ('|hole|', {'kind': 'ref'}, '3X (⌀6.0) THRU')):
        assert ses.command('set_dimension_tol', {'id': _size(ses, name)['id'], 'tol': tol})['text'] == want
    size = _size(ses, '|hole|')
    assert ses.command('set_dimension_text', {'id': size['id'], 'after': 'REAM'})['text'] == '3X (⌀6.0) THRU REAM'
    with pytest.raises(ValueError):
        ses.command('set_dimension_tol', {'id': _size(ses, '|angle|')['id'], 'tol': {'kind': 'fit', 'cls': 'H7'}})
    ses.command('undo')
    assert _size(ses, '|hole|')['text'] == '3X (⌀6.0) THRU'


def test_the_tolerance_stays_with_its_size_and_checks_says_when_the_size_is_gone():
    ses = _open(_plate(), 'dims')
    ses.command('set_dimension_tol', {'id': _size(ses, 'x:d_top|16')['id'], 'tol': {'kind': 'pm', 'value': .03}})
    assert not [c for c in sheet_checks(ses) if 'no longer has' in c['text']]
    own = next(e for s in ses.doc['sheets'] for e in s['elements'] if e.get('own'))['own']
    own[0]['p'] = [17.0, 50.0]
    assert [c['text'] for c in sheet_checks(ses) if 'no longer has' in c['text']] == [
        '±0.03 was typed on a size the model no longer has, so it does not print: type it again where it belongs']


def test_words_on_a_table_size_are_read_by_the_naming_check():
    ses = _open(_plate(), 'dims')
    ses.command('set_dimension_text', {'id': _size(ses, '|slot|')['id'], 'after': 'FOR WIRE'})
    assert [c for c in sheet_checks(ses) if 'WIRE' in c['text']]


def _new_model(ses, step):
    """The editor lays the changed model flat itself; the page can't hand it one (ADR-319)."""
    ses.doc = execute(ses.doc, 'sheet_metal', {'step': step, 'unfold_again': True})['document']


def test_a_bend_keeps_its_tolerance_and_words_when_the_part_gets_wider(tmp_path):
    """They were gone when a sheet got 4 mm wider (work Fusion, 2026-12-24): a bend's place on the blank had moved."""
    ses = _open(Session(_metal(tmp_path, B.strip([30, 90, 60, -45, 25]))), 'flat')
    first, second = (s for s in ses.scene()['sizes'] if '|angle|' in s['id'])
    for size, value in ((first, .5), (second, .2)):
        ses.command('set_dimension_tol', {'id': size['id'], 'tol': {'kind': 'pm', 'value': value}})
    ses.command('set_dimension_text', {'id': _size(ses, '|bend_radius|')['id'], 'after': 'MAX'})
    ses.command('set_dimension_tol', {'id': _size(ses, '|allowance|')['id'], 'tol': {'kind': 'ref'}})
    before = {s['text'] for s in ses.scene()['sizes'] if '|bend_radius|' in s['id'] or '|allowance|' in s['id'] or '|angle|' in s['id']}
    _new_model(ses, _step(tmp_path, B.strip([32, 90, 62, -45, 25], w=44.0), 'wider.step'))
    after = {s['text'] for s in ses.scene()['sizes'] if '|bend_radius|' in s['id'] or '|allowance|' in s['id'] or '|angle|' in s['id']}
    assert after == before and {'90° ±0.5°', '45° ±0.2°'} <= after
    assert not [c for c in sheet_checks(ses) if 'no longer has' in c['text']]
    _new_model(ses, _step(tmp_path, B.strip([32, 90, 62], w=44.0), 'one.step'))
    assert len([c for c in sheet_checks(ses) if 'no longer has' in c['text']]) == 1         # a bend went: nothing is guessed
