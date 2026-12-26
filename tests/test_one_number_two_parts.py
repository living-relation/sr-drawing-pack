"""ADR-310: one number on two different parts. The parts list keeps one row for a number, so the second part is missing there: Save
to vault stops and Checks says which parts they are."""
import lifecycle_fusion as lf
from srdp_lifecycle import flow, preflight
from test_rename_in_fusion import _Comp, _Design


def _rec(cid, name, number, description='', **more):
    return dict(dict(id=cid, name=name, fusion_name=name, part_number=number, description=description, material='Steel, Mild', is_root=False,
                     has_children=False, is_linked=True), **more)


ROOT = _rec('r', 'ASY-0001 FRAME, MAIN', 'ASY-0001', 'FRAME, MAIN', is_root=True, has_children=True, is_linked=False)
BRACKET = _rec('a', 'PRT-0002 BRACKET, SIDE', 'PRT-0002', 'BRACKET, SIDE', from_file='urn:1')


def _said(*records):
    recs = [ROOT] + list(records)
    lines = [(p['component'], p['level']) for p in preflight.check(recs) if 'different parts' in p['problem']]
    stops = [s for s in flow.vault_blockers({'records': recs}) if 'different parts' in s]
    return lines, stops


def test_a_save_as_copy_that_kept_our_number_stops_the_save_and_both_parts_are_named():
    lines, (stop,) = _said(BRACKET, _rec('b', 'PRT-0002 COVER, OTHER', 'PRT-0002', 'COVER, OTHER', from_file='urn:2'))
    assert lines == [('PRT-0002', 'block')]
    assert stop.startswith('PRT-0002: on 2 different parts') and 'BRACKET, SIDE | COVER, OTHER' in stop and 'it becomes a new part' in stop
    flagged = flow.flags({'records': [], 'checks': preflight.check([ROOT, BRACKET, dict(BRACKET, id='b', from_file='urn:2')])})
    assert sum('on 2 different parts' in f for f in flagged) == 1          # one description on both: still two parts


def test_two_versions_or_configurations_of_one_file_are_one_part():
    assert _said(BRACKET, dict(BRACKET, id='b')) == ([], [])


def test_the_same_bought_part_or_screw_in_two_files_is_fine():
    motor = _rec('m', 'SGMXJ-08AWA6CA4', 'SGMXJ-08AWA6CA4', 'SERVO MOTOR, 750 W', from_file='urn:3')
    screw = _rec('s', 'SSH-M5-0.8 x 10 18-8 SS', 'x', 'Socket Head Screw, M5', fastener_pn='SSH-M5-0.8 x 10 18-8 SS')
    assert _said(motor, dict(motor, id='n', from_file='urn:4', description='Servo motor,  750 W'), screw, dict(screw, id='t')) == ([], [])
    lines, stops = _said(motor, dict(motor, id='n', from_file='urn:4', description='GEARBOX, 10 TO 1'))
    assert lines == [('SGMXJ-08AWA6CA4', 'warn')] and stops == []


def test_parts_with_no_number_are_never_one_part():
    a = _rec('a', 'Plate', '2026-11-30-08-01-52-630', 'PLATE')
    assert _said(a, dict(a, id='b', name='Lid', fusion_name='Lid', description='LID')) == ([], [])


def test_every_linked_part_says_which_file_it_comes_from():
    def file_of(comp, urn):
        doc = type('Doc', (), {'isSaved': True, 'dataFile': type('F', (), {'id': urn})()})()
        comp.parentDesign = type('D', (), {'rootComponent': comp, 'parentDocument': doc})()
    a, b, c = (_Comp(k, n, bodies=1, number=pn) for k, n, pn in (('a', 'BRACKET', 'PRT-0002'), ('b', 'COVER', 'PRT-0002'), ('c', 'LID', 'PRT-0003')))
    for comp, urn in ((a, 'urn:1'), (b, 'urn:2'), (c, 'urn:3')):
        file_of(comp, urn)
    design = _Design(inside=[a, b, c])
    for occ in design.rootComponent.allOccurrences:
        occ.isReferencedComponent = True
    found = {r['id']: r.get('from_file') for r in lf.component_records(design)}
    assert found == {'r': None, 'a@1': 'urn:1', 'b@2': 'urn:2', 'c@3': 'urn:3'}


def test_the_same_placeholder_on_two_files_is_named_because_they_share_one_description():
    """Seen on a real machine (ADR-322): a motor plate stood in the parts list with a spacer's description."""
    plate = _rec('a', 'MOTOR PLATE', 'PRT-TBD (vault)', 'KEYED SPACER', from_file='urn:1')
    spacer = dict(plate, id='b', name='PINION SPACER', from_file='urn:2')
    (got,) = [p for p in preflight.check([ROOT, plate, spacer]) if 'only one description' in p['problem']]
    assert (got['component'], got['level']) == ('PRT-TBD (vault)', 'warn') and 'MOTOR PLATE | PINION SPACER' in got['problem']
    for alone in ([plate], [plate, dict(plate, id='c')], [plate, dict(spacer, part_number='')]):
        assert not [p for p in preflight.check([ROOT] + alone) if 'only one description' in p['problem']]
