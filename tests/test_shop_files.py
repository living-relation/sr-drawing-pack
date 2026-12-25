"""ADR-311 (Daniel 2026-12-24): a shop file is made by Fusion from the model in the same read as the STEP. Nobody attaches
one, and it cannot come later."""
import os
from types import SimpleNamespace as NS

import pytest

import drawing_job
import shop_export
from srdp_lifecycle import flow, shopfiles
from srdp_lifecycle.vault_client import sha256_file


@pytest.fixture(autouse=True)
def _own_settings(monkeypatch, tmp_path):
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))


# ---- which file a part needs ----

@pytest.mark.parametrize('note, role', [
    ('PROCESS: LASER CUT', 'dxf'), ('PROCESS: PLASMA CUT', 'dxf'), ('PROCESS: CNC ROUTED', 'dxf'),
    ('PROCESS: LASER CUT, CNC MACHINED', 'dxf'), ('PROCESS: 3D PRINTED, MJF', 'print_3mf'), ('PROCESS: FFF, PLA', 'print_3mf'),
    ('PROCESS: CNC MILLED', ''), ('PROCESS: TUBE LASER CUT', ''), ('PROCESS: SAW CUT', ''), ('PROCESS: LASER ENGRAVED', ''),
    ('PROCESS: CNC MILLED, WATERJET CUT', 'dxf'), ('PROCESS: 3D PRINTED, MJF, CNC MILLED', 'print_3mf'),     # several steps (ADR-314)
    ('PROCESS: SAW CUT, CNC MILLED', ''), ('PROCESS: TUBE LASER CUT, CNC MILLED', ''),
    ('', '')])
def test_the_process_note_decides_the_file(note, role):
    assert shopfiles.role_for(note) == role
    assert shopfiles.role_for(note, sheet_metal=True) == 'dxf'


# ---- what Save to vault does ----

def _work(tmp_path, **shop):
    step = tmp_path / 'PRT-0001.step'
    step.write_text('ISO-10303-21;')
    made = {}
    for role, ending in shopfiles.ENDINGS.items():
        if shop.get(role, True) is True:
            path = tmp_path / ('PRT-0001' + ending)
            path.write_text(role)
            made[role] = {'path': str(path), 'from': 'the model'}
        else:
            made[role] = {'why': shop[role]}
    return {'folder': str(tmp_path), 'step': str(step), 'shop': shopfiles.note_made(made, str(step))}


def test_a_cut_part_sends_its_cut_file_and_a_printed_one_its_print_file(tmp_path):
    work = _work(tmp_path)
    cut = shopfiles.state(work, 'LASER CUT', prove=True)
    assert (cut['answer'], os.path.basename(cut['path']), cut['problem']) == ('attached', 'PRT-0001.dxf', '')
    assert os.path.basename(shopfiles.state(work, 'MJF', prove=True)['path']) == 'PRT-0001.3mf'


def test_a_milled_part_needs_none_unless_the_engineer_wants_the_outline(tmp_path):
    work = _work(tmp_path)
    assert shopfiles.state(work, 'CNC MILLED')['answer'] == 'none'
    assert shopfiles.state(work, 'CNC MILLED', picked='attached')['path'].endswith('.dxf')
    no_plate = _work(tmp_path, dxf='the part is not a plate')
    assert shopfiles.state(no_plate, 'CNC MILLED', picked='attached') == dict(
        shopfiles.state(no_plate, 'CNC MILLED'), answer='none')


def test_a_file_that_is_needed_and_not_there_stops_the_save_until_not_needed(tmp_path):
    work = _work(tmp_path, dxf='the model has no flat pattern')
    stop = shopfiles.blockers(shopfiles.state(work, 'LASER CUT'))
    assert stop and 'the model has no flat pattern' in stop[0] and 'Not needed' in stop[0]
    assert shopfiles.blockers(shopfiles.state(work, 'LASER CUT', picked='none')) == []
    assert 'Rebuild' in shopfiles.blockers(shopfiles.state({'step': work['step']}, 'LASER CUT'))[0]     # an older read


