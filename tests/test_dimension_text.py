"""ADR-190: one thing selected at a time, the engineer's own text round a dimension or hole callout, and a tolerance on
a plain hole callout and an angle."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.annotate import _dim_text, hole_callout_lines  # noqa: E402
from sheet2d.render import _with_degrees  # noqa: E402

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SRDrawing', 'drawing_editor', 'static')
DIA = '⌀'
PLAIN = {'type': 'hole', 'count': 4, 'dia': 6.6, 'feature': {'dia': 6.6, 'through': True, 'cbore': [12.0, 2.8]}}


def _session():
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    return Session(build_sample())


def _first(ses, kind):
    return next(e for s in ses.doc['sheets'] for e in s['elements'] if e.get('type') == kind)


def test_a_plain_hole_read_from_the_model_prints_its_own_tolerance():
    lines = hole_callout_lines(dict(PLAIN, tol={'kind': 'dev', 'plus': 0.1, 'minus': 0}), None)
    assert lines[0] == '4X ' + DIA + '6.6 +0.1/-0 THRU' and len(lines) == 2      # as modeled (ADR-295)
    assert hole_callout_lines(PLAIN, None)[0] == '4X ' + DIA + '6.6 THRU'


def test_limits_never_round_the_tolerance_away():
    tol = {'kind': 'limits', 'plus': 0.05, 'minus': 0}
    assert hole_callout_lines(dict(PLAIN, tol=tol), None)[0] == '4X %s6.65 / %s6.60 THRU' % (DIA, DIA)
    assert _dim_text(25.3, tol, '', 1) == '25.35\n25.30'
    assert _dim_text(0.99612, {'kind': 'limits', 'plus': 0.002, 'minus': 0.001}, '', 3) == '0.998\n0.995'


def test_angles_take_a_tolerance_with_degree_signs():
    assert _with_degrees(_dim_text(45.0, {'kind': 'pm', 'value': 0.5}, '', 0)) == '45° ±0.5°'
    assert _with_degrees(_dim_text(45.0, None, '', 0)) == '45°'


def test_own_text_goes_round_the_value_and_comes_off_again():
    ses = _session()
    dim, depth = _first(ses, 'dim'), len(ses.undo_stack)
    bare = next(d for d in ses.scene()['dimensions'] if d['id'] == dim['id'])['text']
    out = ses.command('set_dimension_text', {'id': dim['id'], 'before': ' 2X ', 'after': 'TYP', 'below': 'SEE NOTE 3'})
    assert out['text'] == '2X %s TYP\nSEE NOTE 3' % bare and len(ses.undo_stack) == depth + 1
    row = next(d for d in ses.scene()['dimensions'] if d['id'] == dim['id'])
    assert (row['before'], row['after'], row['below']) == ('2X', 'TYP', 'SEE NOTE 3')
    ses.command('set_dimension_text', {'id': dim['id'], 'before': '', 'below': ''})
    assert next(d for d in ses.scene()['dimensions'] if d['id'] == dim['id'])['text'] == bare + ' TYP'
    with pytest.raises(ValueError):
        ses.command('set_dimension_text', {'id': dim['id'], 'after': 'X' * 61})


def test_a_hole_callout_takes_text_and_a_tolerance_on_each_of_its_numbers():
    ses = _session()
    hole = _first(ses, 'hole')
    ses.command('set_dimension_text', {'id': hole['id'], 'below': 'DEBURR'})
    assert next(c for c in ses.scene()['callouts'] if c['id'] == hole['id'])['text'].endswith('\nDEBURR')
    for h in [e for s in ses.doc['sheets'] for e in s['elements'] if e.get('type') == 'hole']:
        tol = {'kind': 'pm', 'value': 0.07}
        for part in next(c for c in ses.scene()['callouts'] if c['id'] == h['id'])['parts']:
            assert '±0.07' in ses.command('set_dimension_tol', {'id': h['id'], 'part': part['id'], 'tol': tol})['text']
            ses.command('set_dimension_tol', {'id': h['id'], 'part': part['id'], 'tol': None})


def test_a_tolerance_like_the_title_blocks_says_so():
    ses = _session()
    dim = _first(ses, 'dim')
    out = ses.command('set_dimension_tol', {'id': dim['id'], 'tol': {'kind': 'pm', 'value': 0.0123}})
    assert out['same_as_block'] is False and '0.0123' in out['text']


def test_every_pick_goes_through_one_place():
    for name in ('editor.js', 'notes.js', 'arrange.js'):
        with open(os.path.join(STATIC, name), encoding='utf-8') as f:
            js = f.read()
        assert 'selNote = selDim' not in js and 'selDim = done.id' not in js


def test_a_view_dropped_low_moves_clear_of_the_title_block():
    from sheet2d.layoutcheck import _touches, caption_box, clear_of_blocks, element_box, keepouts
    from sheet2d.model import DrawingDocument, _sheet_wh
    ses = _session()
    doc = DrawingDocument.from_dict(ses.doc)
    sheet = doc.sheets[0]
    wide, high = _sheet_wh(doc, sheet)
    el = {'id': 'dA', 'type': 'view', 'kind': 'detail', 'letter': 'A', 'label': 'Detail A', 'scale': '4:1',
          'x': wide - 90.0, 'y': 50.0, 'w': 30.0, 'h': 30.0}
    sheet['elements'].append(el)
    dx, dy = clear_of_blocks(doc, el)
    assert (dx, dy) != (0.0, 0.0)
    el['x'], el['y'] = el['x'] + dx, el['y'] + dy
    zones = [r for _n, r in keepouts(doc, sheet, 0, wide, high)]
    for box in (element_box(doc, el), caption_box(doc, sheet, el)):
        assert not any(_touches(box, z) for z in zones)
    assert clear_of_blocks(doc, el) == (0.0, 0.0)


def test_the_ribbon_delete_is_the_delete_key_for_whatever_is_selected():
    with open(os.path.join(STATIC, 'editor.js'), encoding='utf-8') as f:
        js = f.read()
    assert "$('delete-view').disabled = !(picks.length || singlePick());" in js
    assert "new KeyboardEvent('keydown', {key: 'Delete'" in js
