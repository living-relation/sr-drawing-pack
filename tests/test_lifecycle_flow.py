"""The SR Drawing flow end to end (ADR-072), with Fusion replaced by stand-ins (lifecycle_fusion is tested with fake objects)."""
import json
import os

import pytest

import lifecycle_fusion as lf
from srdp_lifecycle import flow, handover, package  # noqa: F401
from srdp_lifecycle.vault_client import VaultRefused
from fake_vault import FakeVault

STEP_TEXT = "ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF'));\nENDSEC;\n"


# ---- Fusion stand-ins ---------------------------------------------------------------------------------

class Attr(object):
    def __init__(self, value):
        self.value = value


class Attrs(object):
    def __init__(self):
        self.d = {}

    def itemByName(self, group, name):
        return self.d.get((group, name))

    def add(self, group, name, value):
        self.d[(group, name)] = Attr(value)
        return self.d[(group, name)]


class Named(object):
    def __init__(self, name):
        self.name = name


class Coll(object):
    def __init__(self, items):
        self.items = items
        self.count = len(items)

    def item(self, i):
        return self.items[i]


class Comp(object):
    def __init__(self, cid, name, pn='', desc='', mat='Steel', children=0, locked=False):
        self.id, self.name, self.description = cid, name, desc
        self._pn = pn or name                      # Fusion shows the name when no number was typed
        self.material = Named(mat) if mat else None
        self.occurrences = Coll([None] * children)
        self.attributes = Attrs()
        self.locked = locked

    @property
    def partNumber(self):
        return self._pn

    @partNumber.setter
    def partNumber(self, value):
        if self.locked:
            raise RuntimeError('3 : the component is referenced')
        self._pn = value


class Occ(object):
    def __init__(self, comp, linked=False):
        self.component = comp
        self.isReferencedComponent = linked


class Design(object):
    def __init__(self, root, occs):
        self.rootComponent = root
        root.allOccurrences = Coll(occs)


def fake_design():
    root = Comp('r', 'Frame', desc='Frame', mat='Steel', children=3)
    bracket = Comp('b', 'Bracket', desc='Bracket', mat='Aluminum')
    screw = Comp('s', 'SHCS M3x8', pn='91292A111', desc='Screw')
    linked = Comp('l', 'Hinge', desc='Hinge', mat='Aluminum', locked=True)
    return Design(root, [Occ(bracket), Occ(bracket), Occ(screw), Occ(linked, linked=True)])


def test_component_records_from_fusion(monkeypatch):
    recs = lf.component_records(fake_design())
    assert [(r['id'], r['part_number'], r['is_root'], r['has_children'], r['is_linked']) for r in recs] == [
        ('r', 'Frame', True, True, False), ('b', 'Bracket', False, False, False),
        ('s', '91292A111', False, False, False), ('l', 'Hinge', False, False, True)]
    assert recs[1]['material_soft'] is False
    monkeypatch.setattr(lf, 'default_material', lambda design: 'Steel')
    d = fake_design()
    d.rootComponent.allOccurrences.items[0].component.material = Named('Steel')     # Fusion's default
    assert lf.component_records(d)[1]['material_soft'] is True


def test_auto_part_numbers_writes_into_fusion(tmp_path):
    design = fake_design()
    vault = FakeVault(str(tmp_path))
    result = flow.auto_part_numbers(lf.component_records(design), vault, 'dan',
                                    lambda numbers: lf.write_numbers(design, numbers))
    comps = lf.components_by_id(design)
    assert comps['r'].partNumber == 'ASY-0001' and comps['b'].partNumber == 'PRT-0001'
    assert comps['s'].partNumber == '91292A111'                          # bought: keeps the maker number
    # A linked component cannot be changed from here: no number is used up on it, and it is reported.
    assert result['numbers'] == {'r': 'ASY-0001', 'b': 'PRT-0001'}
    assert comps['l'].partNumber == 'Hinge'
    assert result['problems'] == [('Hinge', flow.LINKED_PROBLEM)]
    assert vault.reserve('PRT', 1, 'dan') == ['PRT-0002']


def test_write_failure_is_reported_per_component():
    design = fake_design()
    comps = lf.components_by_id(design)
    comps['b'].locked = True
    probs = lf.write_numbers(design, {'b': 'PRT-0005', 'r': 'ASY-0005'})
    assert [p[0] for p in probs] == ['Bracket'] and comps['r'].partNumber == 'ASY-0005'


