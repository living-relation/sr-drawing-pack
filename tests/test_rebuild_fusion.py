"""ADR-298, the Fusion side: which open design a drawing editor may have read again, what is asked twice, and what ends a
Rebuild. A small stand-in for Fusion: documents with a design, one of them in front."""
import importlib.util
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Names(types.ModuleType):
    """An adsk module in which every handler and enum exists."""

    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        made = type(name, (object,), {'__getattr__': lambda self, n: 0})
        setattr(self, name, made)
        return made


class Doc(object):
    def __init__(self, name, file_id='', bodies=1):
        self.name, self.isSaved, self.isValid = name, bool(file_id), True
        self.dataFile = types.SimpleNamespace(id=file_id, name=name)
        self.design = types.SimpleNamespace(parentDocument=self, number='', bodies=bodies, allComponents=[],
                                            rootComponent=types.SimpleNamespace(allOccurrences=[]))
        self.products = types.SimpleNamespace(itemByProductType=lambda _t: self.design)


class App(object):
    def __init__(self):
        self.documents, self.activeDocument, self.fired, self.logged = [], None, [], []
        self.userInterface = types.SimpleNamespace(activeCommand='SelectCommand', messageBox=lambda *a: self.answer)
        self.answer = 'no'

    def front(self, doc):
        if doc not in self.documents:
            self.documents.append(doc)
        self.activeDocument = doc
        return doc

    def fireCustomEvent(self, event, _info):
        self.fired.append(event)

    def log(self, text):
        self.logged.append(text)


class Door(object):
    def __init__(self):
        self.told = []

    def begin(self, rebuild, text):
        self.told.append(('begin', rebuild))

    def saved(self, keys, stamp):
        self.told.append(('saved', [k for k in keys if k], stamp))

    def tell(self, state, text='', **more):
        self.told.append((state, text or more.get('folder')))


