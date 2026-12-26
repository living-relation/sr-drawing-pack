"""ADR-339: the Save to vault window shows the Fusion file, the part number, the description and the revision, for a new part and for
a revision. What is changed there goes into Fusion's properties first, then every file is made new and says the same words."""
import json
import os

import pytest

import drawing_job
from drawing_editor.fusion_link import Closed
from fake_vault import FakeVault
from srdp_lifecycle import flow, one_name
from test_existing_drawing import Side, _click, _editor
from test_rebuild import Fusion


class Named(Side):
    """A part whose file, properties, STEP and parts list say what SR Drawing writes. refuse: a field Fusion does not take;
    late: a file name it takes only in the hub."""
    refuse = ''
    taken = ()

    def __init__(self, tmp, model):
        self.model = model
        Side.__init__(self, tmp, **{k: model[k] for k in ('number', 'description', 'client') if k in model})

    def records(self):
        file = self.model.get('file') or 'PRT-0001 PLATE'
        return [dict(Side.records(self)[0], name=file, file_name=file, part_number=self.model['number'], description=self.model['description'])]

    def number_used(self, number):
        return 'on the file "Lid"' if number in self.taken else ''

    def rename_file(self, new):
        self.model['file'] = new['name']
        return []

    def file_renamed(self, new):
        return True

    def rename_part(self, _cid, new):
        for field in ('number', 'description'):
            if field != self.refuse:
                self.model[field] = new[field]
        self.number = self.model['number']
        return []

    def list_step(self, out_dir):
        out = Side.list_step(self, out_dir)
        path = os.path.join(out_dir, 'occurrences.json')
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(data, document=self.model.get('file')), f)
        return out

    def export_step(self, path):
        Side.export_step(self, path)
        import re
        with open(path, encoding='utf-8') as f:
            text = f.read()
        with open(path, 'w', encoding='utf-8') as f:
            f.write(re.sub(r"PRODUCT\('[^']*',\s*'[^']*'", "PRODUCT('%s','%s'" % ((self.model.get('file'),) * 2), text))
        return path

    def write_sidecar(self, step_path):
        bom = os.path.splitext(step_path)[0] + '.bom.json'
        with open(bom, 'w', encoding='utf-8') as f:
            json.dump({'scope': {'component': self.model.get('file')}, 'components': [
                {'id': 'r', 'part_number': self.model['number'], 'description': self.model['description'], 'quantity': 1}]}, f)
        return bom


def _read(work, side, words=None):
    state = drawing_job.fresh_state(words)
    while state['phase'] != 'done':
        assert state['phase'] != 'approve'          # nothing is asked a second time in Fusion
        state = drawing_job.step(state, work, side)


class NamedFusion(Fusion):
    def __call__(self, what, body, timeout=None):
        if what != 'rebuild' or self.gone:
            return Fusion.__call__(self, what, body, timeout)
        self.asked.append((what, body))
        self.reads += 1
        work = str(self.tmp / ('rebuild%d' % self.reads))
        try:
            _read(work, Named(self.tmp, self.model), body.get('words'))
        except drawing_job.Refused as e:
            self.stands[body['id']] = {'state': 'failed', 'text': str(e)}
            return {'started': True}
        self.stamp = 'after%d' % self.reads
        drawing_job.keep_stamp(work, self.stamp, False)
        self.stands[body['id']] = {'state': 'done', 'text': '', 'folder': work}
        return {'started': True}


@pytest.fixture
def part(tmp_path, monkeypatch):
    """(the editor with a new part's drawing, Fusion, the vault). PRT-0001 is the part's; PRT-0002 is given out and free."""
    vault = FakeVault(str(tmp_path / 'fv'))
    vault.reserve('PRT', 2, 'dan')
    model = {'number': 'PRT-0001', 'description': 'PLATE', 'file': 'PRT-0001 PLATE', 'client': vault}
    monkeypatch.setattr(Named, 'refuse', '')
    monkeypatch.setattr(Named, 'taken', ())
    first, work = _click(tmp_path, 'one', kind=lambda tmp, **_k: Named(tmp, model))
    drawing_job.keep_stamp(work, 's1', False)
    ses = _editor(first, work)
    fusion = NamedFusion(tmp_path)
    fusion.model = model
    ses.rebuild.ask, ses.rebuild.sleep, ses.vault_client = fusion, lambda _s: None, vault
    monkeypatch.setattr(ses, 'initials', lambda: 'DG')
    return ses, fusion, vault


def _window(ses):
    ses.command('open_vault_window')
    return ses.scene()['vault']['confirm']


