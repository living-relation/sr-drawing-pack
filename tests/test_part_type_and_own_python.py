"""ADR-092. G9a: a Part type list in Save to vault sets the default output ticks, and the drawing
file keeps the pick. G8a: SR Drawing sets up its own Python with OCP per Windows user the first time it is needed;
SRDRAWING_PYTHON is an optional override; while neither is there the AP242 copy is left out and the reason given."""
import json
import os
import zipfile

import pytest

import runtime_python as rt
from fake_vault import FakeVault  # noqa: E402


# ---- G9a: the Part type (sparkCAD's list since ADR-109) ----

@pytest.fixture(autouse=True)
def _own_settings(monkeypatch, tmp_path):
    """Each test gets its own settings folder, so no cached sparkCAD list leaks in."""
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))


def test_part_type_list_and_defaults():
    from srdp_lifecycle import package
    assert [t['key'] for t in package.SEED_PART_TYPES] == ['assembly', 'laser', 'plasma', 'router', 'tube_laser',
                                                           'print_mjf', 'print_fff', 'cable', 'other']
    assert [t['key'] for t in package.part_types_for('PRT')] == ['laser', 'plasma', 'router', 'tube_laser',
                                                                  'print_mjf', 'print_fff', 'other']
    assert [t['key'] for t in package.part_types_for('ASY')] == ['assembly', 'other']
    assert package.default_part_type('ASY') == 'assembly' and package.default_part_type('SUB') == 'assembly'
    assert package.default_part_type('CBL') == 'cable' and package.default_part_type('PRT') == 'other'
    assert package.default_outputs('cable') == ['drawing_pdf']
    with pytest.raises(ValueError, match='Plasma cut'):
        package.check_part_type('sheet metal', 'PRT')
    with pytest.raises(ValueError, match='part type must be one of'):
        package.check_part_type('laser', 'ASY')


def test_ticks_follow_the_required_files_of_the_type():
    from srdp_lifecycle import package
    assert package.default_outputs('laser') == ['drawing_pdf']        # no engine DXF (ADR-127)
    assert package.default_outputs('router') == ['drawing_pdf', 'nc']
    assert package.default_outputs('print_fff') == ['drawing_pdf', 'gcode']
    assert package.default_outputs('print_mjf') == ['drawing_pdf']
    assert package.default_outputs('assembly') == ['drawing_pdf', 'parts_list']


def test_a_type_added_in_sparkcad_works_from_its_required_files():
    from srdp_lifecycle import package
    live = [{'key': 'waterjet', 'label': 'Waterjet', 'kinds': ['PRT'], 'active': True,
             'files': [{'label': 'STEP', 'ext': ['step']}, {'label': 'DXF', 'ext': ['dxf']}]},
            {'key': 'old', 'label': 'Retired', 'kinds': [], 'active': False, 'files': []},
            {'key': 'other', 'label': 'Other part', 'kinds': [], 'active': True, 'files': []}]
    assert [t['key'] for t in package.part_types_for('PRT', live)] == ['waterjet', 'other']
    assert package.default_part_type('PRT', live) == 'waterjet'
    assert package.default_outputs('waterjet', live) == ['drawing_pdf']
    assert package.find_part_type('old', live) is None


def test_an_older_drawing_pick_reads_as_sparkcad_key():
    from srdp_lifecycle import package
    assert [package.find_part_type(k)['key'] for k in ('plate', 'plasma', 'laser', 'router', 'machined', 'printed')] \
        == ['laser', 'plasma', 'laser', 'router', 'other', 'print_fff']
    no_plasma = [t for t in package.SEED_PART_TYPES if t['key'] != 'plasma']
    assert package.find_part_type('plasma', no_plasma)['key'] == 'laser'


def _session(monkeypatch, kind='PRT', doc=None):
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    from srdp_lifecycle import flow
    monkeypatch.setattr(flow, 'handover_record', lambda work: {'kind': kind})
    return Session(doc or build_sample(), work={'folder': 'unused'})


