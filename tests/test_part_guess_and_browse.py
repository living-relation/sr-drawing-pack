"""ADR-162 and ADR-166 (Daniel 2026-12-21): the process note is suggested from the model, Save to vault reads sparkCAD's
list every time it opens, and files are picked in Windows' own window, never typed as a path."""
import json
import os
import re
import threading
import urllib.error
import urllib.request

import pytest

from drawing_editor import filedialog, server as srv
from drawing_editor.session import Session
from drawing_editor.sheetchecks import vault_stops
from fake_vault import FakeVault
from sheet2d.model import PROCESS_OPEN, DrawingDocument, process_open
from sheet2d.sample import build_sample
from srdp_lifecycle import flow, processnote, vault_client

LID = {'id': 'a', 'name': 'CPDM-ENC-102', 'part_number': 'PRT-0033', 'material': 'Aluminum 6061', 'is_root': True,
       'has_children': False, 'description': 'Lid | walls 3.0, draft 6; M4 heat-set inserts | material: MJF PA12'}


def _note(flat=None, **rec):
    got = processnote.suggest(rec, flat)
    return got and got['text'].replace('PROCESS: ', '')


def test_the_words_in_the_model_beat_its_material():
    assert processnote.suggest(LID) == {'text': 'PROCESS: MJF, PA12', 'why': 'the description says "MJF"'}
    assert _note(material='PA 12 - HP 3D High Reusability') == 'MJF, PA12'
    assert _note(material='PLA') == 'FFF, PLA' and _note(name='CLIP FDM') == 'FFF'
    assert _note(description='LASER CUT GUSSET') == 'LASER CUT' and _note(description='plasma-cut base') == 'PLASMA CUT'
    assert _note(description='TUBE LASER CUT LEG') == 'TUBE LASER CUT' and _note(description='CNC ROUTER, BIRCH') == 'CNC ROUTED'


def test_any_process_and_more_than_one_can_be_named():
    assert _note(description='5-axis machined manifold') == '5-AXIS MACHINED'
    assert _note(description='Bracket, laser cut, then milled') == 'LASER CUT, CNC MACHINED'
    assert _note(description='turned pin') == 'CNC TURNED'


@pytest.mark.parametrize('text', ['ROUTER MOUNT BRACKET', 'LASER HEAD COVER', 'PLASMA TORCH HOLDER', 'PLATE, BASE',
                                  'MILLING FIXTURE', 'TURN KNOB', ''])
def test_a_part_named_after_a_machine_gets_no_suggestion(text):
    assert _note(description=text, material='Steel') is None


def test_a_flat_plate_is_used_when_no_words_say():
    assert _note(3.0, material='Steel') == 'LASER CUT' and _note(12.0, material='Plywood, Birch') == 'CNC ROUTED'
    assert _note(3.0, material='ABS Plastic') is None and _note(material='Steel') is None


def _session(monkeypatch, record=LID, kind='PRT', **kw):
    monkeypatch.setattr(flow, 'handover_record', lambda work: {'kind': kind})
    return Session(dict(build_sample(), bom=[]), work={'folder': 'unused', 'records': [record]}, **kw)


def _tolerance(ses):
    from sheet2d.annotate import block_value
    from sheet2d.model import DrawingDocument, props_with_process
    props = props_with_process(DrawingDocument.from_dict(ses.doc))
    return block_value(dict(props, tol_tiers=None), 2)      # the X.XX row the process gives, without the sample's own rows


def _block(ses):
    from sheet2d.annotate import block_text
    return block_text(dict(ses.doc['properties'], tol_tiers=None, units='mm'))


