"""ADR-090: the Fusion file name carries '<part number> <description>' and never a revision."""
import json
import os

import pytest

from generate_sheet import with_part_numbers
from srdp_lifecycle import flow, preflight
from srdp_lifecycle.part_numbers import bom_cells, classify, parse_name, revision_words, with_name_fields


@pytest.mark.parametrize('name, pn, desc, rev', [
    ('FH-201_Flange_revA', 'FH-201', 'Flange', 'A'),
    ('PRT-0012 BRACKET, MOUNTING, MOTOR', 'PRT-0012', 'BRACKET, MOUNTING, MOTOR', ''),
    ('ASY-0003;FRAME, MAIN', 'ASY-0003', 'FRAME, MAIN', ''),
    ('PRT-0005 Side Plate Rev B', 'PRT-0005', 'Side Plate', 'B'),
    ('ASY-0003_Frame_v2', 'ASY-0003', 'Frame', ''),
    ('FH-200', 'FH-200', '', ''),
])
def test_name_gives_number_and_description(name, pn, desc, rev):
    assert parse_name(name) == {'pn': pn, 'desc': desc, 'rev': rev}


@pytest.mark.parametrize('name', ['COMPOUND', 'Hose Clamp', 'Motor Mount', 'SBH-M4 x 10', ''])
def test_name_without_a_leading_number_gives_nothing(name):
    assert parse_name(name) is None


@pytest.mark.parametrize('name, words', [
    ('FH-201_Flange_revA', ['revA']),
    ('PRT-0005 Side Plate Rev B', ['rev B']),
    ('ASY-0003_Frame_v2', ['v2']),
    ('Bracket_final', ['final']),
    ('Arm_rB', ['rB']),
    ('Cover-R1', ['R1']),
    ('Plate_2026-11-30', ['2026-11-30']),
    ('Plate copy', ['copy']),
    ('PRT-0012 BRACKET, MOUNTING, MOTOR', []),
    ('PRT-0013 PLATE, BASE, 300 X 200', []),
])
def test_revision_words_are_found(name, words):
    assert revision_words(name) == words


def _rec(name, pn='', desc='', **kw):
    base = dict(id=name, name=name, part_number=pn, description=desc, material='6061-T6', material_soft=False,
                is_root=False, has_children=False, source_override='', kind_override='')
    base.update(kw)
    return base


def test_blank_fields_are_filled_from_the_name_and_count_as_made():
    rec = with_name_fields([_rec('FH-201_Flange_revA')])[0]
    assert rec['part_number'] == 'FH-201' and rec['description'] == 'Flange' and rec['number_from_name']
    assert classify(rec)['source'] == 'made' and classify(rec)['needs_number']    # an old number: ADR-174
    typed = with_name_fields([_rec('FH-201_Flange_revA', 'FH-201')])[0]
    assert classify(typed)['source'] == 'made' and classify(typed)['needs_number']
    assert bom_cells(rec) == {'pn': 'FH-201', 'desc': 'Flange', 'mfr': '', 'mat': '6061-T6'}


def test_fusion_fields_win_over_the_name():
    rec = with_name_fields([_rec('PRT-0012 BRACKET', 'PRT-0012', 'BRACKET, MOUNTING, MOTOR')])[0]
    assert rec['description'] == 'BRACKET, MOUNTING, MOTOR' and not rec.get('number_from_name')


def test_hardware_and_fastener_names_are_left_alone():
    recs = with_name_fields([_rec('SHCS M3x8'), _rec('SSH-M4-0.7 x 14', fastener_pn='SSH-M4-0.7 x 14 18-8 SS')])
    assert all(not r.get('number_from_name') for r in recs)
    assert preflight.check(recs[1:]) == [] or all('file name' not in p['problem'] for p in preflight.check(recs))


def _problems(records):
    return [(p['problem'], p['level']) for p in preflight.check(with_name_fields(records))]


