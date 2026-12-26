"""ADR-214 (Daniel's K7a): one question, then each part that lives only inside the file becomes its own linked Fusion
file, deepest first. Stand-ins for Fusion; the live trial is on a copy of a real assembly."""
import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import flow
from test_drawing_job import Side


GIVEN = 'ASY-0001', 'PRT-0001', 'SUB-0001', 'PRT-0002'


class SplitSide(Side):
    """The bracket lives inside the frame's file until it is split; the arm holds a pin."""
    slow = 0            # how many times Fusion says "still saving"
    fails = ()

    def __init__(self, *a, **k):
        Side.__init__(self, *a, **k)
        self.pn = {'r': 'ASY-0001', 'b': 'PRT-0001', 'u': 'SUB-0001', 'p': 'PRT-0002'}
        self.renamed, self.linked, self.is_locked = True, set(), ''

    def records(self):
        names = {'r': 'Frame', 'u': 'Arm', 'p': 'Pin', 'b': 'Bracket'}
        return [dict(id=i, name=self._name(i, n), part_number=self.pn[i], description=n.upper(), material='Steel',
                     material_soft=False, is_root=i == 'r', has_children=i in 'ru', source_override='', kind_override='',
                     fastener_pn='', is_linked=i in self.linked, in_file=i not in self.linked) for i, n in names.items()]

    def locked(self):
        return self.is_locked

    def split_order(self, ids):
        return sorted(ids, key='pbu'.index)

    def split_save(self, part):
        self.calls.append('save ' + part['name'])
        self.wait = self.slow

    def split_saved(self):
        self.wait -= 1
        return self.wait < 0

    def split_swap(self, part):
        if part['id'] in self.fails:
            return ['%s:1: not turned into a linked file (no)' % part['name']]
        self.calls.append('swap ' + part['name'])
        self.linked.add(part['id'])
        return []


def _to_question(tmp_path, side=None):
    side = side or SplitSide(tmp_path, client=FakeVault(str(tmp_path / 'vault'), GIVEN))
    work, state = str(tmp_path / 'work'), drawing_job.fresh_state()
    while state['phase'] not in ('split_ask', 'done'):
        state = drawing_job.step(state, work, side)
    return side, work, state


def _finish(state, work, side):
    said = []
    while state['phase'] != 'done':
        said.append(drawing_job.progress(state))
        state = drawing_job.step(state, work, side)
    return flow.load_work(work), said


def test_the_engineer_is_asked_once_and_the_parts_are_named_deepest_first(tmp_path):
    _side, _work, state = _to_question(tmp_path)
    assert [p['name'] for p in state['parts']] == ['PRT-0002 PIN', 'PRT-0001 BRACKET', 'SUB-0001 ARM']
    text = drawing_job.split_question(state)
    assert text.startswith('3 parts live only inside this Fusion file') and '  PRT-0002 PIN\n' in text
    assert 'Joints to these parts may have to be made again' in text


def test_yes_makes_each_part_its_own_file_and_the_save_is_free(tmp_path):
    side, work, state = _to_question(tmp_path)
    side.slow = 2
    data, said = _finish(drawing_job.split_answered(state, True), work, side)
    assert [c for c in side.calls if c[:4] in ('save', 'swap')] == [
        'save PRT-0002 PIN', 'swap PRT-0002 PIN', 'save PRT-0001 BRACKET', 'swap PRT-0001 BRACKET',
        'save SUB-0001 ARM', 'swap SUB-0001 ARM']
    assert 'SR Drawing: making part 2 of 3 its own Fusion file' in said
    assert flow.built_blockers(data['records']) == [] and data['number_problems'] == []
    assert side.calls.index('swap SUB-0001 ARM') < side.calls.index('export_step')     # the STEP is of the split model


