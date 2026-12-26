"""ADR-169: SR Drawing works out '<vault number> <description>' and the engineer only approves it."""
import importlib
import os
import sys

import pytest

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import flow, naming, part_numbers
from test_drawing_job import Side


@pytest.mark.parametrize('name, description', [
    ('motor bracket', 'BRACKET, MOTOR'), ('Motor Mounting Bracket v12', 'BRACKET, MOUNTING, MOTOR'),
    ('LID', 'LID'), ('Lid for enclosure', 'LID, ENCLOSURE'), ('bracket left', 'BRACKET, LEFT'),
    ('MJF PA12 enclosure lid', 'LID, ENCLOSURE'), ('PRT-0033_enclosure lid_revA', 'LID, ENCLOSURE'),
    ('6061 aluminum side plate', 'PLATE, SIDE'), ('SensorMount', 'MOUNT, SENSOR'), ('BRACKET, MOTOR', 'BRACKET, MOTOR'),
    ('Filament Holder Assembly', 'HOLDER ASSEMBLY, FILAMENT'), ('fuel hanger', 'HANGER, FUEL'), ('Saddle', 'SADDLE'),
    ('poop', ''), ('big poop', ''), ('Component1', ''), ('Untitled', ''), ('Body12', ''), ('', ''),
])
def test_a_name_becomes_a_generic_to_specific_description_or_nothing(name, description):
    assert naming.describe(name) == description


def _rec(**kw):
    return dict(dict(id='a', name='poop', part_number='PRT-0034', description='', material='Steel', is_root=True,
                     has_children=False), **kw)


def test_the_best_clue_in_the_model_wins():
    assert naming.suggest_description(_rec(description='Motor bracket', name='side plate'))[0] == 'BRACKET, MOTOR'
    assert naming.suggest_description(_rec(description='Duet board'))[0] == 'BOARD, DUET'     # typed by an engineer
    assert naming.suggest_description(_rec(inside=['side plate']))[0] == 'PLATE, SIDE'
    assert naming.suggest_description(_rec(inside=['Body1'])) == ('', '')                     # asked, never made up


def test_only_names_that_can_be_fixed_here_are_offered():
    recs = [_rec(), _rec(id='b', name='PRT-0035 LID, ENCLOSURE', part_number='PRT-0035', description='LID, ENCLOSURE'),
            _rec(id='c', is_linked=True), _rec(id='d', part_number=''), _rec(id='e', name='Valve rev B', part_number='9452K12')]
    assert [(r['id'], r['old'], r['number'], r['description']) for r in naming.proposals(recs)] == \
        [('a', 'poop', 'PRT-0034', '')]


def test_parts_told_apart_only_by_a_number_keep_it():
    def offered(*names, **kw):
        recs = [_rec(id=str(i), name=n, part_number='PRT-%04d' % (40 + i), **kw) for i, n in enumerate(names)]
        rows = naming.proposals(recs)
        assert all(naming.problem(r['number'], r['description'], r['old']) == '' for r in rows)
        return [r['description'] for r in rows]
    assert offered(*['LUG %02d' % n for n in range(1, 11)]) == ['LUG, %02d' % n for n in range(1, 11)]
    assert offered('SCRATCH ER LUG 01', 'SCRATCH ER LUG 02') == ['LUG, ER, SCRATCH, 01', 'LUG, ER, SCRATCH, 02']
    assert offered('Side plate', 'side plate 2') == ['PLATE, SIDE', 'PLATE, SIDE, 2']
    assert offered('side plate 2') == ['PLATE, SIDE']                               # nothing to tell apart
    assert offered('side plate 2', 'motor bracket 2') == ['PLATE, SIDE', 'BRACKET, MOTOR']
    assert offered('side plate (1)', 'side plate (2)') == ['PLATE, SIDE'] * 2       # Fusion's own count of one name
    assert offered('a', 'b', description='Side plate 3') == ['PLATE, SIDE'] * 2     # the engineer's one description for both