def test_fusion_is_made_to_ask_to_save_after_a_number_is_written():
    design = fake_design()
    note = lambda: design.rootComponent.attributes.itemByName(lf.ATTR_GROUP, 'numbers_written')
    lf.write_numbers(design, {})
    assert note() is None
    lf.write_numbers(design, {'b': 'PRT-0005'})
    assert note() is not None


class Silent(Comp):
    """A component that takes the write without error but keeps its old number."""

    @property
    def partNumber(self):
        return self._pn

    @partNumber.setter
    def partNumber(self, value):
        pass


def test_a_write_fusion_did_not_keep_is_reported():
    root = Comp('r', 'Frame', children=1)
    design = Design(root, [Occ(Silent('q', 'Quiet'))])
    probs = lf.write_numbers(design, {'q': 'PRT-0007'})
    (name, text), = probs
    assert name == 'Quiet' and text.startswith('Fusion did not keep PRT-0007.')
    assert 'Remove from shared part number' in text        # the click that helps (ADR-210)


def test_auto_part_numbers_without_vault_carries_on_and_flags_it():
    design = fake_design()
    res = flow.auto_part_numbers(lf.component_records(design), None, 'dan',
                                 lambda numbers: lf.write_numbers(design, numbers))
    assert res['numbers'] == {} and 'no vault is set up' in res['vault_note']
    assert lf.components_by_id(design)['b'].partNumber == 'Bracket'


def test_an_old_number_in_the_name_is_told_to_the_vault(tmp_path):
    """ADR-217: "FH-201 Flange" takes PRT-0001 and sparkCAD keeps FH-201 as its old number; a plain name tells nothing."""
    from srdp_lifecycle import part_numbers
    recs = part_numbers.with_name_fields([
        {'id': 'r', 'name': 'Frame', 'part_number': 'Frame', 'is_root': True, 'has_children': True},
        {'id': 'f', 'name': 'FH-201 Flange', 'part_number': 'FH-201 Flange'},
        {'id': 'p', 'name': 'Plate', 'part_number': 'Plate'}])
    vault = FakeVault(str(tmp_path))
    res = flow.auto_part_numbers(recs, vault, 'dan', lambda n: [])
    assert res['numbers'] == {'r': 'ASY-0001', 'f': 'PRT-0001', 'p': 'PRT-0002'}
    assert vault.old_numbers() == {'PRT-0001': ['FH-201']}
    # A part that takes no new number tells nothing more.
    flow.note_old_numbers(vault, recs, {})
    assert vault.old_numbers() == {'PRT-0001': ['FH-201']}
    assert flow.note_old_numbers(vault, recs, {'f': 'PRT-0001', 'p': 'PRT-0002'}) == ['FH-201']        # told again: one copy
    assert vault.old_numbers() == {'PRT-0001': ['FH-201']}


def test_a_vault_without_old_numbers_does_not_stop_the_numbering(tmp_path):
    from srdp_lifecycle import part_numbers
    from srdp_lifecycle.vault_client import HttpVault

    class OldServer(FakeVault):
        note_old_number = None                                  # an older stand-in: no such call
    recs = part_numbers.with_name_fields([{'id': 'f', 'name': 'FH-201 Flange', 'part_number': 'FH-201 Flange'}])
    assert flow.auto_part_numbers(recs, OldServer(str(tmp_path)), 'dan', lambda n: [])['numbers'] == {'f': 'PRT-0001'}

    client = HttpVault('https://vault.invalid')
    asked = []

    def refuse(name, args):
        asked.append((name, args))
        raise VaultRefused('the vault refused (HTTP 404)', 404, 'PGRST202')
    client._rpc = refuse
    assert client.note_old_number('PRT-0001', 'FH-201') is False
    assert asked == [('scad_note_old_number', {'p_vault_id': 'PRT-0001', 'p_number': 'FH-201'})]


class RefusesPrt(FakeVault):
    def reserve(self, kind, count, user):
        if kind == 'PRT':
            raise VaultRefused('the vault refused (HTTP 403): no PRT numbers for dan', 403, 'forbidden')
        return FakeVault.reserve(self, kind, count, user)


