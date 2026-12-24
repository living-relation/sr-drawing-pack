"""The pinned engine release (ADR-103, ADR-115): the version file, the check against the IAP server's tag before
Save to vault, the hand-over record's engine_version, the JSON command line, and the one hardware NAME rule shipped
as data (ADR-115)."""
import io
import json
import os
import shutil
import subprocess

import pytest

import engine_cli
import engine_version
from fake_vault import FakeVault
from sheet2d import meshparts
from srdp_lifecycle import flow

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---- the version file and the check ----

def test_the_version_file_is_one_semver_line():
    v = engine_version.read()
    assert engine_version.VERSION_RE.match(v)
    with open(engine_version.VERSION_FILE, encoding='utf-8') as f:
        assert f.read() == v + '\n'


def test_a_bad_version_file_is_refused(tmp_path):
    bad = tmp_path / 'VERSION'
    bad.write_text('v1.2\n')
    with pytest.raises(ValueError):
        engine_version.read(str(bad))


@pytest.mark.parametrize('local,server,action', [
    ('0.1.0', None, 'skip'), ('0.1.0', '', 'skip'),
    ('0.1.0', 'v0.1.0', 'ok'),
    ('0.1.0', 'v0.2.0', 'block'), ('0.2.0', 'v0.1.0', 'block'),
    ('0.2.0-dev', 'v0.1.0', 'warn'), ('0.1.0-dev', 'v0.1.0', 'warn'),
    ('0.1.0', 'latest', 'warn'),
])
def test_check_matrix(local, server, action):
    got = engine_version.check(server, local)
    assert got['action'] == action
    if action == 'block':
        assert got['message'].startswith('SR Drawing is out of date: run pull.cmd')


class _Server(FakeVault):
    """The tests' vault, with a server engine tag."""

    def __init__(self, folder, tag):
        FakeVault.__init__(self, folder)
        self.tag = tag

    def engine_release(self):
        return self.tag


def _work(tmp_path, vault):
    import test_lifecycle_flow as tlf
    number = vault.reserve('PRT', 1, 'dan')[0]
    recs = [dict(id='r', name=number + ' BRACKET', part_number=number, description='Bracket', material='Al',
                 material_soft=False, is_root=True, has_children=False, source_override='', kind_override='')]
    pdf = tmp_path / 'drawing.pdf'
    pdf.write_text('%PDF')
    return tlf._work(tmp_path, recs), {'drawing_pdf': str(pdf)}


def test_a_release_build_older_than_the_server_does_not_save(tmp_path, monkeypatch):
    monkeypatch.setattr(engine_version, 'read', lambda path=None: '0.1.0')
    vault = _Server(str(tmp_path / 'vault'), 'v0.2.0')
    work, files = _work(tmp_path, vault)
    res = flow.save_to_vault(work, files, ['drawing_pdf'], {}, str(tmp_path / 'packages'), vault)
    assert res['upload'] is None and os.path.isdir(res['folder'])
    assert res['message'].startswith('Not saved to the vault: SR Drawing is out of date: run pull.cmd')
    assert vault._load()['uploads'] == []


def test_a_dev_build_saves_with_a_warning_and_records_its_version(tmp_path, monkeypatch):
    monkeypatch.setattr(engine_version, 'read', lambda path=None: '0.2.0-dev')
    vault = _Server(str(tmp_path / 'vault'), 'v0.1.0')
    work, files = _work(tmp_path, vault)
    res = flow.save_to_vault(work, files, ['drawing_pdf'], {}, str(tmp_path / 'packages'), vault)
    assert res['upload']['status'] == 'in work' and 'development build' in res['version_note']
    assert 'build' not in res['message']
    assert res['handover']['engine_version'] == '0.2.0-dev' and res['handover']['schema_version'] == 2