@pytest.mark.parametrize('typed, ok', [
    ('bracket,motor', True), ('MAGNET', True), ('', False), ('  ', False), ('poop', False), ('BRACKET revA', False),
    ('LID / COVER', False), ('PRT-0012 LID', False), ('12', False)])
def test_what_the_engineer_types_is_checked(typed, ok):
    assert (naming.problem('PRT-0034', typed, 'poop') == '') is ok


class RenameSide(Side):
    def __init__(self, *a, **kw):
        Side.__init__(self, *a, **kw)
        self.names, self.waits, self.reads = {}, 2, 0

    def read_some(self):
        self.reads += 1
        return min(self.reads, 3), 3

    def records(self):
        return [dict(r, **self.names.get(r['id'], {})) for r in Side.records(self)]

    def rename_file(self, new):
        self.calls.append('file')
        return []

    def file_renamed(self, new):
        self.waits -= 1
        return self.waits < 0

    def rename_part(self, cid, new):
        assert self.waits < 0, 'written before Fusion showed the new file name: Fusion would drop it'
        self.calls.append('rename')
        self.names[cid] = {'name': new['name'], 'description': new['description']}
        self.pn[cid] = new['number']
        return []


def _to_approval(tmp_path):
    side = RenameSide(tmp_path, client=FakeVault(str(tmp_path / 'vault')))
    work = str(tmp_path / 'work')
    state, said = drawing_job.fresh_state(), []
    while state['phase'] == 'prepare':
        said.append(drawing_job.progress(state))
        state = drawing_job.step(state, work, side)
    assert said == ['SR Drawing: reading the parts', 'SR Drawing: reading part 2 of 3', 'SR Drawing: reading part 3 of 3']
    return side, work, state


def _finish(state, work, side):
    while state['phase'] != 'done':
        side.calls.append(drawing_job.progress(state))
        state = drawing_job.step(state, work, side)
    return flow.load_work(work)


def test_approved_names_are_in_place_before_the_step_is_written(tmp_path):
    side, work, state = _to_approval(tmp_path)
    assert state['phase'] == 'approve' and [(r['old'], r['number'], r['description']) for r in state['rows']] == [
        ('Frame', 'ASY-0001', 'FRAME'), ('Bracket', 'PRT-0001', 'BRACKET')]
    with pytest.raises(ValueError):
        drawing_job.step(state, work, side)
    data = _finish(drawing_job.answered(state, {'r': {'description': 'Frame, main'}, 'b': {'description': 'BRACKET, MOTOR'}}), work, side)
    assert side.calls.index('file') < side.calls.index('rename') < side.calls.index('export_step')
    assert 'write_numbers' not in side.calls       # a renamed part gets its number with the name: one slow write, not two
    assert side.calls.count('file') == 1 and 'SR Drawing: renaming part 2 of 2' in side.calls
    assert [r['name'] for r in data['records']] == ['ASY-0001 FRAME, MAIN', 'PRT-0001 BRACKET, MOTOR']
    assert data['records'][0]['description'] == 'FRAME, MAIN' and flow.vault_blockers(data) == []


def test_not_now_still_makes_the_draft_and_save_to_vault_says_what_to_do(tmp_path):
    side, work, state = _to_approval(tmp_path)
    data = _finish(drawing_job.answered(state, None), work, side)
    assert 'rename' not in side.calls and len(flow.vault_blockers(data)) == 2
    assert side.pn == {'r': 'ASY-0001', 'b': 'PRT-0001'} and side.calls.count('write_numbers') == 2     # still written


def test_a_file_that_cannot_be_renamed_is_reported_and_the_parts_still_are(tmp_path):
    side, work, state = _to_approval(tmp_path)
    side.waits, side.rename_file = -1, lambda new: [('Frame', 'could not be renamed')]
    data = _finish(drawing_job.answered(state, {'r': {'description': 'Frame, main'}, 'b': {'description': 'BRACKET, MOTOR'}}), work, side)
    assert data['number_problems'] == [['Frame', 'could not be renamed']] and list(side.names) == ['b']