def test_a_good_name_passes():
    assert _problems([_rec('PRT-0012 BRACKET, MOUNTING, MOTOR', 'PRT-0012', 'Bracket')]) == []


def test_name_with_a_revision_is_blocked():
    assert ('file name has a revision or version (revA); remove it in Fusion, the vault keeps the rev', 'block') \
        in _problems([_rec('FH-201_Flange_revA')])


def test_legacy_number_is_a_warning_only():
    assert ('legacy part number FH-201, not a vault number', 'warn') in _problems([_rec('FH-201 FLANGE')])


def test_name_without_number_or_description_is_blocked():
    got = _problems([_rec('COMPOUND'), _rec('FH-200', is_root=True, has_children=True)])
    assert ('file name must be "PRT-#### DESCRIPTION"', 'block') in got
    assert ('file name has no description, it must be "FH-200 DESCRIPTION"', 'block') in got


def test_fusions_time_stamp_is_never_shown_as_the_number():
    assert ('file name must be "PRT-#### Base plate"', 'block') in \
        _problems([_rec('TEST PLATE', '2026-12-22-07-48-20-931', 'Base plate')])


def test_a_linked_part_without_a_vault_number_says_where_to_fix_it():
    from srdp_lifecycle import flow
    plate = dict(_rec('BASE PLATE', '2026-12-22-07-48-20-931'), id='p', is_linked=True)
    assert flow.vault_blockers({'records': [plate]}) == ['1 part has no part number: BASE PLATE. ' + flow.NO_NUMBER]
    assert 'open its own design' in flow.NO_NUMBER and "maker's number" in flow.NO_NUMBER


def test_name_number_must_match_the_part_number():
    assert ('file name number PRT-0001 does not match part number PRT-0002', 'block') \
        in _problems([_rec('PRT-0001 PIN', 'PRT-0002', 'Pin')])


def test_description_order_is_advice():
    assert ('file name description reads best generic to specific, like "PLATE, SIDE"', 'warn') \
        in _problems([_rec('PRT-0005 Side Plate', 'PRT-0005', 'Side plate')])


def test_warnings_are_marked_in_the_editor_flags():
    work = {'checks': preflight.check(with_name_fields([_rec('FH-201 FLANGE')]))}
    assert 'FH-201 FLANGE: warning: legacy part number FH-201, not a vault number' in flow.flags(work)


def test_bom_rows_take_number_and_description_from_the_name(tmp_path):
    flow.write_work(str(tmp_path), {'records': [_rec('FH-201_Flange_revA'), _rec('COMPOUND')]})
    rows = [{'component_name': 'FH-201_Flange_revA', 'description': 'FH-201_Flange_revA', 'part_number': ''},
            {'component_name': 'COMPOUND', 'description': 'COMPOUND', 'part_number': ''}]
    out = with_part_numbers(rows, str(tmp_path))
    assert (out[0]['part_number'], out[0]['description']) == ('FH-201', 'Flange')
    assert (out[1]['part_number'], out[1]['description']) == ('', 'COMPOUND')


def test_bom_rows_from_a_step_alone_still_read_the_name(tmp_path):
    rows = [{'component_name': 'FH-202_Strut_revA', 'description': 'FH-202_Strut_revA', 'part_number': ''}]
    out = with_part_numbers(rows, str(tmp_path))
    assert (out[0]['part_number'], out[0]['description']) == ('FH-202', 'Strut')


def test_a_name_that_is_only_the_number_still_counts_as_numbered():
    rec = with_name_fields([_rec('FH-200', is_root=True, has_children=True)])[0]
    assert rec['part_number'] == 'FH-200' and not classify(rec)['blank']
    assert ('no part number', 'block') not in _problems([_rec('FH-200', is_root=True, has_children=True)])


