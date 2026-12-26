"""ADR-325: a number this vault never gave out counts as none, and only a clear answer from the vault says so."""
import types

import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import existing, flow, vault_client as vc
from test_drawing_job import Side
from test_rename_in_fusion import _Comp, _Design, _Items
from test_shared_part_numbers import Group, design as one_part
from test_vault_lock import Design, make

OLD = 'PRT-0033'


class OldSide(Side):
    """A frame with a lid that carries a number from the test vault in Fusion, in its name and in its own note."""
    linked = False

    def __init__(self, tmp, client):
        Side.__init__(self, tmp, client=client)
        self.pn, self.names = {'r': 'ASY-0001', 'b': OLD}, {'r': 'ASY-0001 FRAME', 'b': OLD + ' LID'}

    def records(self):
        return [dict(r, name=self.names[r['id']], in_file=not (r['id'] == 'b' and self.linked),
                     is_linked=r['id'] == 'b' and self.linked) for r in Side.records(self)]


def _click(tmp_path, side):
    state, work = drawing_job.fresh_state(), str(tmp_path / 'work')
    while state['phase'] != 'done':
        state = drawing_job.step(state, work, side)
    return flow.load_work(work)


def test_the_part_gets_a_new_number_in_fusion_and_the_engineer_is_told(tmp_path):
    side = OldSide(tmp_path, FakeVault(str(tmp_path / 'v'), ['ASY-0001']))
    data = _click(tmp_path, side)
    assert side.pn == {'r': 'ASY-0001', 'b': 'PRT-0001'} and len(side.client.calls) == 1
    assert ['PRT-0033 LID', 'this sparkCAD never gave out PRT-0033; it gets PRT-0001 now'] in data['number_problems']
    assert [r['part_number'] for r in data['records']] == ['ASY-0001', 'PRT-0001']
    _click(tmp_path, side)
    assert len(side.client.calls) == 1                      # the next click finds a number of this vault


def test_a_number_of_this_vault_is_never_given_twice(tmp_path):
    vault = FakeVault(str(tmp_path / 'v'), ['ASY-0001', OLD])
    side = OldSide(tmp_path, vault)
    _click(tmp_path, side)
    assert side.pn['b'] == OLD and not vault.calls
    side.pn['b'], side.names['b'] = '2026-12-24-08-01-52-630', OLD + ' LID'      # Fusion lost it, the name has it
    _click(tmp_path, side)
    assert side.pn['b'] == OLD and not vault.calls


@pytest.mark.parametrize('why', [vc.VaultUnavailable('no answer from sparkCAD'), vc.VaultError('an odd answer')])
def test_without_a_clear_answer_no_number_is_taken_or_written(tmp_path, monkeypatch, why):
    vault = FakeVault(str(tmp_path / 'v'))
    side = OldSide(tmp_path, vault)
    side.pn['r'], side.names['r'] = '', 'FRAME'             # the frame has no number yet, and gets none either

    def no(_numbers):
        raise why
    monkeypatch.setattr(vault, 'issued_numbers', no)
    data = _click(tmp_path, side)
    assert side.pn == {'r': '', 'b': OLD} and not vault.calls
    assert data['vault_note'] == 'No part numbers were taken: %s.' % why


def test_a_design_with_no_number_at_all_is_not_asked_about(tmp_path, monkeypatch):
    vault = FakeVault(str(tmp_path / 'v'))
    monkeypatch.setattr(vault, 'issued_numbers', None)
    side = Side(tmp_path, client=vault)
    _click(tmp_path, side)
    assert side.pn == {'r': 'ASY-0001', 'b': 'PRT-0001'}


def test_a_linked_part_is_named_and_stops_the_save(tmp_path):
    side = OldSide(tmp_path, FakeVault(str(tmp_path / 'v'), ['ASY-0001']))
    side.linked = True
    data = _click(tmp_path, side)
    assert side.pn['b'] == OLD and not side.client.calls
    assert ['PRT-0033 LID', 'this sparkCAD never gave out PRT-0033; ' + flow.LINKED_PROBLEM] in data['number_problems']
    assert any('no part number: PRT-0033 LID' in line for line in flow.vault_blockers(data))