def _press(ses, **confirm):
    """What the page does: save, and once more when the words were written into Fusion."""
    a = {'wanted': ['drawing_pdf'], 'confirm': confirm}
    out = ses.command('save_to_vault', a)['vault']
    if out.get('writing'):
        if ses.rebuild.report.get('problem'):
            return dict(out, problem=ses.rebuild.report['problem'])
        out = ses.command('save_to_vault', dict(a, written=True))['vault']
    return out


def _saved(vault, number):
    rel, record = vault._newest(number)
    return record and (record, os.path.join(vault.folder, rel))


def test_the_window_shows_a_new_part_and_then_its_revision(part):
    ses, fusion, vault = part
    assert _window(ses) == {'file': 'PRT-0001 PLATE', 'renamed': '', 'number': 'PRT-0001', 'description': 'PLATE', 'rev': 'A', 'new': True,
                            'released': '', 'number_open': True}
    assert _press(ses, number='PRT-0001', description='Plate')['uploaded'] and fusion.reads == 0
    record, _folder = _saved(vault, 'PRT-0001')
    assert {f['role']: (f['part_number'], f['description']) for f in record['files'] if 'part_number' in f} == dict.fromkeys(
        ('step', 'bom_json', 'drawing_source'), ('PRT-0001', 'PLATE'))
    now = _window(ses)
    assert not now['new'] and not now['number_open']
    with pytest.raises(ValueError, match='PRT-0001 is saved in sparkCAD, so it keeps its part number'):
        _press(ses, number='PRT-0002', description='PLATE')


@pytest.mark.parametrize('number', ['PRT-0001', 'PRT-0002'])
def test_an_edit_in_the_window_reaches_fusion_and_every_file(part, number):
    ses, fusion, vault = part
    _window(ses)
    old = ses.path
    assert _press(ses, number=number.lower(), description='plate,  long')['uploaded']
    assert (fusion.model['number'], fusion.model['description'], fusion.model['file']) == (number, 'PLATE, LONG', number + ' PLATE, LONG')
    assert ses.doc['properties']['pn'] == number and ses.doc['properties']['title'] == 'PLATE, LONG'
    record, folder = _saved(vault, number)
    assert (record['part_number'], record['description']) == (number, 'PLATE, LONG')
    for f in record['files']:
        assert f['name'].startswith(number) and f.get('description', 'PLATE, LONG') == 'PLATE, LONG', f
        got = one_name.said(f['role'], os.path.join(folder, f['name']), number, 'r')
        assert got in (None, (number, 'PLATE, LONG')), f['role']
    assert os.path.basename(ses.path) == os.path.basename(old).replace('PRT-0001', number)
    assert os.path.exists(old) == (number == 'PRT-0001')
    assert number == 'PRT-0001' or _saved(vault, 'PRT-0001') is None


def test_a_file_with_another_name_is_renamed_even_when_nothing_was_typed(part):
    ses, fusion, vault = part
    fusion.model['file'] = 'PRT-0001 PLATE, WIDE'
    fusion.stamp = 's2'
    assert 'problem' not in ses.command('rebuild')
    assert _window(ses)['renamed'] == 'PRT-0001 PLATE'
    assert _press(ses, number='PRT-0001', description='PLATE')['uploaded'] and fusion.model['file'] == 'PRT-0001 PLATE'


@pytest.mark.parametrize('number, says', [('PRT-0900', 'sparkCAD never gave out PRT-0900'), ('ASY-0001', 'not a number for this kind'),
                                         ('BRACKET', 'is not a part number of ours')])
def test_a_number_that_is_not_free_is_refused_and_the_kept_one_offered(part, number, says):
    ses, fusion, vault = part
    _window(ses)
    with pytest.raises(ValueError, match=says) as e:
        _press(ses, number=number, description='PLATE')
    assert 'PRT-0001 is free and kept for this part' in str(e.value) and fusion.reads == 0


def test_a_number_another_file_in_the_hub_has_changes_nothing(part, monkeypatch):
    ses, fusion, vault = part
    monkeypatch.setattr(Named, 'taken', ('PRT-0002',))
    _window(ses)
    assert 'in use already on the file "Lid"' in _press(ses, number='PRT-0002', description='PLATE')['problem']
    assert fusion.model['number'] == 'PRT-0001' and fusion.model['file'] == 'PRT-0001 PLATE' and not vault._load()['uploads']


def test_a_description_that_says_nothing_is_refused(part):
    ses, fusion, vault = part
    _window(ses)
    with pytest.raises(ValueError, match='type what the part is'):
        _press(ses, number='PRT-0001', description=' ')
    assert fusion.reads == 0


