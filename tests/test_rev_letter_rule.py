"""ADR-318: a changed material, BOM part number or quantity takes a new rev letter, as ADR-153 has it, and sparkCAD says which."""
import hashlib
import json
import os

import pytest

from drawing_editor.session import Session
from sheet2d.bomlink import typed_beside
from sheet2d.commands import execute
from sheet2d.drawingfile import write_drawing_file
from sheet2d.model import DrawingDocument
from srdp_lifecycle import flow, vault_client
from srdp_lifecycle.handover import build, use_typed_numbers
from test_same_model_keeps_letter import _editor, _step


def _says(**answer):
    """sparkCAD's answer to scad_addin_next_rev, for an unchanged item unless told otherwise."""
    return dict({'partNumber': 'PRT-0001', 'status': 'released', 'changeOpen': True, 'mine': True, 'releasedRev': 'A',
                 'nextLetter': 'B', 'nextDecimal': 'A.01', 'sameModel': True, 'needsLetter': False, 'releasesAs': 'A.01',
                 'drawingLetter': 'A', 'changes': None, 'ruleOn': True, 'why': ''}, **answer)


MATERIAL = dict(needsLetter=True, releasesAs='B', drawingLetter='B', changes='the material')


def _asked(tmp_path, monkeypatch, answer, released=None):
    """An editor on a released item, and the records sparkCAD was asked about."""
    ses, _sha = _editor(tmp_path, monkeypatch, released or {'at': '09:00'})
    asked, say = [], {'answer': answer}
    number = ses.work['records'][0]['part_number']
    ses.vault_client.next_rev = lambda record: asked.append(record) or (say['answer'] and dict(say['answer'], partNumber=number))
    return ses, asked, say


def test_another_material_on_the_same_shape_takes_the_next_letter(tmp_path, monkeypatch):
    ses, asked, _say = _asked(tmp_path, monkeypatch, _says(**MATERIAL))
    info = ses.command('new_rev_info', {})
    assert info['next'] == 'B' and not info['blocked']
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and 'The material changed since Rev A, so this is Rev B: click New rev before you submit it.' in out['message']
    assert 'The material changed since Rev A, so this is Rev B; click New rev' in ses.part_checks()
    assert ses.command('new_rev', {'by': 'DG', 'desc': 'Material'})['rev'] == 'B'
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and 'New rev' not in out['message'] and not ses.rev_problem()
    # the released STEP goes with the question as with the save, or sparkCAD would see another model
    assert asked[-1]['step_sha256'] == ses.vault_client._load()['uploads'][-1]['step_sha256']