def test_a_server_with_no_tag_is_skipped(tmp_path):
    vault = _Server(str(tmp_path / 'vault'), None)
    work, files = _work(tmp_path, vault)
    res = flow.save_to_vault(work, files, ['drawing_pdf'], {}, str(tmp_path / 'packages'), vault)
    assert res['upload']['status'] == 'in work' and 'Note:' not in res['message']
    assert res['handover']['engine_version'] == engine_version.read()


# ---- the JSON command line ----

def _cli(req):
    out = io.StringIO()
    code = engine_cli.main(io.StringIO(json.dumps(req)), out)
    return code, json.loads(out.getvalue())


def test_cli_version():
    code, got = _cli({'command': 'version'})
    assert code == 0 and got['ok'] and got['version'] == engine_version.read()
    assert got['handover_schema_version'] == 2 and got['commands'][0] == 'version'


def test_cli_refuses_unknown_commands_and_bad_json():
    code, got = _cli({'command': 'format_disk'})
    assert code == 1 and not got['ok'] and 'unknown command' in got['error']
    out = io.StringIO()
    assert engine_cli.main(io.StringIO('{not json'), out) == 1
    assert 'not JSON' in json.loads(out.getvalue())['error']


def _srdrawing(path):
    from sheet2d import drawingfile
    from sheet2d.sample import build_sample
    drawingfile.write_drawing_file(str(path), build_sample())
    return str(path)


def test_cli_reexport_makes_a_vault_pdf_without_the_draft_mark_unless_asked(tmp_path):
    """ADR-139 (W7a): the vault's PDF carries no DRAFT n, NOT RELEASED mark; "draft": true still asks for one."""
    from drawing_editor import docio
    from sheet2d import drawingfile
    from sheet2d.sample import build_sample
    sample = build_sample()
    sample["draft"] = 1
    src = str(tmp_path / 'PRT-0043.srdrawing')
    drawingfile.write_drawing_file(src, sample)
    assert docio.load(src)['draft'] == 1
    code, got = _cli({'command': 'reexport', 'drawing': src, 'out_folder': str(tmp_path / 'a')})
    assert code == 0 and got['ok'] and not docio.load(got['drawing'])['draft']
    code, got = _cli({'command': 'reexport', 'drawing': src, 'out_folder': str(tmp_path / 'b'), 'draft': True})
    assert code == 0 and got['ok'] and docio.load(got['drawing'])['draft'] == 1


def test_cli_reexport_fills_the_title_and_writes_pdf_and_drawing(tmp_path):
    src = _srdrawing(tmp_path / 'PRT-0042.srdrawing')
    out = tmp_path / 'release'
    code, got = _cli({'command': 'reexport', 'drawing': src, 'out_folder': str(out),
                      'title': {'rev': 'B', 'approved': 'DG', 'approved_date': '2026-12-09'}, 'draft': False})
    assert code == 0 and got['ok'], got
    assert got['pdf'].endswith('PRT-0042.pdf') and open(got['pdf'], 'rb').read(5) == b'%PDF-'
    assert got['pages'] == 2 and 'dxf' not in got and not [n for n in os.listdir(out) if n.endswith('.dxf')]
    from drawing_editor import docio
    doc = docio.load(got['drawing'])
    assert (doc['properties']['rev'], doc['properties']['approved']) == ('B', 'DG') and not doc['draft']
    assert got['engine_version'] == engine_version.read()


def test_cli_reexport_sets_only_the_stamped_title_fields(tmp_path):
    src = _srdrawing(tmp_path / 'PRT-0042.srdrawing')
    code, got = _cli({'command': 'reexport', 'drawing': src, 'out_folder': str(tmp_path / 'o'),
                      'title': {'pn': 'PRT-9999'}})
    assert code == 1 and 'pn' in got['error']
    code, got = _cli({'command': 'reexport', 'drawing': str(tmp_path / 'none.srdrawing'), 'out_folder': 'x'})
    assert code == 1 and '.srdrawing' in got['error']


