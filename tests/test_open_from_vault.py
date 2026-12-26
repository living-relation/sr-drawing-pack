"""ADR-112 (T4a): Open from vault in the drawing editor. The editable drawing and the
STEP it was drawn from come down, checked against their SHA-256, into a work folder; the editor opens the drawing
with its model, and Save to vault saves from that folder with the record the last save left. ADR-202: only an item that is
checked out to the engineer opens or takes a save; neither ever starts a change or checks out by itself."""
import hashlib
import json
import os

import pytest

from srdp_lifecycle import flow, package
from srdp_lifecycle import vault_client as vc
from fake_vault import FakeVault  # noqa: E402


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _saved(fake, number, files=None, extra=None):
    """A package saved into the fake vault as Save to vault leaves it: files plus `<number>.sparkcad.json`."""
    step = b'ISO-10303-21; STEP ' + number.encode()
    files = files if files is not None else {
        'step': ('%s.step' % number, step), 'drawing_pdf': ('%s.pdf' % number, b'%PDF-1'),
        'drawing_source': ('%s.srdrawing' % number, b'{"drawing": 1}')}
    folder = os.path.join(str(fake.folder) + '-pkg', number)
    os.makedirs(folder)
    entries = []
    for role, (name, data) in files.items():
        with open(os.path.join(folder, name), 'wb') as f:
            f.write(data)
        entries.append({'role': role, 'name': name, 'sha256': _sha(data),
                        'made_from': None if role == 'step' else _sha(step)})
    record = dict({'schema': 'sparkcad-handover', 'schema_version': 2, 'kind': number[:3], 'part_number': number,
                   'description': 'BRACKET', 'rev': None, 'status': 'ready', 'draft_reasons': [], 'step_sha256': _sha(step),
                   'files': entries, 'children': [], 'part_type': 'laser'}, **(extra or {}))
    if 'drawing_source' in files:
        record['drawing_source'] = files['drawing_source'][0]
    with open(os.path.join(folder, number + vc.HANDOVER_SUFFIX), 'w', encoding='utf-8') as f:
        json.dump(record, f)
    state = fake._load()
    state['issued'][number] = {'kind': number[:3], 'by': 'dan', 'at': ''}
    fake._save(state)
    fake.upload(folder, record)
    return record


@pytest.fixture
def fake(tmp_path):
    return FakeVault(str(tmp_path / 'vault'))


def test_open_brings_the_drawing_and_its_step_down(fake, tmp_path):
    record = _saved(fake, 'PRT-0017')
    out = flow.open_from_vault(fake, ' prt-0017 ', str(tmp_path / 'open'))
    folder = str(tmp_path / 'open' / 'PRT-0017')
    assert out['work'] == folder
    assert out['drawing'] == os.path.join(folder, 'PRT-0017.srdrawing')
    assert out['step'] == os.path.join(folder, 'vault-inputs', 'PRT-0017.step')
    with open(out['drawing'], 'rb') as f:
        assert f.read() == b'{"drawing": 1}'
    assert vc.sha256_file(out['step']) == record['step_sha256']
    assert 'checked out to you' in out['message'] and 'then check it in in sparkCAD' in out['message']
    work = flow.load_work(folder)
    assert work['step'] == out['step'] and work['vault_item']['part_number'] == 'PRT-0017'
    assert work['handover']['part_number'] == 'PRT-0017'


def test_the_record_for_check_in_is_the_saved_one_without_its_file_list(fake, tmp_path):
    record = _saved(fake, 'PRT-0017')
    work = flow.load_work(flow.open_from_vault(fake, 'PRT-0017', str(tmp_path / 'open'))['work'])
    rec = flow.handover_record(work)
    assert rec['part_number'] == 'PRT-0017' and rec['step_sha256'] == record['step_sha256']
    assert rec['kind'] == 'PRT' and rec['status'] == 'ready'
    assert not {'files', 'drawing_source', 'part_type', 'stamp_map'} & set(rec)   # each save writes these again


