"""The three buttons end to end, with Fusion replaced by stand-ins (lifecycle_fusion is tested with fake objects)."""
import json
import os

import pytest

import lifecycle_fusion as lf
from srdp_lifecycle import flow, handover
from srdp_lifecycle.vault_client import FakeVault, VaultUnavailable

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


def test_component_records_from_fusion():
    recs = lf.component_records(fake_design())
    assert [(r['id'], r['part_number'], r['is_root'], r['has_children'], r['is_linked']) for r in recs] == [
        ('r', 'Frame', True, True, False), ('b', 'Bracket', False, False, False),
        ('s', '91292A111', False, False, False), ('l', 'Hinge', False, False, True)]
    assert recs[1]['material_soft'] is False
    d = fake_design()
    d.rootComponent.allOccurrences.items[0].component.material = Named('Steel')     # same as the design default
    assert lf.component_records(d)[1]['material_soft'] is True


def test_get_part_numbers_writes_into_fusion(tmp_path):
    design = fake_design()
    vault = FakeVault(str(tmp_path))
    result = flow.get_part_numbers(lf.component_records(design), vault, 'dan',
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
    assert probs == [('Quiet', 'Fusion did not keep PRT-0007')]


def test_get_part_numbers_without_vault_changes_nothing():
    design = fake_design()
    with pytest.raises(VaultUnavailable):
        flow.get_part_numbers(lf.component_records(design), None, 'dan',
                              lambda numbers: lf.write_numbers(design, numbers))
    assert lf.components_by_id(design)['b'].partNumber == 'Bracket'


def test_choices_are_remembered_on_the_component():
    design = fake_design()
    comp = lf.components_by_id(design)['b']
    lf.save_choice(comp, 'customer', '')
    rec = [r for r in lf.component_records(design) if r['id'] == 'b'][0]
    assert rec['source_override'] == 'customer'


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


def test_make_drawing_writes_step_bom_and_handover(tmp_path):
    recs = [dict(id='r', name='Frame', part_number='ASY-0001', description='Frame', material='', material_soft=False,
                 is_root=True, has_children=True, source_override='', kind_override='')]
    export_step, write_sidecar = _fake_exports(tmp_path)
    out = flow.make_drawing(recs, str(tmp_path / 'out'), export_step, write_sidecar, render_mode='Exact Lines')
    folder = str(tmp_path / 'out' / 'ASY-0001')
    assert out['folder'] == folder
    assert sorted(os.listdir(folder)) == ['ASY-0001.bom.json', 'ASY-0001.sparkcad.json', 'ASY-0001.step']
    h = handover.load(out['handover_path'])
    assert h['status'] == 'ready' and h['step_protocol'] == 'AP242'
    assert [f['role'] for f in h['files']] == ['step', 'bom_json']
    assert h['children'] == [
        {'part_number': 'PRT-0001', 'qty': 2, 'source': 'made', 'kind': 'PRT', 'description': 'Bracket'},
        {'part_number': '91292A111', 'qty': 1, 'source': 'bought', 'kind': None, 'description': 'Screw'}]
    assert out['problems'] == []


def test_make_drawing_without_number_is_a_draft_named_after_the_design(tmp_path):
    recs = [dict(id='r', name='Frame v3', part_number='', description='', material='Steel', material_soft=False,
                 is_root=True, has_children=False, source_override='', kind_override='')]
    export_step, write_sidecar = _fake_exports(tmp_path)
    out = flow.make_drawing(recs, str(tmp_path / 'out'), export_step, write_sidecar)
    assert os.path.basename(out['folder']) == 'Frame v3'
    assert handover.load(out['handover_path'])['status'] == 'draft'
    assert {p['problem'] for p in out['problems']} == {'no part number', 'no description'}


def test_save_to_vault_finds_outputs_and_uploads(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    number = vault.reserve('PRT', 1, 'dan')[0]
    recs = [dict(id='r', name='Bracket', part_number=number, description='Bracket', material='Al',
                 material_soft=False, is_root=True, has_children=False, source_override='', kind_override='')]
    export_step, write_sidecar = _fake_exports(tmp_path)
    made = flow.make_drawing(recs, str(tmp_path / 'out'), export_step, write_sidecar)
    pdf = os.path.join(made['folder'], number + '.pdf')
    open(pdf, 'w').write('%PDF')
    found = flow.find_outputs(made['folder'])
    assert found['drawing_pdf'] == pdf and found['step'].endswith('.step') and found['bom_json'].endswith('.bom.json')
    nc = tmp_path / 'op1.nc'
    nc.write_text('G0 X0')
    res = flow.save_to_vault(made['handover_path'], ['drawing_pdf', 'nc'], {'nc': str(nc)},
                             str(tmp_path / 'packages'), vault)
    assert res['upload']['status'] == 'in work'
    assert sorted(os.listdir(res['folder'])) == sorted(
        [number + '.step', number + '.bom.json', number + '.pdf', 'op1.nc', number + '.sparkcad.json'])


def test_save_to_vault_keeps_the_package_when_upload_is_not_there(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    number = vault.reserve('PRT', 1, 'dan')[0]
    recs = [dict(id='r', name='Bracket', part_number=number, description='Bracket', material='Al',
                 material_soft=False, is_root=True, has_children=False, source_override='', kind_override='')]
    export_step, write_sidecar = _fake_exports(tmp_path)
    made = flow.make_drawing(recs, str(tmp_path / 'out'), export_step, write_sidecar)
    open(os.path.join(made['folder'], number + '.pdf'), 'w').write('%PDF')
    res = flow.save_to_vault(made['handover_path'], ['drawing_pdf'], {}, str(tmp_path / 'packages'), None)
    assert res['upload'] is None and 'no vault' in res['message']
    assert os.path.isfile(os.path.join(res['folder'], number + '.sparkcad.json'))


def test_srexport_is_found_beside_the_addin(tmp_path):
    addins = tmp_path / 'AddIns'
    me = addins / 'SRDrawingPDF'
    sre = addins / 'SRExport'
    me.mkdir(parents=True)
    sre.mkdir()
    assert lf.find_srexport(lf.srexport_candidates(str(me))) is None        # folder there, code not yet
    for name in lf.SREXPORT_FILES:
        (sre / name).write_text('')
    assert lf.find_srexport(lf.srexport_candidates(str(me))) == str(sre)
    other = tmp_path / 'elsewhere'
    other.mkdir()
    for name in lf.SREXPORT_FILES:
        (other / name).write_text('')
    assert lf.find_srexport(lf.srexport_candidates(str(me), configured=str(other))) == str(other)


def test_buttons_module_loads_without_fusion():
    import lifecycle_commands as lc
    assert [c[0] for c in lc.CMDS] == list(lc.STEPS)
    assert lc._source_kind('Bought') == ('bought', '') and lc._source_kind('CBL') == ('made', 'CBL')
    assert lc._pick_of(dict(name='SHCS M3x8', part_number='')) == 'Bought'
    assert lc._pick_of(dict(name='Arm', part_number='', has_children=True)) == 'SUB'