class _Comp(object):
    """A component as Fusion behaves: a name already used gets " (1)", and each number or description read is counted."""
    used = None

    def __init__(self, cid, name, inside=(), bodies=0, number='STAMP'):
        self.id, self._name, self._pn, self._text, self.reads = cid, name, number, '', 0
        self.occurrences = _Items([_Occ(c) for c in inside])
        self.bRepBodies = _Items([type('Body', (), {'name': 'Body1'})()] * bodies)
        self.names = {}

    def _rename(self, value):
        taken = [n for i, n in self.names.items() if i != self.id]
        self._name = value + ' (1)' if value in taken else value
        self.names[self.id] = self._name

    def _count(self, value):
        self.reads += 1
        return value

    name = property(lambda self: self._name, _rename)
    partNumber = property(lambda self: self._count(self._pn), lambda self, v: setattr(self, '_pn', v))
    description = property(lambda self: self._count(self._text), lambda self, v: setattr(self, '_text', v))


class _Items(list):
    count = property(len)

    def item(self, i):
        return self[i]


class _Occ(object):
    isReferencedComponent = False

    def __init__(self, comp):
        self.component = comp


class _Design(object):
    """A saved design as Fusion behaves (seen live 2026-12-21): a file rename shows on the open design a moment later,
    and the number and description written before it are lost."""

    def __init__(self, saved=True, inside=None):
        outer = self
        inside = [_Comp('b', 'Body', bodies=1)] if inside is None else inside
        self.rootComponent = _Comp('r', 'poop', inside)
        every = []

        def walk(comp):
            for occ in comp.occurrences:
                every.append(occ)
                walk(occ.component)
        walk(self.rootComponent)
        self.rootComponent.allOccurrences = _Items(every)
        names = {c.id: c.name for c in [self.rootComponent] + [o.component for o in every]}
        for comp in [self.rootComponent] + [o.component for o in every]:
            comp.names = names
        self.waiting = None

        class File(object):
            def __setattr__(self, key, value):
                outer.waiting = value
                outer.rootComponent.partNumber, outer.rootComponent.description = 'STAMP', ''

        class Doc(object):
            isSaved, dataFile, name = saved, File(), 'Untitled'
        self.parentDocument = Doc()

    def settle(self):
        self.rootComponent.name = self.waiting


NEW = {'name': 'PRT-0034 BRACKET, MOTOR', 'number': 'PRT-0034', 'description': 'BRACKET, MOTOR'}


def test_the_file_is_renamed_first_and_the_fields_after_fusion_shows_the_new_name():
    design = _Design()
    assert lf.rename_file(design, NEW) == [] and not lf.file_renamed(design, NEW)
    design.settle()
    assert lf.file_renamed(design, NEW) and lf.rename_part(design, 'r', NEW) == []
    child = {'name': 'PRT-0035 LID', 'number': 'PRT-0035', 'description': 'LID'}
    assert lf.rename_part(design, 'b', child) == []
    root, lid = design.rootComponent, design.rootComponent.allOccurrences[0].component
    assert (root.name, root.partNumber, root.description) == tuple(NEW[k] for k in ('name', 'number', 'description'))
    assert (lid.name, lid.partNumber, lid.description) == ('PRT-0035 LID', 'PRT-0035', 'LID')


def test_a_design_not_saved_yet_gets_the_name_for_its_first_save():
    design = _Design(saved=False)
    assert lf.rename_file(design, NEW) == [] and lf.file_renamed(design, NEW)
    assert design.parentDocument.name == NEW['name'] and design.waiting is None


