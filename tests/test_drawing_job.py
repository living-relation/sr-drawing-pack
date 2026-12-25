"""The SR Drawing button's steps (ADR-072): one fixed order, every step automatic, Save to vault only in the editor."""
import json
import os

import pytest

import drawing_job
from generate_sheet import build_drawing
from srdp_lifecycle import flow
from fake_vault import FakeVault

STEP_TEXT = "ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF'));\nENDSEC;\n"


class Reader(object):
    """fusion_read stand-in: writes the read folder files generate_sheet uses."""

    def __init__(self, side=None):
        self.side = side

    def list_step(self, out_dir):
        # the body carries its component's name as Fusion shows it, so its BOM row finds its record (and its number)
        name = self.side._name('b', 'Bracket') if self.side else 'Bracket'
        with open(os.path.join(out_dir, 'occurrences.json'), 'w', encoding='utf-8') as f:
            json.dump({'document': 'Frame', 'length_units': 'mm', 'bodies': [{'key': 'a', 'name': name}],
                       'placements': [{'key': 'a', 'occ': 'Frame:1+%s:1' % name}]}, f)
        return {'seconds': 0.1}


class Side(object):
    material = 'Aluminum 6061'
    saved_as = 'urn:adsk.wipprod:dm.lineage:frame'      # '' before the first save

    def __init__(self, tmp, client=None, note='', step_fails=False):
        self.reader = Reader(self)
        self.client, self.note, self.step_fails = client, note, step_fails
        self.calls = []
        self.pn = {'r': '', 'b': ''}
        self.renamed = False      # True: the engineer has named each file '<part number> <description>' (ADR-090)

    def _name(self, key, desc):
        return '%s %s' % (self.pn[key], desc.upper()) if self.renamed and self.pn[key] else desc

    def records(self):
        self.calls.append('records')
        return [dict(id='r', name=self._name('r', 'Frame'), part_number=self.pn['r'], description='Frame', material='Steel',
                     material_soft=False, is_root=True, has_children=True, source_override='', kind_override=''),
                dict(id='b', name=self._name('b', 'Bracket'), part_number=self.pn['b'], description='Bracket', material=self.material,
                     material_soft=False, is_root=False, has_children=False, source_override='', kind_override='')]

    def write_numbers(self, numbers):
        self.calls.append('write_numbers')
        self.pn.update(numbers)
        return []

    def vault(self):
        return self.client, 'dan', self.note

    def file(self):
        return self.saved_as

    def export_step(self, path):
        self.calls.append('export_step')
        if self.step_fails:
            raise RuntimeError('no STEP')
        with open(path, 'w', encoding='ascii') as f:
            f.write(STEP_TEXT)
        return path

    def export_f3d(self, path):
        self.calls.append('export_f3d')
        with open(path, 'wb') as f:
            f.write(b'PK')
        return path

    def write_sidecar(self, step_path):
        self.calls.append('write_sidecar')
        bom = os.path.splitext(step_path)[0] + '.bom.json'
        with open(bom, 'w', encoding='utf-8') as f:
            json.dump({'components': [{'id': 'b', 'name': 'Bracket', 'part_number': self.pn['b'],
                                       'description': 'Bracket', 'quantity': 1, 'is_assembly': False,
                                       'occurrences': ['Bracket:1']}]}, f)
        return bom


def _run(work, side):
    state, phases = drawing_job.fresh_state(), []
    while state['phase'] != 'done':
        phases.append(state['phase'])
        state = drawing_job.step(state, work, side)
    return phases


