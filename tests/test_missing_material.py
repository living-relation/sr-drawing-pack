"""ADR-201: a made part with no chosen material is asked for it, it goes into Fusion, and Save to vault waits for it."""
import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import flow, materials, preflight
from test_drawing_job import Side
from test_rename_in_fusion import _Comp, _Design, _finish


def _rec(**kw):
    return dict(dict(id='b', name='PRT-0001 BRACKET', part_number='PRT-0001', description='BRACKET', material='Steel',
                     material_soft=True, is_root=False, has_children=False), **kw)


def test_only_made_parts_are_asked_and_a_linked_one_is_set_in_its_own_design():
    recs = [_rec(id='r', name='ASY-0001 FRAME', part_number='ASY-0001', is_root=True, has_children=True), _rec(),
            _rec(id='c', material_soft=False), _rec(id='n', material='', material_soft=False), _rec(id='l', is_linked=True),
            _rec(id='s', name='SHCS_M4x12', part_number='91290A140')]
    assert [r['id'] for r in materials.missing(recs)] == ['b', 'n', 'l']
    assert [(r['id'], r['rename'], r['needs_material']) for r in materials.ask_rows(recs, [])] == [
        ('b', False, True), ('n', False, True)]
    assert [p['id'] for p in preflight.check(recs) if p['problem'] == 'no material'] == ['b', 'n', 'l']
    left = flow.vault_blockers({'records': recs})
    assert left[0] == 'PRT-0001 BRACKET: no material' and left[2].endswith('set it in its own design')
    assert flow.fix_note({'records': recs}).endswith('pick the material in the window that opens')
    assert flow.fix_note({'records': [recs[4]]}) == ''


def test_the_material_window_never_shows_fusions_time_stamp_as_a_number():
    rows = materials.ask_rows([_rec(name='UPRIGHT', part_number='2026-12-23-02-44-10-512'), _rec(id='k')], [])
    assert [row['number'] for row in rows] == ['', 'PRT-0001']


def test_the_list_starts_with_what_this_design_uses():
    assert materials.choices(['Nylon 6'], ['Brass'], ['Brass', 'Aluminum 6061', 'Nylon 6', 'Oak']) == \
        ['Nylon 6', 'Brass', 'Aluminum 6061']


class MaterialSide(Side):
    material, renamed = 'Steel', True

    def rename_part(self, cid, new):
        raise AssertionError('its name is right already')

    def records(self):
        self.renamed = True
        root, part = Side.records(self)
        return [root, dict(part, material_soft=self.material == 'Steel')]

    def write_material(self, cid, name):
        self.calls.append('write_material')
        assert cid == 'b'
        self.material = name
        return []


@pytest.mark.parametrize('picked, kept', [('Nylon 6', []), (None, ['PRT-0001 BRACKET: no material'])])
def test_the_pick_is_in_the_model_before_the_step_is_written(tmp_path, picked, kept):
    side = MaterialSide(tmp_path, client=FakeVault(str(tmp_path / 'vault'), ('ASY-0001', 'PRT-0001')))
    side.pn = {'r': 'ASY-0001', 'b': 'PRT-0001'}
    work = str(tmp_path / 'work')
    state = drawing_job.step(drawing_job.fresh_state(), work, side)
    assert state['phase'] == 'approve' and [r['id'] for r in state['rows']] == ['b']
    answer = {'b': {'description': 'BRACKET', 'material': picked}} if picked else None
    data = _finish(drawing_job.answered(state, answer), work, side)
    assert flow.vault_blockers(data) == kept and (data['records'][1]['material'] == 'Nylon 6') is bool(picked)
    if picked:
        assert side.calls.index('write_material') < side.calls.index('export_step')


class _Material(object):
    def __init__(self, name):
        self.name = name


class _Attrs(dict):
    def itemByName(self, group, name):
        value = self.get((group, name))
        return type('Attr', (), {'value': value})() if value is not None else None

    def add(self, group, name, value):
        self[(group, name)] = value


def _part(cid, *names):
    """As Fusion behaves (seen live 2026-12-22): the component shows a material only when all its bodies share it."""
    class Part(_Comp):
        @property
        def material(self):
            found = {b.material.name for b in self.bRepBodies}
            return self.bRepBodies[0].material if len(found) == 1 else None
    comp = Part(cid, cid, bodies=0)
    for name in names:
        body = type('Body', (), {'name': 'Body1'})()
        body.material = _Material(name)
        comp.bRepBodies.append(body)
    comp.attributes = _Attrs()
    return comp


@pytest.fixture
def fusion(monkeypatch):
    monkeypatch.setattr(lf, 'default_material', lambda design: 'Steel')
    monkeypatch.setattr(lf, '_find_material', lambda design, name: None if name == 'Gone' else _Material(name))


def _read(design):
    return {r['id']: (r['material'], r['material_soft']) for r in lf.component_records(design)}


def test_fusions_default_counts_only_once_it_was_picked(fusion):
    plain, mixed, own = _part('p', 'Steel', 'Steel'), _part('m', 'Nylon 6', 'Steel'), _part('o', 'Nylon 6', 'Brass')
    design = _Design(inside=[plain, mixed, own])
    found = _read(design)
    assert (found['p'], found['m'], found['o']) == (('Steel', True), ('Nylon 6 / Steel', True), ('Nylon 6 / Brass', False))
    assert lf.write_material(design, 'p', 'Steel') == [] and _read(design)['p'] == ('Steel', False)
    assert lf.write_material(design, 'm', 'Brass') == [] and _read(design)['m'] == ('Nylon 6 / Brass', False)    # own one kept
    assert 'no material called Gone' in lf.write_material(design, 'o', 'Gone')[0][1]


def test_sparkcads_material_replaces_every_bodys_own(fusion):
    """ADR-224: the Data Card names the material, so a body's own one does not stay."""
    design = _Design(inside=[_part('o', 'Nylon 6', 'Brass')])
    assert lf.write_material(design, 'o', 'Aluminum 6061', True) == [] and _read(design)['o'] == ('Aluminum 6061', False)
    assert lf.has_material(design, 'Brass') and not lf.has_material(design, 'Gone')


def test_a_whole_assembly_of_one_chosen_material_is_not_asked_again(fusion):
    design = _Design(inside=[_part('a', 'Aluminum 6061'), _part('b', 'Aluminum 6061')])
    assert [_read(design)[i] for i in 'ab'] == [('Aluminum 6061', False)] * 2
