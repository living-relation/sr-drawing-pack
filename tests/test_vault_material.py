"""ADR-224, ADR-260: a material changed on sparkCAD's Data Card reaches the Fusion part on one approval, when Fusion has a
material of that name. Left out, or unknown to Fusion, it is a note and the save sends the model's own."""
import json
import os

import drawing_job
from fake_vault import FakeVault
from srdp_lifecycle import flow, handover, materials, preflight, vault_client, vault_sync
from test_rename_in_fusion import RenameSide, _finish

LIBRARY = ('Aluminum 6061', 'Brass', 'Nylon 6')


class MaterialSide(RenameSide):
    def has_material(self, name):
        self.calls.append('has ' + name)
        return name in LIBRARY

    def write_material(self, cid, name, replace=False):
        assert cid == 'b' and replace, 'sparkCAD\'s material replaces the one in Fusion'
        self.calls.append('write_material')
        self.material = name
        return []


def _side(tmp_path, told):
    vault = FakeVault(str(tmp_path / 'vault'), ('ASY-0001', 'PRT-0001'))
    os.makedirs(vault.folder)
    with open(vault._state_path(), 'w', encoding='utf-8') as f:
        json.dump({'counters': {}, 'issued': {}, 'uploads': [], 'materials': told}, f)
    side = MaterialSide(tmp_path, client=vault)
    side.reads, side.waits = 3, -1
    side.pn = {'r': 'ASY-0001', 'b': 'PRT-0001'}
    side.names = {'r': {'name': 'ASY-0001 FRAME', 'description': 'FRAME'}, 'b': {'name': 'PRT-0001 BRACKET', 'description': 'BRACKET'}}
    return side, str(tmp_path / 'work')


def test_a_material_changed_in_sparkcad_is_set_in_fusion_after_one_approval(tmp_path):
    side, work = _side(tmp_path, {'PRT-0001': 'Brass', 'ASY-0001': 'Brass', 'PRT-0099': 'Gold'})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert state['phase'] == 'approve'
    (row,) = state['rows']
    assert (row['id'], row['rename'], row['needs_material'], row['vault_material'], row['material_now']) == \
        ('b', False, False, 'Brass', 'Aluminum 6061')
    assert [c for c in side.calls if c.startswith('has ')] == ['has Brass']      # an assembly has no material of its own
    data = _finish(drawing_job.answered(state, {'b': {'description': 'BRACKET', 'material': ''}}), work, side)
    assert side.material == 'Brass' and side.calls.index('write_material') < side.calls.index('export_step')
    assert data['records'][1]['material'] == 'Brass' and 'vault_material' not in data['records'][1]
    assert flow.vault_blockers(data) == [] and flow.fix_note(data) == ''


def test_not_now_lets_the_save_go_on_with_the_models_own_material(tmp_path):
    side, work = _side(tmp_path, {'PRT-0001': 'Brass'})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    data = _finish(drawing_job.answered(state, None), work, side)
    assert side.material == 'Aluminum 6061'
    assert flow.vault_blockers(data) == [] and flow.fix_note(data) == ''
    (note,) = [p for p in data['checks'] if 'Data Card' in p['problem']]
    assert note['level'] == preflight.WARN and note['problem'].startswith('sparkCAD\'s Data Card has the material "Brass". ')


def test_a_material_fusion_does_not_have_is_a_note_and_the_save_goes_on(tmp_path):
    side, work = _side(tmp_path, {'PRT-0001': 'Unobtainium'})
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert state['phase'] != 'approve'
    data = _finish(state, work, side)
    assert flow.vault_blockers(data) == []
    (note,) = [p for p in data['checks'] if 'sparkCAD' in p['problem']]
    assert note['level'] == preflight.WARN and note['problem'] == \
        'sparkCAD\'s material "Unobtainium" is not in Fusion\'s libraries; Save to vault sends this one'


def test_the_same_material_or_no_card_change_asks_nothing(tmp_path):
    side, work = _side(tmp_path, {'PRT-0001': 'Aluminum 6061'})
    assert drawing_job.step(drawing_job.fresh_state(), work, side)['phase'] != 'approve'
    assert not [c for c in side.calls if c.startswith('has ')]


def _recs(**part):
    return [dict(id='r', name='ASY-0001 FRAME', part_number='ASY-0001', description='FRAME', is_root=True, has_children=True),
            dict(dict(id='b', name='PRT-0001 BRACKET', part_number='PRT-0001', description='BRACKET', material='Steel'), **part),
            dict(id='s', name='M5 screw', part_number='91290A', description='SCREW', material='Steel'),
            dict(id='f', name='Screw', part_number='PRT-0002', description='SCREW', material='Steel', fastener_pn='SSH-M5')]