def test_a_refused_rename_is_reported_not_hidden():
    design = _Design()
    design.parentDocument.dataFile = None
    old, why = lf.rename_file(design, NEW)[0]
    assert old == 'poop' and 'could not be renamed to "PRT-0034 BRACKET, MOTOR"' in why


# ---- an imported STEP assembly (ADR-174): Fusion nests each part in a component of the same name ----
def _imported():
    flange = _Comp('f', 'FH-201_Flange_revA', bodies=1, number='SOLID')
    screw = _Comp('s', 'SHCS_M4x12', bodies=2, number='Compound')
    shape = _Comp('c', 'COMPOUND', bodies=1, number='Compound')
    clamp = _Comp('h', 'HCLAMP_SAE24', [shape], number='Compound')
    lid = _Comp('l', 'motor lid', bodies=1)
    return _Design(inside=[
        _Comp('F', 'FH-201_Flange_revA (1)', [flange], number='FH-201_Flange_revA (1)'),
        _Comp('S', 'SHCS_M4x12 (1)', [screw], number='91290A140'),
        _Comp('H', 'HCLAMP_SAE24 (1)', [clamp], number='HCLAMP_SAE24 (1)'),
        _Comp('U', 'lid sub-assembly', [lid], number='SUB-0007')])


def test_an_imported_part_is_one_part_with_one_number():
    recs = {r['id']: r for r in part_numbers.with_name_fields(lf.component_records(_imported()))}
    assert list(recs) == ['r', 'f', 's', 'c', 'U', 'l']         # a real sub-assembly with one part stays
    assert (recs['f']['part_number'], recs['f']['around'], recs['f']['has_children']) == ('FH-201', ['F'], False)
    assert part_numbers.bom_cells(recs['s'])['mfr'] == '91290A140'      # typed on the outer one
    assert recs['c']['name'] == 'HCLAMP_SAE24' and recs['c']['fusion_name'] == 'COMPOUND'
    assert part_numbers.classify(recs['c'])['source'] == 'bought' and part_numbers.bom_cells(recs['c'])['mfr'] == ''
    assert recs['U']['part_number'] == 'SUB-0007'


def test_the_second_part_of_an_imported_step_is_ours_too():
    # Fusion numbers them SOLID, SOLID_1, SOLID_2 ... (seen live 2026-12-22); SOLID_1 was read as a maker's number
    for number in ('SOLID', 'SOLID_1', 'Compound_12'):
        rec, = part_numbers.with_name_fields([{'name': 'FH-202_Strut_revA', 'part_number': number}])
        assert (rec['part_number'], part_numbers.classify(rec)['source']) == ('FH-202', 'made')
    assert not part_numbers.is_blank('SOLID_1A', 'x') and not part_numbers.is_blank('SOLIDWORKS_1', 'x')


def test_both_names_of_an_imported_part_change_and_the_next_click_is_clean():
    design = _imported()
    rec = [r for r in part_numbers.with_name_fields(lf.component_records(design)) if r['id'] == 'f']
    row = naming.proposals(rec)[0]
    assert (row['old'], row['number'], row['description']) == ('FH-201_Flange_revA', 'FH-201', 'FLANGE')
    new = {'name': 'FH-201 FLANGE', 'number': 'FH-201', 'description': 'FLANGE', 'around': row['around']}
    assert lf.rename_part(design, 'f', new) == []
    comps = lf.components_by_id(design)
    assert (comps['f'].name, comps['F'].name) == ('FH-201 FLANGE', 'FH-201 FLANGE (1)')
    rec = [r for r in lf.component_records(design) if r['id'] == 'f']
    assert naming.proposals(rec) == [] and rec[0]['around'] == ['F']


