"""ADR-260 (was ADR-216): a description changed on sparkCAD's Data Card is offered and written into the Fusion file on
approval; left out, the save goes on and the file's own text wins. A linked part says where to do it, and a file Fusion
would not update stops Save to vault."""
import json
import os

import drawing_job
from fake_vault import FakeVault
from srdp_lifecycle import flow, naming, part_numbers, preflight, vault_sync
from test_rename_in_fusion import RenameSide, _finish


def _named(tmp_path, descriptions, edits=True):
    """A design already named and numbered, and what sparkCAD says about its two items."""
    vault = FakeVault(str(tmp_path / 'vault'), ('ASY-0001', 'PRT-0001'))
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


def _card_notes(data):
    return [(c['problem'], c['level']) for c in data['checks'] if 'Data Card' in c['problem']]


def test_not_now_lets_the_save_go_on_and_the_files_own_text_wins(tmp_path):
    side, work = _named(tmp_path, {'PRT-0001': 'BRACKET, MOTOR'})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert [r['stops'] for r in state['rows']] == [False]
    data = _finish(drawing_job.answered(state, None), work, side)
    assert flow.vault_blockers(data) == [] and flow.fix_note(data) == ''
    assert data['records'][1]['description'] == 'BRACKET'
    assert _card_notes(data) == [('sparkCAD\'s Data Card has the description "BRACKET, MOTOR". To use it, click SR Drawing '
                                  'again and approve it; Save to vault replaces it with the model\'s', 'warn')]


def _edits(side, edits):
    with open(side.client._state_path(), encoding='utf-8') as f:
        state = json.load(f)
    with open(side.client._state_path(), 'w', encoding='utf-8') as f:
        json.dump(dict(state, card_edits=edits), f)


def test_only_what_was_changed_on_the_card_comes_down(tmp_path):
    """A description changed in Fusion after the last save is newer than the card's: it goes up, nothing is asked."""
    side, work = _named(tmp_path, {'ASY-0001': 'OLD FRAME', 'PRT-0001': 'OLD BRACKET'})
    _edits(side, {'PRT-0099': {'description': 'OTHER'}})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert state['phase'] != 'approve'
    data = _finish(state, work, side)
    assert _card_notes(data) == [] and flow.vault_blockers(data) == []


def test_a_marked_card_change_is_offered_and_written(tmp_path):
    side, work = _named(tmp_path, {'ASY-0001': 'OLD FRAME'})
    _edits(side, {'PRT-0001': {'description': 'BRACKET, MOTOR'}})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert [(r['id'], r['description'], r['source']) for r in state['rows']] == [('b', 'BRACKET, MOTOR', 'sparkCAD')]
    _finish(drawing_job.answered(state, {'b': {'description': 'BRACKET, MOTOR'}}), work, side)
    assert side.names['b']['description'] == 'BRACKET, MOTOR'


def test_a_linked_part_says_where_it_is_done_and_nothing_else_is_marked():
    recs = [dict(id='r', name='ASY-0001 FRAME', part_number='ASY-0001', description='FRAME', is_root=True, has_children=True, material='Steel'),
            dict(id='b', name='PRT-0001 BRACKET', part_number='PRT-0001', description='BRACKET', is_linked=True, material='Steel'),
            dict(id='s', name='M5 screw', part_number='91290A', description='SCREW'),
            dict(id='n', name='Lid', part_number='', description='LID')]
    marked = vault_sync.mark(recs, {'ASY-0001': 'frame', 'PRT-0001': 'BRACKET, MOTOR', '91290A': 'X', '': 'Y'})
    assert [r.get(vault_sync.FIELD) for r in marked] == [None, 'BRACKET, MOTOR', None, None]
    assert naming.proposals(marked) == []                       # a linked part is renamed in its own design
    assert not [l for l in flow.vault_blockers({'records': marked}) if 'BRACKET, MOTOR' in l]
    (line,) = [c['problem'] for c in preflight.check(marked) if 'Data Card' in c['problem']]
    assert line == 'sparkCAD\'s Data Card has the description "BRACKET, MOTOR". To use it, open its own design and click SR Drawing'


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
    rail = dict(id='m', name='MGN12H Linear Carriage', part_number='MGN12H', description='Carriage', is_linked=True, material='')
    assert part_numbers.classify(part_numbers.with_name_fields([root, rail])[1])['source'] == 'bought'
    assert flow.vault_blockers({'records': [root, rail]}) == []
    assert part_numbers.counted_as_bought([root, rail]) == [{'name': 'MGN12H Linear Carriage', 'number': 'MGN12H'}]
    (line,) = flow.vault_blockers({'records': [root, dict(rail, part_number='', material='Steel')]})
    assert "A bought part: type its maker's number in Fusion's Part Number" in line


def test_a_wrong_file_name_still_stops_the_save_and_is_fixed_with_sparkcads_text():
    rec = dict(id='r', name='poop', part_number='PRT-0034', description='', material='Steel', is_root=True)
    marked = vault_sync.mark([rec], {'PRT-0034': 'BRACKET, MOTOR'})
    bare, line = flow.vault_blockers({'records': marked})
    assert bare.startswith('1 part has no description: poop.') and line.startswith('poop: file name')
    (row,) = naming.proposals(part_numbers.with_name_fields(marked))
    assert (row['description'], row['source'], row['stops']) == ('BRACKET, MOTOR', 'sparkCAD', True)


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