def test_no_changes_nothing_and_the_save_stays_blocked(tmp_path):
    side, work, state = _to_question(tmp_path)
    data, _said = _finish(drawing_job.split_answered(state, False), work, side)
    assert not [c for c in side.calls if c.startswith('save ')]
    assert flow.built_blockers(data['records'])[0].startswith('3 parts live only inside this file')


def test_the_first_failure_stops_the_split_and_is_said(tmp_path):
    side, work, state = _to_question(tmp_path)
    side.fails = ('b',)
    data, _said = _finish(drawing_job.split_answered(state, True), work, side)
    assert 'save SUB-0001 ARM' not in side.calls and 'swap PRT-0002 PIN' in side.calls
    assert data['number_problems'][0] == 'PRT-0001 BRACKET:1: not turned into a linked file (no)'
    assert data['number_problems'][1].startswith('The split stopped at PRT-0001 BRACKET; the parts after it were not')
    assert flow.built_blockers(data['records'])[0].startswith('2 parts live only inside this file')
    assert data['number_problems'][1] in flow.flags(data)       # the editor shows it


def test_a_first_file_fusion_never_finishes_saving_changes_nothing_and_says_so(tmp_path, monkeypatch):
    side, work, state = _to_question(tmp_path)
    side.slow = 10 ** 9
    monkeypatch.setattr(drawing_job, 'SPLIT_WAIT_S', 0.0)
    data, _said = _finish(drawing_job.split_answered(state, True), work, side)
    assert not [c for c in side.calls if c.startswith('swap ')]
    assert [c for c in side.calls if c.startswith('save ')] == ['save PRT-0002 PIN']
    note, = data['number_problems']
    assert note.startswith('No part was made its own file, and the design is unchanged: Fusion did not finish saving')
    assert 'Click SR Drawing to try again' in note and '(PRT-0002 PIN)' in note
    assert flow.built_blockers(data['records'])[0].startswith('3 parts live only inside this file')


def test_a_later_file_that_fails_leaves_that_part_alone_and_says_what_is_done_and_what_is_left(tmp_path):
    side, work, state = _to_question(tmp_path)
    first = side.split_save

    def save(part):
        if part['id'] == 'b':
            raise RuntimeError('Fusion could not save the new file')
        first(part)
    side.split_save = save
    data, _said = _finish(drawing_job.split_answered(state, True), work, side)
    assert [c for c in side.calls if c.startswith('swap ')] == ['swap PRT-0002 PIN']
    note, = data['number_problems']
    assert note.startswith('1 of 3 parts are now linked files of their own. Stopped at PRT-0001 BRACKET: Fusion could')
    assert 'Still inside this file: PRT-0001 BRACKET, SUB-0001 ARM.' in note and 'close the design without saving' in note


def test_a_swap_that_breaks_is_said_and_stops_the_split(tmp_path):
    side, work, state = _to_question(tmp_path)

    def swap(part):
        raise RuntimeError('boom')
    side.split_swap = swap
    data, _said = _finish(drawing_job.split_answered(state, True), work, side)
    assert data['number_problems'][0] == 'PRT-0002 PIN: not turned into a linked file (boom)'
    assert [c for c in side.calls if c.startswith('save ')] == ['save PRT-0002 PIN']


def test_nothing_is_asked_on_a_model_that_is_not_checked_out_or_never_saved(tmp_path):
    side = SplitSide(tmp_path, client=FakeVault(str(tmp_path / 'vault'), GIVEN))
    side.is_locked = 'PRT-0001 is not checked out to you.'
    assert _to_question(tmp_path, side)[2]['phase'] == 'done'
    side = SplitSide(tmp_path, client=FakeVault(str(tmp_path / 'vault2'), GIVEN))
    side.saved_as = ''
    assert _to_question(tmp_path / 'b', side)[2]['phase'] == 'done'


