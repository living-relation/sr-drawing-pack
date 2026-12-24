"""ADR-289, from the real bought parts of a large machine: a maker's number that is also the file's name counts, a stand-in
such as TBD does not, digits in a maker's number are no revision, and a maker's part made of many pieces is one part."""
import json

import pytest

import generate_sheet
import lifecycle_fusion as lf
from sheet2d.callouts import rollup_components
from srdp_lifecycle import flow, part_numbers, preflight
from srdp_lifecycle.imported import units
from test_rename_in_fusion import _Comp, _Design

STAMP = '2026-10-05-15-07-40-669'


def _rec(cid, name, number='', **more):
    return dict(dict(id=cid, name=name, part_number=number, description='X', material='Steel', material_soft=False,
                     is_root=False, has_children=False, is_linked=True, in_file=False, kind_override='', fastener_pn=''), **more)


def _source(name, number):
    return part_numbers.classify(part_numbers.with_name_fields([_rec('a', name, number)])[0])['source']


@pytest.mark.parametrize('number', ['SGMXJ-08AWA6CA4', 'STP-MTRACH-42202', 'NP015S-MF1-10-1E1-1S', 'SDR-120-24', 'HDR-30-24',
                                    'EYS9055-18/6.00', '2966171', 'LC1D18BD', '91290A115', 'DD11.0121.1110'])
def test_a_file_named_by_its_makers_number_is_bought(number):
    for name in (number, number + ' v3'):
        rec = part_numbers.with_name_fields([_rec('a', name, number)])[0]
        assert part_numbers.classify(rec) == {'source': 'bought', 'kind': None, 'needs_number': False, 'blank': False}
        assert part_numbers.bom_cells(rec)['mfr'] == number and part_numbers.bom_cells(rec)['pn'] == ''


@pytest.mark.parametrize('name', ['Bracket', 'BRACKET', 'BRACKET-12', 'BRACKET-120', 'PLATE120', 'Part1', 'COMPONENT12', 'FH-201',
                                  '2X4X120', '3X200X450', '20261224', 'NF-A6x25 PWM', 'Side plate 120-300', 'BK12'])
def test_a_plain_name_repeated_as_the_number_is_still_blank(name):
    assert part_numbers.is_blank(name, name) and part_numbers.is_blank(name, name + ' v2')
    assert _source(name, name) == 'made'


@pytest.mark.parametrize('text', ['TBD', 'PRT-TBD (vault)', 'tbd', 'N/A', 'n/a', 'none', 'Unknown', '-', '???', 'XXX', 'TBA'])
def test_a_stand_in_is_no_number(text):
    assert part_numbers.is_blank(text, 'Motor') and not part_numbers.has_number(_rec('a', 'Motor', text))
    assert part_numbers.counted_as_bought([_rec('r', 'ASY'), _rec('a', 'Motor', text)]) == []


def test_real_numbers_that_look_a_little_like_one_stay():
    for number in ('TBD62083A-TBDX', 'NA-7', 'STBDX1', 'X20', 'NONE-7'):
        assert not part_numbers.is_blank(number, 'Motor')


def test_a_makers_number_is_never_read_as_half_an_old_number_of_ours():
    assert part_numbers.parse_name('SDR-120-24 Power supply') is None and part_numbers.parse_name('GBPN-1201-003') is None
    assert part_numbers.parse_name('FH-201_Flange')['pn'] == 'FH-201'
    assert part_numbers.parse_name('PRT-0012 BRACKET')['pn'] == 'PRT-0012'


def test_digits_of_the_makers_number_are_no_revision():
    def said(name, number):
        return [p['problem'] for p in preflight.name_blockers([_rec('a', name, number)])]
    assert said('156592 Pneumatic cylinder', '156592') == [] and said('VALVE R2 Series', 'VAL-R2-77') == []
    assert 'revision' in said('156592 Pneumatic cylinder v2 final', '156592')[0]
    assert 'revision' in said('PRT-0001 PLATE R2', 'PRT-0001')[0]