def test_one_click_runs_every_step_in_order(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    side = Side(tmp_path, client=vault)
    work = str(tmp_path / 'work')
    assert _run(work, side) == ['prepare', 'number', 'number', 'number', 'split', 'list', 'capture']
    # numbers come before the checks and the STEP export; the views are drawn from that STEP
    assert side.calls.index('write_numbers') < side.calls.index('export_step') < side.calls.index('export_f3d')
    data = flow.load_work(work)
    assert data['numbers'] == {'r': 'ASY-0001', 'b': 'PRT-0001'}
    assert data['f3d'] and data['f3d'].endswith('.f3d') and os.path.isfile(data['f3d'])
    assert [r['part_number'] for r in data['records']] == ['ASY-0001', 'PRT-0001']
    assert [(c['component'], c['problem'], c['level']) for c in data['checks']] == [
        ('Frame', 'file name must be "ASY-0001 Frame"', 'block'),
        ('Bracket', 'file name must be "PRT-0001 Bracket"', 'block')]
    assert os.path.isfile(data['step']) and os.path.isfile(data['bom_json'])
    # the sheet's parts list carries the numbers the flow took
    rows = {(r['desc'], r['pn']) for r in build_drawing(work)['bom']}
    assert rows == {('Bracket', 'PRT-0001')}


def test_no_vault_still_makes_the_drawing_and_flags_it(tmp_path):
    side = Side(tmp_path, client=None)
    work = str(tmp_path / 'work')
    _run(work, side)
    data = flow.load_work(work)
    assert 'write_numbers' not in side.calls
    assert any('no vault is set up' in f for f in flow.flags(data))
    assert {c['problem'] for c in data['checks']} >= {'no part number'}
    assert data['vault_note'].count('DRAFT') == 1


def test_a_failed_step_export_is_flagged_and_the_drawing_still_opens(tmp_path):
    side = Side(tmp_path, note='No vault login, so no part numbers were taken.', step_fails=True)
    work = str(tmp_path / 'work')
    assert _run(work, side)[-1] == 'capture'
    data = flow.load_work(work)
    assert 'No vault login, so no part numbers were taken.' in flow.flags(data)
    assert any('STEP was not written' in f for f in flow.flags(data))


def test_a_finished_read_cannot_be_stepped_again(tmp_path):
    with pytest.raises(ValueError):
        drawing_job.step({'phase': 'done'}, str(tmp_path), Side(tmp_path))


def test_save_to_vault_is_an_editor_command(tmp_path, monkeypatch):
    from drawing_editor.session import Session
    vault_dir = tmp_path / 'appdata' / 'SRDrawing'
    vault_dir.mkdir(parents=True)
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'fv')))
    side.renamed = True
    work = str(tmp_path / 'work')
    _run(work, side)
    doc = build_drawing(work)
    ses = Session(doc, path=os.path.join(work, 'drawing.json'), work=flow.load_work(work))
    ses.vault_client = FakeVault(str(tmp_path / 'fv'))      # U1: handed in, never a vault.json mode
    panel = ses.scene()['vault']
    assert panel['flags'] == [] and 'drawing_pdf' in panel['ticked']
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert out['vault']['uploaded'] and 'ASY-0001' in out['vault']['message']
    assert 'ASY-0001.sparkcad.json' in os.listdir(out['vault']['folder'])
    # ADR-126, ADR-306: the record carries where the vault stamps REV, APPROVED BY and DATE into the PDF it just got
    with open(os.path.join(out['vault']['folder'], 'ASY-0001.sparkcad.json'), encoding='utf-8') as f:
        record = json.load(f)
    page = record['stamp_map']['pages'][0]
    assert record['stamp_map']['version'] == 1 and set(page['fields']) == {'rev', 'approved', 'date', 'drawn', 'part_number'}
    assert page['fields']['part_number']['text'] == record['part_number']
    assert page['fields']['rev']['blank'] and page['fields']['approved']['blank']
    assert record['schema_version'] == 2


def test_save_to_vault_message_names_kept_files_and_parts_still_missing(tmp_path, monkeypatch):
    from drawing_editor.session import Session

    class Stub(object):
        def upload(self, folder, record):
            return {'status': 'in work', 'unknown_children': ['PRT-0002'], 'kept': ['ASY-0001 notes.pdf']}

    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'fv')))
    side.renamed = True
    work = str(tmp_path / 'work')
    _run(work, side)
    ses = Session(build_drawing(work), path=os.path.join(work, 'drawing.json'), work=flow.load_work(work))
    ses.vault_client = Stub()
    message = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']['message']
    assert 'Still in the vault from before: ASY-0001 notes.pdf.' in message
    assert 'not in the vault yet: PRT-0002. Save each from its own design.' in message


