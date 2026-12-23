"""ADR-216: sparkCAD's data card drives Fusion. A description changed in sparkCAD reaches the Fusion file through the Rename
step, a linked part says where to do it, and a file Fusion would not update stops Save to vault."""
import json
import os

import drawing_job
from fake_vault import FakeVault
from srdp_lifecycle import flow, naming, part_numbers, vault_sync
from test_rename_in_fusion import RenameSide, _finish


def _named(tmp_path, descriptions, edits=True):
    """A design already named and numbered, and what sparkCAD says about its two items."""
    vault = FakeVault(str(tmp_path / 'vault'))
    os.makedirs(vault.folder)
    with open(vault._state_path(), 'w', encoding='utf-8') as f:
        json.dump({'counters': {}, 'issued': {}, 'uploads': [], 'descriptions': descriptions,
                   'edits_descriptions': edits}, f)
    side = RenameSide(tmp_path, client=vault)
    side.reads, side.waits = 3, -1       # all parts read; this part is not the file, so no file rename to wait for
    side.pn = {'r': 'ASY-0001', 'b': 'PRT-0001'}
    side.names = {'r': {'name': 'ASY-0001 FRAME', 'description': 'FRAME'}, 'b': {'name': 'PRT-0001 BRACKET', 'description': 'BRACKET'}}
    return side, str(tmp_path / 'work')


def test_a_description_changed_in_sparkcad_reaches_fusion_after_one_approval(tmp_path):
    side, work = _named(tmp_path, {'ASY-0001': 'Frame', 'PRT-0001': 'bracket, motor', 'PRT-0099': 'OTHER'})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert state['phase'] == 'approve'
    (row,) = state['rows']
    assert (row['id'], row['number'], row['description'], row['source']) == ('b', 'PRT-0001', 'BRACKET, MOTOR', 'sparkCAD')
    data = flow.load_work(work)
    assert data['vault_descriptions'] == {'ASY-0001': 'Frame', 'PRT-0001': 'bracket, motor'} and data['vault_drives']
    data = _finish(drawing_job.answered(state, {'b': {'description': row['description']}}), work, side)
    assert side.names['b'] == {'name': 'PRT-0001 BRACKET, MOTOR', 'description': 'BRACKET, MOTOR'}
    assert flow.vault_blockers(data) == []


def test_not_now_keeps_save_to_vault_closed_so_the_old_text_cannot_overwrite_sparkcad(tmp_path):
    side, work = _named(tmp_path, {'PRT-0001': 'BRACKET, MOTOR'})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    data = _finish(drawing_job.answered(state, None), work, side)
    assert flow.vault_blockers(data) == ['PRT-0001 BRACKET: file name and description must follow sparkCAD: "PRT-0001 BRACKET, MOTOR"']


def test_a_linked_part_says_where_it_is_done_and_nothing_else_is_marked():
    recs = [dict(id='r', name='ASY-0001 FRAME', part_number='ASY-0001', description='FRAME', is_root=True, has_children=True, material='Steel'),
            dict(id='b', name='PRT-0001 BRACKET', part_number='PRT-0001', description='BRACKET', is_linked=True, material='Steel'),
            dict(id='s', name='M5 screw', part_number='91290A', description='SCREW'),
            dict(id='n', name='Lid', part_number='', description='LID')]
    marked = vault_sync.mark(recs, {'ASY-0001': 'frame', 'PRT-0001': 'BRACKET, MOTOR', '91290A': 'X', '': 'Y'})
    assert [r.get(vault_sync.FIELD) for r in marked] == [None, 'BRACKET, MOTOR', None, None]
    assert naming.proposals(marked) == []                       # a linked part is renamed in its own design
    lines = flow.vault_blockers({'records': marked})      # the Lid has no number at all (ADR-226)
    bare, line = lines[0], [l for l in lines if 'BRACKET, MOTOR' in l][0]
    assert bare.startswith('1 part has no part number: Lid. ')
    assert line.endswith('"PRT-0001 BRACKET, MOTOR". Open its own design and click SR Drawing')


