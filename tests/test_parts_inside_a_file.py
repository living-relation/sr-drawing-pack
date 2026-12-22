"""ADR-184: Save to vault on an assembly also saves the made parts that live only inside its file."""
import json
import os

import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from generate_sheet import build_drawing
from srdp_lifecycle import flow
from test_drawing_job import Reader, Side, _run

NAMES = {'r': 'ASY-0001 FRAME', 'b': 'PRT-0001 BRACKET', 'l': 'PRT-0002 LID', 's': 'SHCS_M4x12', 'x': 'PRT-0009 HINGE'}


def _box(path, size):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(*size).Shape(), STEPControl_AsIs)
    writer.Write(path)
    return path


class PartReader(object):
    def __init__(self, name):
        self.name = name

    def list_step(self, out_dir):
        with open(os.path.join(out_dir, 'occurrences.json'), 'w', encoding='utf-8') as f:
            json.dump({'document': self.name, 'file': 'ASY-0001 FRAME v3', 'length_units': 'mm', 'bodies': [{'key': 'a', 'name': self.name}],
                       'placements': [{'key': 'a', 'occ': ''}]}, f)
        return {'seconds': 0.1}


class PartSide(object):
    def __init__(self, record, size):
        self.record, self.size, self.reader = record, size, PartReader(record['name'])

    def records(self):
        return [dict(self.record, is_root=True)]

    def export_step(self, path):
        if self.size is None:
            raise RuntimeError('no STEP')
        return _box(path, self.size)

    def export_f3d(self, path):
        with open(path, 'wb') as f:
            f.write(b'PK')
        return path

    def write_sidecar(self, step):
        path = os.path.splitext(step)[0] + '.bom.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'components': []}, f)
        return path


class AsmSide(Side):
    """Bracket and lid live in the assembly's file, the screw is bought, the hinge is a linked design."""
    sizes = {'b': (40.0, 20.0, 5.0), 'l': (30.0, 30.0, 3.0)}

    def records(self):
        numbers = {'r': 'ASY-0001', 'b': 'PRT-0001', 'l': 'PRT-0002', 's': '', 'x': 'PRT-0009'}
        return [dict(id=i, name=n, part_number=numbers[i], description=n.split(' ', 1)[-1], material='Steel', material_soft=False,
                     is_root=i == 'r', has_children=i == 'r', is_linked=i == 'x', in_file=i != 'x', source_override='',
                     kind_override='') for i, n in NAMES.items()]

    def inside(self, record):
        self.calls.append('inside ' + record['part_number'])
        return PartSide(record, self.sizes[record['id']])

    def write_sidecar(self, step):
        path = os.path.splitext(step)[0] + '.bom.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'components': [dict(id=r['id'], name=r['name'], part_number=r['part_number'], is_assembly=False,
                                           description=r['description'], occurrences=[r['name'] + ':1'])
                                      for r in self.records()[1:]]}, f)
        return path


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    fake = FakeVault(str(tmp_path / 'fv'))
    state = fake._load()
    state['issued'] = {n: {} for n in ('ASY-0001', 'PRT-0001', 'PRT-0002', 'PRT-0009')}
    fake._save(state)
    return fake


def _editor(tmp_path, vault, name='work', side=None):
    from drawing_editor.session import Session
    side, work = side or AsmSide(tmp_path, client=vault), str(tmp_path / name)
    _run(work, side)
    ses = Session(build_drawing(work), path=os.path.join(work, 'drawing.json'), work=flow.load_work(work))
    ses.vault_client = vault
    ses.command('open_vault_window', {})
    return ses, side


def _rows(ses):
    return [(r['number'], r['description'], r['state']) for r in ses.scene()['vault']['inside']]


def _sent(vault):
    return [u['part_number'] for u in vault._load()['uploads']]


def test_only_made_parts_of_this_file_are_offered_and_read(tmp_path, vault):
    ses, side = _editor(tmp_path, vault)
    assert [c for c in side.calls if c.startswith('inside')] == ['inside PRT-0001', 'inside PRT-0002']
    assert _rows(ses) == [('PRT-0001', 'BRACKET', 'new'), ('PRT-0002', 'LID', 'new')]