def test_a_cut_or_printed_part_never_goes_without_its_file_silently(tmp_path):
    work = _work(tmp_path)
    for note, sheet, words in (('LASER CUT', False, 'is cut, but no cut file'), ('MJF', False, 'is printed, but no 3D print file'),
                               ('', True, 'is bent, but no cut file')):
        assert shopfiles.state(work, note, sheet)['skipped'] == ''
        assert words in shopfiles.state(work, note, sheet, picked='none')['skipped']
    assert 'process note is empty' in shopfiles.state(work, '')['skipped']
    assert shopfiles.state(work, 'CNC MILLED')['skipped'] == ''


def test_coming_later_is_no_answer_any_more(tmp_path):
    assert shopfiles.state(_work(tmp_path), 'LASER CUT', picked='later')['answer'] == 'attached'
    assert shopfiles.state(_work(tmp_path), 'CNC MILLED', picked='later')['answer'] == 'none'
    with pytest.raises(ValueError, match='Made with this save, Not needed'):
        shopfiles.check_answer('later')


def test_a_swapped_file_or_another_model_is_refused(tmp_path):
    work = _work(tmp_path)
    with open(work['shop']['dxf']['path'], 'a') as f:
        f.write('nested')
    assert 'changed after Fusion wrote it' in shopfiles.state(work, 'LASER CUT', prove=True)['problem']
    work = _work(tmp_path)
    with open(work['step'], 'a') as f:
        f.write('DATA;')
    assert 'another model' in shopfiles.state(work, 'LASER CUT', prove=True)['problem']
    os.remove(work['shop']['dxf']['path'])
    assert 'gone' in shopfiles.state(work, 'LASER CUT')['problem']


def test_a_drawing_opened_from_the_vault_leaves_the_vaults_own_file(tmp_path):
    opened = {'step': 'x', 'handover': {'shop_files': 'attached'}}
    found = shopfiles.state(opened, 'LASER CUT', prove=True)
    assert found['kept'] and found['answer'] == 'attached' and not found['path'] and not found['problem']


# ---- the read ----

def _read(tmp_path, record, shop):
    """The last steps of a read in Fusion, from the export of the STEP on."""
    def step(path):
        with open(path, 'w') as f:
            f.write('STEP')
        return path
    work, state = str(tmp_path), {'phase': 'capture', 'start': 0}
    flow.write_work(work, {'records': [record]})
    side = NS(export_step=step, write_sidecar=lambda p: None, export_shop=shop)
    while state['phase'] != 'done':
        state = drawing_job.step(state, work, side)
    return flow.load_work(work)


def test_the_files_are_made_in_the_same_read_as_the_step(tmp_path):
    def shop(folder, name):
        path = os.path.join(folder, name + '.dxf')
        with open(path, 'w') as f:
            f.write('DXF')
        return {'dxf': {'path': path, 'from': "Fusion's flat pattern"}, 'print_3mf': {'why': 'no'}}
    part = dict(id='r', name='PRT-0001 PLATE', part_number='PRT-0001')
    got = _read(tmp_path, part, shop)
    assert got['shop']['dxf']['step_sha256'] == sha256_file(got['step'])
    assert got['shop']['dxf']['sha256'] == sha256_file(got['shop']['dxf']['path'])
    assert got['shop']['print_3mf'] == {'why': 'no'}
    assert _read(tmp_path, dict(part, has_children=True), shop)['shop'] == {}      # an assembly has none


# ---- Fusion's side ----

class Items(object):
    def __init__(self, *items):
        self.items, self.count = items, len(items)

    def item(self, i):
        return self.items[i]


def _p(x, y, z):
    return NS(x=x, y=y, z=z)


