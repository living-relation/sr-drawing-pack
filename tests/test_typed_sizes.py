"""Sizes print as the engineer typed them in Fusion (ADR-293): the decimals, from the Fusion read to the sheet and Checks."""
import json

import pytest

import generate_sheet
from drawing_editor.sheetchecks import drafting
from sheet2d.annotate import hole_callout_lines
from sheet2d.model import DrawingDocument
from sheet2d.units import typed_rows
from test_drafting_practice import H, W, _dim, _doc
from test_tapped_and_hidden import _plate_step


def _row(size, decimals, kind='distance', unit='mm'):
    return {'component_id': 'r', 'kind': kind, 'size_mm': size, 'decimals': decimals, 'unit': unit, 'text': ''}


def test_the_rows_of_the_fusion_read_become_the_drawings_own():
    rows = [_row(5.0, 2, 'diameter'), _row(5.0, 2, 'diameter'), _row(304.8, 1, unit='ft'),
            {'component_id': 'r', 'kind': 'angle', 'size_deg': 22.5, 'decimals': 1, 'unit': 'deg', 'text': '22.5 deg'}]
    assert typed_rows(rows) == [[5.0, 'mm', 2, 'dia'], [304.8, 'in', 1, '']] and typed_rows(None) == []


@pytest.mark.parametrize('decimals, want', [(None, '⌀5.0 THRU'), (3, '⌀5.000 THRU')])
def test_a_new_part_drawing_prints_the_decimals_typed_in_fusion(tmp_path, monkeypatch, decimals, want):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    from srdp_lifecycle.flow import write_work
    step = _plate_step(tmp_path)
    read = {'document': 'Plate', 'length_units': 'mm', 'bodies': [{'key': 'a', 'name': 'Plate'}], 'parts': [],
            'placements': [{'key': 'a', 'occ': ''}]}
    if decimals:
        read['typed_sizes'] = [_row(5.0, decimals, 'diameter')]
    (tmp_path / 'occurrences.json').write_text(json.dumps(read))
    write_work(str(tmp_path), {'step': step, 'records': [{'name': 'Plate', 'has_children': False}], 'render_mode': 'Quick Look'})
    doc = DrawingDocument.from_dict(generate_sheet.build_drawing(str(tmp_path))).to_dict()
    notes = [line for sh in doc['sheets'] for e in sh['elements'] if e.get('type') == 'hole'
             for line in hole_callout_lines(e, doc['properties'])]
    assert want in notes


def _checks(doc):
    return [c['text'] for c in drafting(DrawingDocument.from_dict(doc))]


def test_checks_names_a_size_with_no_row_in_the_tolerance_block_until_it_has_its_own():
    doc = _dim(_doc('row'), (0, 0), (W, 0), (60, -12))
    assert _checks(doc) == []
    doc['properties']['typed_sizes'] = [[W, 'mm', 3, '']]
    assert _checks(doc) == ['120.000 has more decimals than the tolerance block has rows, so no tolerance applies: give it one, '
                            'or change it in Fusion']
    dim = next(e for e in doc['sheets'][0]['elements'] if e['type'] == 'dim')
    dim['tol'] = {'kind': 'pm', 'value': .05}
    assert _checks(doc) == []


def test_checks_names_a_size_typed_two_ways_only_when_the_drawing_prints_it():
    doc = _dim(_doc('two'), (0, 0), (W, 0), (60, -12))
    doc['properties']['typed_sizes'] = [[W, 'mm', 1, ''], [W, 'mm', 2, ''], [H, 'mm', 1, ''], [H, 'mm', 2, '']]
    assert _checks(doc) == ['120.0 is typed in Fusion with 1 and with 2 decimals; the drawing prints 1']


def test_an_angle_prints_as_modeled():
    from sheet2d.render import value_text
    doc = DrawingDocument.from_dict(_doc('angle'))
    sheet = doc.sheets[0]
    assert [value_text(doc, sheet, {'type': 'dim', 'measure': 'angle', 'value': v}) for v in (90, 22.5, 22.25, 44.97, 33.3333)] == [
        '90°', '22.5°', '22.25°', '44.97°', '33.3°']