def test_the_window_suggests_the_note_and_the_tolerance_follows_it(monkeypatch):
    ses = _session(monkeypatch)
    v = ses.scene()['vault']
    got = ses.scene()['process']
    assert {k: got[k] for k in ('text', 'own', 'suggested', 'why')} == {
        'text': '', 'own': False, 'suggested': 'PROCESS: MJF, PA12', 'why': 'the description says "MJF"'}
    assert got['ask'] is False                 # a drawing made before the question never asks
    assert 'Aluminum 6061' in v['material_warning'] and _tolerance(ses) == .13 and not ses.can_undo()
    ses.command('set_process', {'text': ses.scene()['process']['suggested']})
    assert _tolerance(ses) == .5 and ses.scene()['process']['text'] == 'PROCESS: MJF, PA12'
    ses.command('set_process', {'text': '5-axis machined, then anodized'})
    v = ses.scene()['vault']
    assert ses.scene()['process']['text'] == 'PROCESS: 5-axis machined, then anodized'
    assert v['material_warning'] == '' and _tolerance(ses) == .13
    assert sum('PROCESS' in n['text'] for n in ses.doc['notes']) == 1
    ses.command('set_process', {'text': ''})
    assert not any('PROCESS' in n['text'] for n in ses.doc['notes'])


def test_a_parts_first_drawing_asks_how_it_is_made_until_the_engineer_says(monkeypatch):
    """ADR-221, handbuilt-cad DRAWING-RULES 58a: asked once, the answer kept with the drawing."""
    from sheet2d.commands import execute
    from sheet2d.model import PROCESS_OPEN
    ses = _session(monkeypatch)
    ses.doc['properties']['process_confirmed'] = False          # as generate_sheet marks a new part drawing
    got = ses.scene()['process']
    assert got['ask'] and ['CNC MILLED', 'Machined: milled'] in got['choices']
    assert PROCESS_OPEN in execute(ses.doc, 'check', {})['result']['warnings']
    ses.command('set_process', {'text': 'PROCESS: MJF, PA12'})   # set without the engineer: still open
    assert ses.scene()['process']['ask']
    ses.command('set_process', {'text': 'CNC MILLED', 'confirm': True})
    got = ses.scene()['process']
    assert not got['ask'] and got['text'] == 'PROCESS: CNC MILLED' and _tolerance(ses) == .13
    assert ses.doc['properties']['process_confirmed'] is True
    assert PROCESS_OPEN not in execute(ses.doc, 'check', {})['result']['warnings']


def test_the_question_knows_the_shape_is_still_being_read(monkeypatch):
    """ADR-314: the question can open before the model's shape is read; the page then asks again for its star."""
    ses = _session(monkeypatch, dict(LID, name='PLATE', description='Base plate', material='Steel'))
    ses.step = 'plate.step'
    box = ses._features['plate.step'] = {'done': threading.Event(), 'value': None}
    got = ses._process()
    assert got['reading'] and not got['suggested'] and got['steps'] == []
    box['value'] = {'flat': 3.0}
    box['done'].set()
    got = ses._process()
    assert not got['reading'] and got['suggested'] == 'PROCESS: LASER CUT' and got['steps'] == ['LASER CUT']
    ses._features['plate.step'] = {'done': threading.Event(), 'value': None}
    ses.work['records'][0]['description'] = 'MILLED PLATE'       # the words are enough: nothing to wait for
    assert not ses._process()['reading']


def test_only_a_process_written_in_the_description_counts_as_chosen(monkeypatch):
    """ADR-301: any other clue is offered in the picker, prints nothing and sets no tolerance until the engineer picks it."""
    assert processnote.chosen(LID) == 'PROCESS: MJF, PA12' and processnote.chosen({'description': 'Bracket, laser cut'})
    assert not any(processnote.chosen(r) for r in (
        {'name': 'CLIP FDM'}, {'material': 'PA 12'}, {'description': 'BRACKET', 'material': 'PLA'}, {}, None))
    ses = _session(monkeypatch, {'id': 'a', 'name': 'CLIP FDM', 'description': 'CLIP', 'material': 'PLA', 'is_root': True})
    ses.doc['properties']['process_confirmed'] = False
    got = ses.scene()['process']
    assert got['ask'] and got['text'] == '' and got['suggested'] == 'PROCESS: FFF, PLA' and _tolerance(ses) is None
    assert 'NOT SET' in _block(ses) and '\u00b1' not in _block(ses) and vault_stops(DrawingDocument.from_dict(ses.doc)) == [PROCESS_OPEN.rstrip('.')]
    with pytest.raises(ValueError, match='not picked'):
        ses.command('save_to_vault', {})
    ses.command('set_process', {'text': got['suggested']})          # on the sheet, but nobody said so yet
    assert _tolerance(ses) is None
    ses.command('set_process', {'text': got['suggested'], 'confirm': True})
    assert _tolerance(ses) == 1.0 and '\u00b1' in _block(ses) and not vault_stops(DrawingDocument.from_dict(ses.doc))
    ses.command('set_process', {'text': ''})                        # taken away again: the question is open again
    assert _tolerance(ses) is None and 'NOT SET' in _block(ses)
    ses.command('place_text_note', {'sheet': 's1', 'x': 20, 'y': 60, 'text': 'Process: CNC milled'})     # typed counts as said
    assert _tolerance(ses) == .13 and not ses.scene()['process']['ask']


