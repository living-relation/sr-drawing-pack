"""ADR-166: SR Drawing works out '<vault number> <description>' and the engineer only approves it."""
import importlib
import os
import sys

import pytest

import drawing_job
from fake_vault import FakeVault
from lifecycle_fusion import rename
from srdp_lifecycle import flow, naming
from test_drawing_job import Side


@pytest.mark.parametrize('name, description', [
    ('motor bracket', 'BRACKET, MOTOR'), ('Motor Mounting Bracket v12', 'BRACKET, MOUNTING, MOTOR'),
    ('LID', 'LID'), ('Lid for enclosure', 'LID, ENCLOSURE'), ('bracket left', 'BRACKET, LEFT'),
    ('MJF PA12 enclosure lid', 'LID, ENCLOSURE'), ('PRT-0033_enclosure lid_revA', 'LID, ENCLOSURE'),
    ('6061 aluminum side plate', 'PLATE, SIDE'), ('SensorMount', 'MOUNT, SENSOR'), ('BRACKET, MOTOR', 'BRACKET, MOTOR'),
    ('Filament Holder Assembly', 'HOLDER ASSEMBLY, FILAMENT'),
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
    recs = [_rec(), _rec(id='b', name='PRT-0035 LID, ENCLOSURE', part_number='PRT-0035'),
            _rec(id='c', is_linked=True), _rec(id='d', part_number=''), _rec(id='e', name='Valve rev B', part_number='9452K12')]
    assert [(r['id'], r['old'], r['number'], r['description']) for r in naming.proposals(recs)] == \
        [('a', 'poop', 'PRT-0034', '')]


@pytest.mark.parametrize('typed, ok', [
    ('bracket,motor', True), ('MAGNET', True), ('', False), ('  ', False), ('poop', False), ('BRACKET revA', False),
    ('LID / COVER', False), ('PRT-0012 LID', False), ('12', False)])
def test_what_the_engineer_types_is_checked(typed, ok):
    assert (naming.problem('PRT-0034', typed, 'poop') == '') is ok


class RenameSide(Side):
    def __init__(self, *a, **kw):
        Side.__init__(self, *a, **kw)
        self.names = {}

    def records(self):
        return [dict(r, **self.names.get(r['id'], {})) for r in Side.records(self)]

    def rename(self, approved):
        self.calls.append('rename')
        self.names = {k: {'name': v['name'], 'description': v['description']} for k, v in approved.items()}
        return []


def _to_approval(tmp_path):
    side = RenameSide(tmp_path, client=FakeVault(str(tmp_path / 'vault')))
    work = str(tmp_path / 'work')
    return side, work, drawing_job.step(drawing_job.fresh_state(), work, side)


def _finish(state, work, side):
    while state['phase'] != 'done':
        state = drawing_job.step(state, work, side)
    return flow.load_work(work)


def test_approved_names_are_in_place_before_the_step_is_written(tmp_path):
    side, work, state = _to_approval(tmp_path)
    assert state['phase'] == 'approve' and [(r['old'], r['number'], r['description']) for r in state['rows']] == [
        ('Frame', 'ASY-0001', 'FRAME'), ('Bracket', 'PRT-0001', 'BRACKET')]
    with pytest.raises(ValueError):
        drawing_job.step(state, work, side)
    data = _finish(drawing_job.answered(state, {'r': 'Frame, main', 'b': 'BRACKET, MOTOR'}), work, side)
    assert side.calls.index('rename') < side.calls.index('export_step')
    assert [r['name'] for r in data['records']] == ['ASY-0001 FRAME, MAIN', 'PRT-0001 BRACKET, MOTOR']
    assert data['records'][0]['description'] == 'FRAME, MAIN' and flow.name_problems(data) == []


def test_not_now_still_makes_the_draft_and_save_to_vault_says_what_to_do(tmp_path):
    side, work, state = _to_approval(tmp_path)
    data = _finish(drawing_job.answered(state, None), work, side)
    assert 'rename' not in side.calls and len(flow.name_problems(data)) == 2


class _Comp(object):
    def __init__(self, cid, name):
        self.id, self._name, self.partNumber, self.description = cid, name, 'STAMP', ''

    name = property(lambda self: self._name, lambda self, v: setattr(self, '_name', v))


class _Items(list):
    count = property(len)

    def item(self, i):
        return self[i]


class _Occ(object):
    def __init__(self, comp):
        self.component = comp


class _Design(object):
    """A saved design as Fusion behaves (seen live 2026-12-21): a file rename shows on the open design a moment later,
    and the number and description written before it are lost."""

    def __init__(self, saved=True):
        outer = self
        self.rootComponent = _Comp('r', 'poop')
        self.rootComponent.allOccurrences = _Items([_Occ(_Comp('b', 'Body'))])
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


def test_rename_changes_the_file_first_then_the_fields_and_waits_for_the_new_name():
    design = _Design()
    child = {'name': 'PRT-0035 LID', 'number': 'PRT-0035', 'description': 'LID'}
    assert rename(design, {'r': NEW, 'b': child}, design.settle) == []
    root, lid = design.rootComponent, design.rootComponent.allOccurrences[0].component
    assert (root.name, root.partNumber, root.description) == tuple(NEW[k] for k in ('name', 'number', 'description'))
    assert (lid.name, lid.partNumber, lid.description) == ('PRT-0035 LID', 'PRT-0035', 'LID')


def test_a_design_not_saved_yet_gets_the_name_for_its_first_save():
    design = _Design(saved=False)
    assert rename(design, {'r': NEW}, design.settle) == []
    assert design.parentDocument.name == NEW['name'] and design.waiting is None


def test_a_refused_rename_is_reported_not_hidden():
    design = _Design()
    design.parentDocument.dataFile = None
    old, why = rename(design, {'r': NEW}, design.settle)[0]
    assert old == 'poop' and 'could not be renamed to "PRT-0034 BRACKET, MOTOR"' in why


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


class _Inputs(dict):
    itemById = dict.get

    def addTextBoxCommandInput(self, key, _name, text, _rows, _ro):
        return self.setdefault(key, _Input(text))

    def addStringValueInput(self, key, _name, value):
        return self.setdefault(key, _Input(value))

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
    dialog.ask(Ui(), rows, answers.append)
    return made.window, answers


ROW = {'id': 'r', 'old': 'poop', 'number': 'PRT-0034', 'description': '', 'source': '', 'is_root': True}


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
    window.inputChanged.fire()
    assert _valid(window) and 'PRT-0034 BRACKET, MOTOR' in window.commandInputs['new'].formattedText
    window.execute.fire()
    window.destroy.fire()
    assert answers == [{'r': 'bracket, motor'}]


def test_not_now_answers_none_and_several_parts_share_one_window(dialog):
    window, answers = _open(dialog, [dict(ROW, description='FRAME'), dict(ROW, id='b', number='PRT-0035')])
    assert not _valid(window) and 'PRT-0035' in window.commandInputs['state'].formattedText
    window.destroy.fire()
    assert answers == [None]