def test_no_vault_or_no_answer_changes_nothing():
    class Down(object):
        def descriptions(self):
            raise vault_sync.VaultError('down')
    assert vault_sync.told(None) == ({}, False) == vault_sync.told(Down()) == vault_sync.told(object())


def test_a_part_number_fusion_would_not_take_stops_the_save_and_names_the_click():
    recs = [dict(id='r', name='PRT-0034 PLATE', part_number='PRT-0034', fusion_number='PRT-0050', description='PLATE',
                 material='Steel', is_root=True)]
    (line,) = flow.vault_blockers({'records': recs})
    assert 'stays PRT-0034' in line and 'Remove from shared part number' in line
    assert part_numbers.shared_notes([dict(recs[0], fusion_number='2026-10-05-15-28-15-864')]) == []


def test_a_linked_bought_part_with_its_makers_number_never_stops_the_save():
    """An off-the-shelf part is a Fusion file of its own with the maker's number and no Spark number: listed as bought,
    no vault item, no material or file-name check. Without any number it is asked for, and the message says how."""
    root = dict(id='r', name='ASY-0001 FRAME', part_number='ASY-0001', description='FRAME', is_root=True, has_children=True)
    rail = dict(id='m', name='MGN12H Linear Carriage', part_number='MGN12H', description='', is_linked=True, material='')
    assert part_numbers.classify(part_numbers.with_name_fields([root, rail])[1])['source'] == 'bought'
    assert flow.vault_blockers({'records': [root, rail]}) == []
    assert part_numbers.counted_as_bought([root, rail]) == [{'name': 'MGN12H Linear Carriage', 'number': 'MGN12H'}]
    (line,) = flow.vault_blockers({'records': [root, dict(rail, part_number='', material='Steel')]})
    assert "A bought part: type its maker's number in Fusion's Part Number" in line


def test_one_line_not_two_when_the_name_is_wrong_and_sparkcad_has_the_description():
    rec = dict(id='r', name='poop', part_number='PRT-0034', description='', material='Steel', is_root=True)
    marked = vault_sync.mark([rec], {'PRT-0034': 'BRACKET, MOTOR'})
    assert flow.vault_blockers({'records': marked}) == [
        'poop: file name and description must follow sparkCAD: "PRT-0034 BRACKET, MOTOR"']
    (row,) = naming.proposals(part_numbers.with_name_fields(marked))
    assert (row['description'], row['source']) == ('BRACKET, MOTOR', 'sparkCAD')


def test_a_sparkcad_that_cannot_edit_a_description_only_gets_a_note_and_the_save_goes_on(tmp_path):
    """Before IAP 0274 sparkCAD's text is only what the last save sent, so Fusion's newer one must win."""
    side, work = _named(tmp_path, {'PRT-0001': 'BRACKET, MOTOR'}, edits=False)
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert state['phase'] != 'approve'                          # nothing to rename
    data = _finish(state, work, side)
    assert flow.vault_blockers(data) == [] and not data['vault_drives']
    assert [(c['problem'], c['level']) for c in data['checks'] if 'sparkCAD' in c['problem']] == [
        ('description differs from sparkCAD\'s "BRACKET, MOTOR"; Save to vault sends this one', 'warn')]


def test_the_server_is_asked_once_whether_it_can_edit_a_description():
    from srdp_lifecycle import vault_client

    class Client(vault_client.HttpVault):
        def __init__(self, answer):
            self.answer, self.asked = answer, 0

        def _rpc(self, name, args):
            assert name == 'scad_set_description' and args['p_item_id'].strip('0-') == ''      # names no item
            self.asked += 1
            raise self.answer
    old = Client(vault_client.VaultUnavailable('... it has no scad_set_description call yet (it needs ...)'))
    assert old.can_edit_descriptions() is False and old.can_edit_descriptions() is False and old.asked == 1
    assert Client(vault_client.VaultRefused('no', 404, 'PGRST202 Could not find the function')).can_edit_descriptions() is False
    assert Client(vault_client.VaultRefused('no', 403, 'Item not found')).can_edit_descriptions() is True