def test_each_field_is_read_from_fusion_once_and_a_big_design_is_read_in_pieces():
    design, known, ticks = _imported(), {}, iter(range(100))
    seen = [lf.read_some(design, known, seconds=2.5, clock=lambda: next(ticks)) for _ in range(4)]
    assert seen[0][0] < 6 and seen[-1] == (6, 6)
    lf.component_records(design, known)
    lf.write_numbers(design, {'l': 'PRT-0040'}, known)
    comps = lf.components_by_id(design)
    before = {i: c.reads for i, c in comps.items()}
    assert {r['id']: r['part_number'] for r in lf.component_records(design, known)}['l'] == 'PRT-0040'
    assert {i: c.reads for i, c in comps.items()} == before and before['f'] == 2


def test_a_number_that_is_there_already_is_not_written_again(monkeypatch):
    """Work Fusion 2026-12-26: 62 of 184 s of renaming 55 parts went into writing numbers that were right already."""
    design, wrote = _Design(), []
    lid = design.rootComponent.allOccurrences[0].component
    lid.partNumber = 'PRT-0035'
    monkeypatch.setattr(_Comp, '__setattr__', lambda self, k, v: (wrote.append((self.id, k)), object.__setattr__(self, k, v))[1])
    assert lf.rename_part(design, 'b', {'name': 'PRT-0035 LID', 'number': 'PRT-0035', 'description': 'LID'}) == []
    assert ('b', 'partNumber') not in wrote and ('b', 'description') in wrote and lid.partNumber == 'PRT-0035'
    assert lf.rename_part(design, 'b', {'name': 'PRT-0036 LID', 'number': 'PRT-0036', 'description': 'LID'}) == []
    assert ('b', 'partNumber') in wrote and lid.partNumber == 'PRT-0036'


def test_an_empty_design_has_nothing_to_draw():
    assert lf.has_bodies(_imported()) and not lf.has_bodies(_Design(inside=[]))


class _Event(object):
    def __init__(self):
        self.handlers = []

    def add(self, handler):
        self.handlers.append(handler)

    def fire(self, args=None):
        for handler in self.handlers:
            handler.notify(args)


class _Input(object):
    def __init__(self, value=''):
        self.value = self.formattedText = value


class _Choices(list):
    def add(self, name, selected):
        self.append(type('Item', (), {'name': name, 'on': selected})())

    def pick(self, name):
        for item in self:
            item.on = item.name == name


class _DropDown(object):
    def __init__(self):
        self.listItems = _Choices()

    selectedItem = property(lambda self: next((i for i in self.listItems if i.on), None))


class _Inputs(dict):
    itemById = dict.get

    def addTextBoxCommandInput(self, key, _name, text, _rows, _ro):
        return self.setdefault(key, _Input(text))

    def addStringValueInput(self, key, _name, value):
        box = self.setdefault(key, _Input(value))
        box.id = key
        return box

    def addDropDownCommandInput(self, key, _name, _style):
        box = self.setdefault(key, _DropDown())
        box.id = key
        return box

    def addTableCommandInput(self, *_a):
        class Table(object):
            def addCommandInput(self, *_a):
                pass
        return Table()


class _Window(object):
    """A command definition and its command in one."""

    def __init__(self):
        self.commandCreated, self.commandInputs = _Event(), _Inputs()
        self.inputChanged, self.validateInputs, self.execute_, self.destroy = _Event(), _Event(), _Event(), _Event()
        self.command = self

    def setDialogMinimumSize(self, *_a):
        return True

    def setDialogInitialSize(self, *_a):
        pass


class _Definition(object):
    def __init__(self):
        self.commandCreated, self.window = _Event(), _Window()

    def execute(self):
        self.window.execute = self.window.execute_
        self.commandCreated.fire(self.window)
        return True


@pytest.fixture
def dialog(monkeypatch):
    import adsk_stub
    fresh = {}
    adsk_stub.install(fresh)
    for name, module in fresh.items():
        monkeypatch.setitem(sys.modules, name, module)
    for base in ('CommandCreatedEventHandler', 'InputChangedEventHandler', 'ValidateInputsEventHandler',
                 'CommandEventHandler'):
        monkeypatch.setattr(sys.modules['adsk.core'], base, type(base, (object,), {}), raising=False)
    monkeypatch.delitem(sys.modules, 'rename_dialog', raising=False)
    yield importlib.import_module('rename_dialog')
    sys.modules.pop('rename_dialog', None)