def _flat(area, origin, normal):
    return NS(area=area, geometry=NS(objectType='adsk::core::Plane', origin=_p(*origin), normal=_p(*normal)))


def _plate(volume=10.0, bottom=100.0, sheet=False):
    top = _flat(100.0, (0, 0, 0.1), (0, 0, 1))
    faces = [_flat(1.0, (0, 0, 0), (1, 0, 0)), top, _flat(bottom, (5, 5, 0), (0, 0, -1)),
             NS(area=3.0, geometry=NS(objectType='adsk::core::Cylinder'))]
    return NS(faces=Items(*faces), volume=volume, isSolid=True, isLightBulbOn=True, isVisible=True, isSheetMetal=sheet), top


@pytest.mark.parametrize('high, low, normal, picks_high', [
    ((0, 0, 0.3), (5, 5, 0), (0, 0, 1), True), ((0, 0.3, 0), (5, 0, 5), (0, 1, 0), False),
    ((0.3, 0, 0), (0, 5, 5), (1, 0, 0), True)])
def test_a_plate_is_always_seen_from_the_same_side(high, low, normal, picks_high):
    a, b = _flat(100.0, high, normal), _flat(100.0, low, tuple(-n for n in normal))
    for faces in ((a, b), (b, a)):
        assert shop_export.plate_face(NS(faces=Items(*faces), volume=30.0)) is (a if picks_high else b)


def test_only_a_plate_cut_square_through_has_an_outline():
    body, top = _plate()
    assert shop_export.plate_face(body) is top
    assert shop_export.plate_face(_plate(volume=9.9)[0]) is None          # a pocket took metal away
    assert shop_export.plate_face(_plate(bottom=99.0)[0]) is None         # a countersink or a chamfer


class Manager(object):
    def __init__(self):
        self.asked = []

    def _options(self, kind, path, what):
        self.asked.append((kind, what))
        return NS(path=path)

    def createDXFFlatPatternExportOptions(self, path, flat):
        return self._options('flat', path, flat)

    def createDXFSketchExportOptions(self, path, sketch):
        return self._options('sketch', path, sketch)

    def createC3MFExportOptions(self, what, path):
        return self._options('3mf', path, what)

    def execute(self, options):
        with open(options.path, 'w') as f:
            f.write('x')
        return True


class Sketches(Items):
    def __init__(self, temporary, own):
        Items.__init__(self, *own)
        self.addWithoutEdges = lambda face: temporary


def _design(body, flat=None, more=(), sketches=()):
    sketch = NS(project2=lambda faces, linked: None)
    root = NS(bRepBodies=Items(body, *more), flatPattern=flat, sketches=Sketches(sketch, sketches))
    return NS(rootComponent=root, exportManager=Manager())


@pytest.fixture
def _adsk(monkeypatch):
    import sys
    core = NS(CommandEventHandler=object, CommandCreatedEventHandler=object)
    fusion = NS(MeshRefinementSettings=NS(MeshRefinementHigh=0),
                FeatureHealthStates=NS(WarningFeatureHealthState=1, ErrorFeatureHealthState=2))
    for name, module in (('adsk', NS(core=core, fusion=fusion)), ('adsk.core', core), ('adsk.fusion', fusion)):
        monkeypatch.setitem(sys.modules, name, module)


def test_sheet_metal_takes_fusions_flat_pattern(_adsk, tmp_path):
    design = _design(_plate(volume=9.0, sheet=True)[0], flat='FLAT')
    got = shop_export.export_shop(design, str(tmp_path), 'PRT-0001')
    assert got['dxf'] == {'path': str(tmp_path / 'PRT-0001.dxf'), 'from': "Fusion's flat pattern"}
    assert design.exportManager.asked[0] == ('flat', 'FLAT')


