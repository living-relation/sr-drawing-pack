"""ADR-146 (Daniel f1a 2026-12-14: SOLIDWORKS parity): a dimension's own tolerance from the editor, including ISO 286
fits shown as SOLIDWORKS does (Fit, Fit with tolerance, Fit (tolerance only)). Deviations are typed: no ISO table is
built in."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.annotate import _dim_text, normalize_tol  # noqa: E402

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'SRDrawing', 'drawing_editor', 'static')
DIA = '⌀'


def test_fit_texts_match_the_three_solidworks_fit_displays():
    assert _dim_text(20.0, {'kind': 'fit', 'cls': 'H7/g6'}, DIA, 0) == DIA + '20 H7/g6'
    assert _dim_text(20.0, {'kind': 'fit', 'cls': 'H7', 'show': 'fit_tol', 'upper': 0.021, 'lower': 0},
                     DIA, 0) == DIA + '20 H7 (+0.021/0)'
    assert _dim_text(20.0, {'kind': 'fit', 'cls': 'g6', 'show': 'tol_only', 'upper': -0.007, 'lower': -0.02},
                     '', 0) == '20 -0.007/-0.020'


def test_fit_classes_and_deviations_are_checked():
    for good in ('H7', 'g6', 'H7/g6', 'JS9', 'js6', 'ZC11', 'h01', 'H 8 / f 7'):
        assert normalize_tol({'kind': 'fit', 'cls': good})['kind'] == 'fit'
    for bad in ('h7/H7', 'I7', 'H19', 'H', 'g6/H7', 'H7/g6/h5', ''):
        with pytest.raises(ValueError):
            normalize_tol({'kind': 'fit', 'cls': bad})
    with pytest.raises(ValueError):
        normalize_tol({'kind': 'fit', 'cls': 'H7', 'show': 'fit_tol'})    # deviations must be typed
    with pytest.raises(ValueError):
        normalize_tol({'kind': 'fit', 'cls': 'H7', 'show': 'fit_tol', 'upper': 0, 'lower': 0.021})
    with pytest.raises(ValueError):
        normalize_tol({'kind': 'fit', 'cls': 'H7', 'show': 'stacked'})


def test_the_editor_sets_and_clears_a_dimension_tolerance_as_one_undo_step():
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    ses = Session(build_sample())
    dim = next(e for s in ses.doc['sheets'] for e in s['elements'] if e.get('type') == 'dim')
    depth = len(ses.undo_stack)
    out = ses.command('set_dimension_tol', {'id': dim['id'], 'tol': {'kind': 'fit', 'cls': 'H7/g6'}})
    assert out['text'].endswith(' H7/g6') and len(ses.undo_stack) == depth + 1
    row = next(d for d in ses.scene()['dimensions'] if d['id'] == dim['id'])
    assert row['tol'] == {'kind': 'fit', 'cls': 'H7/g6', 'show': 'fit'} and row['text'].endswith('H7/g6')
    out = ses.command('set_dimension_tol', {'id': dim['id'], 'tol': {'kind': 'dev', 'plus': 0.1, 'minus': 0.05}})
    assert out['text'].endswith('0 +0.10/-0.05')          # the size gets the decimals its tolerance needs (ADR-281)
    ses.command('set_dimension_tol', {'id': dim['id'], 'tol': None})
    assert 'tol' not in next(e for s in ses.doc['sheets'] for e in s['elements'] if e.get('id') == dim['id'])
    with pytest.raises(ValueError):
        ses.command('set_dimension_tol', {'id': 'nope', 'tol': None})
    ses.command('undo')
    back = next(e for s in ses.doc['sheets'] for e in s['elements'] if e.get('id') == dim['id'])
    assert back['tol'] == {'kind': 'dev', 'plus': 0.1, 'minus': 0.05}


def test_the_fit_prints_in_the_pdf_with_no_missing_glyphs(tmp_path):
    from sheet2d.commands import execute
    from sheet2d.sample import build_sample
    doc = build_sample()
    dim = next(e for s in doc['sheets'] for e in s['elements'] if e.get('type') == 'dim')
    doc = execute(doc, 'set_dimension_tol', {'id': dim['id'], 'tol': {
        'kind': 'fit', 'cls': 'H7/g6', 'show': 'fit_tol', 'upper': 0.021, 'lower': 0}})['document']
    out = execute(doc, 'export_pdf', {'path': str(tmp_path / 'fit.pdf')})['result']
    assert out['pages'] >= 1 and not [w for w in out['warnings'] if 'glyph' in w]


def test_the_page_has_the_tolerance_box():
    html = open(os.path.join(STATIC, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(STATIC, 'editor.js'), encoding='utf-8').read()
    for show in ('fit', 'fit_tol', 'tol_only', 'dev', 'limits', 'pm', 'basic'):
        assert 'value="%s"' % show in html
    assert "run('set_dimension_tol'" in js