def test_an_edit_in_fusion_while_the_window_is_open_stops_the_save(part):
    """Also when something was typed in the window: it would go over what the engineer just did in Fusion."""
    ses, fusion, vault = part
    _window(ses)
    fusion.stamp = 's1-edited'
    for text in ('PLATE', 'PLATE, LONG'):
        with pytest.raises(ValueError, match='in Fusion changed since this drawing read it'):
            _press(ses, number='PRT-0001', description=text)
    assert fusion.reads == 0 and not vault._load()['uploads']


@pytest.mark.parametrize('field, says', [('number', 'Fusion kept the part number "PRT-0001", not "PRT-0002"'),
                                        ('description', 'Fusion kept the description "PLATE", not "PLATE, LONG"')])
def test_a_failed_write_saves_nothing(part, monkeypatch, field, says):
    ses, fusion, vault = part
    monkeypatch.setattr(Named, 'refuse', field)
    _window(ses)
    assert says in _press(ses, number='PRT-0002', description='PLATE, LONG')['problem']
    assert not vault._load()['uploads']


def test_a_closed_fusion_saves_nothing_when_something_was_typed(part):
    ses, fusion, vault = part
    _window(ses)
    fusion.gone = True
    assert 'Fusion is not open' in _press(ses, number='PRT-0001', description='PLATE, LONG')['problem']
    assert not vault._load()['uploads'] and ses.doc['properties']['title'] == 'PLATE'


@pytest.mark.parametrize('role', ['step', 'bom_json'])
def test_a_file_that_says_something_else_is_named_and_nothing_goes(part, role):
    ses, fusion, vault = part
    path = ses.work[role]
    with open(path, encoding='utf-8') as f:
        text = f.read()
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text.replace('PRT-0001 PLATE', 'PRT-0001 PLATE, OLD').replace('"description": "PLATE"', '"description": "PLATE, OLD"'))
    from sheet2d.drawingfile import step_fingerprint
    ses.source['step_sha256'] = step_fingerprint(ses.work['step'])
    with pytest.raises(ValueError, match=r'%s says "PRT-0001 PLATE, OLD", not "PRT-0001 PLATE"' % os.path.basename(path).replace('.', r'\.')):
        _press(ses, number='PRT-0001', description='PLATE')
    assert not vault._load()['uploads']


def test_other_letters_in_a_step_are_read(tmp_path):
    step = tmp_path / 'PRT-0001.step'
    step.write_bytes(b"#1=PRODUCT('x','PRT-0001 KNOB, 5\\X2\\00B0\\X0\\ L''R v3',$,(#2));")
    assert one_name.said('step', str(step), 'PRT-0001') == ('PRT-0001', "KNOB, 5\u00b0 L'R")
    record = {'part_number': 'PRT-0001', 'description': 'Knob'}
    assert one_name.look(record, {'step': str(step)})[1]
    assert one_name.look(record, {'dxf': str(tmp_path / 'knob.dxf')})[1] == ['the file knob.dxf is not named PRT-0001']


def test_new_words_on_a_released_part_go_into_a_new_step_and_stay_a_change_of_words(part):
    """Coordinator 2026-12-25 on Daniel's rule: every file has the new description, and the model still counts as unchanged."""
    import shutil

    from sheet2d.drawingfile import model_fingerprint, step_fingerprint, write_drawing_file
    ses, fusion, vault = part
    _window(ses)
    assert _press(ses, number='PRT-0001', description='PLATE')['uploaded']
    first = os.path.join(vault.folder, 'first.step')
    shutil.copyfile(ses.work['step'], first)
    sha = step_fingerprint(first)
    vault.models, vault.released = {'PRT-0001': {'rev': 'A', 'path': 'first.step', 'sha256': sha}}, {'PRT-0001': {'A': '2026-12-25'}}
    ses.take_approvals()
    path = os.path.join(vault.folder, 'first.srdrawing')
    write_drawing_file(path, ses.doc)
    there = {'path': 'first.srdrawing', 'sha256': step_fingerprint(path)}
    vault.released_drawing = lambda number: there
    now = _window(ses)
    assert (now['released'], now['rev']) == ('A', 'A.01')
    asked = []
    vault.next_rev = lambda record: asked.append(record['step_sha256'])
    a = {'confirm': {'number': 'PRT-0001', 'description': 'PLATE, LONG'}}
    assert ses.command('save_to_vault', a)['vault']['writing']
    out = ses.command('save_to_vault', dict(a, written=True))['vault']
    assert out['uploaded'], out
    record, folder = _saved(vault, 'PRT-0001')
    step = os.path.join(folder, 'PRT-0001.step')
    assert asked[-1] == record['step_sha256'] != sha          # the question is about the file that goes along, so sparkCAD's answer holds
    assert record['model_sha256'] == model_fingerprint(first)
    assert one_name.said('step', step, 'PRT-0001') == ('PRT-0001', 'PLATE, LONG')
    assert _window(ses)['rev'] == 'A.01'
