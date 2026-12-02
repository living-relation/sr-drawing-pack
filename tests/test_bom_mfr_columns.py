"""BOM columns ITEM / QTY / PART NUMBER / DESCRIPTION / MFR P/N / MATERIAL / FINISH and the N4 fill rule."""
import json
import os

import pytest

from generate_sheet import with_part_numbers
from lifecycle_fusion import _record
from sheet2d.canvas import BOM_COLS, BOM_COLS_COMPACT, BOM_HEADS, bom_row_cells
from sheet2d.commands import execute
from sheet2d.model import _bom_colw
from srdp_lifecycle import flow
from srdp_lifecycle.part_numbers import bom_cells


def _rec(**kw):
    base = {'name': 'Part', 'part_number': '', 'description': '', 'material': '', 'material_soft': False,
            'is_root': False, 'has_children': False, 'source_override': '', 'kind_override': ''}
    base.update(kw)
    return base


def test_six_columns_with_mfr_before_material():
    assert BOM_HEADS == ('ITEM', 'QTY', 'PART NUMBER', 'DESCRIPTION', 'MFR P/N', 'MATERIAL / FINISH')
    assert len(BOM_COLS) == len(BOM_HEADS) == len(BOM_COLS_COMPACT)
    cells = bom_row_cells({'item': 3, 'qty': 2, 'pn': '', 'desc': 'MOTOR', 'mfr': '57HS76', 'mat': 'STEEL'})
    assert cells == ['3', '2', '', 'MOTOR', '57HS76', 'STEEL']


def test_bought_part_number_goes_to_mfr_column():
    cells = bom_cells(_rec(name='Gearbox', part_number='PLE60-10', description='Planetary 10:1',
                           material='Aluminum'))
    assert cells == {'pn': '', 'desc': 'Planetary 10:1', 'mfr': 'PLE60-10', 'mat': 'Aluminum'}


def test_bought_part_with_no_number_leaves_mfr_blank_for_the_engineer():
    cells = bom_cells(_rec(name='Gearbox', part_number='Gearbox', source_override='bought'))
    assert cells['mfr'] == '' and cells['pn'] == ''


def test_made_part_keeps_vault_number_and_no_mfr():
    cells = bom_cells(_rec(name='Bracket', part_number='PRT-0042', description='Bracket', material='6061'))
    assert cells == {'pn': 'PRT-0042', 'desc': 'Bracket', 'mfr': '', 'mat': '6061'}


def test_unnumbered_made_part_and_default_material_stay_blank():
    cells = bom_cells(_rec(name='Plate', part_number='Plate', material='Steel', material_soft=True))
    assert cells == {'pn': '', 'desc': 'Plate', 'mfr': '', 'mat': ''}


def test_sr_fastener_universal_number_no_mfr_and_its_finish():
    # Values as sr-fastener's bom_fields makes them for SSH-M M4 x 14 in SS.
    cells = bom_cells(_rec(name='SSH-M4-0.7 x 14 18-8 SS', part_number='SSH-M4-0.7 x 14 18-8 SS',
                           fastener_pn='SSH-M4-0.7 x 14 18-8 SS', finish='18-8 Stainless Steel',
                           description='Socket Head Screw, M4 x 0.7, 18-8 Stainless Steel',
                           material='Stainless Steel AISI 304'))
    assert cells == {'pn': 'SSH-M4-0.7 x 14 18-8 SS', 'desc': 'Socket Head Screw, M4 x 0.7, 18-8 Stainless Steel',
                     'mfr': '', 'mat': '18-8 Stainless Steel'}


def test_sr_fastener_without_a_finish_falls_back_to_the_material():
    cells = bom_cells(_rec(name='Nut', fastener_pn='HN-M5', finish='', material='Steel'))
    assert cells['mat'] == 'Steel'


class _Attr(object):
    def __init__(self, value):
        self.value = value


