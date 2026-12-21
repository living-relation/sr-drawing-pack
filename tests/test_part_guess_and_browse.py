"""ADR-162 (Daniel 2026-12-21): Save to vault shows sparkCAD's list every time it opens, guesses the part type from the
model, and files are picked in Windows' own window, never typed as a path."""
import json
import os
import re
import threading
import urllib.error
import urllib.request

import pytest

from drawing_editor import filedialog, server as srv
from drawing_editor.session import Session
from fake_vault import FakeVault
from sheet2d.annotate import iso2768_class
from sheet2d.sample import build_sample
from srdp_lifecycle import flow, package, partguess, vault_client

KEYS = [t['key'] for t in package.part_types_for('PRT')]
LID = {'id': 'a', 'name': 'CPDM-ENC-102', 'part_number': 'PRT-0033', 'material': 'Aluminum 6061', 'is_root': True,
       'has_children': False, 'description': 'Lid | walls 3.0, draft 6; M4 heat-set inserts | material: MJF PA12'}


def _key(**rec):
    got = partguess.guess(rec, KEYS)
    return got and got['key']


def test_the_words_in_the_model_beat_its_material():
    assert partguess.guess(LID, KEYS) == {'key': 'print_mjf', 'why': 'the description says "MJF"'}
    assert _key(material='PA 12 - HP 3D High Reusability') == 'print_mjf'
    assert _key(material='PLA') == 'print_fff' and _key(name='CLIP FDM') == 'print_fff'
    assert _key(description='LASER CUT GUSSET') == 'laser' and _key(description='plasma-cut base') == 'plasma'
    assert _key(description='TUBE LASER LEG') == 'tube_laser' and _key(description='CNC ROUTER, BIRCH') == 'router'


@pytest.mark.parametrize('text', ['ROUTER MOUNT BRACKET', 'LASER HEAD COVER', 'PLASMA TORCH HOLDER', 'PLATE, BASE', ''])
def test_a_part_named_after_a_machine_is_not_guessed(text):
    assert _key(description=text, material='Steel') is None


def test_shape_and_sheet_metal_are_used_when_no_words_say():
    steel, ply = {'material': 'Steel'}, {'material': 'Plywood, Birch'}
    assert partguess.guess(steel, KEYS, flat=3.0)['key'] == 'laser'
    assert partguess.guess(ply, KEYS, flat=12.0)['key'] == 'router'
    assert partguess.guess({'material': 'ABS Plastic'}, KEYS, flat=3.0) is None
    assert partguess.guess(steel, KEYS, {'facts': {}, 'answers': {}})['key'] == 'laser'
    assert partguess.guess(steel, KEYS, {'facts': {}, 'answers': {'cut': 'plasma'}})['key'] == 'plasma'
    assert partguess.guess(steel, KEYS, {'facts': {}, 'answers': {'cut': 'punch'}}) is None


def test_a_guess_sparkcad_does_not_offer_is_not_made():
    assert partguess.guess(LID, ['laser', 'other']) is None


def _session(monkeypatch, record=LID, kind='PRT', **kw):
    monkeypatch.setattr(flow, 'handover_record', lambda work: {'kind': kind})
    return Session(build_sample(), work={'folder': 'unused', 'records': [record]}, **kw)


def test_the_window_shows_the_guess_and_the_wrong_material_until_a_pick(monkeypatch):
    ses = _session(monkeypatch)
    v = ses.scene()['vault']
    assert v['part_type'] == 'print_mjf' and v['guess'] == 'the description says "MJF"'
    assert 'Aluminum 6061' in v['material_warning']
    assert iso2768_class(ses.doc['properties']) == 'c' and not ses.can_undo()
    ses.command('set_part_type', {'part_type': 'router'})
    v = ses.scene()['vault']
    assert v['part_type'] == 'router' and v['guess'] == '' and v['material_warning'] == ''
    assert iso2768_class(ses.doc['properties']) == 'm'


