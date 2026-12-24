"""ADR-296: file name, part number and description are three separate properties. A blank Description stops Save to vault
for made and bought parts alike; a bought part's file name without the maker's number or a description is a warning."""
from types import SimpleNamespace as NS

import pytest

import lifecycle_fusion as lf
from srdp_lifecycle import flow, naming, part_numbers, preflight
from test_rename_in_fusion import NEW, _Comp, _Design

ROOT = dict(id='r', name='ASY-0001 FRAME', part_number='ASY-0001', description='FRAME', is_root=True, has_children=True)


def _rec(cid, name, number, description='', **more):
    return dict(dict(id=cid, name=name, part_number=number, description=description, material='Steel', is_linked=True,
                     has_children=False), **more)


@pytest.mark.parametrize('rec', [
    _rec('a', 'PRT-0002 PLATE, SIDE', 'PRT-0002'), _rec('b', 'SGMXJ-08AWA6CA4 MOTOR', 'SGMXJ-08AWA6CA4'),
    _rec('c', 'Hex standoff', '93330A475', '   ')])
def test_a_blank_description_stops_the_save_even_when_the_file_name_has_one(rec):
    """Read twice, as the flow does: once when the design is read and again from its saved record."""
    read = part_numbers.with_name_fields([ROOT, rec])
    (line,) = flow.vault_blockers({'records': read})
    assert line.startswith('1 part has no description: %s. ' % rec['name']) and 'Description' in line
    assert ('no description', 'block') in [(p['problem'], p['level']) for p in preflight.check(read) if p['id'] == rec['id']]
    assert flow.vault_blockers({'records': [ROOT, dict(rec, description='What it is')]}) == []


def test_sr_fastener_and_hardware_named_by_its_size_pass():
    screw = _rec('s', 'Socket Head Screw, M4 x 0.7, 18-8 SS', 'SSH-M4-0.7 x 12 18-8 SS', 'Socket Head Screw, M4 x 0.7, 18-8 SS',
                 fastener_pn='SSH-M4-0.7 x 12 18-8 SS', is_linked=False, in_file=True)
    old = _rec('o', 'SHCS_M4x0.7x14_A2-70_SS', 'SHCS_M4x0.7x14_A2-70_SS')
    work = {'records': [ROOT, screw, old]}
    assert flow.vault_blockers(work) == [] and flow.flags(work) == []


def test_many_blank_descriptions_are_one_line_in_checks():
    records = [ROOT] + [_rec('p%d' % i, 'PRT-%04d PLATE' % i, 'PRT-%04d' % i) for i in range(2, 9)]
    records = part_numbers.with_name_fields(records)
    lines = [t for t in flow.flags({'records': records, 'checks': preflight.check(records)}) if 'no description' in t]
    assert len(lines) == 1 and lines[0].startswith('7 parts have no description: PRT-0002 PLATE, ')


def test_the_rename_window_fixes_a_blank_description_of_a_part_in_this_design():
    here = part_numbers.with_name_fields([dict(ROOT, description='', has_children=False, material='Steel')])
    (row,) = naming.proposals(here)
    assert (row['description'], row['stops'], row['misnamed']) == ('FRAME', True, False)
    assert flow.fix_note({'records': here}) == 'Click SR Drawing in Fusion again and approve the descriptions in the window that opens'
    assert naming.proposals([ROOT, _rec('a', 'PRT-0002 PLATE', 'PRT-0002')]) == []          # linked: fixed in its own file


def test_a_file_that_already_has_the_name_is_not_renamed():
    design = _Design()
    design.rootComponent.name, design.parentDocument.dataFile = NEW['name'], NS(name=NEW['name'])
    assert lf.rename_file(design, NEW) == [] and design.waiting is None


@pytest.mark.parametrize('file, number, lacks', [
    ('SGMXJ-08AWA6CA4 MOTOR, SERVO', 'SGMXJ-08AWA6CA4', None),
    ('Motor LC1D18 BD v4', 'LC1D18-BD', None),                          # a file name cannot hold every sign
    ('EYS9055-18_6.00 lug', 'EYS9055-18/6.00', None),
    ('SGMXJ-08AWA6CA4', 'SGMXJ-08AWA6CA4', 'a description'),
    ('2966171 rev B', '2966171', 'a description'),
    ('Servo motor', 'SGMXJ-08AWA6CA4', "the maker's number"),
    ('Relay 29661715X', '2966171', "the maker's number"),                # another number that only starts the same
    ('91290A115', '2966171', "the maker's number and a description"),
    ('', '2966171', None)])                                             # no file of its own, or an older record
def test_a_bought_parts_file_name_holds_its_number_and_what_it_is(file, number, lacks):
    rec = _rec('m', 'Motor', number, 'Motor', file_name=file)
    assert preflight.bought_files([ROOT, rec]) == ([(file.split(' v4')[0], lacks)] if lacks else [])
    assert not any('lack' in line for line in flow.vault_blockers({'records': [ROOT, rec]}))        # never stops the save


def test_misnamed_bought_files_are_one_line_with_a_count():
    records = [ROOT] + [_rec('m%d' % i, 'Motor', '29661%d' % i, 'Motor', file_name='Motor %d' % i) for i in range(7)]
    (line,) = flow.flags({'records': records})
    assert line.startswith('warning: 7 bought parts have a file name') and line.count('lacks') == flow.NAMED
    assert ' and 2 more. Rename the file in the Fusion hub' in line


def test_the_files_own_name_in_the_hub_counts_not_the_name_the_assembly_still_shows():
    late = _rec('a', 'plate old', 'PRT-0002', 'PLATE', file_name='PRT-0002 PLATE')
    assert flow.vault_blockers({'records': [ROOT, late]}) == []
    wrong = dict(late, name='PRT-0002 PLATE', file_name='plate')
    (line,) = flow.vault_blockers({'records': [ROOT, wrong]})
    assert 'file name must be "PRT-0002 PLATE"' in line


def test_a_linked_parts_hub_name_is_read_once():
    motor = _Comp('m', 'Motor', bodies=1, number='2966171')
    asked = []

    class File(object):
        name = property(lambda self: asked.append(1) or '2966171 Relay')
    design = _Design(inside=[motor])
    design.rootComponent.allOccurrences[0].isReferencedComponent = True
    motor.parentDesign = NS(rootComponent=motor, parentDocument=NS(isSaved=True, dataFile=File()), attributes=None)
    known = {}
    assert lf.read_some(design, known) == (2, 2)
    for _ in range(2):
        rec = [r for r in lf.component_records(design, known) if r['id'] == 'm'][0]
        assert (rec['name'], rec['file_name']) == ('Motor', '2966171 Relay')
    assert len(asked) == 1