def test_two_numbers_on_one_part_are_for_the_engineer_to_sort_out(tmp_path):
    side = OldSide(tmp_path, FakeVault(str(tmp_path / 'v'), ['ASY-0001', 'PRT-0500']))
    side.names['b'] = 'PRT-0500 LID'
    data = _click(tmp_path, side)
    assert side.pn['b'] == OLD and not side.client.calls
    assert 'goes by PRT-0033, which this sparkCAD never gave out, but it also carries PRT-0500' in data['vault_note']


def test_a_number_this_pc_kept_from_the_other_vault_is_not_used(tmp_path):
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'v'), ['ASY-0009']))
    existing.keep_numbers(side.file(), {'r': 'ASY-0009', 'b': OLD})
    _click(tmp_path, side)
    assert side.pn == {'r': 'ASY-0009', 'b': 'PRT-0001'}


def test_the_designs_own_note_takes_the_new_number(monkeypatch):
    monkeypatch.setattr(lf, 'components_by_id', lambda d: {'root': d.rootComponent})
    design = Design(OLD + ' LID', 'urn:lid', OLD, vault_file='urn:lid', vault_number=OLD, vault_file_ok='urn:old')
    assert lf.write_numbers(design, {'root': 'PRT-0001'}) == []
    assert lf.file_note(design) == {'file': 'urn:lid', 'number': 'PRT-0001', 'ok': False, 'replaces': ''}


class LidSide(Side):
    """One saved part, written and read by the add-in's own Fusion code. The file takes its new name at once."""

    def __init__(self, tmp, client, lid):
        Side.__init__(self, tmp, client=client)
        self.lid, self.saved_as = lid, 'urn:lid'

    def records(self):
        return lf.component_records(self.lid)

    def rename_file(self, new):
        self.lid.rootComponent.name = new['name']
        return []

    def file_renamed(self, new):
        return True

    def rename_part(self, cid, new):
        return lf.rename_part(self.lid, cid, new)

    def write_numbers(self, numbers):
        return lf.write_numbers(self.lid, numbers)

    def settle(self):
        lf.settle(self.lid)


def _lid(number=OLD, name=None, **note):
    lid = one_part(name or number + ' PLATE', Group(number), 'urn:lid', **note)
    lid.rootComponent.bRepBodies.item = lambda _i: types.SimpleNamespace(name='Body1', material=types.SimpleNamespace(name='Aluminum 6061'))
    return lid


def _click_lid(tmp_path, vault, lid):
    """One click with a yes in the Rename window. Returns (what that window offered, the work record)."""
    state, work, side, offered = drawing_job.fresh_state(), str(tmp_path / 'work'), LidSide(tmp_path, vault, lid), []
    while state['phase'] != 'done':
        if state['phase'] == 'approve':
            offered += [r['number'] for r in state['rows']]
            state = drawing_job.answered(state, {r['id']: {'description': 'PLATE'} for r in state['rows']})
        else:
            state = drawing_job.step(state, work, side)
    return offered, flow.load_work(work)


def _stands(lid):
    return lid.rootComponent.name, lid.rootComponent.partNumber, lf.file_note(lid)['number'], lf.component_records(lid)[0]['part_number']


def test_a_part_saved_before_the_first_click_keeps_its_new_number_at_every_later_click(tmp_path):
    """Work Fusion, 2026-12-25: the save had noted the old number in the design, and the second click wanted it back."""
    vault, lid = FakeVault(str(tmp_path / 'v')), _lid()

    def save():
        lock = make(lid, {})
        lock._active = lambda: lid
        lock._mark_before_save()
    save()
    assert lf.file_note(lid)['number'] == OLD
    assert _click_lid(tmp_path, vault, lid)[0] == ['PRT-0001']
    new = ('PRT-0001 PLATE',) + ('PRT-0001',) * 3
    assert _stands(lid) == new
    save()
    offered, data = _click_lid(tmp_path, vault, lid)
    assert offered == [] and _stands(lid) == new and not data['vault_note'] and data['number_problems'] == []
    lid = _lid(lid.rootComponent.partNumber, lid.rootComponent.name, **lid.rootComponent.attributes.values)
    offered, data = _click_lid(tmp_path, vault, lid)        # closed and opened again
    assert offered == [] and _stands(lid) == new and len(vault.calls) == 1
    assert data['records'][0]['part_number'] == 'PRT-0001' and data['number_problems'] == []


