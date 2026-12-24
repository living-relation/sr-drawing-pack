"""A maker's number typed on the drawing's BOM is the one sparkCAD's record carries (ADR-307)."""
import pytest

from sheet2d.bomlink import typed_mfr
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from srdp_lifecycle.handover import use_typed_numbers


def _doc():
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    rows = [{'component_name': 'Motor', 'description': 'Stepper NEMA23', 'part_number': '', 'mfr_pn': '57HS76-3004', 'quantity': 1},
            {'component_name': 'Belt', 'description': 'Belt', 'part_number': '', 'mfr_pn': 'GT2-6', 'quantity': 1}]
    return execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows, 'replace': True})['document']


def _type(doc, desc, value):
    key = next(r['key'] for r in doc['bom'] if r['desc'] == desc)
    return execute(doc, 'edit_bom_row', {'key': key, 'mfr': value})['document']


def _record():
    return {'children': [{'part_number': '57HS76-3004', 'source': 'bought'}, {'part_number': 'GT2-6', 'source': 'bought'},
                         {'part_number': 'PRT-0007', 'source': 'made'}, {'part_number': '', 'source': 'bought'}],
            'purchased': [{'name': 'Motor', 'number': '57HS76-3004'}, {'name': 'Belt', 'number': 'GT2-6'}]}


def test_the_typed_number_is_in_the_record_and_a_reset_puts_fusions_back():
    doc, record = _type(_doc(), 'Stepper NEMA23', '57HS76-4004'), _record()
    typed = typed_mfr(DrawingDocument.from_dict(doc))
    assert typed == {'57HS76-3004': '57HS76-4004'}
    use_typed_numbers(record, typed)
    assert [k['part_number'] for k in record['children']] == ['57HS76-4004', 'GT2-6', 'PRT-0007', '']
    assert record['purchased'][0] == {'name': 'Motor', 'number': '57HS76-4004', 'fusion_number': '57HS76-3004'}
    use_typed_numbers(record, {'57HS76-3004': '57HS76-5004'})       # opened from the vault and typed again
    assert record['children'][0] == {'part_number': '57HS76-5004', 'source': 'bought', 'fusion_number': '57HS76-3004'}
    use_typed_numbers(record, {})
    assert record == _record()


@pytest.mark.parametrize('number', ['PRT-0007', 'prt-0007', 'ASY-12345'])
def test_a_spark_number_is_refused_as_a_makers_number(number):
    with pytest.raises(ValueError, match='Spark part number'):
        _type(_doc(), 'Belt', number)
