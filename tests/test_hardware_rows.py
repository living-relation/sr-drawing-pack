"""ADR-201: a hardware component's own name fills PART NUMBER, DESCRIPTION and MATERIAL, and it is never a sparkCAD item."""
import pytest

from srdp_lifecycle import handover, hardware, part_numbers


@pytest.mark.parametrize('name, number, desc, mat', [
    ('SFHCS_M6x1.0x16_A2-70_SS', 'SFHCS_M6x1.0x16_A2-70_SS', 'Hex-Drive Flat Head Screw, M6x1.0x16', 'A2-70 SS'),
    ('SHCS_M4x0.7x14_A2-70_SS (1)', 'SHCS_M4x0.7x14_A2-70_SS', 'Socket Head Screw, M4x0.7x14', 'A2-70 SS'),
    ('ORING_AS568-153_FKM75_Parker-V1263-75', 'ORING_AS568-153_FKM75_Parker-V1263-75', 'O-Ring, AS568-153',
     'FKM 75 Parker V1263-75'),
    ('HCLAMP_SAE24_304SS', 'HCLAMP_SAE24_304SS', 'Hose Clamp, SAE24', '304 SS'),
    ('NHX-M3-0.5 18-8 SS', 'NHX-M3-0.5 18-8 SS', 'Hex Nut, M3-0.5', '18-8 SS'),
    ('SHCS M3x8', 'SHCS M3x8', 'Socket Head Screw, M3x8', ''),               # no material in the name: none made up
])
def test_the_name_is_split_and_nothing_is_added(name, number, desc, mat):
    assert hardware.read_name(name) == {'number': number, 'desc': desc, 'mat': mat}


@pytest.mark.parametrize('name', ['Bracket', 'ISO 7045 M3x35 A2, Pan Head', 'M4x10 phillips', '', None, 'SHCS'])
def test_a_name_that_is_not_a_type_code_says_nothing(name):
    assert hardware.read_name(name) is None


def test_the_bom_row_keeps_what_an_engineer_typed_and_the_makers_number():
    rec = {'name': 'SHCS_M4x0.7x14_A2-70_SS', 'part_number': '91292A118', 'description': 'Screw, flange', 'material': 'Steel',
           'material_soft': True}
    assert part_numbers.bom_cells(rec) == {'pn': 'SHCS_M4x0.7x14_A2-70_SS', 'desc': 'Screw, flange', 'mfr': '91292A118',
                                           'mat': 'A2-70 SS'}


def test_hardware_is_marked_for_sparkcad_and_never_takes_a_number_of_ours():
    parts = [('NNL_M4x0.7_A2', ''), ('SHCS_M4x0.7x14_A2-70_SS', '91292A118'), ('Lid', 'PRT-0002'), ('Valve', '9452K12'),
             ('Screw', 'SHCS-M3')]
    side = {'components': [{'id': str(i), 'name': n, 'part_number': pn, 'occurrences': [n + ':1'], 'material': 'Steel'}
                           for i, (n, pn) in enumerate(parts)]}
    rows = handover.children_from_sidecar(side, {'4': {'fastener_pn': 'SHCS-M3', 'source': 'made', 'kind': 'PRT'}})
    assert [bool(r.get('hardware')) for r in rows] == [True, True, False, False, True]
    assert [r['source'] for r in rows] == ['bought', 'bought', 'made', 'bought', 'bought'] and rows[4]['kind'] is None
    assert (rows[0]['part_number'], rows[0]['description']) == ('NNL_M4x0.7_A2', 'Nylon-Insert Locknut, M4x0.7')
    assert rows[1]['part_number'] == '91292A118'
    assert part_numbers.plan([{'id': 'a', 'name': 'NNL_M4x0.7_A2', 'part_number': '', 'is_root': False}]) == []


def test_a_fastener_sr_fastener_did_not_write_is_said_as_handbuilt_cad_does():
    """handbuilt-cad DRAWING-RULES 104."""
    from srdp_lifecycle.hardware import typed_fastener
    for number in ('SSH-M3-0.5 x 12 ZN', 'SBH-1/4-20 x 1.5 18-8 SS-BO', 'SSH-4-40 x 0.25 18-8 SS', 'NHX-M5-0.8 18-8 SS',
                   'WGP-M5 x 10 18-8 SS', 'WSA-1/4 x 0.734 18-8 SS', 'FHS-M5-12'):
        assert not typed_fastener(number, 'Socket Head Screw, M3 x 0.5', '')
    for number in ('ISO4762-M3x12', 'SFHCS_M6x1.0x16_A2-70_SS', 'SBH-M3-0.5 x 8 v1', ''):
        assert typed_fastener(number, 'Hex-Drive Flat Head Screw, M6', '')
    assert not typed_fastener('', 'Pan Head Screw, M3', '91290A115') and not typed_fastener('ORING_1', 'O-Ring, 20x2', '')