@pytest.mark.parametrize('alone', [True, False])
def test_a_design_left_with_the_old_note_goes_by_fusions_number_when_no_other_file_has_it(tmp_path, monkeypatch, alone):
    from srdp_lifecycle import own_record
    monkeypatch.setattr(own_record, 'look', lambda *_a: ('own' if alone else 'first', 'm1', '', ''))
    vault = FakeVault(str(tmp_path / 'v'), ['PRT-0431'])
    lid = _lid('PRT-0431', vault_file='urn:lid', vault_number=OLD)
    offered, data = _click_lid(tmp_path, vault, lid)
    assert not vault.calls and lid.rootComponent.partNumber == 'PRT-0431'
    if alone:
        assert offered == [] and _stands(lid)[2:] == ('PRT-0431',) * 2 and not data['vault_note']
        assert data['number_problems'] == []
    else:
        assert lf.file_note(lid)['number'] == OLD and 'No part numbers were taken' in data['vault_note']


@pytest.mark.parametrize('shown', ['PRT-0034', OLD])
def test_checks_say_why_a_copy_gets_a_new_number(tmp_path, shown):
    """The file sparkCAD has for PRT-0034 is another one; Fusion's own Part Number may be a third number."""
    vault = FakeVault(str(tmp_path / 'v'), ['PRT-0034'])
    lid = _lid(shown, 'PRT-0034 PLATE', vault_file='urn:first', vault_number='PRT-0034')
    data = _click_lid(tmp_path, vault, lid)[1]
    new = data['records'][0]['part_number']
    assert new not in ('PRT-0034', OLD) and data['number_problems'] == [
        ['PLATE', 'PRT-0034 belongs to another file and this one is a copy, so it gets its own number: ' + new]]
    assert _click_lid(tmp_path, vault, lid)[1]['number_problems'] == [] and lf.component_records(lid)[0]['part_number'] == new


def test_a_real_number_in_the_note_still_wins_over_one_typed_in_fusion(tmp_path, monkeypatch):
    from srdp_lifecycle import own_record
    monkeypatch.setattr(own_record, 'look', lambda *_a: ('own', 'm1', '', ''))
    for typed in ('PRT-0050', 'PRT-9413'):          # one this vault gave out, one it did not
        vault = FakeVault(str(tmp_path / typed), ['PRT-0034', 'PRT-0050'])
        lid = _lid(typed, 'PRT-0034 PLATE', vault_file='urn:lid', vault_number='PRT-0034')
        data = _click_lid(tmp_path, vault, lid)[1]
        assert lf.file_note(lid)['number'] == data['records'][0]['part_number'] == 'PRT-0034' and not vault.calls


def test_a_first_save_still_on_its_way_is_waited_for(tmp_path, monkeypatch):
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'v')))
    side.saved_as = 'C:/cache/lid.f3d'
    state = drawing_job.step(drawing_job.fresh_state(), str(tmp_path / 'w'), side)
    assert state['phase'] == 'prepare' and not side.calls
    side.saved_as = 'urn:lid'
    assert drawing_job.step(state, str(tmp_path / 'w'), side)['phase'] != 'prepare'
    late = {'id': 'r', 'is_root': True, 'part_number': 'PRT-0001', 'name': 'PRT-0001 LID', 'fusion_file': ''}
    assert flow.no_file_blockers([late]) and not flow.no_file_blockers([dict(late, fusion_file='urn:lid')])


def _http(monkeypatch, answer):
    client, sent = vc.HttpVault('https://iap.example', 'k'), []

    def rpc(name, args):
        sent.append((name, args))
        got = answer(name, args)
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(client, '_rpc', rpc)
    return client, sent


def test_every_number_must_be_answered(monkeypatch):
    def row(n):
        return {'asked': n, 'partNumber': n, 'issued': n != OLD, 'saved': False}
    many = ['PRT-%04d' % n for n in range(1, 602)]
    client, sent = _http(monkeypatch, lambda _n, a: [row(n) for n in a['p_numbers']])
    got = client.issued_numbers(many + [OLD])
    assert [n for n, yes in got.items() if not yes] == [OLD] and [len(a['p_numbers']) for _n, a in sent] == [500, 101]
    for bad in ([], None, {'asked': OLD}, [{'asked': OLD}], [{'asked': OLD, 'issued': None}], [row('PRT-0001')]):
        with pytest.raises(vc.VaultError):
            _http(monkeypatch, lambda _n, _a, bad=bad: bad)[0].issued_numbers([OLD])