def test_a_plate_takes_the_outline_of_its_face(_adsk, tmp_path):
    design = _design(_plate()[0])
    assert 'path' in shop_export.export_shop(design, str(tmp_path), 'a')['dxf']
    design.exportManager.execute = lambda options: False
    assert 'could not write it' in shop_export.export_shop(design, str(tmp_path), 'b')['dxf']['why']


class Event(list):
    add = list.append

    def fire(self, args=None):
        for handler in self:
            handler.notify(args)


class Ui(object):
    """Fusion's commands: execute() only asks for one, and run() is Fusion getting to it."""

    def __init__(self, starts=True):
        self.starts, self.definition, self.commandDefinitions = starts, None, self

    def itemById(self, _id):
        return self.definition

    def addButtonDefinition(self, *_names):
        self.definition = NS(commandCreated=Event(), execute=lambda: self.starts, deleteMe=lambda: None)
        return self.definition

    def run(self, closed_early=False):
        command, args = NS(execute=Event(), destroy=Event()), NS(executeFailed=False, executeFailedMessage='x')
        self.definition.commandCreated.fire(NS(command=command))
        if not closed_early:
            command.execute.fire(args)
        command.destroy.fire()
        return args


def test_what_a_shop_file_needs_is_dropped_by_fusion_itself(_adsk):
    """Seen in work Fusion 2026-12-25: a click on SR Drawing marked a just saved plate as changed. Only a command that says it
    failed takes that mark back too."""
    ui, seen = Ui(), []
    shop_export.dropped(ui, lambda: seen.append('work') or 'files', lambda made: seen.append(made))
    assert seen == []                                       # Fusion runs it later, never inside SR Drawing's own step
    args = ui.run()
    assert seen == ['work', 'files'] and args.executeFailed and args.executeFailedMessage == ''
    for ui, early in ((Ui(), True), (Ui(starts=False), None)):
        del seen[:]
        shop_export.dropped(ui, lambda: seen.append('work'), lambda made: seen.append(made))
        if early:
            ui.run(closed_early=True)
        assert seen == [None]                               # the read goes on all the same


def test_a_part_with_no_such_file_says_why(_adsk, tmp_path):
    def why(design):
        return shop_export.export_shop(design, str(tmp_path), 'a')['dxf']['why']
    assert 'Create Flat Pattern' in why(_design(_plate(volume=9.0, sheet=True)[0]))
    assert 'not a plate cut square through' in why(_design(_plate(volume=9.0)[0]))
    assert '2 solid bodies' in why(_design(_plate()[0], more=(_plate()[0],)))


def test_the_engineers_own_cut_file_sketch_goes_first(_adsk, tmp_path):
    own = NS(name='cut file', healthState=0)
    pocket = _plate(volume=9.0)[0]
    design = _design(pocket, sketches=(NS(name='Sketch1', healthState=0), own))
    got = shop_export.export_shop(design, str(tmp_path), 'a')['dxf']
    assert got['from'] == 'the sketch "Cut file" in the model' and design.exportManager.asked[0] == ('sketch', own)
    assert 'name the sketch "Cut file"' in shop_export.export_shop(_design(pocket), str(tmp_path), 'b')['dxf']['why']
    lost = _design(pocket, sketches=(NS(name='Cut file', healthState=1),))
    assert 'lost its link' in shop_export.export_shop(lost, str(tmp_path), 'c')['dxf']['why']
    assert '2 sketches' in shop_export.export_shop(_design(pocket, sketches=(own, own)), str(tmp_path), 'd')['dxf']['why']


def test_a_print_file_never_holds_hidden_bodies(_adsk, tmp_path):
    hidden = _plate()[0]
    hidden.isLightBulbOn = False
    one = _design(_plate()[0], more=(hidden,))
    assert 'path' in shop_export.export_shop(one, str(tmp_path), 'a')['print_3mf']
    assert one.exportManager.asked[-1] == ('3mf', one.rootComponent.bRepBodies.item(0))
    two = _design(_plate()[0], more=(_plate()[0], hidden))
    assert 'hidden bodies' in shop_export.export_shop(two, str(tmp_path), 'b')['print_3mf']['why']