def test_a_later_kind_refused_lists_the_taken_numbers_under_drawing_checks(tmp_path):
    design = fake_design()
    vault = RefusesPrt(str(tmp_path))
    res = flow.auto_part_numbers(lf.component_records(design), vault, 'dan',
                                 lambda numbers: lf.write_numbers(design, numbers))
    comps = lf.components_by_id(design)
    assert res['numbers'] == {} and comps['r'].partNumber == 'Frame' and comps['b'].partNumber == 'Bracket'
    note = res['vault_note']
    assert note.startswith('No part numbers written into Fusion: '
                           'the vault refused (HTTP 403): no PRT numbers for dan.')
    assert note.count('DRAFT') == 1
    assert 'Already taken in the vault and left unused: ASY-0001 (Frame).' in note
    assert 'PRT-' not in note.split('unused:')[1]               # the refused kind took nothing
    assert note in flow.flags({'vault_note': note})


def test_the_first_kind_refused_lists_no_taken_numbers(tmp_path):
    design = fake_design()

    class RefusesAsy(FakeVault):
        def reserve(self, kind, count, user):
            raise VaultRefused('the vault refused (HTTP 403)', 403, 'forbidden')
    res = flow.auto_part_numbers(lf.component_records(design), RefusesAsy(str(tmp_path)), 'dan', lambda n: [])
    assert 'unused' not in res['vault_note'] and 'DRAFT' in res['vault_note']


def test_a_made_or_bought_mark_left_in_an_old_file_is_not_read():
    design = fake_design()
    comp = lf.components_by_id(design)['b']
    comp.attributes.add(lf.ATTR_GROUP, 'source', 'bought')      # what the first version wrote (ADR-232)
    rec = [r for r in lf.component_records(design) if r['id'] == 'b'][0]
    assert 'source_override' not in rec
    from srdp_lifecycle import part_numbers
    assert part_numbers.classify(rec)['source'] == 'made'


def _fake_exports(tmp_path):
    def export_step(path):
        with open(path, 'w', encoding='ascii') as f:
            f.write(STEP_TEXT)
        return path

    def write_sidecar(step_path):
        bom = os.path.splitext(step_path)[0] + '.bom.json'
        comps = [{'id': 'b', 'name': 'Bracket', 'part_number': 'PRT-0001', 'description': 'Bracket',
                  'quantity': 2, 'is_assembly': False, 'occurrences': ['Bracket:1', 'Bracket:2']},
                 {'id': 's', 'name': 'SHCS M3x8', 'part_number': '91292A111', 'description': 'Screw',
                  'quantity': 1, 'is_assembly': False, 'occurrences': ['SHCS M3x8:1']}]
        with open(bom, 'w', encoding='utf-8') as f:
            json.dump({'components': comps}, f)
        return bom
    return export_step, write_sidecar


def _work(tmp_path, recs, with_files=True):
    """A work folder as the SR Drawing flow leaves it: records, checks and the hidden vault inputs."""
    work = str(tmp_path / 'work')
    os.makedirs(work, exist_ok=True)
    export_step, write_sidecar = _fake_exports(tmp_path)
    cap = flow.capture_vault_inputs(work, recs, export_step, write_sidecar) if with_files else \
        {'step': None, 'bom_json': None, 'problems': []}
    flow.write_work(work, {'records': recs, 'checks': [], 'numbers': {}, 'number_problems': [], 'vault_note': '',
                           'render_mode': 'Exact Lines', 'step': cap['step'], 'bom_json': cap['bom_json'],
                           'capture_problems': cap['problems']})
    return flow.load_work(work)


def test_hidden_vault_inputs_and_the_handover_built_at_save_time(tmp_path):
    recs = [dict(id='r', name='ASY-0001 FRAME', part_number='ASY-0001', description='Frame', material='', material_soft=False,
                 is_root=True, has_children=True, source_override='', kind_override='')]
    work = _work(tmp_path, recs)
    assert sorted(os.listdir(os.path.join(work['folder'], 'vault-inputs'))) == ['ASY-0001.bom.json', 'ASY-0001.step']
    h = flow.handover_record(work)
    assert h['status'] == 'ready' and h['step_protocol'] == 'AP242' and h['render_mode'] == 'Exact Lines'
    assert h['children'] == [
        {'part_number': 'PRT-0001', 'qty': 2, 'source': 'made', 'kind': 'PRT', 'description': 'Bracket'},
        {'part_number': '91292A111', 'qty': 1, 'source': 'bought', 'kind': None, 'description': 'Screw',
         'hardware': True}]


