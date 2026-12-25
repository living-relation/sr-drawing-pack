"""The script that lists where SR BOM's rows and SR Drawing's differ (Daniel 2026-12-24: one BOM maker)."""
import importlib.util
import os
from types import SimpleNamespace


def _script():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dev', 'srbom', 'compare_bom_makers.py')
    spec = importlib.util.spec_from_file_location('compare_bom_makers', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(name, qty=1, **cells):
    return dict({'name': name, 'qty': qty, 'pn': '', 'mfr': '', 'desc': '', 'mat': ''}, **cells)


def test_it_names_every_difference():
    lines = _script().compare(
        [_row('PLATE', 2, pn='PRT-0101'), _row('BRACKET', pn='PRT-0102'), _row('BRACKET', pn='PRT-0103'), _row('SKETCH')],
        [_row('BRACKET', 2, pn='PRT-0103'), _row('PLATE', 3, pn='PRT-0101'), _row('FRAME')])
    assert lines == ['PLATE: QTY "2" in SR BOM, "3" in SR Drawing', 'BRACKET: 2 rows in SR BOM, 1 in SR Drawing',
                     'only in SR BOM: SKETCH (qty 1)', 'only in SR Drawing: FRAME (qty 1)', 'the order of the rows differs']


def test_the_same_list_has_no_difference():
    rows = [_row('PLATE', 2), _row('CAP')]
    assert _script().compare(rows, rows) == []


def test_it_lists_parts_with_no_description():
    records = [{'id': 'a', 'name': 'BRACKET'}, {'id': 'b', 'name': 'PLATE'}]
    rows = [_row('BRACKET', pn='PRT-0102', desc='BRACKET'), _row('PLATE', pn='PRT-0101', desc='Base plate')]
    assert _script().no_description(records, rows, {'a': '', 'b': 'Base plate'}) == [('PRT-0102', 'BRACKET')]


def test_it_counts_blank_descriptions_made_and_bought_apart():
    script = _script()
    raw = script.raw_descriptions({'p': SimpleNamespace(description='Base plate'), 'm': SimpleNamespace(description=' ')})
    assert raw == {'p': 'Base plate', 'm': ''}
    records = [{'id': 'f', 'name': 'FRAME', 'is_root': True, 'has_children': True},
               {'id': 'b', 'name': 'PRT-0102 BRACKET', 'part_number': 'PRT-0102'},       # the file name does not count
               {'id': 'p', 'name': 'PLATE', 'part_number': 'PRT-0101'},
               {'id': 'm', 'name': 'Motor', 'part_number': 'SGMXJ-08AWA6CA4', 'description': 'borrowed'},
               {'id': 's', 'name': 'Screw', 'fastener_pn': 'SHCS-M4x12-SS'},
               {'id': 'h', 'name': 'SHCS_M4x0.7x14_A2-70_SS'}]
    assert script.blank_counts(records, raw) == {'made': [2, 1], 'bought': [1, 1]}