def test_the_stop_says_why_a_typed_number_does_not_count():
    line, = flow.no_number_blockers([_rec('a', 'BK12', 'BK12'), _rec('b', 'Bracket', 'Bracket')])
    assert line.startswith("2 parts have no part number: BK12 (its Part Number only repeats its name; if that is the maker's "
                           'number, add what the part is to the name), Bracket. ')


# ---- a maker's part made of several components -----------------------------------------------------

def _motor(**piece):
    return [_rec('r', 'ASY-0001 AXIS', 'ASY-0001', is_root=True, has_children=True, is_linked=False),
            _rec('M', 'Motor', 'STP-42202', has_children=True), _rec('a', 'Flange', STAMP, **dict({'is_linked': False}, **piece)),
            _rec('b', 'SHAFT', 'SHAFT', is_linked=False), _rec('p', 'PRT-0001 PLATE', 'PRT-0001')]


CHAINS = [['M'], ['M', 'a'], ['M', 'b'], ['p']]


def test_a_makers_part_of_many_pieces_is_one_part():
    assert units(_motor(), CHAINS) == {'M': ['a', 'b']}


def test_an_assembly_that_holds_real_parts_is_left_as_it_is():
    assert units(_motor(is_linked=True), CHAINS) == {}                      # another file linked in
    assert units(_motor(part_number='ACME-7'), CHAINS) == {}                # a number typed on something inside
    assert units(_motor(part_number='PRT-0002'), CHAINS) == {}
    assert units(_motor(fastener_pn='SSH-M4-12-SS'), CHAINS) == {}
    ours = _motor()
    ours[1].update(name='SUB-0001 ARM', part_number='SUB-0001')             # Spark's own sub-assembly
    assert units(ours, CHAINS) == {}
    ours[1].update(name='Arm', part_number=STAMP)
    assert units(ours, CHAINS) == {}


def _axis():
    pieces = [_Comp('a', 'Flange', bodies=1), _Comp('b', 'SHAFT', bodies=1)]
    pieces[0].partNumber, pieces[1].partNumber = STAMP + '_1', 'SHAFT'
    motor = _Comp('M', 'Motor', pieces)
    motor.partNumber = 'STP-42202'
    design = _Design(inside=[motor, _Comp('p', 'PRT-0001 PLATE', bodies=1)])
    occs = design.rootComponent.allOccurrences
    occs[0].isReferencedComponent = occs[3].isReferencedComponent = True
    occs[1].assemblyContext = occs[2].assemblyContext = occs[0]
    return design


def test_the_read_and_the_parts_list_have_one_row_for_it(tmp_path):
    records = lf.component_records(_axis())
    assert [r['id'] for r in records] == ['r', 'M', 'p'] and records[1]['holds'] == ['Flange', 'SHAFT']
    assert not any('Flange' in line or 'SHAFT' in line for line in flow.vault_blockers({'records': records}))
    parts = [{'occ': o, 'pieces': 1} for o in ('Motor:1+Flange:1', 'Motor:1+SHAFT:1', 'Arm:1+Motor:2+Flange:1',
                                               'Arm:1+Motor:2+SHAFT:1', 'PRT-0001 PLATE:1')]
    (tmp_path / 'occurrences.json').write_text(json.dumps({'parts': parts}))
    flow.write_work(str(tmp_path), {'records': records})
    rows = generate_sheet.model_bom_rows(str(tmp_path))
    assert [(r['component_name'], r['qty'], r['mfr_pn']) for r in rows] == [('Motor', 2, 'STP-42202'), ('PRT-0001 PLATE', 1, '')]
    bom, _targets = rollup_components(rows)
    assert bom[0]['names'] == ['Motor', 'Flange', 'SHAFT'] and bom[1]['names'] == ['PRT-0001 PLATE']
    # its balloon points at whichever piece shows
    assert generate_sheet.tipped(rows, {'SHAFT': {'x': 1, 'y': 2}})[0]['at'] == {'x': 1, 'y': 2}