def test_a_weldment_or_a_sheet_metal_part_never_waits_for_a_process():
    assert process_open({'process_confirmed': False}) and not process_open({}) and not process_open({'process_confirmed': True})
    assert not process_open({'process_confirmed': False, 'weldment': {}}) and not process_open({'process_confirmed': False, 'sheet_metal': {'t': 1}})


def test_the_sheet_tab_lists_the_sheet_sizes_and_changes_every_sheet(monkeypatch):
    """The Sheet size list (ADR-221): the standard sizes, the current one marked, one size for the whole drawing."""
    ses = _session(monkeypatch)
    scene = ses.scene()
    assert scene['sheet']['size'] == 'B' and ['C', 'C (17x22)'] in scene['sheet_sizes'] and ['A3', 'A3'] in scene['sheet_sizes']
    ses.command('set_sheet_size', {'size': 'C'})
    scene = ses.scene()
    assert scene['sheet']['size'] == 'C' and (scene['sheet']['width'], scene['sheet']['height']) == (558.8, 431.8)
    assert {s.get('size') for s in ses.doc['sheets']} == {'C'} and ses.can_undo()
    with pytest.raises(ValueError):
        ses.command('set_sheet_size', {'size': 'Z9'})


def test_a_process_typed_as_a_note_on_the_sheet_counts_and_is_not_doubled(monkeypatch):
    ses = _session(monkeypatch)
    ses.command('place_text_note', {'sheet': 's1', 'x': 20, 'y': 60, 'text': 'Process: SLS nylon'})
    got = ses.scene()['process']
    assert got['text'].strip() == 'Process: SLS nylon' and got['own'] and not got['suggested'] and _tolerance(ses) == .5


def test_a_part_can_have_several_steps_and_each_is_kept_on_its_own(monkeypatch):
    """ADR-314: ticked one by one, printed as one note, the tolerance block the looser value per row."""
    ses = _session(monkeypatch)
    ses.command('set_process', {'processes': ['WATERJET CUT', 'CNC MILLED'], 'confirm': True})
    note = next(n for n in ses.doc['notes'] if 'PROCESS' in n['text'])
    assert note['text'] == 'PROCESS: WATERJET CUT, CNC MILLED' and note['processes'] == ['WATERJET CUT', 'CNC MILLED']
    assert ses.scene()['process']['steps'] == ['WATERJET CUT', 'CNC MILLED'] and _tolerance(ses) == .5
    ses.command('edit_note', {'key': note['key'], 'text': 'PROCESS: CNC MILLED'})      # typed over on the sheet
    assert ses.scene()['process']['steps'] == ['CNC MILLED'] and _tolerance(ses) == .13
    ses.command('set_process', {'processes': []})
    assert not any('PROCESS' in n['text'] for n in ses.doc['notes'])


@pytest.mark.parametrize('note, steps', [
    ('PROCESS: MJF, PA12', ['MJF, PA12']), ('PROCESS: 3D PRINTED, FDM, CNC MILLED', ['3D PRINTED, FDM', 'CNC MILLED']),
    ('laser cut and milled', ['laser cut', 'milled']), ('A36, PLASMA CUT + BENT', ['A36, PLASMA CUT', 'BENT']),
    ('5-axis machined, then anodized', ['5-axis machined, then anodized']), ('INJECTION MOLDED', ['INJECTION MOLDED']), ('', [])])
