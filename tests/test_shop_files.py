"""ADR-311 (Daniel 2026-12-24): a cut file is made by Fusion from the model in the same read as the STEP. Nobody attaches
one, and it cannot come later. ADR-335 (Daniel 2026-12-25): how the part is made decides alone, and there is no 3MF."""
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

@pytest.mark.parametrize('note, needs', [
    ('PROCESS: LASER CUT', True), ('PROCESS: PLASMA CUT', True), ('PROCESS: CNC ROUTED', True),
    ('PROCESS: LASER CUT, CNC MACHINED', True), ('PROCESS: 3D PRINTED, MJF', False), ('PROCESS: FFF, PLA', False),
    ('PROCESS: CNC MILLED', False), ('PROCESS: TUBE LASER CUT', False), ('PROCESS: SAW CUT', False), ('PROCESS: LASER ENGRAVED', False),
    ('PROCESS: CNC MILLED, WATERJET CUT', True), ('PROCESS: 3D PRINTED, MJF, CNC MILLED', False),     # several steps (ADR-314)
    ('PROCESS: SAW CUT, CNC MILLED', False), ('PROCESS: TUBE LASER CUT, CNC MILLED', False)])
def test_how_the_part_is_made_decides_alone(note, needs):
    assert shopfiles.needs_cut_file(note) is needs
    assert shopfiles.needs_cut_file(note, sheet_metal=True) is True


# ---- what Save to vault does ----

def _work(tmp_path, dxf=True):
    step, path = tmp_path / 'PRT-0001.step', tmp_path / 'PRT-0001.dxf'
    step.write_text('ISO-10303-21;')
    path.write_text('dxf')
    made = {'dxf': {'path': str(path), 'from': 'the model'} if dxf is True else {'why': dxf}}
    return {'folder': str(tmp_path), 'step': str(step), 'shop': shopfiles.note_made(made, str(step))}


def test_a_cut_part_always_sends_its_cut_file_and_a_printed_one_nothing(tmp_path):
    work = _work(tmp_path)
    cut = shopfiles.state(work, 'LASER CUT', prove=True)
    assert (cut['answer'], os.path.basename(cut['path']), cut['problem']) == ('attached', 'PRT-0001.dxf', '')
    for note in ('MJF', 'CNC MILLED', None):        # None: a weldment
        found = shopfiles.state(work, note, prove=True)
        assert (found['answer'], found['path'], found['problem']) == ('none', '', ''), note


def test_a_needed_file_that_is_not_there_stops_the_save_with_no_way_around(tmp_path):
    work = _work(tmp_path, dxf='the model has no flat pattern')
    for note, sheet in (('LASER CUT', False), ('', True)):
        stop = shopfiles.blockers(shopfiles.state(work, note, sheet))
        assert stop and 'the model has no flat pattern' in stop[0] and 'Not needed' not in stop[0]
    assert 'Rebuild' in shopfiles.blockers(shopfiles.state({'step': work['step']}, 'LASER CUT'))[0]     # an older read


def test_a_part_nobody_said_how_it_is_made_is_not_saved(tmp_path):
    assert 'how the part is made' in shopfiles.blockers(shopfiles.state(_work(tmp_path), ''))[0]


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
        return {'dxf': {'path': path, 'from': "Fusion's flat pattern"}}
    part = dict(id='r', name='PRT-0001 PLATE', part_number='PRT-0001')
    got = _read(tmp_path, part, shop)
    assert got['shop']['dxf']['step_sha256'] == sha256_file(got['step'])
    assert got['shop']['dxf']['sha256'] == sha256_file(got['shop']['dxf']['path'])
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
    core = NS()
    fusion = NS(FeatureHealthStates=NS(WarningFeatureHealthState=1, ErrorFeatureHealthState=2))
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
    assert shop == {'file': 'PRT-0001.dxf', 'from': 'the model', 'kept': False, 'problem': ''}
    gone = _session(monkeypatch, _work(tmp_path, dxf='the model has no flat pattern'), 'LASER CUT', shop_files='none')
    assert 'no flat pattern' in gone._shop_panel(gone._process())['problem']        # an older drawing's Not needed says nothing
    line = next(line for line in gone.part_checks() if 'no flat pattern' in line)       # Rebuild is in the editor, not in that window
    assert 'Save to vault window' not in line and line.endswith('Save to vault waits for it')
    milled = _session(monkeypatch, _work(tmp_path, dxf='not a plate'), 'CNC MILLED')
    assert milled._shop_panel(milled._process()) == {'file': '', 'from': '', 'kept': False, 'problem': ''}


def test_a_bent_part_that_is_also_milled_keeps_its_flat_pattern(monkeypatch, tmp_path):
    """Its note says only what else is done to it (ADR-314), so it never decides the file."""
    for note in ('', 'CNC MILLED'):
        shop = _session(monkeypatch, _work(tmp_path), note, sheet_metal=True)._shop()
        assert (shop['answer'], shop['path'][-4:], shop['problem']) == ('attached', '.dxf', '')


def test_a_suggested_process_is_no_answer_yet(monkeypatch, tmp_path):
    from drawing_editor.session import Session
    ses = _session(monkeypatch, _work(tmp_path))
    monkeypatch.setattr(Session, '_process', lambda self: {'text': '', 'suggested': 'PROCESS: LASER CUT'})
    shop = ses._shop_panel(ses._process())
    assert 'nobody said how the part is made' in shop['problem']
    ses.doc['properties']['process_confirmed'] = False
    assert sum('ow the part is made' in line for line in ses.part_checks()) == 1        # Checks asks it once


def test_the_page_has_no_way_to_attach_a_file_or_go_without_one():
    import drawing_editor
    here = os.path.join(os.path.dirname(drawing_editor.__file__), 'static')
    text = ''.join(open(os.path.join(here, n), encoding='utf-8').read() for n in ('index.html', 'editor.js'))
    assert 'id="vault-shop-note"' in text
    for gone in ('vault-shop-choices', 'set_shop_files', 'Not needed', '3MF', 'vault-add-file', 'vault-attach', 'Coming later', 'Add file'):
        assert gone not in text, gone


@pytest.mark.parametrize('note, sent_role', [('LASER CUT', 'dxf'), ('MJF', None), ('CNC MILLED', None)])
def test_save_to_vault_sends_the_file_of_this_read(monkeypatch, tmp_path, note, sent_role):
    from drawing_editor import exports
    ses = _session(monkeypatch, _work(tmp_path), note)
    ses.path = str(tmp_path / 'p.srdrawing')
    sent = {}
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path, info=None: {'path': path})
    monkeypatch.setattr(flow, 'save_to_vault', lambda *a, **k: sent.update(wanted=a[2], files=a[3], answer=k['shop_files']) or
                        {'folder': 'f', 'message': 'ok', 'upload': None})
    monkeypatch.setattr(type(ses), '_vault', lambda self, a: None)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf', 'dxf']})        # the page cannot ask for one either
    assert sent['answer'] == ('attached' if sent_role else 'none')
    assert list(sent['files']) == ([sent_role] if sent_role else [])
    assert sorted(sent['wanted']) == sorted(['drawing_pdf', 'drawing_source'] + ([sent_role] if sent_role else []))