def test_an_assembly_is_never_guessed_from_its_words(monkeypatch):
    ses = _session(monkeypatch, dict(LID, has_children=True), kind='ASY')
    assert ses.scene()['vault']['part_type'] == 'assembly' and 'part_type_guess' not in ses.doc['properties']


def test_saving_accepts_the_guess_but_a_plain_other_stays_open(monkeypatch, tmp_path):
    from drawing_editor import exports
    sent = []
    monkeypatch.setattr(exports, 'export_pdf', lambda doc, path: sent.append(doc['properties'].get('part_type')) or
                        {'path': path})
    monkeypatch.setattr(flow, 'save_to_vault', lambda *a, **k: sent.append(k['part_type']) or
                        {'folder': 'f', 'message': 'ok', 'upload': None})
    monkeypatch.setattr(Session, '_vault', lambda self, a: None)
    for record, want in ((LID, ['print_mjf', 'print_mjf']), (dict(LID, description='LID'), [None, 'other'])):
        ses = _session(monkeypatch, record, path=str(tmp_path / 'p.srdrawing'))
        del sent[:]
        ses.command('save_to_vault', {'wanted': ['drawing_pdf']})
        assert sent == want


class _Gate(object):
    """A signed-in Engineer whose sign-in came from Fusion."""
    def __init__(self, client):
        self.client = client

    def check(self, name):
        pass

    def can_view(self):
        return True

    def can_edit(self):
        return True

    def state(self):
        return {'can_view': True, 'can_edit': True}


def test_a_name_that_stops_the_save_is_said_when_the_window_opens(monkeypatch):
    blocked = _session(monkeypatch).scene()['vault']['blocked']
    assert len(blocked) == 1 and 'rename it in Fusion to "PRT-0033 Lid"' in blocked[0]      # no | or / in the name
    assert _session(monkeypatch, dict(LID, name='PRT-0033 LID, ENCLOSURE')).scene()['vault']['blocked'] == []


def test_a_part_with_a_bad_file_name_is_still_offered_part_types_only():
    ses = Session(build_sample(), work={'folder': 'unused', 'records': [LID]})
    assert [k for k, _l in ses.scene()['vault']['part_types']] == KEYS


def test_a_refused_save_keeps_the_window_open_with_the_reason():
    with open(os.path.join(os.path.dirname(srv.__file__), 'static', 'editor.js'), encoding='utf-8') as f:
        js = f.read()
    body = js[js.index('function saveToVault()'):]
    body = body[:body.index('\n}\n')]
    assert 'vaultMessage(err.message' in body and body.count("$('vault-dialog').close()") == 1


def test_opening_the_window_reads_the_list_with_the_sign_in_from_fusion(monkeypatch, tmp_path):
    from sr_fusion_common import settings
    old = [{'key': 'laser', 'label': 'Laser / plasma cut', 'kinds': []}, {'key': 'other', 'label': 'Other part', 'kinds': []}]
    vault_client.save_part_types_cache(settings.settings_dir(), old)
    ses = _session(monkeypatch, access=_Gate(FakeVault(str(tmp_path / 'v'))))
    assert len(ses.vault_panel()['part_types']) == 2
    ses.command('open_vault_window')
    assert [k for k, _l in ses.vault_panel()['part_types']] == KEYS and ses.vault_panel()['part_type'] == 'print_mjf'


def test_a_kept_list_from_another_vault_is_never_shown(tmp_path):
    types = [{'key': 'laser', 'label': 'x', 'kinds': []}]
    vault_client.save_part_types_cache(str(tmp_path), types, 'http://127.0.0.1:5')
    assert vault_client.load_part_types_cache(str(tmp_path), 'https://vault.example') is None
    assert vault_client.load_part_types_cache(str(tmp_path), 'http://127.0.0.1:5') == types


def test_tests_never_touch_the_real_settings_folder():
    from sr_fusion_common import settings
    assert 'appdata' in settings.settings_dir() and 'Roaming' not in settings.settings_dir()


# ---- browsing ----