def test_sr_fastener_hardware_stays_inside():
    recs = [dict(id='r', is_root=True), dict(id='s', name='Screw', in_file=True, fastener_pn='SSH-M4-12-SS'),
            dict(id='b', name='PRT-0001 BRACKET', in_file=True), dict(id='x', name='PRT-0009 HINGE', in_file=False)]
    assert drawing_job.split_parts(recs) == [{'id': 'b', 'name': 'PRT-0001 BRACKET', 'description': '', 'around': []}]


# --- the Fusion calls, on stand-ins ---

class Items(list):
    count = property(len)

    def item(self, i):
        return self[i]


class Occ(object):
    isReferencedComponent, isLightBulbOn, isGrounded = False, True, False

    def __init__(self, comp, owner, at, path=''):
        self.component, self.owner, self.transform2, self.fullPathName = comp, owner, at, path
        self.name = comp.name + ':1'

    def deleteMe(self):
        self.owner.occurrences.remove(self)
        return True


class Occs(Items):
    def addByInsert(self, data_file, transform, linked):
        if data_file == 'other project':
            return None
        new = Occ(Comp('new-' + data_file, data_file), self.owner, transform)
        new.isReferencedComponent = linked
        self.append(new)
        return new


class Comp(object):
    def __init__(self, cid, name):
        self.id, self.name = cid, name
        self.occurrences = Occs()
        self.occurrences.owner = self
        self.saved = []

    def place(self, comp, at):
        occ = Occ(comp, self, at)
        self.occurrences.append(occ)
        return occ

    def saveCopyAs(self, name, folder, description, tag):
        self.saved.append((name, folder, description, tag))
        return type('Upload', (), {'uploadState': 1, 'dataFile': name})()


class Design(object):
    def __init__(self):
        self.rootComponent = Comp('r', 'ASY-0001 FRAME')
        folder = type('File', (), {'parentFolder': 'the design folder'})
        self.parentDocument = type('Doc', (), {'dataFile': folder})

    @property
    def _all(self):
        out = []

        def walk(comp, path):
            for occ in comp.occurrences:
                occ.fullPathName = (path + '+' if path else '') + occ.name
                out.append(occ)
                walk(occ.component, occ.fullPathName)
        walk(self.rootComponent, '')
        return Items(out)

    def __getattr__(self, name):
        raise AttributeError(name)


def _design():
    design = Design()
    root = design.rootComponent
    arm, pin, bracket = Comp('u', 'SUB-0001 ARM'), Comp('p', 'PRT-0002 PIN'), Comp('b', 'PRT-0001 BRACKET')
    root.place(arm, 'arm at 1')
    root.place(bracket, 'bracket at 1')
    hidden = root.place(bracket, 'bracket at 2')
    hidden.isLightBulbOn = False
    arm.place(pin, 'pin in arm')
    type(root).allOccurrences = property(lambda self: design._all)
    return design, root, arm, pin, bracket


def test_the_deepest_part_goes_first():
    design, _root, _arm, _pin, _bracket = _design()
    assert lf.split_order(design, ['u', 'p', 'b']) == ['p', 'u', 'b']


def test_a_part_is_saved_into_the_designs_own_folder_under_its_name():
    design, _root, _arm, _pin, bracket = _design()
    upload = lf.split_save(design, 'b', 'PRT-0001 BRACKET', 'BRACKET')
    assert bracket.saved == [('PRT-0001 BRACKET', 'the design folder', 'BRACKET', '')]
    assert lf.split_saved(upload) == 'PRT-0001 BRACKET'
    assert lf.split_saved(type('Upload', (), {'uploadState': 0, 'dataFile': None})()) is None
    import pytest
    with pytest.raises(RuntimeError):
        lf.split_saved(type('Upload', (), {'uploadState': 2, 'dataFile': None})())