def test_cli_runs_as_a_process_with_no_fusion():
    import sys
    proc = subprocess.run([sys.executable, os.path.join(ROOT, 'SRDrawing', 'engine_cli.py')], input=json.dumps({'command': 'version'}), capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)['ok']


# ---- the one hardware NAME rule, as data (ADR-115) ----

def test_hardware_names_cases_hold_in_python():
    cases = meshparts.RULE['cases']
    for name in cases['hardware']:
        assert meshparts.is_hardware(name), name
    for name in cases['not_hardware']:
        assert not meshparts.is_hardware(name), name


def test_hardware_names_file_has_the_agreed_keys():
    rule = meshparts.RULE
    assert {'hardware_re', 'not_hardware_re', 'flags', 'underscore_is_space', 'cases'} <= set(rule)
    assert rule['flags'] == 'i' and rule['underscore_is_space'] is True
    assert '|FH|' not in rule['hardware_re'] and '(FH|' not in rule['hardware_re']     # never the bare FH code


JS = r"""
const rule = JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8'));
const hw = new RegExp(rule.hardware_re, rule.flags), not = new RegExp(rule.not_hardware_re, rule.flags);
const is = (n) => { n = rule.underscore_is_space ? n.replace(/_/g, ' ') : n; return hw.test(n) && !not.test(n); };
const bad = rule.cases.hardware.filter((n) => !is(n)).concat(rule.cases.not_hardware.filter(is));
console.log(JSON.stringify(bad));
"""


