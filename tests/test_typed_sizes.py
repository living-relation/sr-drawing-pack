"""Sizes print as the engineer typed them in Fusion (ADR-295): the decimals, from the Fusion read to the sheet and Checks."""
import json
from pathlib import Path

import pytest

import generate_sheet
from drawing_editor.sheetchecks import drafting
from sheet2d.annotate import hole_callout_lines
from sheet2d.features import num
from sheet2d.model import DrawingDocument
from sheet2d.units import along, shown_units, typed_rows
from test_drafting_practice import H, W, _dim, _doc
from test_tapped_and_hidden import _plate_step


def _row(size, decimals, kind='distance', unit='mm'):
    return {'component_id': 'r', 'kind': kind, 'size_mm': size, 'decimals': decimals, 'unit': unit, 'text': ''}


def test_the_rows_of_the_fusion_read_become_the_drawings_own():
    rows = [_row(5.0, 2, 'diameter'), _row(5.0, 2, 'diameter'), _row(304.8, 1, unit='ft'),
            {'component_id': 'r', 'kind': 'angle', 'size_deg': 22.5, 'decimals': 1, 'unit': 'deg', 'text': '22.5 deg'}]
    assert typed_rows(rows) == [[5.0, 'mm', 2, 'dia'], [304.8, 'in', 1, '']] and typed_rows(None) == []


@pytest.mark.parametrize('decimals, want', [(None, '⌀5 THRU'), (3, '⌀5.000 THRU')])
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


def test_a_depth_fusion_filled_in_itself_prints_the_normal_decimals(monkeypatch):
    """M6 made with Fusion's Hole command in an inch design, 10 mm deep, printed .3937008000 in work Fusion (2026-12-24)."""
    monkeypatch.syspath_prepend(str(Path(generate_sheet.__file__).parents[1] / 'SRExport'))
    import sidecar_core as core
    read = [core.typed_size('r', kind, text, size, 'in', {}) for kind, text, size in (
        ('depth', '0.3937007874 in', 10.0), ('diameter', '0.1968503937 in', 5.0), ('distance', '0.4724409449 in', 12.0),
        ('depth', '0.50 in', 12.7))]
    assert read[:3] == [None] * 3
    units = shown_units({'units': 'in', 'typed_sizes': typed_rows([r for r in read if r])})
    assert [num(v, units, kind='depth') for v in (10.0, 12.0, 12.7)] == ['.39', '.47', '.50'] and num(5.0, units, kind='dia') == '.20'


def _checks(doc):
    return [c['text'] for c in drafting(DrawingDocument.from_dict(doc))]


def test_checks_names_a_size_with_no_row_in_the_tolerance_block_until_it_has_its_own():
    doc = _dim(_doc('row'), (0, 0), (W, 0), (60, -12))
    assert _checks(doc) == ['The model does not say how many decimals 120 should show, so no zero is added: add zeros in Decimals where a size needs a closer tolerance']
    doc['properties']['typed_sizes'] = [[W, 'mm', 3, '', {'from': [0, 0, 0], 'to': [W, 0, 0]}]]
    assert _checks(doc) == ['120.000 has more decimals than the tolerance block has rows, so no tolerance applies: give it one, '
                            'or change it in Fusion']
    dim = next(e for e in doc['sheets'][0]['elements'] if e['type'] == 'dim')
    dim['tol'] = {'kind': 'pm', 'value': .05}
    assert _checks(doc) == []


def test_checks_names_a_size_typed_two_ways_only_when_the_drawing_prints_it():
    doc = _dim(_doc('two'), (0, 0), (W, 0), (60, -12))
    doc['properties']['typed_sizes'] = [[v, 'mm', n, '', {'from': [0, 0, 0], 'to': to}] for v, to in ((W, [W, 0, 0]), (H, [0, H, 0])) for n in (1, 2)]
    assert _checks(doc) == ['120.0 is typed in Fusion with 1 and with 2 decimals, and nothing tells which feature this is; the '
                            'drawing prints 1']


def test_an_angle_prints_as_modeled():
    from sheet2d.render import value_text
    doc = DrawingDocument.from_dict(_doc('angle'))
    sheet = doc.sheets[0]
    assert [value_text(doc, sheet, {'type': 'dim', 'measure': 'angle', 'value': v}) for v in (90, 22.5, 22.25, 44.97, 33.3333)] == [
        '90°', '22.5°', '22.25°', '44.97°', '33°']


def _hole(x, decimals, size=5.0):
    return dict(_row(size, decimals, 'diameter'), at=[x, 20.0, 0.0], axis=[0.0, 0.0, -1.0])