def test_many_bad_names_get_one_line_that_fixes_them_all():
    recs = [{'id': str(i), 'name': 'Lid %d' % i, 'part_number': 'PRT-%04d' % i, 'description': '', 'material': 'PLA',
             'is_root': False, 'has_children': False} for i in (1, 2, 3)]
    work = {'records': recs, 'checks': []}
    assert flow.flags(work) == ['Click SR Drawing in Fusion again and approve the new names in the window that opens']
    linked = [dict(r, is_linked=True) for r in recs]            # renamed in their own designs
    assert flow.fix_note({'records': linked}) == ''


def test_a_time_stamp_fusion_made_up_is_no_maker_number():
    from srdp_lifecycle.part_numbers import bom_cells, classify, is_blank
    piece = {'name': 'Pin1Body', 'part_number': '2026-09-08-17-50-23-663_12'}      # one of many in an imported STEP
    assert bom_cells(piece)['mfr'] == '' and bom_cells(piece)['pn'] == ''
    assert classify(piece) == {'source': 'bought', 'kind': None, 'needs_number': False, 'blank': True}
    assert [p['problem'] for p in preflight.check([dict(piece, id='1', description='x')])] == ['no maker number']
    new = classify({'name': 'Plate', 'part_number': '2026-09-08-17-50-23-663'})     # a component made in Fusion
    assert new['source'] == 'made' and new['needs_number']
    assert not is_blank('2026-09-08_1', 'Plate')


def test_a_number_fusion_dropped_comes_back_from_the_name():
    """Closed without a save after a rename: the name kept PRT-0041, Fusion's Part Number went back to "LONG RAIL"."""
    from srdp_lifecycle.part_numbers import bom_cells, classify, lost_numbers
    rail = {'id': 'a', 'name': 'PRT-0041 RAIL, LONG', 'part_number': 'LONG RAIL', 'description': ''}
    read = with_name_fields([rail])[0]
    assert classify(read)['source'] == 'made' and not classify(read)['needs_number']
    assert (bom_cells(read)['pn'], bom_cells(read)['desc'], bom_cells(read)['mfr']) == ('PRT-0041', 'RAIL, LONG', '')
    assert lost_numbers([rail]) == {'a': 'PRT-0041'}                           # written into Fusion again
    assert lost_numbers([dict(rail, is_linked=True)]) == {}                    # numbered in its own design
    assert lost_numbers([dict(rail, part_number='PRT-0041')]) == {}
    other = dict(rail, part_number='PRT-0050')                                 # two numbers of ours: said, never guessed
    assert with_name_fields([other])[0]['part_number'] == 'PRT-0050' and lost_numbers([other]) == {}
    bought = dict(rail, name='Rail', part_number='LONG RAIL')
    assert classify(with_name_fields([bought])[0])['source'] == 'bought'


def test_many_parts_with_the_same_problem_share_one_line_in_the_editor():
    """Work Fusion, 2026-12-23: next to the sheet's one line, every part still had its own."""
    def work(count):
        checks = [{'component': 'PLATE', 'id': '1', 'problem': 'no material', 'level': 'block'}]
        return {'checks': checks + [{'component': 'ROD %d' % i, 'id': str(i), 'problem': 'no part number', 'level': 'block'}
                                    for i in range(count)]}
    assert len(flow.flags(work(6))) == 7
    assert flow.flags(work(8)) == ['PLATE: no material', '8 parts: no part number (ROD 0, ROD 1, ROD 2, ROD 3, ROD 4 and 3 more)']


def test_the_name_asked_for_has_the_number_kind_of_the_part():
    def asked(**kw):
        return [p['problem'] for p in preflight.check([_rec('FRAME', desc='FRAME', **kw)]) if p['problem'].startswith('file name must')]
    assert asked(is_root=True, has_children=True) == ['file name must be "ASY-#### FRAME"']
    assert asked(has_children=True) == ['file name must be "SUB-#### FRAME"']
    assert asked() == ['file name must be "PRT-#### FRAME"']