def test_ticked_parts_are_saved_with_their_model_and_the_rest_is_named(tmp_path, vault):
    ses, _side = _editor(tmp_path, vault)
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0001']})['vault']
    assert _sent(vault) == ['ASY-0001', 'PRT-0001']
    assert 'Parts saved too: PRT-0001. Each still needs its own drawing' in out['message']
    _rel, record = vault._newest('PRT-0001')
    assert record['made_inside'] == 'ASY-0001' and record['kind'] == 'PRT'
    # sparkCAD opens only items with a drawing file, so an empty one goes along; no PDF: sparkCAD refuses a Submit
    assert [f['role'] for f in record['files']] == ['step', 'bom_json', 'f3d', 'drawing_source']


def test_nothing_ticked_saves_the_assembly_alone(tmp_path, vault):
    ses, _side = _editor(tmp_path, vault)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': []})
    assert _sent(vault) == ['ASY-0001']


def test_a_part_with_its_own_design_in_sparkcad_is_never_written_over(tmp_path, vault):
    monkey = vault.saved_inside
    vault.saved_inside = lambda n: '' if n == 'PRT-0001' else monkey(n)
    ses, side = _editor(tmp_path, vault)
    assert _rows(ses) == [('PRT-0002', 'LID', 'new')] and 'inside PRT-0001' not in side.calls
    vault.saved_inside = lambda _n: ''                      # saved from its own design after the window opened
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0002']})['vault']
    assert _sent(vault) == ['ASY-0001'] and out['uploaded']
    assert 'Parts not saved: PRT-0002 (sparkCAD has it from its own design).' in out['message']


def test_a_later_save_offers_only_the_part_whose_model_changed(tmp_path, vault):
    ses, _side = _editor(tmp_path, vault)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0001', 'PRT-0002']})
    side = AsmSide(tmp_path, client=vault)
    side.sizes = {'b': (40.0, 25.0, 5.0), 'l': (30.0, 30.0, 3.0)}
    ses, _side = _editor(tmp_path, vault, 'again', side)
    assert _rows(ses) == [('PRT-0001', 'BRACKET', 'changed'), ('PRT-0002', 'LID', 'same')]


def test_a_changed_part_that_is_not_checked_out_is_refused_and_its_row_opens_it(tmp_path, vault):
    """ADR-202: the made parts saved along with an assembly follow the same rule as the assembly."""
    ses, _side = _editor(tmp_path, vault)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0001', 'PRT-0002']})
    vault.check_in('PRT-0001')
    vault.item_url = lambda n: 'https://vault.example/spark_cad/?item=' + n
    side = AsmSide(tmp_path, client=vault)
    side.sizes = {'b': (40.0, 25.0, 5.0), 'l': (30.0, 30.0, 3.0)}
    ses, _side = _editor(tmp_path, vault, 'again', side)
    row, same = ses.scene()['vault']['inside']
    assert 'PRT-0001 is not checked out to you' in row['problem'] and row['url'].endswith('?item=PRT-0001')
    assert same['state'] == 'same' and not same['problem']
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0001']})['vault']
    assert out['uploaded'] and 'Parts not saved: PRT-0001 (PRT-0001 is not checked out to you' in out['message']
    assert _sent(vault) == ['ASY-0001', 'PRT-0001', 'PRT-0002', 'ASY-0001']


def test_an_assembly_always_sends_its_parts_list(tmp_path, vault):
    ses, _side = _editor(tmp_path, vault)
    assert 'parts_list' not in [r for r, _l in ses.scene()['vault']['roles']]          # nothing to untick
    ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': []})
    _rel, record = vault._newest('ASY-0001')
    assert 'parts_list' in [f['role'] for f in record['files']]


def test_a_part_fusion_could_not_export_is_shown_and_never_stops_the_assembly(tmp_path, vault):
    side = AsmSide(tmp_path, client=vault)
    side.sizes = {'b': None, 'l': (30.0, 30.0, 3.0)}
    ses, _side = _editor(tmp_path, vault, side=side)
    assert 'the STEP was not written (no STEP)' in ses.scene()['vault']['inside'][0]['problem']
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0001', 'PRT-0002']})['vault']
    assert _sent(vault) == ['ASY-0001', 'PRT-0002'] and 'Parts not saved: PRT-0001' in out['message']