@pytest.fixture
def sr(monkeypatch):
    """(the add-in's module, its app)."""
    app = App()
    core, fusion, pkg = _Names('adsk.core'), _Names('adsk.fusion'), types.ModuleType('adsk')
    core.Application = types.SimpleNamespace(get=lambda: app)
    core.DialogResults = types.SimpleNamespace(DialogYes='yes')
    core.MessageBoxButtonTypes = types.SimpleNamespace(YesNoButtonType=1)
    core.MessageBoxIconTypes = types.SimpleNamespace(QuestionIconType=1)
    fusion.Design = types.SimpleNamespace(cast=lambda product: product)
    pkg.core, pkg.fusion = core, fusion
    for name, module in (('adsk', pkg), ('adsk.core', core), ('adsk.fusion', fusion)):
        monkeypatch.setitem(sys.modules, name, module)
    for name in ('fusion_read', 'lifecycle_fusion'):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setattr(sys, 'path', list(sys.path))
    spec = importlib.util.spec_from_file_location('srdrawing_addin', os.path.join(ROOT, 'SRDrawing', 'SRDrawing.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    import lifecycle_fusion
    monkeypatch.setattr(lifecycle_fusion, 'has_bodies', lambda design: bool(design.bodies))
    monkeypatch.setattr(module, '_busy', lambda text='': None)
    module._door = Door()
    yield module, app
    for name in ('fusion_read', 'lifecycle_fusion', 'rename_dialog'):
        sys.modules.pop(name, None)


ASK = {'id': 'r1', 'design_id': 'urn:plate', 'folder': '', 'number': 'PRT-1', 'file': 'PRT-1 Plate'}


def test_the_design_of_the_drawing_in_front_is_read(sr):
    module, app = sr
    app.front(Doc('PRT-1 Plate v3', 'urn:plate'))
    answer, after = module._asked('rebuild', dict(ASK))
    assert answer == {'started': True} and after is not None and module._door.told == [('begin', 'r1')]


@pytest.mark.parametrize('open_too, says', [(True, 'Another design is in front'), (False, 'is not open in Fusion')])
def test_another_design_in_front_is_never_read(sr, open_too, says):
    module, app = sr
    if open_too:
        app.front(Doc('PRT-1 Plate v3', 'urn:plate'))
    app.front(Doc('PRT-2 Cover v1', 'urn:cover'))
    answer, after = module._asked('rebuild', dict(ASK))
    assert says in answer['problem'] and 'PRT-1 Plate' in answer['problem'] and after is None and module._door.told == []


def test_a_save_as_copy_is_another_design(sr):
    module, app = sr
    copy = app.front(Doc('PRT-1 Plate copy', 'urn:copy'))
    module._drawn['read'] = copy                # it was drawn from this window before the copy was made
    assert 'not open' in module._asked('rebuild', dict(ASK, folder='read'))[0]['problem']


@pytest.mark.parametrize('number, other', [('PRT-1', True), ('PRT-7', False), ('', False)])
def test_a_design_that_is_a_different_part_now_is_not_read_into_the_items_drawing(sr, monkeypatch, number, other):
    """A copy that is not checked out by this engineer becomes a new part: Rebuild leaves the item's drawing alone."""
    module, app = sr
    doc, read = app.front(Doc('PRT-1 Plate v3', 'urn:plate')), []
    monkeypatch.setattr(module, '_settings', lambda: None)
    monkeypatch.setattr(module, '_vault_config', lambda: (None, None))
    monkeypatch.setattr(module, '_needs_login', lambda client: False)
    monkeypatch.setattr(module, '_start', lambda side, words=None: read.append(side))
    monkeypatch.setattr(module, '_Side', lambda *a: a)
    monkeypatch.setattr(module, '_lock', types.SimpleNamespace(
        in_the_vault=lambda design: ('', ''), seen=lambda d: None, not_the_item=lambda design, pn: pn == 'PRT-1'))
    monkeypatch.setattr(module, '_vault_login', {'checked': True})
    module._rebuild(doc.design, dict(ASK, number=number))
    assert bool(read) is not other and (('failed' in str(module._door.told)) is other)


def test_an_item_that_is_not_checked_out_any_more_is_not_read_again(sr, monkeypatch):
    module, app = sr
    doc, read = app.front(Doc('PRT-1 Plate v3', 'urn:plate')), []
    for name, value in (('_settings', lambda: None), ('_vault_config', lambda: (None, None)), ('_needs_login', lambda client: False),
                        ('_start', lambda side, words=None: read.append(side)), ('_vault_login', {'checked': True})):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(module, '_lock', types.SimpleNamespace(
        in_the_vault=lambda design: ('PRT-1', 'PRT-1 is not checked out to you. In sparkCAD, check it out, then click SR Drawing again.'),
        seen=lambda d: None, not_the_item=lambda *_a: False))
    module._rebuild(doc.design, dict(ASK))
    assert not read and 'then click Rebuild again' in str(module._door.told)


def test_a_click_on_an_item_that_is_not_checked_out_makes_no_drawing(sr, monkeypatch):
    module, app = sr
    doc, read, said = app.front(Doc('PRT-1 Plate v3', 'urn:plate')), [], []
    monkeypatch.setattr(module, '_front_design', lambda: doc.design)
    monkeypatch.setitem(sys.modules, 'lifecycle_fusion', types.SimpleNamespace(has_bodies=lambda d: True))
    monkeypatch.setattr('srdp_lifecycle.lost_parts.lost_parts', lambda root: [])
    monkeypatch.setattr(module, '_start', lambda side, words=None: read.append(side))
    monkeypatch.setattr(module, '_Side', lambda *a: a)
    answers = [('PRT-1', 'why'), ('', '')]
    monkeypatch.setattr(module, '_lock', types.SimpleNamespace(
        in_the_vault=lambda design: answers.pop(0), seen=lambda d: None, say_in_the_vault=lambda *a: said.append(a)))
    assert module.begin() is None and said == [('PRT-1', 'why')] and not read
    module.begin()
    assert len(read) == 1 and len(said) == 1


@pytest.mark.parametrize('yes', [True, False])
def test_a_copy_that_is_not_made_a_new_part_gets_no_drawing(sr, monkeypatch, tmp_path, yes):
    module, app = sr
    doc = app.front(Doc('PRT-1 Plate copy', 'urn:copy'))
    answer = {'a': {'description': 'PLATE, LONG', 'material': ''}} if yes else None
    monkeypatch.setitem(sys.modules, 'rename_dialog', types.SimpleNamespace(ask=lambda _ui, _rows, _m, done: done(answer)))
    work = tmp_path / 'read'
    work.mkdir()
    row = {'id': 'a', 'number': 'PRT-7', 'name': 'Plate', 'copy_of': 'PRT-1', 'is_root': True}
    import drawing_job
    steps = [{'phase': 'approve', 'rows': [row]}, {'phase': 'done'}]
    monkeypatch.setattr(drawing_job, 'step', lambda *_a, **_k: steps.pop(0))
    module._pending = ({'phase': 'prepare', 'start': 0}, str(work), _side(doc))
    module._drawn[str(work)] = doc
    module._Step().notify(None)
    assert work.exists() is yes and (module._pending is not None) is yes and (str(work) in module._drawn) is yes


def test_a_design_never_saved_is_known_by_its_window_also_after_its_first_save(sr):
    module, app = sr
    doc = app.front(Doc('Untitled'))
    module._drawn['read'] = doc
    ask = dict(ASK, design_id='', folder='read', number='')
    assert module._asked('rebuild', ask)[0] == {'started': True}
    doc.isSaved, doc.dataFile.id = True, 'urn:new'
    assert module._asked('rebuild', ask)[0] == {'started': True}
    app.front(Doc('Untitled'))                  # a second design never saved
    assert 'Another design' in module._asked('rebuild', ask)[0]['problem']
    app.documents.remove(doc)
    doc.isValid = False
    assert 'not open' in module._asked('rebuild', ask)[0]['problem']


def test_a_drawing_from_sparkcad_is_known_by_its_part_number(sr):
    module, app = sr
    app.front(Doc('PRT-1 Plate v3', 'urn:plate')).design.number = 'PRT-1'
    module._lock = types.SimpleNamespace(is_item=lambda design, number: design.number == number, seen=lambda doc: None,
                                         looked_at=lambda number: False)
    ask = dict(ASK, design_id='')
    assert module._asked('rebuild', ask)[0] == {'started': True}
    assert 'not open' in module._asked('rebuild', dict(ask, number='PRT-9'))[0]['problem']
    assert 'not open' in module._asked('rebuild', dict(ask, number=''))[0]['problem']


def test_what_the_engineer_is_doing_is_never_ended(sr):
    module, app = sr
    app.front(Doc('PRT-1 Plate v3', 'urn:plate'))
    app.userInterface.activeCommand = 'Extrude'
    assert 'A command is open' in module._asked('rebuild', dict(ASK))[0]['problem']
    app.userInterface.activeCommand = 'SelectCommand'
    module._pending = ('state', 'work', 'side')
    assert 'already' in module._asked('rebuild', dict(ASK))[0]['problem']


def test_a_model_without_bodies_is_said(sr):
    module, app = sr
    app.front(Doc('PRT-1 Plate v3', 'urn:plate', bodies=0))
    assert 'no bodies' in module._asked('rebuild', dict(ASK))[0]['problem']


def test_the_stamp_of_a_design_behind_another_one_is_given(sr, monkeypatch):
    import model_stamp
    module, app = sr
    _words(monkeypatch, {'a': 'PLATE'})
    monkeypatch.setattr(model_stamp, 'stamp', lambda design: 'of ' + design.parentDocument.name)
    app.front(Doc('PRT-1 Plate v3', 'urn:plate'))
    app.front(Doc('PRT-2 Cover v1', 'urn:cover'))
    assert module._asked('stamp', dict(ASK))[0] == {'stamp': model_stamp.with_words('of PRT-1 Plate v3', [['a', '', 'PLATE']])}
    assert module._asked('stamp', dict(ASK, design_id='urn:gone'))[0] == {'stamp': ''}


def _words(monkeypatch, parts):
    """The parts' descriptions, which Fusion gives one in each slice."""
    import lifecycle_fusion

    def read_some(_design, known, _seconds):
        known.update([next((k, v) for k, v in parts.items() if k not in known)])
        return len(known), len(parts)
    monkeypatch.setattr(lifecycle_fusion, 'read_some', read_some)
    monkeypatch.setattr(lifecycle_fusion, 'said', lambda _design, known: [[k, '', v] for k, v in known.items()])


def test_two_editors_look_at_a_big_assembly_in_turns(sr, monkeypatch):
    import model_stamp
    module, app = sr
    _words(monkeypatch, {'a': 'PLATE', 'b': 'COVER', 'c': 'PIN'})
    app.front(Doc('PRT-1 Plate v3', 'urn:plate'))
    told = [module._asked('stamp', dict(ASK, look=look))[0] for look in ('one', 'two') * 3]
    assert told[:4] == [{'reading': True}] * 4 and told[4] == told[5] and '|' in told[4]['stamp'] and not module._looks
    for n in range(9):                          # editors that never ask again
        module._asked('stamp', dict(ASK, look=str(n)))
    assert len(module._looks) == 3
    doc = app.activeDocument
    assert model_stamp.differs(told[4]['stamp'], module._stamp_now(doc.design, None).get('stamp') or '') == ''       # a save has one slice


class Steady(object):
    def before(self, phase, renaming=False):
        return

    after = before

    def end(self):
        return 's1', False


def _side(doc):
    return types.SimpleNamespace(design=doc.design, steady=Steady(), file=lambda: 'PRT-1 Plate', material_names=[],
                                 whole_stamp=lambda shape: shape)


def _steps(module, monkeypatch, side, states, tmp_path):
    """Run the add-in's step event through these states, as Fusion would."""
    import drawing_job
    states = list(states)
    monkeypatch.setattr(drawing_job, 'step', lambda state, work, side, render_mode: states.pop(0))
    monkeypatch.setattr(drawing_job, 'progress', lambda state: 'SR Drawing: ' + state['phase'])
    monkeypatch.setattr(drawing_job, 'keep_stamp', lambda work, stamp, moved: None)
    monkeypatch.setattr(drawing_job, 'sheet_ready', lambda state: state['phase'] == 'done')
    monkeypatch.setattr(drawing_job, 'answered', lambda state, found: dict(state, phase='after', found=found))
    module._queue({'phase': 'prepare'}, str(tmp_path), side)
    for _n in range(20):
        if module._pending is None:
            return
        module._Step().notify(None)
    raise AssertionError('it never ended')


def test_a_rebuild_hands_the_read_to_the_editor_and_opens_no_window(sr, monkeypatch, tmp_path):
    import sheet_job
    module, app = sr
    module._rebuilding = side = _side(app.front(Doc('PRT-1 Plate v3', 'urn:plate')))
    monkeypatch.setattr(sheet_job, 'spawn_background', lambda work: pytest.fail('it opened an editor'))
    _steps(module, monkeypatch, side, [{'phase': 'step'}, {'phase': 'done'}], tmp_path)
    assert module._door.told[-2:] == [('saved', ['urn:plate'], 's1'), ('done', str(tmp_path))] and module._rebuilding is None


def test_not_now_is_not_asked_again_by_the_next_rebuild(sr, monkeypatch, tmp_path):
    module, app = sr
    asked = []

    def ask(_ui, rows, _materials, done):
        asked.append(rows)
        done(None)                              # "Not now"
    monkeypatch.setitem(sys.modules, 'rename_dialog', types.SimpleNamespace(ask=ask))
    doc = app.front(Doc('PRT-1 Plate v3', 'urn:plate'))

    def rebuild(number):
        module._rebuilding = side = _side(doc)
        rows = [{'id': 'a', 'number': number, 'name': 'Part', 'needs_material': True}]
        _steps(module, monkeypatch, side, [{'phase': 'approve', 'rows': rows}, {'phase': 'done'}], tmp_path)
    rebuild('PRT-1')
    assert len(asked) == 1 and any(state == 'asking' for state, *_t in module._door.told)
    rebuild('PRT-1')
    assert len(asked) == 1
    rebuild('PRT-2')                            # something else to ask about
    assert len(asked) == 2


@pytest.mark.parametrize('phase', ['split_ask', 'solids_ask'])
def test_a_no_about_how_the_design_is_built_holds_when_its_parts_change(sr, monkeypatch, tmp_path, phase):
    import drawing_job
    module, app = sr
    asked = []
    for name in ('split', 'solids'):
        monkeypatch.setattr(drawing_job, name + '_question', lambda state: '%d parts' % len(state['parts']))
        monkeypatch.setattr(drawing_job, name + '_answered', lambda state, yes: dict(state, phase='after'))
    monkeypatch.setattr(app.userInterface, 'messageBox', lambda text, *_a: asked.append(text) or 'no', raising=False)

    def rebuild(doc, *parts):
        module._rebuilding = side = _side(doc)
        side.file = lambda: doc.name
        _steps(module, monkeypatch, side, [{'phase': phase, 'parts': [{'id': p, 'name': p} for p in parts]}, {'phase': 'done'}], tmp_path)
    doc = app.front(Doc('ASY-1 Frame v3', 'urn:frame'))
    rebuild(doc, 'a')
    rebuild(doc, 'a', 'b')
    rebuild(doc, 'c')
    assert asked == ['1 parts']
    rebuild(app.front(Doc('ASY-2 Table v1', 'urn:table')), 'a')
    assert len(asked) == 2                      # another design has its own answer


def test_only_the_wait_for_a_new_file_name_may_change_the_design(sr, monkeypatch, tmp_path):
    module, app = sr
    seen = []
    side = _side(app.front(Doc('PRT-1 Plate v3', 'urn:plate')))
    side.steady.before = lambda phase, renaming=False: seen.append((phase, renaming))
    _steps(module, monkeypatch, side, [{'phase': 'rename'}, {'phase': 'rename', 'asked': 1.0}, {'phase': 'rename'}, {'phase': 'split', 'asked': 1.0},
                                       {'phase': 'after'}, {'phase': 'done'}], tmp_path)
    assert seen == [('prepare', False), ('rename', False), ('rename', True), ('rename', False), ('split', False), ('after', False)]


def test_an_error_while_reading_ends_the_rebuild_with_a_reason(sr, monkeypatch, tmp_path):
    import drawing_job
    module, app = sr
    module._rebuilding = side = _side(app.front(Doc('PRT-1 Plate v3', 'urn:plate')))

    def broken(*_a, **_k):
        raise RuntimeError('3 : export failed')
    monkeypatch.setattr(drawing_job, 'step', broken)
    monkeypatch.setattr(drawing_job, 'progress', lambda state: '')
    module._queue({'phase': 'prepare'}, str(tmp_path), side)
    module._Step().notify(None)
    state, text = module._door.told[-1]
    assert state == 'failed' and 'export failed' in text and module._rebuilding is None


def test_a_click_in_fusion_ends_a_rebuild_that_runs(sr, monkeypatch):
    module, app = sr
    doc = app.front(Doc('PRT-1 Plate v3', 'urn:plate', bodies=0))
    module._rebuilding = _side(doc)
    monkeypatch.setattr(module, '_front_design', lambda: None)
    monkeypatch.setattr(module, '_message', lambda text: None)
    module.begin()
    assert module._door.told[-1][0] == 'failed' and module._rebuilding is None


def _at_the_shop_files(module, app, tmp_path, monkeypatch):
    """A read whose next step is the shop files. Returns (what it did, a look at its shop files)."""
    from srdp_lifecycle import flow
    step = tmp_path / 'vault-inputs' / 'PRT-1 Plate.step'
    step.parent.mkdir()
    step.write_text('STEP')
    flow.write_work(str(tmp_path), {'records': [{'id': 'r'}], 'step': str(step)})
    told = []
    side = types.SimpleNamespace(
        export_shop=lambda folder, name: told.append((os.path.basename(folder), name)) or {'dxf': {'why': 'no plate'}},
        steady=types.SimpleNamespace(before=lambda phase, renaming=False: told.append('before'),
                                     after=lambda phase: told.append('after'), end=lambda: ('s1', False)), whole_stamp=lambda shape: shape,
        design=app.front(Doc('PRT-1 Plate', 'urn:plate')).design)
    monkeypatch.setattr(module, '_seen', lambda doc, stamp: None)
    module._rebuilding = side
    module._queue({'phase': 'shop', 'start': 0}, str(tmp_path), side)
    return told, lambda: flow.load_work(str(tmp_path))['shop']


class Event(list):
    add = list.append


class Command(object):
    """SR Drawing's one command: execute() only asks for it, and run() is Fusion getting to it."""

    def __init__(self, module, starts=True):
        self.module, self.starts, self.asked = module, starts, 0

    def itemById(self, name):
        assert name == self.module.CMD_ID               # never a command of its own (ADR-072)
        return self

    def execute(self):
        self.asked += 1
        return self.starts

    def run(self, closed_early=False):
        command = types.SimpleNamespace(execute=Event(), destroy=Event(),
                                        commandInputs=types.SimpleNamespace(itemById=lambda name: None))
        args = types.SimpleNamespace(executeFailed=False, executeFailedMessage='x', command=command)
        self.module._Created().notify(args)
        for event in ([] if closed_early else [command.execute]) + [command.destroy]:
            for handler in event:
                handler.notify(args)
        return args


def test_the_shop_files_are_made_in_our_one_command_which_fusion_drops(sr, tmp_path, monkeypatch):
    """Seen in work Fusion 2026-12-25: a click on SR Drawing marked a just saved plate as changed. Only a command that says it
    failed takes that mark back too."""
    module, app = sr
    told, shop = _at_the_shop_files(module, app, tmp_path, monkeypatch)
    command = app.userInterface.commandDefinitions = Command(module)
    module._Step().notify(None)
    assert told == ['before'] and command.asked == 1 and module._pending is None       # Fusion has not come to it yet
    args = command.run()
    assert args.executeFailed and args.executeFailedMessage == ''
    module._Step().notify(None)
    # what the command did is SR Drawing's own doing, so the design is looked at anew before it is compared again
    assert told == ['before', ('vault-inputs', 'PRT-1 Plate'), 'after', 'after']
    assert shop() == {'dxf': {'why': 'no plate'}} and module._door.told[-1] == ('done', str(tmp_path))


def test_the_engineers_next_click_is_a_click_again(sr, tmp_path, monkeypatch):
    module, app = sr
    told, _shop = _at_the_shop_files(module, app, tmp_path, monkeypatch)
    command = app.userInterface.commandDefinitions = Command(module)
    module._Step().notify(None)
    command.run()
    begun = []
    monkeypatch.setattr(module, '_settings', lambda: None)
    monkeypatch.setattr(module, '_vault_config', lambda: ({}, None))
    monkeypatch.setattr(module, '_needs_login', lambda client: False)
    monkeypatch.setattr(module, 'begin', lambda note, info: begun.append('drawing'))
    from srdp_lifecycle import vault_client
    monkeypatch.setattr(vault_client, 'setup_problem', lambda folder: '')
    args = command.run()
    assert begun == ['drawing'] and not args.executeFailed and len([t for t in told if isinstance(t, tuple)]) == 1


@pytest.mark.parametrize('starts', [True, False])
def test_the_read_goes_on_when_the_command_never_ran(sr, tmp_path, monkeypatch, starts):
    module, app = sr
    _told, shop = _at_the_shop_files(module, app, tmp_path, monkeypatch)
    command = app.userInterface.commandDefinitions = Command(module, starts)
    module._Step().notify(None)
    if starts:
        command.run(closed_early=True)
    assert module._shop_run is None
    module._Step().notify(None)
    assert 'click Rebuild' in shop()['dxf']['why'] and module._door.told[-1] == ('done', str(tmp_path))


def test_the_shop_files_never_end_a_command_of_the_engineer(sr, tmp_path, monkeypatch):
    module, app = sr
    told, shop = _at_the_shop_files(module, app, tmp_path, monkeypatch)
    command = app.userInterface.commandDefinitions = Command(module)
    now = [100.0]
    monkeypatch.setattr(module.time, 'monotonic', lambda: now[0])
    app.userInterface.activeCommand = 'Extrude'
    for _ in range(3):
        module._Step().notify(None)
        assert module._pending is not None and 'after' not in told             # it waits
    now[0] += module.SHOP_WAIT_S
    module._Step().notify(None)                                                 # and goes on without them
    module._Step().notify(None)
    assert command.asked == 0
    assert 'command was open in Fusion' in shop()['dxf']['why'] and module._door.told[-1] == ('done', str(tmp_path))