def _open(dialog, rows):
    made, answers = _Definition(), []

    class Definitions(object):
        itemById = staticmethod(lambda _id: None)
        addButtonDefinition = staticmethod(lambda *_a: made)

    class Ui(object):
        commandDefinitions = Definitions()
    dialog.ask(Ui(), rows, lambda: {'short': ['Aluminum 6061', 'Nylon 6'], 'all': ['Acrylic', 'Nylon 6']}, answers.append)
    return made.window, answers


ROW = {'id': 'r', 'old': 'poop', 'number': 'PRT-0034', 'description': '', 'source': '', 'is_root': True}


class _Changed(object):
    def __init__(self, window, key):
        self.input = window.commandInputs[key]


def _pick(window, key, name):
    window.commandInputs[key].listItems.pick(name)
    window.inputChanged.fire(_Changed(window, key))


def _valid(window):
    class Args(object):
        areInputsValid = True
    window.validateInputs.fire(Args)
    return Args.areInputsValid


def test_the_window_shows_the_vault_number_and_waits_for_a_description(dialog):
    window, answers = _open(dialog, [ROW])
    assert window.commandInputs['old'].value == 'poop' and 'PRT-0034' in window.commandInputs['number'].value
    assert not _valid(window) and window.okButtonText == 'Rename'
    window.commandInputs['d0'].value = 'bracket, motor'
    window.inputChanged.fire(_Changed(window, 'd0'))
    assert _valid(window) and 'PRT-0034 BRACKET, MOTOR' in window.commandInputs['new'].formattedText
    window.execute.fire()
    window.destroy.fire()
    assert answers == [{'r': {'description': 'bracket, motor', 'material': ''}}]


def test_not_now_answers_none_and_several_parts_share_one_window(dialog):
    window, answers = _open(dialog, [dict(ROW, description='FRAME'), dict(ROW, id='b', number='PRT-0035')])
    assert not _valid(window) and 'PRT-0035' in window.commandInputs['state'].formattedText
    window.destroy.fire()
    assert answers == [None]


def test_the_parts_that_need_a_change_are_on_top_and_the_message_is_plain_text(dialog):
    """Work Fusion 2026-12-25: with 55 parts the one that greyed out Rename was row 44, and the message showed &quot;."""
    good = [dict(ROW, id='g%d' % i, number='PRT-00%d' % (40 + i), description='FRAME') for i in range(3)]
    window, answers = _open(dialog, good + [dict(ROW, id='u', old='UNIT, UPPER', number='SUB-0155', description='UNIT, UPPER')])
    assert 'SUB-0155' in window.commandInputs['n0'].value and not _valid(window)
    assert window.commandInputs['state'].formattedText == 'SUB-0155: "UNIT, UPPER" does not say what the part is.'
    window.commandInputs['d0'].value = window.commandInputs['d1'].value = ''
    window.inputChanged.fire(_Changed(window, 'd0'))
    assert window.commandInputs['state'].formattedText.startswith('2 parts still need a change. SUB-0155: ')
    window.commandInputs['d0'].value, window.commandInputs['d1'].value = 'FRAME, UPPER', 'FRAME'
    assert _valid(window)
    window.execute.fire()
    window.destroy.fire()
    assert answers[0]['u']['description'] == 'FRAME, UPPER' and answers[0]['g0']['description'] == 'FRAME'


BARE = {'id': 'b', 'old': 'PRT-0035 LID', 'number': 'PRT-0035', 'description': 'LID', 'rename': False, 'needs_material': True}