def test_save_to_vault_from_an_opened_drawing_keeps_it_checked_out(fake, tmp_path):
    _saved(fake, 'PRT-0017')
    out = flow.open_from_vault(fake, 'PRT-0017', str(tmp_path / 'open'))
    work = flow.load_work(out['work'])
    with open(out['drawing'], 'w', encoding='utf-8') as f:
        f.write('{"drawing": 2}')                                   # edited in the editor
    pdf = os.path.join(out['work'], 'PRT-0017.pdf')
    with open(pdf, 'wb') as f:
        f.write(b'%PDF-2')
    res = flow.save_to_vault(work, {'drawing_pdf': pdf, 'drawing_source': out['drawing']},
                             ['drawing_pdf', 'drawing_source'], {}, os.path.join(out['work'], 'packages'), fake,
                             part_type='laser')
    assert res['upload']['version'] == 2
    assert 'PRT-0017' in fake._load()['checked_out'] and 'It stays checked out to you' in res['message']
    sent = {e['role']: e for e in res['handover']['files']}
    assert set(sent) >= {'step', 'drawing_pdf', 'drawing_source'}
    assert sent['drawing_source']['made_from'] == res['handover']['step_sha256']
    assert res['handover']['part_type'] == 'laser'
    assert res['handover']['model_sha256'] == flow.ho.model_fingerprint(work['step'])     # ADR-200


def test_opened_again_the_older_copy_stays_only_with_work_the_vault_does_not_have(fake, tmp_path, monkeypatch):
    """ADR-338: no old rev stays on the PC, and no engineer's work is lost."""
    from srdp_lifecycle import existing
    monkeypatch.setattr(existing, 'root', lambda: str(tmp_path / 'links'))
    _saved(fake, 'PRT-0017')
    _saved(fake, 'PRT-0018')
    root = str(tmp_path / 'open')

    def draw(out, text):
        with open(out['drawing'], 'w', encoding='utf-8') as f:
            f.write(text)
        return out

    def old():
        return [n for n in sorted(os.listdir(root)) if '.old-' in n]
    flow.open_from_vault(fake, 'PRT-0017', root)
    out = flow.open_from_vault(fake, 'PRT-0017', root)
    assert not old() and os.path.isfile(out['drawing'])             # as it came down: gone
    existing.remember('PRT-0017', '', path=draw(out, 'saved')['drawing'], vault_sha256=_sha(b'saved'))
    out = flow.open_from_vault(fake, 'PRT-0017', root)
    assert not old()                                                # changed, and the vault has it: gone
    draw(out, 'my work')
    flow.open_from_vault(fake, 'PRT-0017', root)
    assert len(old()) == 1                                          # never saved to the vault: stays
    os.makedirs(os.path.join(root, 'PRT-0018.old-20261201-080000'))                             # nothing to go by: stays
    before = flow.open_from_vault(fake, 'PRT-0018', root)['work']
    os.rename(before, before + '.old-20261202-080000')              # left by an earlier release
    flow.open_from_vault(fake, 'PRT-0018', root)
    assert [n[:12] for n in old()] == ['PRT-0017.old', 'PRT-0018.old'] and old()[1].endswith('-080000') and '1201' in old()[1]
    with open(os.path.join(root, old()[0], 'PRT-0017.srdrawing'), encoding='utf-8') as f:
        assert f.read() == 'my work'


def test_a_copy_is_not_taken_away_when_the_new_one_does_not_come_down(fake, tmp_path, monkeypatch):
    _saved(fake, 'PRT-0017')
    root = str(tmp_path / 'open')
    flow.open_from_vault(fake, 'PRT-0017', root)

    def down(_path, _dest):
        raise vc.VaultUnavailable('no answer')
    monkeypatch.setattr(fake, 'download', down)
    with pytest.raises(vc.VaultUnavailable):
        flow.open_from_vault(fake, 'PRT-0017', root)
    assert [n for n in os.listdir(root) if n.startswith('PRT-0017.old-')]