def test_each_button_offers_its_own_file_types(monkeypatch):
    asked = []
    monkeypatch.setattr(filedialog, 'ask', lambda title, filters, save=False, current=None:
                        asked.append((title, [p for _l, p in filters], save, current)) or 'C:\\x\\part')
    assert filedialog.browse('print_3mf') == 'C:\\x\\part'
    filedialog.browse('nc')
    filedialog.browse('open')
    assert asked == [('3D print file', ['*.3mf'], False, None),
                     ('CNC program', ['*.nc;*.ngc;*.tap;*.cnc'], False, None),
                     ('Open a drawing', ['*.srdrawing', '*.json'], False, None)]
    with pytest.raises(ValueError):
        filedialog.browse('drawing_pdf')


def test_save_as_adds_the_extension_and_never_replaces_unasked():
    assert filedialog.with_extension('p.json') == 'p.json' and filedialog.with_extension('') == ''
    assert filedialog.with_extension('PRT-0001', exists=lambda p: False) == 'PRT-0001.srdrawing'
    with pytest.raises(ValueError, match='already there'):
        filedialog.with_extension('PRT-0001', exists=lambda p: True)


def test_browsing_never_starts_in_the_temporary_work_folder(tmp_path, monkeypatch):
    work = tmp_path / 'temp' / 'work'
    work.mkdir(parents=True)
    monkeypatch.setattr(filedialog.tempfile, 'gettempdir', lambda: str(tmp_path / 'temp'))
    assert filedialog.start_folder(str(work / 'a.srdrawing')) is None and filedialog.start_folder(None) is None
    assert filedialog.start_folder(str(tmp_path / 'a.srdrawing')) == str(tmp_path)


def _post(url, body):
    req = urllib.request.Request(url + '/api/browse', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_the_server_answers_the_path_and_only_to_a_signed_in_engineer(monkeypatch):
    ses = Session(build_sample())
    monkeypatch.setattr(filedialog, 'ask', lambda *a, **k: 'C:\\jobs\\lid.3mf')
    httpd = srv.make_server(ses, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d' % httpd.server_address[1]
    try:
        assert _post(url, {'for': 'print_3mf'}) == (200, {'path': 'C:\\jobs\\lid.3mf'})
        assert _post(url, {'for': 'nonsense'})[0] == 400
        monkeypatch.setattr(ses, 'can_view', lambda: False)
        assert _post(url, {'for': 'print_3mf'})[0] == 403
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_no_place_on_the_page_asks_for_a_typed_path():
    static = os.path.join(os.path.dirname(srv.__file__), 'static')
    text = ''.join(open(os.path.join(static, n), encoding='utf-8').read() for n in ('index.html', 'editor.js'))
    assert not re.search(r'full path[,)]|window\.prompt\([^)]*(path|file)', text, re.I)
    assert "browse('open'" in text and "browse('save_as'" in text and 'data-browse=' in text


# ---- the shape, from a STEP (needs OCP) ----

def _solid(make):
    pytest.importorskip('OCP')
    from vieweng.features3d import flat_thickness
    return flat_thickness(make())


def _box(x, y, z, hole=None):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    shape = BRepPrimAPI_MakeBox(float(x), float(y), float(z)).Shape()
    if hole:
        r, bottom = hole
        tool = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x / 2, y / 2, bottom), gp_Dir(0, 0, 1)), float(r), 100.0).Shape()
        shape = BRepAlgoAPI_Cut(shape, tool).Shape()
    walk = TopExp_Explorer(shape, TopAbs_SOLID)
    return [walk.Current()]


def test_a_plate_with_through_holes_is_flat_and_a_pocket_or_a_block_is_not():
    assert _solid(lambda: _box(100, 60, 5, (4, -1))) == 5.0
    assert _solid(lambda: _box(100, 60, 5, (4, 2))) is None
    assert _solid(lambda: _box(30, 30, 10)) is None and _solid(lambda: _box(200, 200, 20)) is None