def test_picking_a_part_type_sets_the_ticks_and_undoes(monkeypatch):
    ses = _session(monkeypatch)
    v = ses.scene()['vault']
    assert v['part_type'] == 'other' and v['ticked'] == ['drawing_pdf']
    assert v['part_types'][0] == ['laser', 'Laser cut (CO2, fiber)']
    assert 'assembly' not in [k for k, _l in v['part_types']]
    ses.command('set_part_type', {'part_type': 'laser'})
    scene = ses.scene()
    assert scene['vault']['part_type'] == 'laser' and scene['vault']['ticked'] == ['drawing_pdf']
    assert ses.dirty
    assert ses.doc['properties']['part_type'] == 'laser'
    ses.command('set_part_type', {'part_type': 'print_fff'})
    assert ses.scene()['vault']['ticked'] == ['drawing_pdf', 'gcode']
    ses.command('undo')
    assert ses.scene()['vault']['part_type'] == 'laser'
    ses.command('undo')
    assert ses.scene()['vault']['part_type'] == 'other' and 'part_type' not in ses.doc['properties']


def test_a_bad_part_type_changes_nothing(monkeypatch):
    ses = _session(monkeypatch)
    with pytest.raises(ValueError, match='part type must be one of'):
        ses.command('set_part_type', {'part_type': 'wood'})
    assert not ses.can_undo() and 'part_type' not in ses.doc['properties']


def test_the_kind_gives_the_part_type_until_one_is_picked(monkeypatch):
    assert _session(monkeypatch, kind='CBL').scene()['vault']['part_type'] == 'cable'
    assert _session(monkeypatch, kind='ASY').scene()['vault']['ticked'] == ['drawing_pdf', 'parts_list']


def test_the_drawing_file_keeps_the_pick(monkeypatch, tmp_path):
    from drawing_editor import docio
    ses = _session(monkeypatch)
    ses.command('set_part_type', {'part_type': 'router'})
    path = ses.command('save', {'path': str(tmp_path / 'DRAFT-PLATE.srdrawing')})['path']
    with open(path, encoding='utf-8') as f:
        assert json.load(f)['document']['properties']['part_type'] == 'router'
    opened = docio.open_file(path)
    again = _session(monkeypatch, doc=opened['document'])
    assert again.scene()['vault']['part_type'] == 'router'


def test_an_older_drawing_keeps_its_pick_as_sparkcad_type(monkeypatch):
    from sheet2d.sample import build_sample
    doc = build_sample()
    doc.setdefault('properties', {})['part_type'] = 'plate'
    assert _session(monkeypatch, doc=doc).scene()['vault']['part_type'] == 'laser'


def test_the_list_comes_from_sparkcad_once_signed_in_and_is_kept_offline(monkeypatch, tmp_path):
    from srdp_lifecycle import vault_client
    live = [{'key': 'waterjet', 'label': 'Waterjet', 'kinds': ['PRT'], 'active': True,
             'files': [{'label': 'DXF', 'ext': ['dxf']}]},
            {'key': 'other', 'label': 'Other part', 'kinds': [], 'active': True, 'files': []}]

    class Live(FakeVault):
        def part_types(self):
            return live
    ses = _session(monkeypatch)
    monkeypatch.setattr('sr_fusion_common.settings.load', lambda name, defaults, folder=None: dict(defaults))
    monkeypatch.setattr(vault_client, 'from_settings', lambda cfg, folder=None: Live(str(tmp_path / 'v')))
    ses._vault({})
    assert ses.scene()['vault']['part_types'] == [['waterjet', 'Waterjet'], ['other', 'Other part']]
    later = _session(monkeypatch)            # a new editor, offline: the kept list
    assert later.scene()['vault']['part_types'][0] == ['waterjet', 'Waterjet']
    assert later.scene()['vault']['part_type'] == 'waterjet'


