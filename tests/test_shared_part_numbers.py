"""ADR-210: a part number that Fusion shares between files never changes or blocks a vault part's own number. The stand-in
follows Autodesk's help: a new number on one file of a group goes to every file in it."""
import types

import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import flow, part_numbers
from test_drawing_job import Side
from test_vault_lock import Attrs

NS = types.SimpleNamespace
STAMP = '2026-10-05-15-28-15-864'


class Group(object):
    def __init__(self, number):
        self.number = number


class Comp(object):
    """A design's top component whose part number is the group's. refuses: 'error' | 'silent' | ''."""

    def __init__(self, name, group, refuses='', **note):
        self.id, self.name, self.group, self.refuses = 'root', name, group, refuses
        self.description, self.attributes, self.material = 'PLATE', Attrs(note), None
        self.allOccurrences = self.occurrences = NS(count=0)
        self.bRepBodies = NS(count=1, item=lambda _i: NS(material=None, name='Body1'))

    @property
    def partNumber(self):
        return self.group.number

    @partNumber.setter
    def partNumber(self, value):
        if self.refuses == 'error':
            raise RuntimeError('This property is read-only and cannot be edited')
        if not self.refuses:
            self.group.number = value


def design(name, group, file, **kw):
    comp = Comp(name, group, **kw)
    return NS(rootComponent=comp, parentDocument=NS(isSaved=True, dataFile=NS(id=file)))


def number_of(d):
    return lf.component_records(d)[0]['part_number']


def test_a_copy_in_the_same_group_does_not_change_the_first_part():
    group = Group('PRT-0034')
    first = design('PRT-0034 PLATE', group, 'urn:one', vault_file='urn:one', vault_number='PRT-0034')
    copy = design('PRT-0034 PLATE', group, 'urn:two', vault_file='urn:one', vault_number='PRT-0034')
    assert number_of(copy) == ''                                    # it asks for a number of its own
    assert lf.write_numbers(copy, {'root': 'PRT-0050'}) == []
    lf.settle(copy)
    assert number_of(copy) == 'PRT-0050'
    assert first.rootComponent.partNumber == 'PRT-0050'             # what Fusion now shows for the first one
    assert number_of(first) == 'PRT-0034'
    lf.settle(first)
    assert lf.file_note(first)['number'] == 'PRT-0034'
    records = lf.component_records(first)
    assert part_numbers.lost_numbers(records) == {}                 # written back, it would change the copy
    (_name, text), = part_numbers.shared_notes(records)
    assert 'stays PRT-0034' in text and 'Remove from shared part number' in text
    assert lf.rename_part(first, 'root', {'name': 'PRT-0034 PLATE', 'number': 'PRT-0034', 'description': 'PLATE'}) == []
    assert group.number == 'PRT-0050'


@pytest.mark.parametrize('state, typed', [(('own', 'm1', '', ''), True), (('first', 'm1', '', ''), False), (('copy', 'm1', '', ''), False),
                                          (('own', '', '', ''), False), (None, False)])
def test_a_number_typed_over_in_fusion_is_called_that_and_not_shared(monkeypatch, state, typed):
    """Work Fusion, 2026-12-25: PRT-0413 typed over to PRT-9413, and Checks blamed another file."""
    from srdp_lifecycle import own_record

    def look(_comp, _design):
        if state is None:
            raise RuntimeError('the cloud does not answer')
        return state
    monkeypatch.setattr(own_record, 'look', look)
    records = lf.component_records(design('PLATE', Group('PRT-9413'), 'urn:one', vault_file='urn:one', vault_number='PRT-0413'))
    (_name, text), = part_numbers.shared_notes(records)
    assert 'stays PRT-0413' in text and ('changed by hand' in text and 'Put PRT-0413 back' in text) == typed == ('another file' not in text)


def test_a_part_taken_out_of_the_group_gets_its_number_back_in_fusion():
    d = design('PLATE', Group(STAMP), 'urn:one', vault_file='urn:one', vault_number='PRT-0034')
    records = lf.component_records(d)
    assert part_numbers.lost_numbers(records) == {'root': 'PRT-0034'} and part_numbers.shared_notes(records) == []


