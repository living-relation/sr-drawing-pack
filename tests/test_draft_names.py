"""ADR-075: a drawing with no part number saves as DRAFT-<title>.srdrawing and is renamed <part number>.srdrawing
once numbered; SR Drawing writes and opens a .srdrawing (no drawing JSON); sheet 2 and on have a SCALE box."""
import json
import os

import pytest

from sheet2d import drawingfile
from sheet2d.commands import execute


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


# ---- file names ----

def test_a_numbered_drawing_is_named_by_its_part_number():
    assert drawingfile.file_name('PRT-0042', 'BRACKET') == 'PRT-0042.srdrawing'
    assert drawingfile.file_name('PRT-0042') == 'PRT-0042.srdrawing'


def test_a_draft_is_named_by_its_title():
    assert drawingfile.file_name('', 'BRACKET V3') == 'DRAFT-BRACKET V3.srdrawing'
    assert drawingfile.file_name(None, 'A/B: C?') == 'DRAFT-A_B_ C_.srdrawing'
    with pytest.raises(ValueError):
        drawingfile.file_name('', '  ')
    with pytest.raises(ValueError):
        drawingfile.file_name('PRT/0042', 'BRACKET')


def test_a_draft_file_moves_to_the_part_number_once_numbered(tmp_path):
    draft = str(tmp_path / 'DRAFT-BRACKET.srdrawing')
    assert drawingfile.is_draft_name(draft) and not drawingfile.is_draft_name(str(tmp_path / 'PRT-1.srdrawing'))
    unnumbered = {'properties': {'title': 'BRACKET', 'pn': ''}}
    numbered = {'properties': {'title': 'BRACKET', 'pn': 'PRT-0042'}}
    assert drawingfile.numbered_path(draft, unnumbered) == draft
    assert drawingfile.numbered_path(draft, numbered) == str(tmp_path / 'PRT-0042.srdrawing')
    other = str(tmp_path / 'my copy.srdrawing')  # a name the engineer chose is kept
    assert drawingfile.numbered_path(other, numbered) == other


# ---- the editor's Save renames the draft ----

def _doc(pn=''):
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'set_title', field='title', value='BRACKET')
    doc, _ = _go(doc, 'set_drawing_units', units='mm', source='fusion')     # the unit comes from the model
    if pn:
        doc, _ = _go(doc, 'set_title', field='pn', value=pn)
    return doc


def test_saving_a_numbered_draft_renames_the_file(tmp_path):
    from drawing_editor.session import Session
    draft = str(tmp_path / 'DRAFT-BRACKET.srdrawing')
    ses = Session(_doc(), path=draft)
    assert ses.command('save')['path'] == draft and os.path.isfile(draft)
    ses.doc['properties']['pn'] = 'PRT-0042'  # numbered later (SR Drawing again, with the vault up)
    out = ses.command('save')
    target = str(tmp_path / 'PRT-0042.srdrawing')
    assert out == {'path': target, 'renamed_from': draft}
    assert os.path.isfile(target) and not os.path.exists(draft)
    assert ses.path == target and ses.scene()['file']['name'] == 'PRT-0042.srdrawing'
    raw = json.loads(open(target, encoding='utf-8').read())
    assert raw['document']['properties']['pn'] == 'PRT-0042'


def test_a_numbered_save_never_overwrites_another_drawing(tmp_path):
    from drawing_editor.session import Session
    target = tmp_path / 'PRT-0042.srdrawing'
    target.write_text('someone else', encoding='utf-8')
    draft = str(tmp_path / 'DRAFT-BRACKET.srdrawing')
    ses = Session(_doc('PRT-0042'), path=draft)
    with pytest.raises(ValueError, match='PRT-0042.srdrawing'):
        ses.command('save')
    assert target.read_text(encoding='utf-8') == 'someone else'


# ---- SR Drawing writes a .srdrawing and opens the editor on it ----

def _read_folder(tmp_path, records=None, step=None):
    with open(os.path.join(str(tmp_path), 'occurrences.json'), 'w', encoding='utf-8') as handle:
        json.dump({'document': 'Bracket v3', 'bodies': [{'key': 'a', 'name': 'Bracket'}],
                   'placements': [{'key': 'a', 'occ': 'Bracket v3:1+Bracket:1'}]}, handle)
    if records is not None:
        from srdp_lifecycle import flow
        flow.write_work(str(tmp_path), {'records': records, 'checks': [], 'numbers': {}, 'number_problems': [],
                                        'vault_note': '', 'render_mode': '', 'step': step, 'bom_json': None,
                                        'capture_problems': []})


def _root(pn):
    # Fusion shows the design name with its version; a numbered design is named '<number> <description>' (ADR-090)
    return dict(id='r', name=('%s BRACKET v3' % pn) if pn else 'Bracket v3', part_number=pn, description='Bracket', material='Steel',
                material_soft=False, is_root=True, has_children=True, source_override='', kind_override='')