def test_an_item_not_checked_out_is_not_opened_and_stays_as_it_was(fake, tmp_path):
    fake.no_view = True         # a sparkCAD that cannot show an item without a check-out yet (ADR-303, test_view_only.py)
    _saved(fake, 'PRT-0017')
    fake.check_in('PRT-0017')
    with pytest.raises(vc.NotCheckedOut, match='In sparkCAD, check it out, then open it again'):
        flow.open_from_vault(fake, 'PRT-0017', str(tmp_path / 'open'))
    assert not fake._load()['checked_out'] and not os.path.exists(str(tmp_path / 'open'))


def test_an_item_with_no_editable_drawing_is_not_opened(fake, tmp_path):
    step = b'ISO-10303-21; STEP PRT-0018'
    _saved(fake, 'PRT-0018', files={'step': ('PRT-0018.step', step), 'drawing_pdf': ('PRT-0018.pdf', b'%PDF')})
    with pytest.raises(vc.VaultError) as e:
        flow.open_from_vault(fake, 'PRT-0018', str(tmp_path / 'open'))
    assert 'PRT-0018 in sparkCAD is missing its editable drawing (.srdrawing)' in str(e.value)
    assert not os.path.exists(str(tmp_path / 'open' / 'PRT-0018'))


def test_a_file_that_comes_down_damaged_is_refused(fake, tmp_path, monkeypatch):
    _saved(fake, 'PRT-0017')
    real = fake.download

    def broken(path, dest):
        real(path, dest)
        with open(dest, 'ab') as f:
            f.write(b'!')
    monkeypatch.setattr(fake, 'download', broken)
    with pytest.raises(vc.VaultError) as e:
        flow.open_from_vault(fake, 'PRT-0017', str(tmp_path / 'open'))
    assert 'damaged' in str(e.value)


def test_a_number_not_in_the_vault_or_not_a_vault_number_is_refused(fake, tmp_path):
    with pytest.raises(vc.VaultRefused):
        flow.open_from_vault(fake, 'PRT-0099', str(tmp_path / 'open'))
    with pytest.raises(package.PackageError):
        flow.open_from_vault(fake, 'bracket', str(tmp_path / 'open'))
    with pytest.raises(vc.VaultUnavailable):
        flow.open_from_vault(None, 'PRT-0017', str(tmp_path / 'open'))


def test_the_opened_step_missing_later_stops_save_to_vault_plainly(fake, tmp_path):
    _saved(fake, 'PRT-0017')
    out = flow.open_from_vault(fake, 'PRT-0017', str(tmp_path / 'open'))
    work = flow.load_work(out['work'])
    os.remove(out['step'])
    with pytest.raises(package.PackageError) as e:
        flow.handover_record(work)
    assert 'open the drawing from the vault again' in str(e.value)


# ---- the editor: SR Drawing makes and saves the drawing, a new session opens it from the vault ----