def test_the_file_goes_with_the_number_and_an_older_vault_gets_none(monkeypatch):
    new, sent = _http(monkeypatch, lambda _n, a: ['PRT-%04d' % i for i in range(a['p_count'])])
    new.reserve('PRT', 2, 'dan', ['urn:lid', None])
    new.reserve('PRT', 1, 'dan', [None])
    assert [a.get('p_fusion_files') for _n, a in sent] == [['urn:lid', None], None]
    old, sent = _http(monkeypatch, lambda n, a: vc.VaultUnavailable('it has no %s call yet' % n) if 'p_fusion_files' in a
                      else ['PRT-0001'] * a['p_count'])
    assert old.reserve('PRT', 2, 'dan', ['urn:lid', None]) == ['PRT-0001'] * 2 and len(sent) == 2
    gone, _sent = _http(monkeypatch, lambda n, _a: vc.VaultUnavailable('it has no %s call yet' % n))
    with pytest.raises(vc.VaultUnavailable):
        gone.reserve('PRT', 1, 'dan', ['urn:lid'])


def test_only_the_design_itself_sends_its_file(tmp_path):
    side = Side(tmp_path, client=FakeVault(str(tmp_path / 'v')))
    records = side.records
    side.records = lambda: [dict(r, fusion_file='urn:frame') if r['is_root'] else r for r in records()]
    _click(tmp_path, side)
    assert [(c['kind'], c.get('files')) for c in side.client.calls] == [('ASY', ['urn:frame']), ('PRT', None)]


def test_a_linked_part_is_saved_from_its_own_file_and_never_as_the_assemblys():
    """Each save sends the id of the file it was drawn from; an assembly takes no number for a part that has its own file."""
    def in_file(design, urn):
        design.parentDocument = type('Doc', (), {'isSaved': True, 'name': '', 'dataFile': type('F', (), {'id': urn, 'name': ''})()})()
        design.rootComponent.parentDesign = design
        return design
    part = _Design(inside=[])
    lid = part.rootComponent = _Comp('a', 'LID', bodies=1, number='')
    lid.allOccurrences = _Items()
    in_file(part, 'urn:lid')
    frame = in_file(_Design(inside=[lid, _Comp('b', 'BRACKET', bodies=1, number='')]), 'urn:frame')
    frame.rootComponent.partNumber = ''
    frame.rootComponent.allOccurrences[0].isReferencedComponent = True
    whole, linked, inside = lf.component_records(frame)
    assert whole['fusion_file'] == 'urn:frame' and linked['from_file'] == 'urn:lid' and inside['in_file']
    assert 'fusion_file' not in linked and 'fusion_file' not in inside
    asked = []
    vault = type('V', (), {'reserve': lambda _s, kind, n, _u, files=None: asked.append((kind, n, files)) or
                           ['%s-%04d' % (kind, i + 1) for i in range(n)]})()
    got = flow.auto_part_numbers([whole, linked, inside], vault, 'dan')
    assert sorted(asked) == [('ASY', 1, ['urn:frame']), ('PRT', 1, None)] and linked['id'] not in got['numbers']
    assert [name for name, _why in got['problems']] == ['LID']
    assert lf.component_records(part)[0]['fusion_file'] == 'urn:lid'        # the assembly may stay open beside it


def test_a_number_given_to_another_file_and_not_saved_yet_is_seen_before_the_save():
    design = Design(file='urn:two')
    lock = make(design, {'PRT-0034': {'known': False, 'mine': False, 'fusion_file': 'urn:one'}})
    lock._yes = lambda _text: pytest.fail('nothing is saved yet, so no file can take its place')
    lock.sort_out_copy(design)
    assert lf.is_copy(design)               # SR Drawing gives it a number of its own at this click
    first = Design(file='urn:one')
    make(first, {'PRT-0034': {'known': False, 'mine': False, 'fusion_file': 'urn:one'}}).sort_out_copy(first)
    assert not lf.is_copy(first)