def test_from_vault_starts_the_parts_first_drawing_and_saves_it_back(tmp_path, vault):
    ses, _side = _editor(tmp_path, vault)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0001']})
    got = ses.command('open_from_vault', {'part_number': 'PRT-0001'})
    assert got['vault']['message'].startswith('Started the first drawing of PRT-0001')
    props = ses.doc['properties']
    assert (props['pn'], props['title'], props['material']) == ('PRT-0001', 'BRACKET', 'Steel') and not ses.doc.get('bom')
    assert props['source'] == 'ASY-0001 FRAME.f3d'          # the file that holds the part; it has none of its own
    values = {e['value'] for s in ses.doc['sheets'] for e in s['elements'] if e.get('value')}
    assert {'40.0', '20.0', '5.0'} <= values                # drawn from the part's own model
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf']})['vault']
    assert out['uploaded'] and _sent(vault) == ['ASY-0001', 'PRT-0001', 'PRT-0001']
    _rel, record = vault._newest('PRT-0001')
    assert record['drawing_source'] == 'PRT-0001.srdrawing' and vault.saved_inside('PRT-0001') == 'ASY-0001'

    # The part's model changes in the assembly: its drawing stays in sparkCAD, never replaced by an empty one.
    side = AsmSide(tmp_path, client=vault)
    side.sizes = {'b': (40.0, 25.0, 5.0), 'l': (30.0, 30.0, 3.0)}
    ses, _side = _editor(tmp_path, vault, 'again', side)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf'], 'inside': ['PRT-0001']})
    _rel, record = vault._newest('PRT-0001')
    assert 'drawing_source' not in [f['role'] for f in record['files']]


def test_the_editor_starts_before_the_parts_are_read_and_says_so(tmp_path, vault):
    from drawing_editor.session import Session
    side, work, state, ready = AsmSide(tmp_path, client=vault), str(tmp_path / 'work'), drawing_job.fresh_state(), []
    while state['phase'] != 'done':
        state = drawing_job.step(state, work, side)
        ready.append((state['phase'], drawing_job.sheet_ready(state)))
        if state['phase'] == 'inside' and state['start'] == 1:
            ses = Session(build_drawing(work), path=os.path.join(work, 'drawing.json'), work=flow.load_work(work))
            ses.vault_client = vault
            ses.command('open_vault_window', {})
            assert 'still reading them (1 of 2)' in ses.scene()['vault']['inside_note'] and len(_rows(ses)) == 1
    assert [p for p, yes in ready if yes] == ['inside'] and ready[-1] == ('done', False)
    ses.command('open_vault_window', {})
    assert len(_rows(ses)) == 2 and not ses.scene()['vault']['inside_note']
    assert drawing_job.sheet_ready({'phase': 'done', 'start': 0})           # nothing inside: at the end, as before


def test_fusion_steps_say_which_part_is_being_saved():
    assert drawing_job.progress({'phase': 'inside', 'start': 1, 'of': 4}) == 'SR Drawing: saving part 2 of 4 for the vault'


def test_a_part_inside_a_linked_design_is_not_this_files_own():
    from test_rename_in_fusion import _Comp, _Design
    design = _Design(inside=[_Comp('L', 'PRT-0009 HINGE', [_Comp('p', 'pin', bodies=1)]), _Comp('b', 'bracket', bodies=1)])
    hinge, pin, bracket = design.rootComponent.allOccurrences
    hinge.isReferencedComponent, pin.assemblyContext = True, hinge
    assert {r['id']: r['in_file'] for r in lf.component_records(design)} == {'r': True, 'L': False, 'p': False, 'b': True}


def test_a_part_inside_is_read_as_a_design_of_its_own():
    from test_rename_in_fusion import _Comp, _Design
    design = _Design(inside=[_Comp('b', 'PRT-0001 BRACKET', bodies=1)])
    design.exportManager = 'the open design'
    comp = design.rootComponent.allOccurrences[0].component
    comp.allOccurrences = type(design.rootComponent.allOccurrences)()
    part = lf.Inside(design, comp, 'PRT-0001 BRACKET')
    found = lf.inside_records(part, {'name': 'PRT-0001 BRACKET', 'part_number': 'PRT-0001', 'description': 'BRACKET',
                                     'material_soft': True})
    assert part.exportManager == 'the open design' and len(found) == 1
    assert found[0]['is_root'] and found[0]['part_number'] == 'PRT-0001' and found[0]['material_soft']