def test_every_placement_becomes_the_linked_file_at_the_same_spot():
    design, root, _arm, _pin, _bracket = _design()
    assert lf.split_swap(design, 'b', 'file-b') == []
    now = [(o.component.id, o.transform2, o.isReferencedComponent, o.isLightBulbOn) for o in root.occurrences]
    assert now == [('u', 'arm at 1', False, True), ('new-file-b', 'bracket at 1', True, True),
                   ('new-file-b', 'bracket at 2', True, False)]


def test_a_part_inside_a_sub_assembly_is_swapped_where_it_sits():
    design, _root, arm, _pin, _bracket = _design()
    assert lf.split_swap(design, 'p', 'file-p') == []
    assert [(o.component.id, o.transform2) for o in arm.occurrences] == [('new-file-p', 'pin in arm')]


def test_a_placement_fusion_will_not_replace_is_left_as_it_was_and_named():
    design, root, _arm, _pin, _bracket = _design()
    problems = lf.split_swap(design, 'b', 'other project')
    assert problems == ['PRT-0001 BRACKET:1: not turned into a linked file (Fusion did not insert the new file)'] * 2
    assert [o.component.id for o in root.occurrences] == ['u', 'b', 'b']



def test_the_part_number_and_description_of_an_inside_part_are_known_for_its_new_file():
    """Fusion gives a split-off file a new date number, so a bought part would lose its maker's number (seen live)."""
    design, root, _arm, _pin, bracket = _design()
    bracket.partNumber, bracket.description = 'PLE60-10', 'GEARBOX, PLANETARY'
    known, inside = {}, {'id': 'b', 'name': 'PRT-0001 BRACKET'}
    part = lf.part_fields(design, inside, known)
    assert part == {'name': 'PRT-0001 BRACKET', 'part_number': 'PLE60-10', 'description': 'GEARBOX, PLANETARY'}
    bracket.partNumber = '2026-12-22-23-44-01-270'
    assert lf.part_fields(design, inside, {})['part_number'] == ''
    bracket.partNumber = 'PLE60-10'
    assert lf.split_swap(design, 'b', 'file-b', known) == []
    assert known['new-file-b'] == ['PLE60-10', 'GEARBOX, PLANETARY']        # the next read does not take the date number
    new = [o.component for o in root.occurrences if o.component.id == 'new-file-b'][0]
    new.partNumber, new.description = '2026-12-22-23-44-01-270', ''
    assert not lf.split_keep(design, 'new-file-b', part) and new.partNumber == 'PLE60-10'
    assert new.description == 'GEARBOX, PLANETARY' and lf.split_keep(design, 'new-file-b', part)
    new.name, new.partNumber = 'PRT-0001 BRACKET', ''
    assert not lf.split_keep(design, 'gone', part) and new.partNumber == 'PLE60-10'         # found by its name


def test_the_fusion_side_remembers_every_split_part_even_when_the_linked_one_has_the_same_id(monkeypatch):
    """Fusion gives the linked part the inside part's id (seen live), so nothing may depend on a new id showing up."""
    import re
    from pathlib import Path
    source = Path(lf.__file__).with_name('SRDrawing.py').read_text(encoding='utf-8')
    body = re.search(r'    def split_swap\(self, part\):.*?(?=\n    def settle)', source, re.S).group(0)
    space = {}
    exec('class Side(object):\n' + body, space)            # SRDrawing.py itself needs Fusion to be imported
    side = space['Side']()
    side.design, side.known, side._new_file, side._to_keep = 'design', {}, 'file', []
    fields = {'name': 'GEARBOX', 'part_number': 'PLE60-10', 'description': ''}
    monkeypatch.setattr(lf, 'part_fields', lambda d, part, known: fields)
    monkeypatch.setattr(lf, 'split_swap', lambda *a: [])
    monkeypatch.setattr(lf, 'split_keep', lambda design, cid, part: (design, cid, part))
    assert side.split_swap({'id': 'g', 'name': 'GEARBOX'}) == [] and side.split_to_keep() == ['GEARBOX']
    assert side.split_keep(0) == ('design', 'g', fields)


