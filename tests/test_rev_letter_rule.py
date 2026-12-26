"""ADR-318: a changed material, BOM part number or quantity takes a new rev letter, as ADR-153 has it, and sparkCAD says which."""
import json

import pytest

from drawing_editor.session import Session
from sheet2d.bomlink import typed_beside
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from srdp_lifecycle import flow, vault_client
from srdp_lifecycle.handover import build, use_typed_numbers
from test_same_model_keeps_letter import _editor, _step, release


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
    with pytest.raises(ValueError, match='The material changed since Rev A, so this is Rev B: click New rev, then save again'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert 'The material changed since Rev A, so this is Rev B; click New rev' in ses.part_checks()
    assert ses.command('new_rev', {'by': 'DG', 'desc': 'Material'})['rev'] == 'B'
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and not ses.rev_problem()
    # the released STEP goes with the question as with the save, or sparkCAD would see another model
    assert asked[-1]['step_sha256'] == ses.vault_client._load()['uploads'][-1]['step_sha256']


@pytest.mark.parametrize('z, what', [('1.', 'A thread'), ('2.', 'The model and a thread')])
def test_a_thread_is_said_once_and_a_changed_shape_with_it(tmp_path, monkeypatch, z, what):
    """Work Fusion, 2026-12-25: "A thread and a thread changed", and nothing about the plate that got thicker too."""
    import sheet2d.drawingdiff as drawingdiff
    ses, _asked_, _say = _asked(tmp_path, monkeypatch, _says(needsLetter=True, drawingLetter='B', changes='a thread'), {'at': '09:00', 'z': z})
    monkeypatch.setattr(drawingdiff, 'reasons', lambda change, props: ['thread'])
    ses._look_at_rev()
    assert ses.rev_problem() == '%s changed since Rev A, so this is Rev B: click New rev' % what


@pytest.mark.parametrize('z, changes, line', [
    ('2.', None, 'The model changed since Rev A, so this is Rev B: click New rev'),
    ('2.', 'the material', 'The material changed since Rev A, so this is Rev B: click New rev'),
    ('1.', None, 'This change is Rev B: click New rev')])
def test_a_shape_sparkcad_gives_no_words_for_is_said(tmp_path, monkeypatch, z, changes, line):
    """Work Fusion, 2026-12-25: a thicker plate said only "This change is Rev C"."""
    ses, _asked_, _say = _asked(tmp_path, monkeypatch, _says(needsLetter=True, drawingLetter='B', changes=changes), {'at': '09:00', 'z': z})
    ses._look_at_rev()
    assert ses.rev_problem() == line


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


def _part(tmp_path, monkeypatch, before=None):
    """An editor on a part released with the note BLACK ANODIZE; its sparkCAD finds nothing changed. before(ses): what else the released drawing has."""
    ses, asked, _say = _asked(tmp_path, monkeypatch, _says())
    number = ses.work['records'][0]['part_number']
    key = ses.command('add_note', {'text': 'BLACK ANODIZE'})['key']
    if before:
        before(ses)
    release(ses.vault_client, number, ses.doc, 'finish.srdrawing')

    sent, upload = [], ses.vault_client.upload
    ses.vault_client.upload = lambda folder, handover: sent.append(handover) or upload(folder, handover)
    return ses, asked, key, sent


def _save(ses):
    return ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']


def test_only_the_engineer_knows_what_changed_words_mean(tmp_path, monkeypatch):
    ses, asked, key, sent = _part(tmp_path, monkeypatch)
    ses.command('edit_note', {'key': key, 'text': 'CLEAR ANODIZE'})
    words = [{'was': 'BLACK ANODIZE', 'now': 'CLEAR ANODIZE'}]
    info = ses.command('new_rev_info', {})
    assert info['blocked'] and info['ask_words'] == words and asked[-1]['letter_reason'] == 'clerical'     # asks about the rest
    out = _save(ses)
    assert not out['uploaded'] and out['ask_words'] == words and not sent
    ses.command('words_mean', {'meaning': 'finish'})
    with pytest.raises(ValueError, match='The finish changed since Rev A, so this is Rev B: click New rev, then save again'):
        _save(ses)
    info = ses.command('new_rev_info', {})
    assert info['next'] == 'B' and not info['blocked']
    assert ses.command('new_rev', {'by': 'DG', 'desc': 'Clear'})['rev'] == 'B'
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    assert _save(ses)['uploaded'] and sent[-1]['letter_reason'] == 'finish' and not ses.rev_problem()
    # sparkCAD reads the newest save only: every save of this change says it again, also after the drawing was closed
    again = Session(json.loads(json.dumps(ses.doc)), path=ses.path, work=ses.work)
    again.vault_client, again.open_web = ses.vault_client, ses.open_web
    assert _save(again)['uploaded'] and sent[-1]['letter_reason'] == 'finish'
    ses.command('edit_note', {'key': key, 'text': 'black  anodize'})      # put back: the letter has no reason any more
    with pytest.raises(ValueError, match='Rev B is not needed. Nothing that takes a letter changed since Rev A.*Remove beside Rev B'):
        _save(ses)
    ses.command('remove_rev', {'rev': 'B'})
    assert _save(ses)['uploaded'] and sent[-1]['letter_reason'] == 'clerical' and 'letter_words' not in sent[-1]


def test_a_spelling_fix_goes_out_as_a_decimal_and_the_approver_sees_it(tmp_path, monkeypatch):
    ses, _asked_, key, sent = _part(tmp_path, monkeypatch)
    ses.command('edit_note', {'key': key, 'text': 'BLACK ANODISE'})
    ses.command('words_mean', {'meaning': 'clerical'})
    assert 'the same as Rev A' in ses.command('new_rev_info', {})['reason']
    assert _save(ses)['uploaded'] and sent[-1]['letter_reason'] == 'clerical'
    assert sent[-1]['letter_words'] == [{'was': 'BLACK ANODIZE', 'now': 'BLACK ANODISE'}]
    ses.command('edit_note', {'key': key, 'text': 'CLEAR ANODIZE'})        # the answer was about other words
    assert _save(ses)['ask_words'] == [{'was': 'BLACK ANODIZE', 'now': 'CLEAR ANODIZE'}]
    with pytest.raises(ValueError, match='say one of'):
        ses.command('words_mean', {'meaning': 'nothing'})


@pytest.mark.parametrize('now,why', [('ANODIZE BLACK 0.02 MM', 'note'), ('BLACK ANODIZE \u00b0', 'note')])
def test_another_number_or_sign_in_a_note_is_never_spelling(tmp_path, monkeypatch, now, why):
    ses, _asked_, key, sent = _part(tmp_path, monkeypatch)
    ses.command('edit_note', {'key': key, 'text': now})
    assert ses.command('new_rev_info', {})['next'] == 'B'
    with pytest.raises(ValueError, match='changed since Rev A, so this is Rev B: click New rev'):
        _save(ses)
    ses.command('new_rev', {'by': 'DG', 'desc': 'Note'})
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    assert _save(ses)['uploaded'] and sent[-1]['letter_reason'] == why


def test_without_a_released_drawing_to_compare_with_it_is_a_letter(tmp_path, monkeypatch):
    ses, asked, _key, sent = _part(tmp_path, monkeypatch)
    ses.vault_client.released_drawing = lambda n: None
    ses.vault_client.next_rev = lambda record: asked.append(record) or None
    with pytest.raises(ValueError, match='no editable drawing of Rev A to compare with, so this is Rev B: click New rev'):
        _save(ses)
    ses.command('new_rev', {'by': 'DG', 'desc': 'Checked'})
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    assert _save(ses)['uploaded'] and sent[-1]['letter_reason'] == 'unknown'

    def broken(_number):
        raise vault_client.VaultError('no answer')
    ses.vault_client.released_drawing = broken
    with pytest.raises(ValueError, match='no answer'):                     # nothing goes out unseen
        _save(ses)
    assert 'letter_reason' in flow.VAULT_SAVE_FIELDS and 'letter_words' in flow.VAULT_SAVE_FIELDS


def test_the_letter_after_z(tmp_path, monkeypatch):
    from sheet2d.revs import next_letter
    assert [next_letter(x) for x in ('H', 'K', 'N', 'P', 'Z', 'AA', 'AH', 'AZ')] == ['J', 'M', 'P', 'R', 'AA', 'AB', 'AJ', 'BA']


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


def test_every_save_has_its_own_pdf_and_says_what_it_was_made_from(tmp_path, monkeypatch):
    """ADR-319: a model change no view shows would else give the same PDF for two models. The words sparkCAD checks are the ones
    in the PDF."""
    pypdf = pytest.importorskip('pypdf')
    ses, _asked_, _key, sent = _part(tmp_path, monkeypatch)
    shas = []
    for _ in range(2):
        assert _save(ses)['uploaded']
        shas.append(next(f['sha256'] for f in sent[-1]['files'] if f['role'] == 'drawing_pdf'))
    assert shas[0] != shas[1]
    pdf = pypdf.PdfReader(ses.exports['pdf'])
    number = sent[-1]['part_number']
    assert pdf.metadata.title == number and pdf.metadata.subject == 'Made from STEP SHA-256 ' + sent[-1]['step_sha256']
    pages = sent[-1]['stamp_map']['pages']
    assert len(pages) == len(pdf.pages) and all(p['fields']['part_number']['text'] == number for p in pages)
    assert all(number in page.extract_text() for page in pdf.pages)
    assert [f['role'] for f in sent[-1]['files']].count('step') == 1


def test_a_drawing_with_another_number_is_not_sent(tmp_path, monkeypatch):
    ses, _asked_, _key, sent = _part(tmp_path, monkeypatch)
    ses.doc['properties']['pn'] = 'PRT-0999'
    with pytest.raises(ValueError, match='the title block says PRT-0999, but this is '):
        _save(ses)
    assert not sent
