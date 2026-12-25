"""A part drawing says nothing about what goes into a hole (ADR-315)."""
import os

import pytest

from sheet2d import sheetmetal as SM
from sheet2d.annotate import hole_callout_lines
from sheet2d.commands import execute
from sheet_metal_sample import IN, drawing, facts
from test_sheet_metal import _texts

HERE = os.path.dirname(os.path.abspath(__file__))
NUT = {'pn': 'S-M4-1ZI', 'desc': 'Self-clinching nut, M4 x 0.7', 'hole': 5.41, 'plus': .08, 'minus': 0.0, 'min_t': 1.0,
       'max_t': None, 'min_edge': 6.9, 'max_hrb': 80, 'side': 'NEAR'}


def _drawing(units='in', d=5.41):
    f = facts()
    for lp in f['flat']['loops']:
        e = lp['edges'][0]
        if e['kind'] == 'circle' and abs(e['r'] - .1005 * IN) < 1e-6:
            e['r'] = d / 2
    return execute(drawing(units), 'sheet_metal', {'facts': f})['document']


@pytest.mark.parametrize('units, says', [('in', '\u2300.213 THRU'), ('mm', '\u23005.41 THRU')])
def test_a_hole_the_size_of_a_clinch_nuts_is_just_a_hole(units, says):
    from sheet2d.flatsheet import hole_groups
    doc = _drawing(units)
    assert says in [n for _l, n, _c in hole_groups(SM.state(doc['properties']))]
    assert hole_callout_lines({'feature': {'dia': 5.41, 'through': True}, 'count': 4}, doc['properties']) == ['4X ' + says]
    assert 'hardware' not in SM.summary(doc['properties'])


def test_a_press_in_part_picked_in_an_older_drawing_is_not_printed():
    doc = _drawing()
    old = execute(doc, 'check', {})['document']
    old['properties']['sheet_metal']['hardware'] = [NUT]
    assert _texts(old) == _texts(doc) and SM.warnings(old['properties']) == SM.warnings(doc['properties'])
    assert SM.part_notes(old['properties']) == SM.part_notes(doc['properties'])


def test_the_editor_offers_no_press_in_part():
    static = os.path.join(HERE, '..', 'SRDrawing', 'drawing_editor', 'static')
    for name in ('editor.js', 'index.html'):
        with open(os.path.join(static, name), encoding='utf-8') as f:
            text = f.read()
        assert 'sm-hardware' not in text and 'ress-in' not in text