class KeepSide(SplitSide):
    """Fusion's cloud puts its own number over the first `again` writes."""
    again, broken = 1, ()

    def split_to_keep(self):
        return ['PRT-0002 PIN', 'PRT-0001 BRACKET']

    def split_keep(self, at):
        name = self.split_to_keep()[at]
        if name in self.broken:
            raise RuntimeError('read only')
        self.calls.append('keep ' + name)
        return self.calls.count('keep ' + name) > self.again


def _kept(tmp_path, monkeypatch, **k):
    side, work, state = _to_question(tmp_path, KeepSide(tmp_path, client=FakeVault(str(tmp_path / 'vault'), GIVEN)))
    vars(side).update(k)
    now = [0.0]

    def clock():
        now[0] += 1.0
        return now[0]
    monkeypatch.setattr(drawing_job.time, 'monotonic', clock)
    data, said = _finish(drawing_job.split_answered(state, True), work, side)
    return side, data, said


def test_the_numbers_are_written_again_until_fusion_leaves_them(tmp_path, monkeypatch):
    side, data, said = _kept(tmp_path, monkeypatch, again=2)
    assert side.calls.count('keep PRT-0002 PIN') == 3 and side.calls.count('keep PRT-0001 BRACKET') == 3
    assert side.calls.index('keep PRT-0002 PIN') > side.calls.index('swap SUB-0001 ARM')
    assert data['number_problems'] == [] and 'SR Drawing: putting the part numbers into the new files' in said


def test_a_file_that_has_its_number_is_not_looked_at_again(tmp_path, monkeypatch):
    monkeypatch.setattr(KeepSide, 'split_keep', lambda self, at: self.calls.append('keep %d' % at) or at == 0 or self.calls.count('keep 1') > 3)
    side, data, _said = _kept(tmp_path, monkeypatch)
    assert side.calls.count('keep 0') == 1 and side.calls.count('keep 1') == 4 and data['number_problems'] == []


def test_a_number_fusion_never_keeps_or_refuses_is_said_and_the_drawing_is_still_made(tmp_path, monkeypatch):
    _side, data, _said = _kept(tmp_path, monkeypatch, again=99, broken=('PRT-0001 BRACKET',))
    refused, lost = data['number_problems']
    assert refused.startswith('PRT-0001 BRACKET: its new file did not take') and '(read only)' in refused
    assert lost.startswith('Fusion kept its own part number in the new file of: PRT-0002 PIN.')


# --- the design is saved once after a finished split ---

class SavedSide(KeepSide):
    refuses, uploads = '', 2

    def settle(self):
        self.calls.append('settle')

    def save_design(self):
        self.calls.append('design')
        if self.refuses == 'boom':
            raise RuntimeError('no connection')
        return self.refuses

    def design_saved(self):
        self.uploads -= 1
        return self.uploads < 0


def _saved(tmp_path, monkeypatch, **k):
    monkeypatch.setattr('test_split_inside_parts.KeepSide', SavedSide)
    return _kept(tmp_path, monkeypatch, **k)


def test_a_finished_split_is_saved_once_after_the_numbers_and_before_the_model_is_read(tmp_path, monkeypatch):
    side, data, said = _saved(tmp_path, monkeypatch)
    last_number = max(i for i, c in enumerate(side.calls) if c.startswith('keep '))
    at = side.calls.index('design')
    assert side.calls.count('design') == 1 and side.calls[at - 1] == 'settle'
    assert last_number < at < side.calls.index('export_step')
    assert 'settle' not in side.calls[at:] and 'SR Drawing: saving the design in Fusion' in said
    assert data['number_problems'] == []


@pytest.mark.parametrize('refuses, why', [('PRT-0001 is checked out by Ann.', 'PRT-0001 is checked out by Ann. Save'),
                                          ('boom', 'no connection. Save')])