@pytest.mark.parametrize('refuses', ['error', 'silent'])
@pytest.mark.parametrize('write', ['numbers', 'rename'])
def test_a_number_fusion_refuses_still_reaches_the_drawing_and_the_vault(refuses, write):
    d = design('PLATE', Group(STAMP), 'urn:two', refuses=refuses)
    if write == 'numbers':
        (_name, text), = lf.write_numbers(d, {'root': 'PRT-0051'})
    else:
        (_name, text), = lf.rename_part(d, 'root', {'name': 'PLATE', 'number': 'PRT-0051', 'description': 'PLATE'})
    assert 'use PRT-0051 all the same' in text and 'Remove from shared part number' in text
    lf.settle(d)
    assert number_of(d) == 'PRT-0051'


def test_a_linked_part_keeps_its_own_number_in_the_parts_list():
    child = design('PRT-0034 PLATE', Group('PRT-0050'), 'urn:one', vault_file='urn:one', vault_number='PRT-0034')
    comp = child.rootComponent
    comp.id, comp.parentDesign = 'child', child
    top = design('ASY-0009 FRAME', Group('ASY-0009'), 'urn:top')
    occ = NS(component=comp, isReferencedComponent=True, assemblyContext=None)
    top.rootComponent.allOccurrences = top.rootComponent.occurrences = NS(count=1, item=lambda _i: occ)
    assert [r['part_number'] for r in lf.component_records(top)] == ['ASY-0009', 'PRT-0034']


def test_what_fusion_loads_again_after_a_rename_is_no_change():
    """Work Fusion, 2026-12-25: the first save of a new assembly said "the model changed". Fusion loads each part's number and
    description again after the file got its new name, some time after SR Drawing wrote them."""
    from model_stamp import differs, with_words
    child = design('Component1', Group('Component1'), 'urn:top').rootComponent
    child.id, child.description = 'child', ''
    top = design('Untitled', Group(STAMP), 'urn:top')
    occ = NS(component=child, isReferencedComponent=False, assemblyContext=None)
    top.rootComponent.allOccurrences = top.rootComponent.occurrences = NS(count=1, item=lambda _i: occ)

    def now():
        return with_words('shape', lf.said(top, {}))
    known = {}
    lf.component_records(top, known)
    before = now()
    for cid, name, number in (('root', 'ASY-0001 FRAME', 'ASY-0001'), ('child', 'PRT-0002 PIN', 'PRT-0002')):
        assert lf.rename_part(top, cid, {'name': name, 'number': number, 'description': name[9:]}, known) == []
    child.group.number, child.description = 'Component1', ''            # the old ones, for a moment
    kept = with_words('shape', lf.said(top, known))
    assert kept != before
    child.group.number, child.description = 'PRT-0002', 'PIN'
    assert differs(kept, now()) == ''
    child.description = 'PIN, LONG'                                     # the engineer
    assert differs(kept, now()) == 'words'


def test_a_number_fusion_filled_in_follows_the_name_and_is_no_change():
    part = design('Component1', Group('Component1'), 'urn:one')
    before = lf.said(part, {})
    part.rootComponent.name = part.rootComponent.group.number = 'Pin'
    assert lf.said(part, {}) == before == [['root', '', 'PLATE']]


def test_the_click_goes_on_and_the_editor_says_which_number_counts(tmp_path):
    side = Side(tmp_path, FakeVault(tmp_path, ('ASY-0001', 'PRT-0034', 'PRT-0050')))
    side.pn = {'r': 'ASY-0001', 'b': 'PRT-0034'}
    records = side.records
    side.records = lambda: [dict(r, fusion_number='PRT-0050') if r['id'] == 'b' else r for r in records()]
    state = {'phase': 'prepare'}
    state = drawing_job.step(state, str(tmp_path), side)
    assert any('Fusion shows part number PRT-0050' in line for line in flow.flags(flow.load_work(str(tmp_path))))
    assert state['phase'] != 'done' and side.pn['b'] == 'PRT-0034'
