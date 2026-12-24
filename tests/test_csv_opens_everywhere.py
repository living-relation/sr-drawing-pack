"""The BOM's CSV opens the same in Google Sheets, LibreOffice and Excel: every column but ITEM and QTY is text, every cell
the same way (ADR-293, Daniel 2026-12-24)."""
import csv
import importlib.util
import os

import pytest
from drawing_editor import exports
from drawing_editor.csv_text import as_text

WORDS = ['0402', '12E5', '1-12', '1/4', 'MAR-12', 'TRUE', '-1', '=A1', 'PRT-0101', '6061-T6', 'Ø6 PIN', 'BRACKET, LEFT']


@pytest.mark.parametrize('word', WORDS)
def test_every_word_is_written_as_text(word):
    assert as_text(word) == '="%s"' % word


def test_quotes_blanks_and_long_text():
    assert as_text('BRACKET, 1/4" LEFT') == '="BRACKET, 1/4"" LEFT"'
    assert as_text('') == as_text(None) == ''
    assert as_text('A' * 256) == 'A' * 256


def test_the_parts_list_file_keeps_makers_numbers(tmp_path):
    path = str(tmp_path / 'ASY-0001.parts-list.csv')
    exports.write_parts_list({'bom': [
        {'item': 1, 'qty': 4, 'pn': 'PRT-0101', 'desc': 'BRACKET, 1/4" LEFT', 'mfr': '0402', 'mat': '6061-T6'},
        {'item': 2, 'qty': 1, 'pn': 'PRT-0102', 'desc': 'CAP', 'mfr': '', 'mat': 'ABS'}]}, path)
    with open(path, 'rb') as f:
        assert f.read(4) == b'ITEM'          # no hidden mark first: the Google Sheets phone app printed it
    with open(path, encoding='utf-8', newline='') as f:
        rows = list(csv.reader(f))
    assert rows[1] == ['1', '4', '="PRT-0101"', '="BRACKET, 1/4"" LEFT"', '="0402"', '="6061-T6"']
    assert rows[2] == ['2', '1', '="PRT-0102"', '="CAP"', '', '="ABS"']


def test_sr_bom_writes_its_cells_the_same_way():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRBom', 'bom_core.py')
    spec = importlib.util.spec_from_file_location('srbom_core_for_csv', path)
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    assert [core.as_text(w) for w in WORDS + ['', 'A"B']] == [as_text(w) for w in WORDS + ['', 'A"B']]
    out = core.to_csv([{'item': 1, 'qty': 2, 'part_number': '0402', 'description': 'CAP', 'material': ''}])
    assert out.splitlines()[1] == '1,2,"=""0402""","=""CAP""",,'
    layered = core.to_csv([{'item': i, 'qty': 2, 'part_number': 'P', 'description': 'D', 'material': 'M'} for i in ('1', '1.1', '1.10')])
    assert [line.split(',')[0] for line in layered.splitlines()[1:]] == ['"=""1"""', '"=""1.1"""', '"=""1.10"""']