def test_only_made_parts_with_a_vault_number_follow_and_a_linked_one_says_where():
    told = {'ASY-0001': 'Brass', 'PRT-0001': 'Brass', '91290A': 'Brass', 'PRT-0002': 'Brass'}
    recs = _recs(is_linked=True)
    changes = vault_sync.material_changes(recs, told, lambda name: True)
    assert changes == {'PRT-0001': {'name': 'Brass', 'in_fusion': True}}
    marked = vault_sync.mark_materials(recs, changes)
    assert [r.get(vault_sync.MATERIAL) for r in marked] == [None, 'Brass', None, None]
    assert materials.ask_rows(marked, []) == []                 # a linked part is set in its own design
    assert flow.vault_blockers({'records': marked}) == []
    (line,) = [c['problem'] for c in preflight.check(marked) if 'Data Card' in c['problem']]
    assert line.endswith('"Brass". To use it, open its own design and click SR Drawing')


def test_a_part_with_no_material_chosen_still_stops_and_takes_sparkcads():
    marked = vault_sync.mark_materials(_recs(material_soft=True), {'PRT-0001': {'name': 'Steel', 'in_fusion': True}})
    assert marked[1][vault_sync.MATERIAL] == 'Steel'            # nobody chose Steel in Fusion: sparkCAD's is still to set
    assert flow.vault_blockers({'records': marked}) == ['PRT-0001 BRACKET: no material']
    assert flow.fix_note({'records': marked}).endswith('approve sparkCAD\'s material in the window that opens')
    (row,) = materials.ask_rows(marked, [])
    assert (row['needs_material'], row['vault_material'], row['material_now'], row['stops']) == (False, 'Steel', '', True)


def test_no_vault_no_answer_or_an_older_sparkcad_changes_nothing():
    class Silent(object):
        def materials(self):
            raise vault_client.VaultUnavailable('no answer')

    class Client(vault_client.HttpVault):
        def __init__(self, answer):
            self.answer = answer

        def _rpc(self, name, args):
            assert (name, args) == ('scad_materials', {})
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
    assert vault_sync.told_materials(None) == {} and vault_sync.told_materials(Silent()) == {}
    assert vault_sync.told_materials(object()) == {}
    assert Client(vault_client.VaultRefused('no', 404, 'PGRST202 Could not find the function')).materials() == {}
    # only a material changed on the Data Card since the last save from Fusion drives; one from Fusion is left alone
    assert Client([{'vault_id': 'PRT-0001', 'material': 'Brass', 'edited': True},
                   {'vault_id': 'PRT-0002', 'material': 'Steel', 'edited': False}]).materials() == {'PRT-0001': 'Brass'}


def test_one_call_says_what_was_changed_on_the_card_and_an_older_sparkcad_is_asked_the_old_way():
    class Client(vault_client.HttpVault):
        def __init__(self, answers):
            self.answers = answers

        def _rpc(self, name, args):
            answer = self.answers[name]
            if isinstance(answer, Exception):
                raise answer
            return answer
    new = Client({'scad_card_edits': [{'vault_id': 'PRT-0001', 'description': 'LID', 'material': 'Brass'},
                                      {'vault_id': 'PRT-0002', 'material': ' ', 'description': None}]})
    assert new.card_edits() == {'PRT-0001': {'description': 'LID', 'material': 'Brass'}, 'PRT-0002': {}}
    assert vault_sync.card(new) == ({'PRT-0001': 'LID'}, True, {'PRT-0001': 'Brass'})
    old = Client({'scad_card_edits': vault_client.VaultRefused('no', 404, 'PGRST202'),
                  'scad_bundles': [{'vault_id': 'PRT-0001', 'description': 'LID'}],
                  'scad_set_description': vault_client.VaultRefused('no', 403, 'Item not found'),
                  'scad_materials': [{'vault_id': 'PRT-0001', 'material': 'Brass', 'edited': True}]})
    assert old.card_edits() is None
    assert vault_sync.card(old) == ({'PRT-0001': 'LID'}, True, {'PRT-0001': 'Brass'})
    down = Client({'scad_card_edits': vault_client.VaultUnavailable('no answer')})
    assert vault_sync.card(down) == ({}, False, {}) == vault_sync.card(None)


def test_the_save_tells_sparkcad_the_parts_chosen_material(tmp_path):
    step = tmp_path / 'p.step'
    step.write_text("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AP214'));\nENDSEC;\n")
    part = dict(id='b', name='PRT-0001 BRACKET', part_number='PRT-0001', description='BRACKET', material='Brass', is_root=True)
    assert handover.build(part, str(step))['material'] == 'Brass'
    assert handover.build(dict(part, material_soft=True), str(step))['material'] == ''      # Fusion's default: not chosen (ADR-318)
    assert 'material' not in handover.build(dict(part, part_number='ASY-0001', has_children=True), str(step))