def test_a_failed_capture_is_flagged_not_fatal(tmp_path):
    def broken(path):
        raise RuntimeError('export failed')
    recs = [dict(id='r', name='Frame', part_number='', description='', material='Al', is_root=True)]
    cap = flow.capture_vault_inputs(str(tmp_path), recs, broken, None)
    assert cap['step'] is None and 'STEP was not written (export failed)' in cap['problems'][0]
    work = {'records': recs, 'checks': [{'component': 'Frame', 'problem': 'no description'}],
            'number_problems': [('Hinge', flow.LINKED_PROBLEM)], 'vault_note': 'No part numbers taken: x.',
            'capture_problems': cap['problems']}
    assert flow.flags(work)[:3] == ['Frame: no description', 'Hinge: ' + flow.LINKED_PROBLEM,
                                    'No part numbers taken: x.']
    with pytest.raises(package.PackageError):
        flow.handover_record(dict(work, step=None))


def test_save_to_vault_uploads_the_editor_outputs(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    number = vault.reserve('PRT', 1, 'dan')[0]
    recs = [dict(id='r', name=number + ' BRACKET', part_number=number, description='Bracket', material='Al',
                 material_soft=False, is_root=True, has_children=False, source_override='', kind_override='')]
    work = _work(tmp_path, recs)
    pdf = tmp_path / 'drawing.pdf'
    pdf.write_text('%PDF')
    dxf = tmp_path / (number + '.dxf')
    dxf.write_text('0')
    res = flow.save_to_vault(work, {'drawing_pdf': str(pdf)}, ['drawing_pdf', 'dxf'], {'dxf': str(dxf)},
                             str(tmp_path / 'packages'), vault)
    assert res['upload']['status'] == 'in work'
    assert sorted(os.listdir(res['folder'])) == sorted(
        [number + '.step', number + '.bom.json', 'drawing.pdf', number + '.dxf', number + '.sparkcad.json'])


def test_this_file_takes_its_place_is_sent_with_one_save_only(tmp_path):
    """An editor left open must not answer for a later save, after a roll back for example (ADR-325)."""
    vault = FakeVault(str(tmp_path / 'vault'))
    number = vault.reserve('PRT', 1, 'dan')[0]
    work = _work(tmp_path, [dict(id='r', name=number + ' BRACKET', part_number=number, description='Bracket', material='Al',
                                 material_soft=False, is_root=True, has_children=False, source_override='', kind_override='',
                                 fusion_file='urn:two', fusion_file_confirmed=True, fusion_file_replaces='urn:one')])
    pdf = tmp_path / 'drawing.pdf'
    pdf.write_text('%PDF')
    first, second = (flow.save_to_vault(work, {'drawing_pdf': str(pdf)}, ['drawing_pdf'], {}, str(tmp_path / 'p'), vault)['handover']
                     for _n in range(2))
    assert first['fusion_file_replaces'] == 'urn:one' and first['fusion_file_confirmed']
    assert second['fusion_file'] == 'urn:two' and not {'fusion_file_replaces', 'fusion_file_confirmed'} & set(second)
    step = {'step': work['step']}
    assert 'fusion_file_replaces' not in flow.handover_record(dict(step, handover=first))       # opened from the vault


def test_save_to_vault_refuses_a_draft_and_keeps_the_package_without_upload(tmp_path):
    # a legacy number read from the name passes the name rule but is no vault number, so the item is a draft
    draft = _work(tmp_path, [dict(id='r', name='FH-200 FRAME v3', part_number='', description='Frame', material='Al', is_root=True)])
    pdf = tmp_path / 'drawing.pdf'
    pdf.write_text('%PDF')
    with pytest.raises(package.PackageError, match='draft'):
        flow.save_to_vault(draft, {'drawing_pdf': str(pdf)}, ['drawing_pdf'], {}, str(tmp_path / 'p'), None)
    vault = FakeVault(str(tmp_path / 'vault'))
    number = vault.reserve('PRT', 1, 'dan')[0]
    ready = _work(tmp_path / 'b', [dict(id='r', name=number + ' BRACKET', part_number=number, description='Bracket',
                                        material='Al', is_root=True)])
    res = flow.save_to_vault(ready, {'drawing_pdf': str(pdf)}, ['drawing_pdf'], {}, str(tmp_path / 'packages'), None)
    assert res['upload'] is None and 'no vault' in res['message']
    assert os.path.isfile(os.path.join(res['folder'], number + '.sparkcad.json'))


def test_srexport_is_the_one_beside_srdrawing_in_the_package(tmp_path):
    root = tmp_path / 'sr-drawing-pack'
    me = root / 'SRDrawing'
    sre = root / 'SRExport'
    me.mkdir(parents=True)
    sre.mkdir()
    assert lf.bundled_srexport(str(me)) is None        # folder there, code not yet
    for name in lf.SREXPORT_FILES:
        (sre / name).write_text('')
    assert lf.bundled_srexport(str(me)) == str(sre)


def test_srexport_elsewhere_is_not_used(tmp_path):
    me = tmp_path / 'active' / 'sr-drawing-pack' / 'SRDrawing'
    me.mkdir(parents=True)
    old = tmp_path / 'active' / 'sr-export' / 'SRExport'       # the retired separate clone (ADR-138)
    old.mkdir(parents=True)
    for f in lf.SREXPORT_FILES:
        (old / f).write_text('')
    assert lf.bundled_srexport(str(me)) is None


# ---- P10a, ADR-110: Fusion's F3D archive goes with every save ----

def _f3d_export(path):
    with open(path, 'wb') as f:
        f.write(b'PK\x03\x04 fusion archive')
    return path


def test_the_f3d_archive_is_written_beside_the_step_and_sent_with_the_package(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    number = vault.reserve('PRT', 1, 'dan')[0]
    recs = [dict(id='r', name=number + ' BRACKET', part_number=number, description='Bracket', material='Al',
                 material_soft=False, is_root=True, has_children=False, source_override='', kind_override='')]
    work = str(tmp_path / 'work')
    os.makedirs(work)
    export_step, write_sidecar = _fake_exports(tmp_path)
    cap = flow.capture_vault_inputs(work, recs, export_step, write_sidecar, _f3d_export)
    assert cap['f3d'] == os.path.join(work, 'vault-inputs', number + '.f3d') and cap['problems'] == []
    flow.write_work(work, {'records': recs, 'checks': [], 'numbers': {}, 'number_problems': [], 'vault_note': '',
                           'render_mode': 'Exact Lines', 'step': cap['step'], 'bom_json': cap['bom_json'],
                           'f3d': cap['f3d'], 'capture_problems': []})
    pdf = tmp_path / 'drawing.pdf'
    pdf.write_text('%PDF')
    res = flow.save_to_vault(flow.load_work(work), {'drawing_pdf': str(pdf)}, ['drawing_pdf'], {},
                             str(tmp_path / 'packages'), vault)
    assert number + '.f3d' in os.listdir(res['folder'])
    entry = [f for f in res['handover']['files'] if f['role'] == 'f3d'][0]
    assert entry['name'] == number + '.f3d' and entry['made_from'] == res['handover']['step_sha256']


def test_a_failed_f3d_export_is_flagged_and_save_to_vault_waits(tmp_path):
    def broken(path):
        raise RuntimeError('archive export failed')
    recs = [dict(id='r', name='PRT-0001 BRACKET', part_number='PRT-0001', description='Bracket', is_root=True)]
    export_step, write_sidecar = _fake_exports(tmp_path)
    cap = flow.capture_vault_inputs(str(tmp_path), recs, export_step, write_sidecar, broken)
    assert cap['step'] and cap['bom_json'] and cap['f3d'] is None
    assert cap['problems'] == ['The F3D of the model was not written (archive export failed). sparkCAD needs it: click '
                               'Rebuild']
    stop = ['The F3D of the model was not written (archive export failed). Click Rebuild']
    assert flow.f3d_blockers(dict(cap, records=recs)) == stop == flow.vault_blockers(dict(cap, records=recs))[-1:]
    assert flow.f3d_blockers({'records': recs, 'f3d': str(tmp_path / 'gone.f3d')})[0].count('the file is gone') == 1
    linked = recs + [dict(id='b', name='PRT-0002 LID', part_number='PRT-0002', is_linked=True)]
    assert flow.f3d_blockers(dict(cap, records=linked)) == []           # noted only: sparkCAD asks for it at Submit
    assert flow.f3d_blockers(dict(cap, records=recs, handover={'part_number': 'PRT-0001'})) == []


def test_fusion_archive_export_uses_fusions_own_archive_of_the_whole_design(tmp_path):
    seen = []

    class Opts(object):
        pass

    class EM(object):
        def createFusionArchiveExportOptions(self, path, comp):
            seen.append((path, comp))
            o = Opts()
            o.path = path
            return o

        def execute(self, opts):
            with open(opts.path, 'wb') as f:
                f.write(b'PK')
            return True

    class Design(object):
        exportManager = EM()
        rootComponent = 'root'
    path = str(tmp_path / 'PRT-0001.f3d')
    assert lf.export_f3d(Design(), path) == path and seen == [(path, 'root')]