def test_a_save_that_is_refused_or_fails_is_said_and_the_drawing_is_still_made(tmp_path, monkeypatch, refuses, why):
    _side, data, _said = _saved(tmp_path, monkeypatch, refuses=refuses)
    note, = data['number_problems']
    assert why + ' the design in Fusion too' in note and note in flow.flags(data)


def test_a_save_fusion_never_finishes_is_said(tmp_path, monkeypatch):
    _side, data, _said = _saved(tmp_path, monkeypatch, uploads=10 ** 9)
    note, = data['number_problems']
    assert 'did not finish saving the design in 120 s' in note


def test_a_stopped_split_is_not_saved_so_it_can_be_taken_back(tmp_path, monkeypatch):
    side, data, _said = _saved(tmp_path, monkeypatch, fails=('b',))
    assert 'design' not in side.calls
    assert 'The design is not saved yet' in data['number_problems'][1]


def test_a_number_fusion_would_not_take_does_not_stop_the_save(tmp_path, monkeypatch):
    side, data, _said = _saved(tmp_path, monkeypatch, broken=('PRT-0001 BRACKET',))
    assert side.calls.count('design') == 1 and len(data['number_problems']) == 1


def test_the_design_counts_as_saved_only_when_fusion_has_the_whole_file():
    from types import SimpleNamespace as NS
    asked = []
    doc = NS(isModified=True, dataFile=NS(isComplete=False), save=lambda text: asked.append(text) or True)
    design = NS(parentDocument=doc)
    assert lf.save_design(design) == '' and len(asked) == 1 and not lf.design_saved(design)
    doc.isModified = False
    assert not lf.design_saved(design)
    doc.dataFile.isComplete = True
    assert lf.design_saved(design)
    doc.save = lambda text: False
    assert lf.save_design(design) == 'Fusion did not save it'


# --- an imported STEP: each part sits in a component of its own (ADR-174) ---