def test_nothing_changed_still_keeps_the_letter(tmp_path, monkeypatch):
    ses, _asked_, _say = _asked(tmp_path, monkeypatch, _says())
    info = ses.command('new_rev_info', {})
    assert info['blocked'] and 'the same as Rev A' in info['reason'] and info['reason'].endswith('as A.01.')
    with pytest.raises(ValueError, match='the same as Rev A'):
        ses.command('new_rev', {'by': 'DG', 'desc': 'Note added'})
    ses._engine('new_rev', {'by': 'DG', 'desc': 'Note added'})
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    with pytest.raises(ValueError, match='Rev B is not needed.*click Remove beside Rev B on the Sheet tab, then save again'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    ses.command('remove_rev', {'rev': 'B'})
    assert ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']


def _finish(tmp_path, monkeypatch):
    """An editor on a part released with the note BLACK ANODIZE; sparkCAD counts a finish only when the record says so."""
    ses, asked, _say = _asked(tmp_path, monkeypatch, _says())
    number, folder = ses.work['records'][0]['part_number'], ses.vault_client.folder
    key = ses.command('add_note', {'text': 'BLACK ANODIZE'})['key']
    path = os.path.join(folder, 'released.srdrawing')
    write_drawing_file(path, ses.doc)
    with open(path, 'rb') as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    ses.vault_client.released_drawing = lambda n: {'path': 'released.srdrawing', 'sha256': sha} if n == number else None

    def answer(record):
        asked.append(record)
        said = dict(needsLetter=True, drawingLetter='B', changes='the finish') if record.get('letter_reason') == 'finish' else {}
        return _says(partNumber=number, **said)
    ses.vault_client.next_rev = answer
    sent, upload = [], ses.vault_client.upload
    ses.vault_client.upload = lambda folder, handover: sent.append(handover) or upload(folder, handover)
    return ses, asked, key, sent


def test_a_new_finish_is_a_note_and_the_engineer_says_so(tmp_path, monkeypatch):
    ses, asked, key, sent = _finish(tmp_path, monkeypatch)
    info = ses.command('new_rev_info', {})
    assert info['ask_finish'] and info['next'] == 'B' and 'every note is the same as on Rev A' in info['finish_note']
    with pytest.raises(ValueError, match='every note is the same as on Rev A'):
        ses.command('new_rev', {'by': 'DG', 'finish': True})
    ses.command('edit_note', {'key': key, 'text': 'CLEAR ANODIZE'})
    assert not ses.command('new_rev_info', {})['finish_note']
    with pytest.raises(ValueError, match='the same as Rev A'):            # the engineer said no
        ses.command('new_rev', {'by': 'DG', 'finish': False})
    assert ses.command('new_rev', {'by': 'DG', 'desc': 'Finish changed', 'finish': True})['rev'] == 'B'
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and sent[-1]['letter_reason'] == 'finish' and not ses.rev_problem()
    # sparkCAD reads the newest save only: every save of this change says it again, also after the drawing was closed
    again = Session(json.loads(json.dumps(ses.doc)), path=ses.path, work=ses.work)
    again.vault_client, again.open_web = ses.vault_client, ses.open_web
    assert again.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']
    assert len(sent) == 2 and sent[-1]['letter_reason'] == asked[-1]['letter_reason'] == 'finish'
    ses.command('edit_note', {'key': key, 'text': 'black  anodize'})      # put back: the letter has no reason any more
    with pytest.raises(ValueError, match='says the finish changed, but every note is the same as on Rev A.*Remove beside Rev B'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    ses.command('remove_rev', {'rev': 'B'})
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and 'letter_reason' not in sent[-1] and 'letter_reason' not in asked[-1]


def test_the_finish_reason_ends_with_its_letter(tmp_path, monkeypatch):
    ses, asked, key, _sent = _finish(tmp_path, monkeypatch)
    ses.command('edit_note', {'key': key, 'text': 'CLEAR ANODIZE'})
    ses.command('new_rev', {'by': 'DG', 'finish': True})
    ses._look_at_rev()
    assert asked[-1]['letter_reason'] == 'finish'
    number = ses.work['records'][0]['part_number']
    ses.vault_client.models[number]['rev'] = 'B'                           # released, and the drawing has not heard yet
    ses._look_at_rev()
    assert 'letter_reason' not in asked[-1]
    doc = execute(ses.doc, 'approve_rev', {'rev': 'B', 'date': '2026-12-24'})['document']
    assert 'letter_reason' not in doc['properties']
    # a drawing opened from the vault brings the last record along, never its reason
    assert 'letter_reason' in flow.VAULT_SAVE_FIELDS


def test_a_sparkcad_that_does_not_say_is_not_asked_about_the_finish(tmp_path, monkeypatch):
    ses, _asked_, _say = _asked(tmp_path, monkeypatch, None)
    assert 'ask_finish' not in ses.command('new_rev_info', {})


def test_after_a_roll_back_the_letter_used_before_is_skipped(tmp_path, monkeypatch):
    ses, _asked_, say = _asked(tmp_path, monkeypatch, _says(needsLetter=True, drawingLetter='C', nextLetter='C', nextDecimal=None))
    ses._engine('new_rev', {'by': 'DG', 'desc': 'Too early'})
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    with pytest.raises(ValueError, match='This change is Rev C: click Remove beside Rev B on the Sheet tab, then click New rev'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    ses.command('remove_rev', {'rev': 'B'})
    assert ses.command('new_rev_info', {})['next'] == 'C'
    assert ses.command('new_rev', {'by': 'DG', 'desc': 'Hole moved', 'rev': 'Q'})['rev'] == 'C'      # sparkCAD's, never a typed one


def test_a_sparkcad_that_does_not_say_changes_nothing(tmp_path, monkeypatch):
    ses, _asked_, say = _asked(tmp_path, monkeypatch, None)
    assert ses.command('new_rev_info', {})['blocked']                      # the same model, as before

    def down(_record):
        raise vault_client.VaultUnavailable('no answer')
    ses.vault_client.next_rev = down
    assert ses.command('new_rev_info', {})['blocked'] and not ses.rev_problem()
    assert ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']


def test_a_rebuild_asks_and_an_unfinished_drawing_can_ask_too(tmp_path, monkeypatch):
    ses, asked, _say = _asked(tmp_path, monkeypatch, _says(**MATERIAL))
    monkeypatch.setattr(flow, 'vault_blockers', lambda work: ['no material'])
    ses._look_at_rev()
    assert asked and ses.rev_problem().startswith('The material changed')
    ses.work['records'][0]['part_number'] = 'ASY-0099'                     # another item by now: the answer was not about it
    assert not ses.rev_problem()


def test_every_child_says_its_typed_makers_number_and_a_made_part_its_material(tmp_path):
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    rows = [{'component_name': 'Screw', 'description': 'Screw', 'part_number': 'SHCS-M4', 'mfr_pn': '', 'quantity': 4},
            {'component_name': 'Motor', 'description': 'Motor', 'part_number': '', 'mfr_pn': '57HS76', 'quantity': 1}]
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows, 'replace': True})['document']
    for desc, value in (('Screw', '91292A111'), ('Motor', '57HS77')):
        doc = execute(doc, 'edit_bom_row', {'key': next(r['key'] for r in doc['bom'] if r['desc'] == desc), 'mfr': value})['document']
    beside = typed_beside(DrawingDocument.from_dict(doc))
    assert beside == {'SHCS-M4': '91292A111'}                              # the motor's typed number is its part number (ADR-307)
    record = {'children': [{'part_number': 'SHCS-M4', 'source': 'bought'}, {'part_number': 'PRT-0007', 'source': 'made'}]}
    use_typed_numbers(record, {}, beside)
    assert [k['mfr'] for k in record['children']] == ['91292A111', '']
    use_typed_numbers(record, {}, {})
    assert [k['mfr'] for k in record['children']] == ['', '']              # taken off again: sparkCAD sees it
    step = _step(tmp_path / 'part.step')
    part = {'id': 'a', 'name': 'PLATE', 'part_number': 'PRT-0007', 'description': 'PLATE', 'is_root': True, 'material': 'Steel'}
    assert build(part, step)['material'] == 'Steel' and build(dict(part, material_soft=True), step)['material'] == ''


@pytest.mark.parametrize('error', ['has no scad_addin_next_rev call', None])
def test_the_question_to_sparkcad(error):
    sent = []

    class Vault(vault_client.HttpVault):
        def __init__(self):
            pass

        def _rpc(self, name, args):
            sent.append((name, args))
            if error:
                raise vault_client.VaultUnavailable('this server ' + error)
            return _says()
    got = Vault().next_rev({'part_number': 'PRT-0001'})
    assert sent == [('scad_addin_next_rev', {'p_record': {'part_number': 'PRT-0001'}})]
    assert got is None if error else got['drawingLetter'] == 'A'
