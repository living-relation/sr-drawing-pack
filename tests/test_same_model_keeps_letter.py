"""ADR-191: a drawing-only change keeps its rev letter, also when Fusion wrote the same model out again; a rev started by
mistake can be taken off."""
import hashlib
import os

import pytest

from drawing_editor.session import Session
from fake_vault import FakeVault
from generate_sheet import build_drawing
from sheet2d.commands import execute
from sheet2d.drawingfile import model_fingerprint, same_model, write_drawing_file
from sheet2d.sample import build_sample
from srdp_lifecycle import flow, vault_client
from test_drawing_job import Side, _run

STEP = ("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AUTOMOTIVE_DESIGN'));\n/* time_stamp */ '%s'\nENDSEC;\nDATA;\n"
        "#1=PRODUCT('PRT-0001','PRT-0001 MOUNT%s','%s',(#3));\n#2=CARTESIAN_POINT('',(0.,0.,%s));\nENDSEC;\n")


def _step(path, at='10:00', version='', desc='MOUNT', z='1.'):
    with open(str(path), 'w', encoding='ascii', newline='\n') as f:
        f.write(STEP % (at, version, desc, z))
    return str(path)


def test_the_same_model_written_twice_is_one_model(tmp_path):
    a = _step(tmp_path / 'a.step')
    assert same_model(a, _step(tmp_path / 'b.step', at='11:00', version=' v2'))
    assert not same_model(a, _step(tmp_path / 'c.step', z='2.'))
    d = _step(tmp_path / 'd.step', desc='BRACKET')
    assert not same_model(a, d)
    assert same_model(a, d, 'PRT-0001') and not same_model(a, d, 'PRT-0002')          # only the part's own words (ADR-339)
    assert not same_model(a, _step(tmp_path / 'e.step', desc='BRACKET', z='2.'), 'PRT-0001')


def test_a_description_gone_or_typed_in_fusion_is_not_a_changed_model(tmp_path):
    a, b = _step(tmp_path / 'a.step'), _step(tmp_path / 'b.step')
    with open(b, encoding='ascii') as f:
        text = f.read().replace("'MOUNT',(#3)", '$,(#3)')           # how Fusion writes a part without a description
    with open(b, 'w', encoding='ascii', newline='\n') as f:
        f.write(text)
    assert '$,(#3)' in text and model_fingerprint(a) == model_fingerprint(b)
    assert model_fingerprint(a) != model_fingerprint(_step(tmp_path / 'c.step', z='2.'))


COMMENT = ("ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n/* the shop's plate */\n#1=PRODUCT('A /* no comment */','it''s',$,(#3));\n"
           "#2=CARTESIAN_POINT('',(%s,0.,0.));\n/* 'end' */\nENDSEC;\n")


def test_an_apostrophe_in_a_comment_hides_no_geometry(tmp_path):
    def step(name, text):
        (tmp_path / name).write_text(text, encoding='ascii', newline='\n')
        return str(tmp_path / name)
    one, moved = step('a.step', COMMENT % '1.'), step('b.step', COMMENT % '2.')
    assert model_fingerprint(one) != model_fingerprint(moved) and not same_model(one, moved)
    bare = step('c.step', (COMMENT % '1.').replace("/* the shop's plate */", '').replace("/* 'end' */", ''))
    assert same_model(one, bare)
    # sparkCAD's vault has a test with this same text and value: both sides must give one fingerprint
    assert model_fingerprint(one) == 'e484a28aa44be4552940bc1ea35432511338de60ac8bff7c02739b63b8cd4803'


def release(vault, number, doc, name='released.srdrawing'):
    """sparkCAD holds `doc` as the editable drawing of the released rev of `number`."""
    path = os.path.join(vault.folder, name)
    write_drawing_file(path, doc)
    with open(path, 'rb') as f:
        there = {'path': name, 'sha256': hashlib.sha256(f.read()).hexdigest()}
    vault.released_drawing = lambda n: there if n == number else None


def _editor(tmp_path, monkeypatch, released, rev='A'):
    """An editor on a saved work folder whose item sparkCAD released with the model `released` and this drawing."""
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    vault = FakeVault(str(tmp_path / 'fv'))
    side = Side(tmp_path, client=vault)
    side.renamed = True
    work = str(tmp_path / 'work')
    _run(work, side)
    rec = flow.load_work(work)
    _step(rec['step'], at='12:00')
    number = rec['records'][0]['part_number']
    os.makedirs(vault.folder, exist_ok=True)
    there = _step(os.path.join(vault.folder, 'released.step'), **released)
    with open(there, 'rb') as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    vault.models = {number: {'rev': rev, 'path': 'released.step', 'sha256': sha}}
    vault.released = {number: {'A': '2026-12-21'}}
    doc = execute(build_drawing(work), 'new_rev', {'by': 'DG'})['document']
    doc = execute(doc, 'approve_rev', {'rev': 'A', 'date': '2026-12-21'})['document']
    doc['properties']['pn'] = number
    ses = Session(doc, path=os.path.join(work, 'drawing.json'), work=rec)
    ses.vault_client = vault
    release(vault, number, ses.doc)
    ses.open_web = lambda url: True
    return ses, sha