def test_the_editor_opens_from_the_vault_and_saves_back(tmp_path, monkeypatch):
    from drawing_editor import docio
    from drawing_editor.session import Session
    import test_drawing_job as tdj
    from generate_sheet import generate
    appdata = tmp_path / 'appdata'
    (appdata / 'SRDrawing').mkdir(parents=True)
    monkeypatch.setenv('APPDATA', str(appdata))
    side = tdj.Side(tmp_path, client=FakeVault(str(tmp_path / 'fv')))
    side.renamed = True
    work = str(tmp_path / 'work')
    tdj._run(work, side)
    result = generate(work, open_editor=False)
    opened = docio.open_file(result['drawing'])
    first = Session(opened['document'], path=result['drawing'], source=opened['source'], work=flow.load_work(work))
    first.vault_client = FakeVault(str(tmp_path / 'fv'))   # U1: handed in, never a vault.json mode
    out = first.command('save_to_vault', {'wanted': ['drawing_pdf']})      # the editable file goes anyway
    assert out['vault']['uploaded']
    assert any(n.endswith('.srdrawing') for n in os.listdir(out['vault']['folder']))
    assert 'drawing_source' not in [r for r, _l in first.vault_panel()['roles']]

    ses = Session(docio.open_file(result['drawing'])['document'])          # any drawing open in the editor
    ses.vault_client = FakeVault(str(tmp_path / 'fv'))
    got = ses.command('open_from_vault', {'part_number': 'ASY-0001'})
    assert got['vault']['opened'] and 'checked out to you' in got['vault']['message']
    assert ses.path.endswith(os.path.join('vault-work', 'ASY-0001', 'ASY-0001.srdrawing'))
    assert ses.step.endswith(os.path.join('ASY-0001', 'vault-inputs', 'ASY-0001.step'))
    assert ses.work['vault_item']['part_number'] == 'ASY-0001'
    assert ses.doc['properties']['pn'] == 'ASY-0001' and not ses.dirty
    assert ses.scene()['vault'] is not None                                 # Save to vault is offered

    ses.command('set_sheet', {'sheet': ses.doc['sheets'][0]['id']})
    back = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert back['vault']['uploaded']
    fv = FakeVault(str(tmp_path / 'fv'))
    assert [u['version'] for u in fv._load()['uploads'] if u['part_number'] == 'ASY-0001'] == [1, 2]
    assert 'ASY-0001' in fv._load()['checked_out']

    # Checked in: the next save and the next open are refused, in words, and sparkCAD opens on the item (ADR-202).
    fv.check_in('ASY-0001')
    fv.no_view = True           # a sparkCAD without the view-only call (ADR-303, test_view_only.py)
    ses.vault_client = fv
    fv.item_url = lambda n: 'https://vault.example/spark_cad/?item=' + n
    pages, before, was = [], ses.path, json.dumps(ses.doc)
    ses.open_web = lambda url: pages.append(url) or True
    ses.command('open_vault_window', {})
    note = ses.scene()['vault']['checkout']
    assert note == {'text': 'ASY-0001 is not checked out to you. In sparkCAD, check it out, then save again.',
                    'url': 'https://vault.example/spark_cad/?item=ASY-0001'} and pages == []
    no = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert not no['uploaded'] and no['message'] == note['text'] and no['opened'] and pages == [note['url']]
    no = ses.command('open_from_vault', {'part_number': 'asy-0001'})['vault']
    assert no['message'].startswith('Not opened from the vault: ASY-0001 is not checked out') and len(pages) == 2
    assert ses.path == before and json.dumps(ses.doc) == was
    assert len([u for u in fv._load()['uploads'] if u['part_number'] == 'ASY-0001']) == 2
    fv.check_out('ASY-0001')
    assert ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['uploaded']


def test_the_editor_says_why_it_did_not_open(tmp_path, monkeypatch):
    from drawing_editor.session import Session
    appdata = tmp_path / 'appdata'
    (appdata / 'SRDrawing').mkdir(parents=True)
    monkeypatch.setenv('APPDATA', str(appdata))
    import test_draft_names as tdn
    ses = Session(tdn._doc('PRT-0042'))
    ses.vault_client = FakeVault(str(tmp_path / 'fv'))
    with pytest.raises(ValueError) as e:
        ses.command('open_from_vault', {'part_number': 'PRT-0042'})
    assert str(e.value).startswith('Not opened from the vault: PRT-0042 is not in the vault')
    assert ses.doc['properties']['pn'] == 'PRT-0042' and ses.work is None   # the open drawing is untouched


def test_the_editor_page_has_no_dxf_controls():
    """ADR-127 (Daniel 2026-12-12): the engine writes no DXF, so the page has no Export DXF button and no DXF content
    choice; Save to vault offers Fusion's own DXF as an attached file."""
    here = os.path.join(os.path.dirname(flow.__file__), '..', 'drawing_editor', 'static')
    html = open(os.path.join(here, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(here, 'editor.js'), encoding='utf-8').read()
    assert 'dxf' not in (html + js).lower()