@pytest.mark.skipif(shutil.which('node') is None, reason='Node.js is not on this machine; CI runs it')
def test_hardware_names_cases_hold_in_javascript():
    proc = subprocess.run(['node', '-e', JS, meshparts.NAMES_FILE], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == []


# ---- the server lock (release/server-wheels.txt) ----

def test_server_lock_lines_are_file_sha256_url_and_keep_ocp_8_0_1_1_0():
    path = os.path.join(ROOT, 'release', 'server-wheels.txt')
    with open(path, encoding='utf-8') as f:
        rows = [ln.split() for ln in f if ln.strip()]
    assert rows and all(len(r) == 3 and len(r[1]) == 64 and r[2].startswith('https://') for r in rows)
    assert all(r[2].rsplit('/', 1)[-1].replace('%2b', '+').replace('%7e', '~') == r[0] for r in rows)
    names = [r[0] for r in rows]
    assert len(names) == len(set(names))
    wheels = [n for n in names if n.endswith('.whl')]
    assert any(n.startswith('cadquery_ocp-8.0.1.1.0-cp312-cp312-manylinux') for n in wheels)
    assert all('cp312' in n or 'py3-none-any' in n or 'py2.py3-none-any' in n for n in wheels)
    debs = [n for n in names if n.endswith('.deb')]
    assert any(n.startswith('python3.12-venv_') for n in debs) and any(n.startswith('libgl1_') for n in debs)


def test_engine_tarball_leaves_out_the_fusion_glue_and_rebuilds_byte_for_byte(tmp_path):
    import hashlib
    import sys
    import tarfile
    tool = os.path.join(ROOT, 'tools', 'release', 'build_engine.py')
    shas = []
    for n in (1, 2):
        out = subprocess.run([sys.executable, tool, '--dev', '--out', str(tmp_path / str(n))], capture_output=True,
                             text=True, check=True).stdout.strip()
        shas.append(hashlib.sha256(open(out, 'rb').read()).hexdigest())
    assert shas[0] == shas[1]
    with tarfile.open(out) as tar:
        names = tar.getnames()
    stem = 'sr-drawing-engine-v%s/' % engine_version.read()
    assert stem + 'SRDrawing/engine_cli.py' in names and stem + 'SRDrawing/sheet2d/hardware_names.json' in names
    assert not [n for n in names if n.endswith(('SRDrawing.py', 'fusion_read.py', 'fusion.py', 'runtime_python.py', 'window_engine.py',
                                                          'main.js'))]


def test_cli_reexport_refuses_a_dxf_request(tmp_path):
    """ADR-127: the engine writes no DXF; a worker still asking for one is told so, never silently skipped."""
    src = _srdrawing(tmp_path / 'PRT-0042.srdrawing')
    code, got = _cli({'command': 'reexport', 'drawing': src, 'out_folder': str(tmp_path / 'o'), 'dxf': 'sheet'})
    assert code == 1 and 'DXF' in got['error'] and not (tmp_path / 'o').exists()
    code, got = _cli({'command': 'reexport', 'drawing': src, 'out_folder': str(tmp_path / 'o'), 'dxf': None})
    assert code == 0 and got['ok']


# ---- the explode planner copy a server compares with sparkCAD's files (ADR-242) ----

@pytest.fixture
def planner(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(os.path.join(ROOT, 'tools', 'release'))
    import check_planner
    monkeypatch.setattr(check_planner, 'RECORD', str(tmp_path / 'planner-check.json'))
    return check_planner


def _platform(planner, folder, monkeypatch, line_end=b'\n'):
    """A stand-in IAP checkout and a planner copy built from it."""
    data = folder / 'iap' / planner.DATA
    data.mkdir(parents=True)
    for name in planner.FILES:
        (data / name).write_bytes(b'// ' + name.encode() + line_end)
    copy = folder / 'explode-planner.js'
    copy.write_text('// one\n// two\n// three\n' + ''.join(
        '//   %s  %s\n' % (s, n) for n, s in planner.platform_sums(str(folder / 'iap')).items()))
    monkeypatch.setattr(planner, 'COPY', str(copy))
    monkeypatch.setattr(planner, 'copy_sums', lambda path=str(copy), real=planner.copy_sums: real(path))
    for args in (['init', '-q'], ['-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.hooksPath=/dev/null',
                                  'commit', '-q', '--allow-empty', '-m', 'x']):
        subprocess.run(['git', '-C', str(folder / 'iap')] + args, check=True)
    return folder / 'iap', copy


def test_the_shipped_planner_copy_names_every_file_the_server_checks(planner):
    assert set(planner.copy_sums()) == set(planner.FILES)


def test_a_matching_planner_writes_the_record_for_this_version(planner, tmp_path, monkeypatch):
    iap, copy = _platform(planner, tmp_path, monkeypatch)
    planner.main(str(iap))
    version = engine_version.read()
    assert planner.record_problem(version, planner.RECORD, str(copy)) is None
    assert 'not 9.9.9' in planner.record_problem('9.9.9', planner.RECORD, str(copy))
    copy.write_text(copy.read_text().replace('explode-plan.ts', 'other.ts'))
    assert 'explode-plan.ts' in planner.record_problem(version, planner.RECORD, str(copy))


def test_a_changed_sparkcad_file_is_named_and_writes_no_record(planner, tmp_path, monkeypatch):
    iap, _copy = _platform(planner, tmp_path, monkeypatch)
    (iap / planner.DATA / 'cad-model.ts').write_text('changed')
    with pytest.raises(SystemExit, match='cad-model.ts'):
        planner.main(str(iap))
    assert not os.path.exists(planner.RECORD)


def test_a_sum_line_the_server_would_not_match_does_not_count(planner, tmp_path):
    copy = tmp_path / 'c.js'
    copy.write_text('//   %s *cad-model.ts\n' % ('a' * 64))      # Git Bash's sha256sum without -t
    assert planner.copy_sums(str(copy)) == {}


def test_no_release_is_built_without_a_planner_check(planner, tmp_path, monkeypatch):
    import build_engine
    monkeypatch.setattr(engine_version, 'read', lambda *a: '9.9.9')
    with pytest.raises(SystemExit, match='No release: '):
        build_engine.build(str(tmp_path))