def test_a_drawing_not_made_from_fusion_has_no_save_to_vault():
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    ses = Session(build_sample())
    assert ses.scene()['vault'] is None
    with pytest.raises(ValueError, match='not made by SR Drawing'):
        ses.command('save_to_vault', {})


def test_only_a_whole_step_file_draws_views(tmp_path):
    from generate_sheet import is_step_file
    good = tmp_path / 'a.step'
    good.write_text('ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=X();\nENDSEC;\nEND-ISO-10303-21;\n')
    cut = tmp_path / 'b.step'
    cut.write_text('ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\n#1=X();\n')
    empty = tmp_path / 'c.step'
    empty.write_text('ISO-10303-21;\n')
    assert is_step_file(str(good))
    assert not is_step_file(str(cut)) and not is_step_file(str(empty))
    assert not is_step_file(str(tmp_path / 'missing.step'))


def test_a_cut_short_step_gives_empty_view_frames(tmp_path):
    import json as _json
    from generate_sheet import build_drawing
    from srdp_lifecycle.flow import write_work
    cut = tmp_path / 'cut.step'
    cut.write_text('ISO-10303-21;\n')
    (tmp_path / 'occurrences.json').write_text(_json.dumps({'document': 'Box', 'bodies': [], 'placements': []}))
    write_work(str(tmp_path), {"step": str(cut)})
    doc = build_drawing(str(tmp_path))
    views = [el for el in doc['sheets'][0]['elements'] if el.get('type') == 'view']
    assert views and not any(el.get('geom') for el in views)


def test_save_to_vault_refuses_a_file_name_without_its_number(tmp_path, monkeypatch):
    """ADR-090: the Fusion name must be '<part number> <description>' before anything goes to the vault."""
    from drawing_editor.session import Session
    vault_dir = tmp_path / 'appdata' / 'SRDrawing'
    vault_dir.mkdir(parents=True)
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'fv')))
    work = str(tmp_path / 'work')
    _run(work, side)
    ses = Session(build_drawing(work), path=os.path.join(work, 'drawing.json'), work=flow.load_work(work))
    ses.vault_client = FakeVault(str(tmp_path / 'fv'))
    with pytest.raises(ValueError) as err:
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert 'approve the file names' in str(err.value) and '"ASY-0001 Frame"' in str(err.value)
    assert not os.path.isdir(str(tmp_path / 'fv' / 'ASY-0001'))


def test_the_same_design_gets_the_same_numbers_when_it_was_closed_without_saving(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    for click in ('one', 'two', 'three'):               # a new Side: Fusion lost what the last click wrote
        side = Side(tmp_path, client=vault)
        _run(str(tmp_path / click), side)
        assert side.pn == {'r': 'ASY-0001', 'b': 'PRT-0001'}
    other = Side(tmp_path, client=vault)                # another file, a Save As copy for one, has the same component ids
    other.saved_as = 'urn:adsk.wipprod:dm.lineage:other'
    _run(str(tmp_path / 'other'), other)
    assert other.pn == {'r': 'ASY-0002', 'b': 'PRT-0002'}


def test_a_design_never_saved_uses_up_no_number(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    side = Side(tmp_path, client=vault)
    side.saved_as = ''
    work = str(tmp_path / 'work')
    _run(work, side)
    assert side.pn == {'r': '', 'b': ''}
    assert flow.load_work(work)['vault_note'] == drawing_job.NOT_SAVED
    assert vault.reserve('PRT', 1, 'dan') == ['PRT-0001']


def test_numbers_taken_before_a_refusal_are_used_by_the_next_click(tmp_path):
    from srdp_lifecycle.vault_client import VaultRefused

    class NoParts(FakeVault):
        def reserve(self, kind, count, user):
            if kind == 'PRT':
                raise VaultRefused('the vault refused', 403, 'forbidden')
            return FakeVault.reserve(self, kind, count, user)
    side, work = Side(tmp_path, client=NoParts(str(tmp_path / 'vault'))), str(tmp_path / 'work')
    _run(work, side)
    assert 'ASY-0001. The next SR Drawing click uses them.' in flow.load_work(work)['vault_note'] and not side.pn['r']
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'vault')))
    _run(str(tmp_path / 'again'), side)
    assert side.pn == {'r': 'ASY-0001', 'b': 'PRT-0001'}