def test_a_part_with_a_good_name_is_only_asked_for_its_material(dialog):
    window, answers = _open(dialog, [BARE])
    assert window.okButtonText == 'Save' and 'd0' not in window.commandInputs and not _valid(window)
    assert 'choose the material' in window.commandInputs['state'].formattedText
    _pick(window, 'm0', dialog.MORE)                    # the short list becomes every material Fusion has
    assert [i.name for i in window.commandInputs['m0'].listItems] == [dialog.PICK, 'Acrylic', 'Nylon 6'] and not _valid(window)
    _pick(window, 'm0', 'Acrylic')
    assert _valid(window)
    window.execute.fire()
    window.destroy.fire()
    assert answers == [{'b': {'description': 'LID', 'material': 'Acrylic'}}]


def test_one_pick_sets_every_part_and_one_can_still_differ(dialog):
    window, answers = _open(dialog, [dict(ROW, description='FRAME'), BARE, dict(BARE, id='c')])
    assert 'm0' not in window.commandInputs                   # the first only needs its name
    _pick(window, 'all', 'Aluminum 6061')
    assert _valid(window)
    _pick(window, 'm2', 'Nylon 6')
    window.execute.fire()
    window.destroy.fire()
    assert [answers[0][i]['material'] for i in ('r', 'b', 'c')] == ['', 'Aluminum 6061', 'Nylon 6']


def test_the_file_name_rule_reads_the_hub_file_not_the_name_the_open_design_still_shows():
    """Seen in work Fusion 2026-12-22: after a rename the hub file had the new name, the open design kept the old one."""
    design = _Design()
    root = design.rootComponent
    root.partNumber, root.description = 'PRT-0034', 'BRACKET, MOTOR'

    class File(object):
        name = 'PRT-0034 BRACKET, MOTOR'
    design.parentDocument.dataFile = File()
    assert lf.file_name(design) == 'PRT-0034 BRACKET, MOTOR' and root.name == 'poop'
    rec = lf.component_records(design)[0]
    assert rec['name'] == 'PRT-0034 BRACKET, MOTOR' and rec['fusion_name'] == 'poop'
    design.parentDocument.isSaved = False
    assert lf.file_name(design) == '' and lf.component_records(design)[0]['name'] == 'poop'


def test_common_shop_words_are_part_words():
    """The upright of the trial assembly in work Fusion got no suggested description: the word was not known."""
    from srdp_lifecycle.naming import describe
    assert describe('Upright') == 'UPRIGHT' and describe('left upright') == 'UPRIGHT, LEFT'
    assert describe('fan grille') == 'GRILLE, FAN' and describe('valve cover') == 'COVER, VALVE'
    assert describe('Component1') == '' and describe('poop') == ''


def test_the_message_stands_above_the_table_so_a_short_window_never_hides_it(dialog):
    keys = list(_open(dialog, [ROW, dict(ROW, id='s', number='PRT-0035')])[0].commandInputs)
    assert keys.index('state') < keys.index('h0')
    keys = list(_open(dialog, [ROW])[0].commandInputs)
    assert keys[-1] == 'state'


def test_a_long_write_says_how_long_it_takes_before_the_click(dialog):
    """Work Fusion 2026-12-26: 30 parts took over three minutes after the click, and the window had not said so."""
    def said(count, **more):
        rows = [dict(ROW, id='p%d' % i, number='PRT-%04d' % (100 + i), description='FRAME', **more) for i in range(count)]
        return _open(dialog, rows)[0].commandInputs['state'].formattedText
    assert said(30).startswith('Writing 30 parts takes about 3 minutes, and Fusion does not answer meanwhile. Save the design')
    assert said(5).startswith('Writing 5 parts takes about 30 seconds') and said(12).startswith('Writing 12 parts takes about 1 minute,')
    assert said(4).startswith('Save the design')
    assert said(55, writes_number=False).startswith('Writing 55 parts takes about 3 minutes')     # the numbers are in Fusion already