# ---- the editor ----

def _session(monkeypatch, work, note='', **props):
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    monkeypatch.setattr(flow, 'handover_record', lambda w: {'kind': 'PRT'})
    monkeypatch.setattr(Session, '_process', lambda self: {'text': note, 'suggested': ''})
    doc = build_sample()
    doc.setdefault('properties', {}).update(props)
    return Session(doc, work=work)


def test_the_window_names_the_file_or_says_what_is_missing(monkeypatch, tmp_path):
    ses = _session(monkeypatch, _work(tmp_path), 'LASER CUT')
    shop = ses._shop_panel(ses._process())
    assert (shop['answer'], shop['file'], shop['from'], shop['problem']) == ('attached', 'PRT-0001.dxf', 'the model', '')
    assert [label for _k, label in shop['choices']] == ['Made with this save', 'Not needed']
    ses.command('set_shop_files', {'answer': 'none'})
    assert ses._shop_panel(ses._process())['answer'] == 'none' and ses.doc['properties']['shop_files'] == 'none'
    milled = _session(monkeypatch, _work(tmp_path, dxf='not a plate'), 'CNC MILLED')
    assert milled._shop_panel(milled._process())['choices'] == []


def test_a_bent_part_that_is_also_milled_keeps_its_flat_pattern(monkeypatch, tmp_path):
    """Its note says only what else is done to it (ADR-314), so it never decides the file."""
    for note in ('', 'CNC MILLED'):
        shop = _session(monkeypatch, _work(tmp_path), note, sheet_metal=True)._shop()
        assert (shop['answer'], shop['role'], shop['skipped']) == ('attached', 'dxf', '')


def test_a_suggested_process_is_no_answer_yet(monkeypatch, tmp_path):
    from drawing_editor.session import Session
    ses = _session(monkeypatch, _work(tmp_path))
    monkeypatch.setattr(Session, '_process', lambda self: {'text': '', 'suggested': 'PROCESS: LASER CUT'})
    shop = ses._shop_panel(ses._process())
    assert shop['answer'] == 'none' and 'process note is empty' in shop['skipped'] and shop['choices']


def test_the_page_has_no_way_to_attach_a_file():
    import drawing_editor
    here = os.path.join(os.path.dirname(drawing_editor.__file__), 'static')
    text = ''.join(open(os.path.join(here, n), encoding='utf-8').read() for n in ('index.html', 'editor.js'))
    assert 'id="vault-shop-choices"' in text and "run('set_shop_files'" in text
    for gone in ('vault-add-file', 'vault-attach', 'Coming later', 'Add file'):
        assert gone not in text, gone


@pytest.mark.parametrize('note, sent_role', [('LASER CUT', 'dxf'), ('MJF', 'print_3mf'), ('CNC MILLED', None)])
def test_save_to_vault_sends_the_file_of_this_read(monkeypatch, tmp_path, note, sent_role):
    from drawing_editor import exports
    ses = _session(monkeypatch, _work(tmp_path), note)
    ses.path = str(tmp_path / 'p.srdrawing')
    sent = {}
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path: {'path': path})
    monkeypatch.setattr(flow, 'save_to_vault', lambda *a, **k: sent.update(wanted=a[2], files=a[3], answer=k['shop_files']) or
                        {'folder': 'f', 'message': 'ok', 'upload': None})
    monkeypatch.setattr(type(ses), '_vault', lambda self, a: None)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf', 'dxf']})        # the page cannot ask for one either
    assert sent['answer'] == ('attached' if sent_role else 'none')
    assert list(sent['files']) == ([sent_role] if sent_role else [])
    assert sorted(sent['wanted']) == sorted(['drawing_pdf', 'drawing_source'] + ([sent_role] if sent_role else []))