class At(object):
    """A 4x4 position. transformBy(o) makes this = o * this, as in Fusion."""

    def __init__(self, rows):
        self.r = [list(x) for x in rows]

    def copy(self):
        return At(self.r)

    def transformBy(self, o):
        self.r = [[sum(o.r[i][k] * self.r[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _move(x, y, z):
    return At([[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]])


def _turn_z(x, y, z):       # 90 degrees about Z, then moved
    return At([[0, -1, 0, x], [1, 0, 0, y], [0, 0, 1, z], [0, 0, 0, 1]])


def _imported():
    """Fuel hanger style: FLANGE (1) twice, each holding FLANGE; a clamp three deep, COMPOUND inside; a true
    sub-assembly ARM with one part of another name in it."""
    design = Design()
    root = design.rootComponent
    type(root).allOccurrences = property(lambda self: design._all)
    flange, flange1 = Comp('f', 'PRT-0036 FLANGE'), Comp('F', 'PRT-0036 FLANGE (1)')
    shape, clamp, clamp1 = Comp('c', 'COMPOUND'), Comp('C', 'HCLAMP SAE24'), Comp('CC', 'HCLAMP SAE24 (1)')
    arm, pin = Comp('u', 'SUB-0001 ARM'), Comp('p', 'PRT-0002 PIN')
    for comp in (flange, shape, pin):
        comp.bRepBodies = Items(['body'])
    flange1.place(flange, _move(1, 0, 0))
    clamp.place(shape, _move(0, 2, 0))
    clamp1.place(clamp, _turn_z(0, 0, 3))
    root.place(flange1, _turn_z(10, 0, 0))
    root.place(flange1, _move(20, 0, 0)).isLightBulbOn = False
    root.place(clamp1, _move(5, 0, 0))
    root.place(arm, _move(0, 0, 7))
    arm.place(pin, _move(0, 0, 1))
    return design, root, arm


def _asked(design):
    recs = [dict(id=c.id, name=c.name, in_file=not linked, around=[a.id for a in around])
            for _cid, c, linked, around in lf._parts(design)]
    return drawing_job.split_parts(recs)


def test_an_imported_part_is_asked_about_once_and_a_true_sub_assembly_stays():
    design, _root, _arm = _imported()
    assert {p['id']: p['around'] for p in _asked(design)} == {'f': ['F'], 'c': ['C', 'CC'], 'u': [], 'p': []}


def test_one_file_per_imported_part_at_the_same_place_and_nothing_left_inside():
    design, root, arm = _imported()
    parts = {p['id']: p for p in _asked(design)}
    for cid in lf.split_order(design, list(parts)):
        assert lf.split_swap(design, cid, 'file-' + cid, around=parts[cid]['around']) == []
    assert [(o.component.id, o.isReferencedComponent, o.isLightBulbOn) for o in root.occurrences] == [
        ('new-file-c', True, True), ('new-file-f', True, True), ('new-file-f', True, False), ('new-file-u', True, True)]
    spots = [[row[3] for row in o.transform2.r[:3]] for o in root.occurrences]
    assert spots == [[3, 0, 3], [10, 1, 0], [21, 0, 0], [0, 0, 7]]
    assert root.occurrences[1].transform2.r[0][:3] == [0, -1, 0]        # still turned
    assert [o.component.id for o in arm.occurrences] == ['new-file-p']  # swapped in the arm before the arm was saved
    assert _asked(design) == []


def test_a_component_with_something_else_in_it_is_not_folded_away():
    design, root, _arm = _imported()
    holder = root.occurrences[0].component
    holder.sketches = Items(['a sketch'])
    assert lf.split_swap(design, 'f', 'file-f', around=['F']) == []
    assert root.occurrences[0].component is holder
    assert [o.component.id for o in holder.occurrences] == ['new-file-f']


def test_a_file_that_lands_somewhere_else_is_taken_out_and_the_part_stays():
    design, root, _arm = _imported()

    def box(x):
        point = lambda v: type('P', (), {'x': v, 'y': 0.0, 'z': 0.0})()
        return type('Box', (), {'minPoint': point(x), 'maxPoint': point(x + 1)})()
    add = root.occurrences.addByInsert
    root.occurrences[0].preciseBoundingBox = box(0.0)

    def elsewhere(*a):
        new = add(*a)
        new.preciseBoundingBox = box(4.0)
        return new
    root.occurrences.addByInsert = elsewhere
    problems = lf.split_swap(design, 'f', 'file-f', around=['F'])
    assert len(problems) == 1 and 'did not land in the same place' in problems[0]
    # the one with no box could have been swapped: one part is never half linked, half inside
    assert [o.component.id for o in root.occurrences] == ['F', 'F', 'CC', 'u']


def test_a_box_fusion_has_not_worked_out_yet_is_no_reading():
    """Seen live 2026-12-23: right after the insert boundingBox is all zeros, and a part in the right place was refused."""
    design, root, _arm = _imported()

    def box(a, b):
        return type('Box', (), {k: type('P', (), {'x': v, 'y': v, 'z': v})() for k, v in (('minPoint', a), ('maxPoint', b))})()
    root.occurrences[0].preciseBoundingBox = box(1.0, 2.0)
    add = root.occurrences.addByInsert

    def early(*a):
        new = add(*a)
        new.boundingBox = new.preciseBoundingBox = box(0.0, 0.0)
        return new
    root.occurrences.addByInsert = early
    assert lf.split_swap(design, 'f', 'file-f', around=['F']) == []
    assert 'F' not in [o.component.id for o in root.occurrences]


def test_a_makers_number_typed_only_on_the_outer_component_goes_into_the_new_file():
    design, root, _arm = _imported()
    outer = root.occurrences[0].component
    outer.partNumber, outer.description = 'PLE60-10', 'GEARBOX, PLANETARY'
    root.occurrences[0].component.occurrences[0].component.partNumber = '2026-12-22-23-44-01-270'
    known, part = {}, {'id': 'f', 'name': 'PRT-0036 FLANGE', 'around': ['F']}
    assert lf.part_fields(design, part, known) == {
        'name': 'PRT-0036 FLANGE', 'part_number': 'PLE60-10', 'description': 'GEARBOX, PLANETARY'}
    assert lf.split_swap(design, 'f', 'file-f', known, ['F']) == []
    assert known['new-file-f'] == ['PLE60-10', 'GEARBOX, PLANETARY']


# --- a design with history: Delete takes back the step that made the part (seen live 2026-12-25) ---

class Removed(object):
    """Fusion's Remove: a step of its own, that can be taken back."""
    def __init__(self, parent, occ):
        self.parent, self.occ, self.at = parent, occ, parent.occurrences.index(occ)
        parent.occurrences.remove(occ)

    def deleteMe(self):
        self.parent.occurrences.insert(self.at, self.occ)


def _solid(name='tube'):
    return type('Body', (), {'name': name, 'isSolid': True})()


def _with_history(remove=Removed):
    """The frame has its own plate drawn in it; a tube was drawn there too and put in a part of its own, placed twice."""
    design, root, arm, _pin, _bracket = _design()
    design.designType = 1
    tube = Comp('t', 'PRT-0379 TUBE')
    root.bRepBodies, tube.bRepBodies = Items([_solid('plate')]), Items([_solid(), _solid('plug')])
    root.place(tube, 'tube at 1')
    root.place(tube, 'tube at 2')

    def back(occ):                  # Delete: the solids are where they were drawn
        root.bRepBodies.extend(tube.bRepBodies)
        return Occ.deleteMe(occ)
    for occ in root.occurrences:
        if occ.component is tube:
            occ.deleteMe = lambda occ=occ: back(occ)
    for comp in (root, arm):
        comp.features = type('Features', (), {'removeFeatures': type('Removes', (), {
            'add': staticmethod(lambda occ, comp=comp: remove(comp, occ))})})
    return design, root


def _seen(root):
    return [(o.component.id, o.transform2) for o in root.occurrences if o.component.id in ('t', 'new-file-t')]


def test_with_history_the_inside_part_goes_with_remove_so_its_solid_does_not_come_back():
    # Go-live look: PRT-0379 was linked at the right place, and its solid was in the assembly again
    design, root = _with_history()
    known = {}
    assert lf.split_swap(design, 't', 'file-t', known) == []
    assert [b.name for b in root.bRepBodies] == ['plate'] and 'new-file-t' in known
    assert _seen(root) == [('new-file-t', 'tube at 1'), ('new-file-t', 'tube at 2')]


def _refuses(_comp, _occ):
    raise RuntimeError('no')


def _leaves_the_solid(comp, occ):
    comp.bRepBodies.extend(occ.component.bRepBodies)
    return Removed(comp, occ)


@pytest.mark.parametrize('remove', [_refuses, lambda _comp, _occ: None, _leaves_the_solid])
def test_a_part_that_does_not_go_right_is_never_there_twice_and_the_engineer_reads_what_to_do(remove):
    design, root = _with_history(remove)
    known = {}
    lines = lf.split_swap(design, 't', 'file-t', known)
    assert _seen(root) == [('t', 'tube at 1'), ('t', 'tube at 2')] and 'new-file-t' not in known
    assert len(lines) == 2 and all('nothing is there twice' in line and 'choose Remove (not Delete)' in line for line in lines)


def test_without_history_a_solid_too_many_is_seen_too():
    design, root = _with_history()
    design.designType = 0
    lines = lf.split_swap(design, 't', 'file-t')
    assert len(lines) == 2 and 'its solid came back into the assembly' in lines[0]
    assert 'new-file-t' not in [o.component.id for o in root.occurrences]       # the solid is there, so no link beside it