def test_typed_words_are_read_as_steps(note, steps):
    from sheet2d.processes import split
    assert split(note) == steps


def test_an_assembly_has_no_process_note_and_a_sheet_metal_part_only_adds_to_its_own(monkeypatch):
    assert _session(monkeypatch, dict(LID, has_children=True), kind='ASY').scene()['process'] is None
    ses = _session(monkeypatch)
    ses.doc['properties']['sheet_metal'] = {'facts': {}, 'answers': {}}
    got = ses._process()
    assert got['also'] and not got['suggested'] and not got['ask']
    assert [c[0] for c in got['choices']] == ['CNC MILLED', 'CNC TURNED', 'SAW CUT']       # its cut is its own answer


class _Gate(object):
    """A signed-in Engineer whose sign-in came from Fusion."""
    def __init__(self, client):
        self.client = client

    def vault_client(self):
        return self.client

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
    assert len(blocked) == 1 and 'must be "PRT-0033 Lid"' in blocked[0]      # no | or / in the name
    assert _session(monkeypatch, dict(LID, name='PRT-0033 LID, ENCLOSURE')).scene()['vault']['blocked'] == []


def test_a_part_with_a_bad_file_name_is_still_a_part():
    ses = Session(build_sample(), work={'folder': 'unused', 'records': [LID]})
    assert ses.scene()['vault']['part_types'] == [['part', 'Part']]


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
    assert ses.vault_panel()['part_types'] == [['part', 'Part']] and ses.vault_panel()['part_type'] == 'part'


def test_a_kept_list_from_another_vault_is_never_shown(tmp_path):
    types = [{'key': 'laser', 'label': 'x', 'kinds': []}]
    vault_client.save_part_types_cache(str(tmp_path), types, 'http://127.0.0.1:5')
    assert vault_client.load_part_types_cache(str(tmp_path), 'https://vault.example') is None
    assert vault_client.load_part_types_cache(str(tmp_path), 'http://127.0.0.1:5') == types


def test_tests_never_touch_the_real_settings_folder():
    from sr_fusion_common import settings
    assert 'appdata' in settings.settings_dir() and 'Roaming' not in settings.settings_dir()


# ---- browsing ----

def test_only_a_drawing_is_browsed_for(monkeypatch):
    asked = []
    monkeypatch.setattr(filedialog, 'ask', lambda title, filters, save=False, current=None:
                        asked.append((title, [p for _l, p in filters], save, current)) or 'C:\\x\\part')
    assert filedialog.browse('open') == 'C:\\x\\part'
    assert asked == [('Open a drawing', ['*.srdrawing', '*.json'], False, None)]
    assert filedialog.filter_text(()) == 'All files (*.*)\0*.*\0\0'
    with pytest.raises(ValueError):
        filedialog.browse('shop_file')          # Fusion makes them (ADR-311)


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
    monkeypatch.setattr(filedialog, 'ask', lambda *a, **k: 'C:\\jobs\\lid.srdrawing')
    httpd = srv.make_server(ses, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d' % httpd.server_address[1]
    try:
        assert _post(url, {'for': 'open'}) == (200, {'path': 'C:\\jobs\\lid.srdrawing'})
        assert _post(url, {'for': 'nonsense'})[0] == 400
        monkeypatch.setattr(ses, 'can_view', lambda: False)
        assert _post(url, {'for': 'open'})[0] == 403
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_no_place_on_the_page_asks_for_a_typed_path():
    static = os.path.join(os.path.dirname(srv.__file__), 'static')
    text = ''.join(open(os.path.join(static, n), encoding='utf-8').read() for n in ('index.html', 'editor.js'))
    assert not re.search(r'full path[,)]|window\.prompt\([^)]*(path|file)', text, re.I)
    assert "browse('open'" in text and "browse('save_as'" in text and "browse('shop_file'" not in text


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