def test_save_to_vault_sends_the_picked_part_type_and_never_makes_a_dxf(monkeypatch, tmp_path):
    from drawing_editor import exports
    from srdp_lifecycle import flow
    ses = _session(monkeypatch)
    ses.path = str(tmp_path / 'p.srdrawing')
    sent = []
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path: {'path': path})
    monkeypatch.setattr(flow, 'save_to_vault',
                        lambda *a, **k: sent.append((k.get('part_type'), sorted(a[1]))) or
                        {'folder': 'f', 'message': 'ok', 'upload': None})
    monkeypatch.setattr(type(ses), '_vault', lambda self, a: None)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    ses.command('set_part_type', {'part_type': 'router'})
    ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert [t for t, _f in sent] == ['other', 'router']
    assert all(not any('dxf' in role for role in roles) for _t, roles in sent)


def test_an_assembly_sends_its_parts_list_made_from_the_drawing_bom(monkeypatch, tmp_path):
    """Assemblies tick Parts list by default; Save to vault refused 'parts_list: no file' because nothing made it
    (12-14 and 12-17 walk-throughs). The editor now writes the drawing's own BOM rows as a CSV."""
    import csv
    from drawing_editor import exports
    from srdp_lifecycle import flow
    ses = _session(monkeypatch, kind='ASY')
    assert ses.doc.get('bom'), 'the sample drawing has a BOM'
    ses.path = str(tmp_path / 'ASY-0001.srdrawing')
    sent = {}
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path: {'path': path})
    monkeypatch.setattr(flow, 'save_to_vault',
                        lambda *a, **k: sent.update(files=dict(a[1]), wanted=list(a[2])) or
                        {'folder': 'f', 'message': 'ok', 'upload': None})
    monkeypatch.setattr(type(ses), '_vault', lambda self, a: None)
    ses.command('save_to_vault', {'wanted': ses.scene()['vault']['ticked']})
    assert 'parts_list' in sent['wanted']
    path = sent['files']['parts_list']
    assert path.endswith('ASY-0001.parts-list.csv')
    rows = list(csv.reader(open(path, encoding='utf-8-sig')))
    assert rows[0] == ['ITEM', 'QTY', 'PART NUMBER', 'DESCRIPTION', 'MFR P/N', 'MATERIAL / FINISH']
    assert len(rows) == 1 + len(ses.doc['bom'])
    assert rows[1][2] == (ses.doc['bom'][0].get('pn') or '')


def test_no_bom_no_parts_list(tmp_path):
    from drawing_editor import exports
    with pytest.raises(ValueError, match='no BOM'):
        exports.write_parts_list({'bom': []}, str(tmp_path / 'x.csv'))


def test_the_vault_pdf_and_its_stamp_map_have_no_draft_mark_but_the_drawing_keeps_its_draft(monkeypatch, tmp_path):
    """ADR-139 (W7a, Daniel 2026-12-14): the PDF sent to the vault has no DRAFT band or watermark; local exports and
    the .srdrawing keep the draft number."""
    from drawing_editor import exports
    from sheet2d import stampmap
    from sheet2d.model import DrawingDocument
    from srdp_lifecycle import flow
    ses = _session(monkeypatch)
    ses.path = str(tmp_path / 'p.srdrawing')
    ses.doc['draft'] = 1
    seen = {'pdf': []}
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path: seen['pdf'].append(doc.get('draft')) or {'path': path})
    monkeypatch.setattr(flow, 'save_to_vault',
                        lambda *a, **k: seen.update(map=k.get('stamp_map')) or
                        {'folder': 'f', 'message': 'ok', 'upload': None})
    monkeypatch.setattr(type(ses), '_vault', lambda self, a: None)
    ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
    assert seen['pdf'] == [None]
    clean = DrawingDocument.from_dict(dict(ses.doc, draft=None))
    assert seen['map'] == stampmap.stamp_map(clean)
    assert ses.doc['draft'] == 1                      # the drawing itself still says draft
    # a plain Export PDF keeps the mark
    got = []
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path: got.append(doc.get('draft')) or {'path': path})
    ses.command('export_pdf', {'path': str(tmp_path / 'x.pdf')})
    assert got == [1]