def test_a_drawing_only_change_sends_the_released_model_again(tmp_path, monkeypatch):
    ses, sha = _editor(tmp_path, monkeypatch, {'at': '09:00'})
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and 'New rev' not in out['message']
    assert ses.vault_client._load()['uploads'][-1]['step_sha256'] == sha
    with open(ses.work['step'], 'rb') as f:
        assert hashlib.sha256(f.read()).hexdigest() != sha          # the read from Fusion is left as it is


def test_new_rev_is_refused_while_the_model_is_the_released_one(tmp_path, monkeypatch):
    ses, _sha = _editor(tmp_path, monkeypatch, {'at': '09:00'})
    info = ses.command('new_rev_info', {})
    assert info['blocked'] and 'the same as Rev A' in info['reason'] and info['reason'].endswith('as A.01.')
    with pytest.raises(ValueError, match='the same as Rev A'):
        ses.command('new_rev', {'by': 'DG', 'desc': 'Note added'})


def test_a_rev_already_started_says_how_to_take_it_off(tmp_path, monkeypatch):
    ses, _sha = _editor(tmp_path, monkeypatch, {'at': '09:00'})
    ses._engine('new_rev', {'by': 'DG', 'desc': 'Note added'})
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    with pytest.raises(ValueError, match='Rev B is not needed.*click Remove beside Rev B'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    ses.command('remove_rev', {'rev': 'B'})
    assert ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']


def test_a_changed_model_still_takes_a_new_rev_and_says_when_it_is_missing(tmp_path, monkeypatch):
    ses, sha = _editor(tmp_path, monkeypatch, {'at': '09:00', 'z': '2.'})
    with pytest.raises(ValueError, match='The model changed since Rev A, so this is Rev B: click New rev, then save again'):
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert ses.command('new_rev_info', {})['next'] == 'B' and not ses.command('new_rev_info', {})['blocked']
    ses.command('new_rev', {'by': 'DG', 'desc': 'Longer'})
    ses.command('place_rev_mark', {'x': 100, 'y': 100})
    assert ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']
    assert ses.vault_client._load()['uploads'][-1]['step_sha256'] != sha


def test_the_approved_files_are_only_compared_with_and_do_not_stay_on_the_pc(tmp_path, monkeypatch):
    """ADR-338: sparkCAD is where files are seen."""
    import tempfile
    (tmp_path / 'temp').mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path / 'temp'))
    ses, _sha = _editor(tmp_path, monkeypatch, {'at': '08:00', 'z': '3.'})
    got, real = [], ses.vault_client.download
    ses.vault_client.download = lambda path, dest: got.append(path) or real(path, dest)
    for _ in range(2):
        assert ses.command('new_rev_info', {})['next'] == 'B'
    assert got == ['released.step', 'released.srdrawing', 'released.srdrawing']         # the model is not fetched twice
    assert not os.path.exists(os.path.join(ses.work['folder'], 'released')) and not os.listdir(str(tmp_path / 'temp'))


def test_no_answer_about_the_released_model_stops_nothing(tmp_path, monkeypatch):
    ses, _sha = _editor(tmp_path, monkeypatch, {'at': '09:00'})

    def down(_number):
        raise vault_client.VaultUnavailable('no answer')
    ses.vault_client.released_model = down
    assert not ses.command('new_rev_info', {})['blocked']


def test_remove_rev_takes_the_row_and_its_markers_and_never_an_approved_rev():
    doc = execute(build_sample(), 'new_rev', {'by': 'DG', 'desc': 'Clamp hole moved'})['document']
    letter = doc['revlog'][-1]['rev']
    doc = execute(doc, 'place_rev_mark', {'x': 100, 'y': 100})['document']
    out = execute(doc, 'remove_rev', {'rev': letter})
    assert out['result']['markers'] == 1 and letter not in [r['rev'] for r in out['document']['revlog']]
    assert out['document']['properties']['rev'] == out['document']['revlog'][-1]['rev']
    with pytest.raises(ValueError, match='not approved yet'):
        execute(out['document'], 'remove_rev', {'rev': out['document']['revlog'][-1]['rev']})


def test_the_released_model_is_not_used_after_a_rollback():
    files = [{'file_name': 'PRT-0001.step', 'path': 'makers/x.step', 'sha256': 'a' * 64, 'stored': True}]
    item = {'vault_id': 'PRT-0001', 'rev': 'A.01', 'released': {'files': files}, 'revisions': [{'rev': 'A'}, {'rev': 'A.01'}]}
    vault = vault_client.HttpVault('https://vault.example')
    vault._rpc = lambda _name, _args: [item]
    assert vault.released_model('PRT-0001') == {'rev': 'A.01', 'path': 'makers/x.step', 'sha256': 'a' * 64}
    item['revisions'].append({'rev': 'B'})
    assert vault.released_model('PRT-0001') is None
