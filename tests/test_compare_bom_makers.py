"""The script that lists where SR BOM's rows and SR Drawing's differ (Daniel 2026-12-24: one BOM maker)."""
import importlib.util
import os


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
    records = [{'name': 'BRACKET', 'description': ' '}, {'name': 'PLATE', 'description': 'Base plate'}]
    rows = [_row('BRACKET', pn='PRT-0102', desc='BRACKET'), _row('PLATE', pn='PRT-0101', desc='Base plate')]
    assert _script().no_description(records, rows) == [('PRT-0102', 'BRACKET')]