def test_the_editor_export_pdf_is_always_a_draft_check_print_even_with_no_draft_number(monkeypatch, tmp_path):
    """Z1b (Daniel 2026-12-14): the editor's Export PDF is for check prints of work in progress, so it always carries
    the DRAFT mark; the document itself is not changed."""
    from drawing_editor import exports
    ses = _session(monkeypatch)
    ses.doc['draft'] = None
    got = []
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path: got.append(doc.get('draft')) or {'path': path})
    ses.command('export_pdf', {'path': str(tmp_path / 'x.pdf')})
    assert got == [1]
    assert ses.doc['draft'] is None


def test_the_editor_page_has_the_part_type_list():
    here = os.path.join(os.path.dirname(rt.__file__), 'drawing_editor', 'static')
    html = open(os.path.join(here, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(here, 'editor.js'), encoding='utf-8').read()
    assert 'id="vault-part-type"' in html and "run('set_part_type'" in js


# ---- G8a: SR Drawing's own Python ----

def _ready(base, python, spec=None):
    os.makedirs(base, exist_ok=True)
    with open(os.path.join(base, 'ready.json'), 'w', encoding='utf-8') as f:
        json.dump({'python': python, 'spec': spec or rt.spec_id()}, f)


def test_the_per_user_folder_is_under_localappdata():
    assert rt.home({'LOCALAPPDATA': os.path.join('L', 'AppData')}) == os.path.join('L', 'AppData', 'SRDrawing',
                                                                                   'python')
    assert rt.home({}) is None


def test_ready_only_for_todays_pins_and_an_existing_python(tmp_path):
    base = str(tmp_path / 'py')
    py = str(tmp_path / 'python.exe')
    assert rt.ready_python(base) is None                                   # never set up
    _ready(base, py)
    assert rt.ready_python(base, isfile=lambda p: False) is None           # the file is gone
    assert rt.ready_python(base, isfile=lambda p: p == py) == py
    _ready(base, py, spec='older')
    assert rt.ready_python(base, isfile=lambda p: True) is None            # a pin changed: set up again
    with open(os.path.join(base, 'ready.json'), 'w') as f:
        f.write('{not json')
    assert rt.ready_python(base, isfile=lambda p: True) is None


def test_the_pins_are_exact():
    assert len(rt.UV_SHA256) == 64 and rt.PYTHON_VERSION.count('.') == 2
    text = open(rt.REQUIREMENTS, encoding='utf-8').read()
    pins = {ln.split('==')[0]: ln.split('==')[1].split()[0] for ln in text.splitlines() if '==' in ln}
    assert {'cadquery-ocp', 'vtk', 'numpy'} <= set(pins)
    assert text.count('--hash=sha256:') >= len(pins)


def test_find_python_override_then_own_python_then_fusions(tmp_path):
    from sheet_job import PYTHON_ENV, find_python, needs_setup
    local = str(tmp_path / 'local')
    base = os.path.join(local, 'SRDrawing', 'python')
    own = str(tmp_path / 'own' / 'python.exe')
    mine = str(tmp_path / 'my' / 'python.exe')
    fusion = str(tmp_path / 'Fusion360.exe')
    bundled = str(tmp_path / 'Python' / 'python.exe')
    files = {own, mine, bundled}
    kw = dict(executable=fusion, isfile=lambda p: p in files, which=lambda n: None)
    env = {'LOCALAPPDATA': local}
    assert find_python(env=env, **kw) == bundled and needs_setup(env, isfile=lambda p: p in files)
    _ready(base, own)
    assert find_python(env=env, **kw) == own and not needs_setup(env, isfile=lambda p: p in files)
    assert find_python(env=dict(env, **{PYTHON_ENV: mine}), **kw) == mine
    assert find_python(env=dict(env, **{PYTHON_ENV: str(tmp_path / 'gone.exe')}), **kw) == own
    assert PYTHON_ENV == 'SRDRAWING_PYTHON' == rt.PYTHON_ENV


def test_the_first_sheet_build_sets_up_the_python_then_builds(tmp_path, monkeypatch):
    import sheet_job
    monkeypatch.setattr(sheet_job, 'base_python', lambda: 'base-python')
    env = {'LOCALAPPDATA': str(tmp_path)}
    argv = sheet_job.background_command('WORK', env=env)
    assert argv[:3] == ['base-python', os.path.abspath(rt.__file__), 'setup']
    assert argv[3] == '--then' and argv[4].endswith('generate_sheet.py') and argv[5] == 'WORK'
    own = str(tmp_path / 'own.exe')
    open(own, 'w').close()
    _ready(rt.home(env), own)
    assert sheet_job.background_command('WORK', env=env)[0] == own
    assert 'setting up its own Python' in sheet_job.FIRST_USE


class _Done(object):
    def __init__(self, code=0, out=b''):
        self.returncode, self.stdout = code, out


def _fake_uv(tmp_path):
    exe = str(tmp_path / 'uv.exe')
    open(exe, 'w').close()
    return exe


def test_setup_makes_the_environment_and_writes_ready_last(tmp_path, monkeypatch):
    base = str(tmp_path / 'py')
    monkeypatch.setattr(rt, 'find_uv', lambda b, d, w: 'uv.exe')
    calls = []

    def run(argv, env=None, **kw):
        assert not os.path.exists(os.path.join(base, 'ready.json'))
        calls.append((argv, env))
        return _Done()
    python = rt.setup(base, run=run)
    assert python == rt.env_python(rt.env_dir(base))
    venv, pip, check = [c[0] for c in calls]
    assert venv[:5] == ['uv.exe', 'venv', '--clear', '--python', rt.PYTHON_VERSION]
    assert pip[:5] == ['uv.exe', 'pip', 'install', '--python', python] and '--require-hashes' in pip
    assert pip[-2:] == ['-r', rt.REQUIREMENTS] and check == [python, '-c', rt.IMPORT_CHECK]
    env = calls[0][1]
    assert env['UV_PYTHON_INSTALL_DIR'] == os.path.join(base, 'cpython')
    assert env['UV_PYTHON_PREFERENCE'] == 'only-managed'
    assert rt.ready_python(base, isfile=lambda p: p == python) == python
    assert not os.path.exists(os.path.join(base, 'setup.lock'))


def test_a_failed_setup_says_why_and_is_not_ready(tmp_path, monkeypatch):
    base = str(tmp_path / 'py')
    monkeypatch.setattr(rt, 'find_uv', lambda b, d, w: 'uv.exe')

    def run(argv, env=None, **kw):
        return _Done(1, b'ModuleNotFoundError: No module named OCP\n') if argv[1] == '-c' else _Done()
    with pytest.raises(rt.SetupError, match='import check failed: ModuleNotFoundError'):
        rt.setup(base, run=run)
    assert rt.ready_python(base, isfile=lambda p: True) is None
    st, reason = rt.state(base)
    assert st == rt.FAILED and 'OCP' in reason
    assert 'could not set up' in rt.status_message(base) and 'setup.log' in rt.status_message(base)
    assert not os.path.exists(os.path.join(base, 'setup.lock'))


def test_setting_up_is_shown_while_another_setup_runs(tmp_path):
    base = str(tmp_path / 'py')
    os.makedirs(base)
    open(os.path.join(base, 'setup.lock'), 'w').close()
    assert rt.state(base)[0] == rt.SETTING_UP and 'setting up' in rt.status_message(base)
    started = []
    assert rt.start_setup('base-python', base, popen=started.append) is None and started == []   # not twice
    os.utime(os.path.join(base, 'setup.lock'), (1, 1))
    assert rt.state(base)[0] == rt.NOT_SET_UP                               # a stale lock is not a setup
    rt.start_setup('base-python', base, popen=started.append)
    assert started == [['base-python', os.path.abspath(rt.__file__), 'setup']]


@pytest.mark.skipif(os.name != 'nt', reason='the pinned uv download is the Windows one')
def test_uv_is_downloaded_once_and_checked(tmp_path, monkeypatch):
    base = str(tmp_path / 'py')
    os.makedirs(base)
    good = tmp_path / 'good.zip'
    with zipfile.ZipFile(str(good), 'w') as z:
        z.writestr('uv.exe', b'MZ uv')
    monkeypatch.setattr(rt, 'UV_SHA256', rt._sha256(str(good)))
    got = []

    def download(url, dest):
        got.append(url)
        with open(str(good), 'rb') as src, open(dest, 'wb') as out:
            out.write(src.read())
    exe = rt.find_uv(base, download, which=lambda n: None)
    assert open(exe, 'rb').read() == b'MZ uv' and got == [rt.UV_URL]
    assert rt.find_uv(base, lambda u, d: pytest.fail('downloaded twice'), which=lambda n: None) == exe


@pytest.mark.skipif(os.name != 'nt', reason='the pinned uv download is the Windows one')
def test_a_uv_download_that_does_not_match_is_not_used(tmp_path):
    base = str(tmp_path / 'py')
    os.makedirs(base)

    def download(url, dest):
        with zipfile.ZipFile(dest, 'w') as z:
            z.writestr('uv.exe', b'not the real one')
    with pytest.raises(rt.SetupError, match='sha256'):
        rt.find_uv(base, download, which=lambda n: None)
    assert not os.path.exists(os.path.join(base, 'uv-%s' % rt.UV_VERSION, 'uv.exe'))
    assert rt.find_uv(base, download, which=lambda n: 'C:/tools/uv.exe') == 'C:/tools/uv.exe'


def test_setup_then_runs_the_script_even_when_the_setup_failed(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(rt, 'setup', lambda **kw: 'own-python')
    assert rt.main(['x', 'setup', '--then', 'gen.py', 'WORK'], popen=started.append) == 0
    assert started == [['own-python', 'gen.py', 'WORK']]

    def fail(**kw):
        raise rt.SetupError('no network')
    monkeypatch.setattr(rt, 'setup', fail)
    assert rt.main(['x', 'setup', '--then', 'gen.py', 'WORK'], popen=started.append) == 1
    assert started[-1][1:] == ['gen.py', 'WORK']
    assert rt.main(['x', 'build'], popen=started.append) == 2


# ---- the AP242 copy without OCP in this Python ----

def _step(tmp_path):
    step = tmp_path / 'ASY-0001.step'
    step.write_text("ISO-10303-21;\nHEADER;\nFILE_SCHEMA (('AUTOMOTIVE_DESIGN'));\nENDSEC;\n", encoding='ascii')
    return str(step)


def test_without_ocp_the_copy_is_made_by_the_own_python(tmp_path, monkeypatch):
    from srdp_lifecycle import stepcopy
    local = str(tmp_path / 'local')
    monkeypatch.setenv('LOCALAPPDATA', local)
    monkeypatch.delenv(rt.PYTHON_ENV, raising=False)
    own = str(tmp_path / 'own.exe')
    open(own, 'w').close()
    _ready(rt.home(), own)
    step = _step(tmp_path)
    seen = []

    def run(argv, **kw):
        seen.append(argv)
        open(stepcopy.ap242_path(step), 'w').close()
        return _Done(0, b'done\n')
    assert stepcopy.ensure_ap242(step, run=run, has_ocp=lambda: False) == stepcopy.ap242_path(step)
    assert seen[0][0] == own and seen[0][1].endswith('stepcopy.py') and seen[0][2] == step


def test_without_any_ocp_python_the_setup_starts_and_the_reason_is_given(tmp_path, monkeypatch):
    from srdp_lifecycle import flow, stepcopy
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    monkeypatch.delenv(rt.PYTHON_ENV, raising=False)
    monkeypatch.setattr(stepcopy, '_base_python', lambda: 'base-python')
    started = []
    step = _step(tmp_path)
    with pytest.raises(stepcopy.StepCopyError) as e:
        stepcopy.ensure_ap242(step, run=lambda *a, **k: pytest.fail('no Python to run'),
                              start_setup=lambda py, base: started.append((py, base)) or 'proc', has_ocp=lambda: False)
    assert started == [('base-python', rt.home())]
    assert 'own Python with OCP' in str(e.value) and 'Save to vault again' in str(e.value)
    assert 'is setting up its own Python' in str(e.value)
    assert not os.path.exists(stepcopy.ap242_path(step))
    note = []
    monkeypatch.setattr(stepcopy, 'ensure_ap242', lambda s: (_ for _ in ()).throw(e.value))
    monkeypatch.setattr(flow, 'handover_record', lambda work: {'part_number': 'ASY-0001', 'files': []})
    monkeypatch.setattr(flow.package, 'build_package', lambda root, rec, files, wanted: note.append(files) or
                        ('folder', {'files': []}))
    res = flow.save_to_vault({'step': step}, {}, ['drawing_pdf'], {}, str(tmp_path), None)
    assert 'step_ap242' not in note[0] and 'AP214 STEP only' in res['message']


def test_a_failing_own_python_is_reported(tmp_path, monkeypatch):
    from srdp_lifecycle import stepcopy
    own = str(tmp_path / 'own.exe')
    open(own, 'w').close()
    monkeypatch.setenv(rt.PYTHON_ENV, own)
    with pytest.raises(stepcopy.StepCopyError, match='could not be read'):
        stepcopy.ensure_ap242(_step(tmp_path), run=lambda *a, **k: _Done(1, b'x\nAP242 copy not written: the STEP '
                                                                              b'could not be read\n'),
                              has_ocp=lambda: False)


# ---- the sheet build without OCP: empty frames and the reason in Drawing checks ----

def test_the_sheet_build_without_ocp_says_why(tmp_path, monkeypatch):
    import generate_sheet
    from sheet2d import viewsheet
    from srdp_lifecycle import flow
    step = tmp_path / 'm.step'
    step.write_bytes(b'ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n')
    flow.write_work(str(tmp_path), {'step': str(step), 'records': []})
    (tmp_path / 'occurrences.json').write_text('{"document": "Plate", "placements": [], "bodies": []}',
                                              encoding='utf-8')
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))

    def no_ocp(*a, **k):
        raise ModuleNotFoundError("No module named 'OCP'", name='OCP')
    monkeypatch.setattr(viewsheet, 'build_step_sheet', no_ocp)
    doc = generate_sheet.build_drawing(str(tmp_path))
    views = [e for e in doc['sheets'][0]['elements'] if e.get('type') == 'view']
    assert len(views) == 4 and not any(v.get('geom') for v in views)
    flags = flow.flags(flow.load_work(str(tmp_path)))
    assert any('views are empty' in f and 'no OCP' in f and 'own Python' in f for f in flags)


def test_start_step_copy_waits_for_an_ocp_python(tmp_path, monkeypatch):
    import generate_sheet
    import sheet_job
    from srdp_lifecycle import flow
    step = tmp_path / 'm.step'
    step.write_text('x', encoding='ascii')
    flow.write_work(str(tmp_path), {'step': str(step)})
    started = []
    monkeypatch.setattr(sheet_job, 'own_python', lambda: None)
    assert generate_sheet.start_step_copy(str(tmp_path), popen=started.append) is None and started == []
    monkeypatch.setattr(sheet_job, 'own_python', lambda: 'own-python')
    generate_sheet.start_step_copy(str(tmp_path), popen=started.append)
    assert started[0][0] == 'own-python' and started[0][2] == str(step)


def test_the_add_in_tells_the_engineer_on_first_use():
    src = open(os.path.join(os.path.dirname(rt.__file__), 'SRDrawing.py'), encoding='utf-8').read()
    assert 'needs_setup()' in src and '_message(FIRST_USE)' in src