def _built(tmp_path, typed):
    from srdp_lifecycle.flow import write_work
    read = {'document': 'Plate', 'length_units': 'mm', 'bodies': [{'key': 'a', 'name': 'Plate'}], 'parts': [],
            'placements': [{'key': 'a', 'occ': ''}], 'typed_sizes': typed}
    (tmp_path / 'occurrences.json').write_text(json.dumps(read))
    write_work(str(tmp_path), {'step': _plate_step(tmp_path), 'records': [{'name': 'Plate', 'has_children': False}], 'render_mode': 'Quick Look'})
    return DrawingDocument.from_dict(generate_sheet.build_drawing(str(tmp_path))).to_dict()


def _notes(doc):
    return sorted(line for sh in doc['sheets'] for e in sh['elements'] if e.get('type') == 'hole'
                  for line in hole_callout_lines(e, doc['properties']))


def test_each_hole_of_one_size_prints_its_own_decimals(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    doc = _built(tmp_path, [_hole(10.0, 1), _hole(30.0, 3), _hole(70.0, 2)])
    assert _notes(doc) == ['⌀5.0 ↧ 12', '⌀5.00 THRU', '⌀5.000 ↧ 12']
    assert not [t for t in _checks(doc) if 'typed in Fusion with' in t]


def test_a_hole_with_no_place_of_its_own_counts_with_the_others_of_its_size(tmp_path, monkeypatch):
    """A copy Fusion gives no place for."""
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    assert '2X ⌀5.00 ↧ 12' in _notes(_built(tmp_path, [_hole(10.0, 2)]))


def test_a_copy_nothing_ties_to_its_hole_is_named_in_checks(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    doc = _built(tmp_path, [_hole(10.0, 3), _hole(70.0, None)])
    assert _notes(doc) == ['⌀5 THRU', '⌀5 ↧ 12', '⌀5.000 ↧ 12']
    assert [t for t in _checks(doc) if 'a copy of' in t] == [
        '5 is typed in Fusion with 3 decimals for one hole and not typed for another, and nothing tells which of them this one is a '
        'copy of; the drawing prints none']
    doc = _built(tmp_path, [_hole(10.0, 3), _hole(30.0, 1)])        # both typed
    assert [t for t in _checks(doc) if 'nothing tells which feature' in t] and not [t for t in _checks(doc) if 'a copy of' in t]
    assert not [t for t in _checks(_built(tmp_path, [_hole(10.0, 3), _hole(30.0, None), _hole(70.0, None)])) if 'a copy of' in t]


def test_the_copies_of_a_typed_hole_keep_its_decimals_beside_an_untyped_one(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    assert _notes(_built(tmp_path, [_hole(10.0, 2), _hole(30.0, 2), _hole(70.0, None)])) == ['2X ⌀5.00 ↧ 12', '⌀5 THRU']


def test_update_views_counts_a_tolerance_whose_size_went(tmp_path, monkeypatch):
    """The status line said every note found its place while Checks listed one that did not (work Fusion, 2026-12-24)."""
    from sheet2d.modelchange import update_views
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    doc = DrawingDocument.from_dict(_built(tmp_path, []))
    assert update_views(doc, _plate_step(tmp_path))['lost'] == []
    el = next(e for s in doc.sheets for e in s['elements'] if e['type'] == 'part_dims')
    el['own'] = [{'k': 'u', 'p': [33.0], 'tol': {'kind': 'pm', 'value': .05}}]
    assert update_views(doc, _plate_step(tmp_path))['lost'] == ['%s (±0.05)' % el['id']]


def test_each_distance_of_one_size_prints_its_own_decimals():
    doc = _dim(_doc('places'), (0, 0), (W, 0), (60, -12))
    wide = [W, 'mm', 2, '', {'from': [0, 0, 0], 'to': [W, 0, 0]}]
    deep = [W, 'mm', 3, '', {'from': [0, 0, 0], 'to': [0, W, 0]}]
    from sheet2d.render import value_text
    for typed, want in (([wide, deep], '120.00'), ([deep], '120'), ([deep, [W, 'mm', 3, '']], '120'),
                        ([[W, 'mm', 2, '', {'from': [5, 0, 0], 'to': [5 + W, 0, 0]}]], '120')):
        doc['properties']['typed_sizes'] = typed
        got = DrawingDocument.from_dict(doc)
        assert value_text(got, got.sheets[0], next(e for e in got.sheets[0]['elements'] if e['type'] == 'dim')) == want
    doc['properties']['typed_sizes'] = [wide, deep]
    assert _checks(doc) == []


def test_a_typed_size_never_counts_for_another_feature_of_that_size(tmp_path, monkeypatch):
    """Two extrudes typed "20.00 mm" and "10.00 mm" in an inch design made every other 10 mm size in it print .394 (work Fusion,
    2026-12-24): a hole's depth, a thread's, a countersink."""
    run = dict(_row(10.0, 2), **{'from': [0, 0, 0], 'to': [0, 0, 10.0]})
    units = shown_units({'units': 'in', 'typed_sizes': typed_rows([run])})
    assert [num(10.0, units, kind=k) for k in (None, 'depth', 'dia', 'rad', 'cham')] == ['.39'] * 5
    assert num(10.0, units, where=along([0, 0, 1], 0, 10)) == '.394' and num(10.0, units, where=along([0, 0, 1], 5, 15)) == '.39'
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    slab = dict(_row(12.0, 3), **{'from': [0, 0, 0], 'to': [0, 0, 12.0]})
    assert _notes(_built(tmp_path, [slab, dict(_row(5.0, 3), **{'from': [0, 0, 0], 'to': [5.0, 0, 0]})])) == ['2X ⌀5 ↧ 12', '⌀5 THRU']


def test_a_depth_prints_the_decimals_typed_for_its_own_hole(tmp_path, monkeypatch):
    """Of a hole feature, or of a round cut (an extrude)."""
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    deep = dict(_hole(10.0, 2, 12.0), kind='depth')
    assert _notes(_built(tmp_path, [deep, dict(_hole(30.0, None, 12.0), kind='depth')])) == [
        '⌀5 THRU', '⌀5 ↧ 12', '⌀5 ↧ 12.00']
    (tmp_path / 'cut').mkdir()
    cut = dict(_hole(30.0, 3, 12.0), kind='distance', **{'from': [30.0, 20.0, 20.0], 'to': [30.0, 20.0, 8.0]})
    assert '⌀5 ↧ 12.000' in _notes(_built(tmp_path / 'cut', [cut, dict(_hole(10.0, None, 12.0), kind='depth')]))


def test_a_hole_nobody_typed_does_not_take_the_decimals_of_one_that_was(tmp_path, monkeypatch):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    assert _notes(_built(tmp_path, [_hole(10.0, 3), _hole(30.0, None)])) == ['⌀5 THRU', '⌀5 ↧ 12', '⌀5.000 ↧ 12']


def test_a_slot_prints_its_own_typed_width():
    from sheet2d.partdims import round_notes, _round_notes
    slot = {'c': (30.0, 10.0), 'w': 6.0, 'l': 26.0, 'r': 3.0, 'ends': [(20.0, 10.0), (40.0, 10.0)]}
    what, basis = {'slots': [slot], 'bosses': [], 'radii': []}, ([0, 0, 1], [1, 0, 0], [0, 1, 0])
    units = shown_units({'units': 'mm', 'typed_sizes': [[6.0, 'mm', 3, '', {'from': [20, 7, 0], 'to': [20, 13, 0]}],
                                                       [26.0, 'mm', 2, '', {'from': [0, 0, 0], 'to': [26, 0, 0]}]]})
    assert _round_notes(what, units, basis=basis)[0][0] == 'SLOT 6.000 X 26' and round_notes(what, units)[0][0] == 'SLOT 6 X 26'
    # typed on the round end of the slot (work Fusion, 2026-12-24); a hole of that size elsewhere does not count
    for x, want in ((40, 'SLOT .236 X 1.02'), (90, 'SLOT .24 X 1.02')):
        inch = shown_units({'units': 'in', 'typed_sizes': [[6.0, 'mm', 3, 'dia', {'at': [x, 10, 5], 'axis': [0, 0, 1]}]]})
        assert _round_notes(what, inch, basis=basis)[0][0] == want


def test_an_overall_size_prints_the_decimals_typed_for_it_and_follows_the_model():
    from sheet2d.anchors import _overall_again
    from sheet2d.autodims import overall_text
    geom = {'basis': [[0, 0, 1], [1, 0, 0], [0, 1, 0]]}
    doc = DrawingDocument.from_dict(_doc('overall'))
    doc.properties['typed_sizes'] = [[W, 'mm', 2, '', {'from': [0, 0, 0], 'to': [W, 0, 0]}]]
    units = shown_units(doc.properties)
    assert overall_text(geom, 'h', (0.0, W), units, 2) == '120.00' and overall_text(geom, 'v', (0.0, W), units, 2) == '120'
    doc.properties['typed_sizes'] = []          # changed in the model, and no longer typed as one number
    el = {'id': 'ad-w', 'orient': 'h', 'offset': -10.0, 'value': '120.00',
          'anchors': {'p1': {'kind': 'point', 'u': 0.0, 'v': 0.0}, 'p2': {'kind': 'point', 'u': W, 'v': 0.0}}}
    assert _overall_again(doc, el, [0.0, W, 0.0, H], [0.0, W + 5, 0.0, H], 1.0) == 'moved' and el['value'] == '125'
    el = dict(el, value='99.0')                 # the engineer's own words stay
    _overall_again(doc, el, [0.0, W + 5, 0.0, H], [0.0, W, 0.0, H], 1.0)
    assert el['value'] == '99.0'