def test_sr_drawing_saves_a_draft_srdrawing_when_there_is_no_number(tmp_path):
    from generate_sheet import generate
    _read_folder(tmp_path, records=[_root('')])
    result = generate(str(tmp_path), open_editor=False)
    assert os.path.basename(result['drawing']) == 'DRAFT-BRACKET V3.srdrawing'
    assert not os.path.exists(os.path.join(str(tmp_path), 'drawing.json'))
    info = drawingfile.read_drawing_file(result['drawing'], register=False)
    assert info['document']['properties']['title'] == 'BRACKET V3'
    assert not info['document']['properties'].get('pn')


def test_sr_drawing_names_the_file_by_the_vault_number_and_records_the_step(tmp_path):
    from generate_sheet import generate
    step = tmp_path / 'vault-inputs' / 'ASY-0007.step'
    step.parent.mkdir()
    step.write_text('ISO-10303-21;\n', encoding='ascii')
    _read_folder(tmp_path, records=[_root('ASY-0007')], step=str(step))
    result = generate(str(tmp_path), open_editor=False)
    assert os.path.basename(result['drawing']) == 'ASY-0007.srdrawing'
    info = drawingfile.read_drawing_file(result['drawing'], register=False)
    assert info['document']['properties']['pn'] == 'ASY-0007'
    assert info['source'] == {'step_name': 'ASY-0007.step', 'step_sha256': drawingfile.step_fingerprint(str(step)),
                              'model_sha256': drawingfile.model_fingerprint(str(step))}


def test_a_non_vault_number_in_fusion_is_not_a_drawing_number(tmp_path):
    from generate_sheet import generate
    _read_folder(tmp_path, records=[_root('20261130T101500')])  # Fusion's time stamp, not a vault number
    result = generate(str(tmp_path), open_editor=False)
    assert os.path.basename(result['drawing']).startswith('DRAFT-')


def test_the_editor_opens_on_the_srdrawing(tmp_path):
    from generate_sheet import generate
    _read_folder(tmp_path, records=[_root('')])
    calls = []
    result = generate(str(tmp_path), open_editor=True, popen=lambda argv: calls.append(argv) or 'proc')
    argv = calls[0]
    assert argv[argv.index('--drawing') + 1] == result['drawing']
    assert argv[argv.index('--fusion') + 1] == str(tmp_path)


def test_save_to_vault_sends_the_drawing_file_named_by_its_number(tmp_path, monkeypatch):
    from drawing_editor.session import Session
    from srdp_lifecycle import flow
    import test_drawing_job as tdj
    vault_dir = tmp_path / 'appdata' / 'SRDrawing'
    vault_dir.mkdir(parents=True)
    monkeypatch.setenv('APPDATA', str(tmp_path / 'appdata'))
    from fake_vault import FakeVault
    side = tdj.Side(tmp_path, client=FakeVault(str(tmp_path / 'fv')))
    side.renamed = True     # named '<number> <description>' (ADR-090)
    work = str(tmp_path / 'work')
    tdj._run(work, side)
    from generate_sheet import generate
    result = generate(work, open_editor=False)
    assert os.path.basename(result['drawing']) == 'ASY-0001.srdrawing'
    from drawing_editor import docio
    opened = docio.open_file(result['drawing'])
    ses = Session(opened['document'], path=result['drawing'], source=opened['source'], work=flow.load_work(work))
    ses.vault_client = FakeVault(str(tmp_path / 'fv'))      # U1: the fake vault is handed in, never a vault.json mode
    out = ses.command('save_to_vault', {'wanted': ['drawing_pdf', 'drawing_source']})
    assert out['vault']['uploaded']
    sent = os.listdir(out['vault']['folder'])
    assert any(name.endswith('.srdrawing') for name in sent)


# ---- sheet 2 and on: a SCALE box ----

def test_the_continuation_block_has_a_scale_box():
    from sheet2d.formats import default_template
    boxes = {b['field']: b for b in default_template('B', continuation=True)['boxes']}
    assert boxes['scale']['label'] == 'SCALE'
    row = [boxes[f] for f in ('pn', 'rev', 'size_letter', 'scale', 'units', 'sheet')]
    for left, right in zip(row, row[1:]):  # one row, side by side, no overlap
        assert abs(left['x'] + left['w'] - right['x']) < 1e-6 and left['y'] == right['y']


def test_sheet_two_prints_its_scale():
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    doc = _doc('PRT-0042')
    doc, _ = _go(doc, 'set_title', field='scale', value='1:2')
    doc, _ = _go(doc, 'add_sheet', id='s2')
    texts = [it[3] for it in render_sheets(DrawingDocument.from_dict(doc))[1].items if it[0] == 'tx']
    assert 'SCALE' in texts and '1:2' in texts