class _Attrs(object):
    def __init__(self, found):
        self.found = found

    def itemByName(self, group, name):
        value = self.found.get((group, name))
        return _Attr(value) if value is not None else None


class _Comp(object):
    def __init__(self, attrs):
        self.id, self.name, self.partNumber, self.description = 'c1', 'SHCS', 'SHCS-M5-16-BO', 'SHCS'
        self.material = None
        self.attributes = _Attrs(attrs)

        class _Occ(object):
            count = 0
        self.occurrences = _Occ()


def test_record_reads_the_sr_fastener_attributes():
    rec = _record(_Comp({('srfastener', 'part_number'): 'SHCS-M5-16-BO', ('srfastener', 'finish'): 'Black oxide'}),
                  False, '', False)
    assert rec['fastener_pn'] == 'SHCS-M5-16-BO' and rec['finish'] == 'Black oxide'
    plain = _record(_Comp({}), False, '', False)
    assert plain['fastener_pn'] == '' and plain['finish'] == ''


def test_with_part_numbers_fills_mfr_and_material(tmp_path):
    flow.write_work(str(tmp_path), {'records': [
        _rec(name='Frame', part_number='ASY-0001', is_root=True, has_children=True),
        _rec(name='Motor', part_number='57HS76-3004', description='Stepper NEMA23', material='Steel'),
        _rec(name='Bracket', part_number='PRT-0007', description='Motor bracket', material='6061-T6'),
    ]})
    rows = with_part_numbers([{'description': 'Motor', 'part_number': '', 'qty': 2},
                              {'description': 'Bracket', 'part_number': '', 'qty': 1}], str(tmp_path))
    assert rows[0]['part_number'] == '' and rows[0]['mfr_pn'] == '57HS76-3004'
    assert rows[0]['description'] == 'Stepper NEMA23' and rows[0]['material'] == 'Steel'
    assert rows[1]['part_number'] == 'PRT-0007' and rows[1]['mfr_pn'] == '' and rows[1]['material'] == '6061-T6'


def test_components_carry_mfr_into_the_bom_and_the_cell_stays_editable():
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': [
        {'description': 'Stepper NEMA23', 'part_number': '', 'mfr_pn': '57HS76-3004', 'material': 'Steel', 'qty': 2},
    ]})['document']
    row = doc['bom'][0]
    assert row['mfr'] == '57HS76-3004' and row['mat'] == 'Steel'
    doc = execute(doc, 'edit_bom_row', {'key': row['key'], 'mfr': '57HS76-3004-A'})['document']
    assert doc['bom'][0]['mfr'] == '57HS76-3004-A'


def test_csv_reads_mfr_and_material_finish_heads():
    text = 'ITEM,QTY,PART NUMBER,DESCRIPTION,MFR P/N,MATERIAL / FINISH\n1,4,,Washer M5,92141A029,Steel / Zinc\n'
    doc = execute(None, 'load_bom_csv', {'text': text})['document']
    assert doc['bom'][0]['mfr'] == '92141A029' and doc['bom'][0]['mat'] == 'Steel / Zinc'


def test_a_width_list_saved_before_the_mfr_column_is_ignored():
    assert _bom_colw({'colw': [9, 9, 44, 80, 40], 'anchor': 'free'}, None, False) == tuple(float(c) for c in BOM_COLS)


def test_placing_a_bom_with_the_wrong_number_of_widths_is_refused():
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    with pytest.raises(ValueError, match='6 widths'):
        execute(doc, 'place_bom', {'sheet': 's1', 'colw': [9, 9, 44, 80, 40]})


def test_every_header_fits_its_column():
    from sheet2d.canvas import BOM_TEXT_MM
    from sheet2d.font import text_width_mm
    for widths in (BOM_COLS, BOM_COLS_COMPACT):
        for head, w in zip(BOM_HEADS, widths):
            assert text_width_mm(head, BOM_TEXT_MM, True) + 1.0 <= w, (head, w)
