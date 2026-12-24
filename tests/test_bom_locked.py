"""BOM cells tied to the part files (ADR-134, Daniel 2026-12-12).

Every cell is locked to the part file except MFR P/N; a typed MFR P/N shows a * in the editor and Reset to linked
brings the part's value back; reopening beside a changed model refreshes the locked cells, keeps typed MFR P/N,
keeps balloons on their rows, and flags added, changed and removed rows for the engineer.
"""
import json
import os

import pytest

from drawing_editor.session import Session
from sheet2d.bomlink import review_list
from sheet2d.canvas import bom_row_cells
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.scene import build_scene
from srdp_lifecycle import flow


def _rec(**kw):
    base = {'name': 'Part', 'part_number': '', 'description': '', 'material': '', 'material_soft': False,
            'is_root': False, 'has_children': False, 'source_override': '', 'kind_override': ''}
    base.update(kw)
    return base


MODEL_A = [
    _rec(name='Frame', part_number='ASY-0001', is_root=True, has_children=True),
    _rec(name='Bracket', part_number='PRT-0007', description='Motor bracket', material='6061-T6'),
    _rec(name='Motor', part_number='57HS76-3004', description='Stepper NEMA23', material='Steel'),
    _rec(name='Spacer', part_number='PRT-0009', description='Spacer 10 mm', material='Delrin'),
]


def _read(folder, records, names):
    """A Fusion read folder: occurrences.json (one placement per name) and the flow record."""
    os.makedirs(folder, exist_ok=True)
    placements = [{'key': str(i), 'occ': '%s:%d' % (n, i)} for i, n in enumerate(names)]
    with open(os.path.join(folder, 'occurrences.json'), 'w', encoding='utf-8') as fh:
        json.dump({'document': 'FRAME', 'bodies': [], 'placements': placements}, fh)
    flow.write_work(folder, {'records': records})
    return folder


def _built(folder):
    """The drawing SR Drawing makes from that read (no STEP: empty frames), with balloons on every row."""
    from generate_sheet import model_bom_rows
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_title', {'field': 'pn', 'value': 'ASY-0001'})['document']
    doc = execute(doc, 'place_view', {'id': 'v_trimetric', 'sheet': 's1', 'x': 200, 'y': 120, 'w': 120,
                                      'h': 90, 'label': 'TRIMETRIC'})['document']
    rows = model_bom_rows(folder)
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows, 'replace': True})['document']
    doc = execute(doc, 'auto_balloons', {'sheet': 's1', 'components': rows, 'view': 'v_trimetric'})['document']
    return doc


def _row(doc, desc):
    return next(r for r in doc['bom'] if r['desc'] == desc)


def _balloons(doc):
    return {el['id']: el['bom_key'] for s in doc['sheets'] for el in s['elements'] if el.get('type') == 'balloon'}


@pytest.fixture
def doc(tmp_path):
    folder = _read(str(tmp_path / 'read1'), MODEL_A, ['Bracket', 'Motor', 'Motor', 'Spacer'])
    return _built(folder)


@pytest.mark.parametrize('field,value', [('pn', 'X'), ('desc', 'X'), ('qty', 3), ('mat', 'X'), ('item', 9),
                                         ('shown', False)])
def test_every_cell_but_mfr_is_locked(doc, field, value):
    key = doc['bom'][0]['key']
    with pytest.raises(ValueError, match='locked to the part file'):
        execute(doc, 'edit_bom_row', {'key': key, field: value})


def test_add_row_on_an_existing_key_cannot_change_a_locked_cell(doc):
    row = doc['bom'][0]
    with pytest.raises(ValueError, match='locked'):
        execute(doc, 'add_bom_row', {'key': row['key'], 'desc': 'typed'})
    same = execute(doc, 'add_bom_row', {'key': row['key'], 'desc': row['desc'], 'qty': row['qty']})['document']
    assert same['bom'][0] == row


def test_mfr_fills_from_the_part_or_stays_blank(doc):
    assert _row(doc, 'Stepper NEMA23')['mfr'] == '57HS76-3004'     # bought part: its maker's number (N4)
    assert _row(doc, 'Motor bracket')['mfr'] == ''                 # made part: blank
    assert _row(doc, 'Stepper NEMA23')['qty'] == 2


def test_typed_mfr_is_marked_and_reset_brings_the_part_value_back(doc):
    key = _row(doc, 'Motor bracket')['key']
    out = execute(doc, 'edit_bom_row', {'key': key, 'mfr': 'MCM-1234'})
    assert out['result']['mfr_edited'] is True
    doc = out['document']
    row = _row(doc, 'Motor bracket')
    assert row['mfr'] == 'MCM-1234' and row['mfr_edited'] and row['mfr_linked'] == ''
    sel = execute(doc, 'select_bom_row', {'key': key})['result']
    assert sel['mfr_edited'] and sel['mfr_linked'] == '' and sel['desc'] == 'Motor bracket'
    doc = execute(doc, 'reset_bom_mfr', {'key': key})['document']
    row = _row(doc, 'Motor bracket')
    assert row['mfr'] == '' and 'mfr_edited' not in row and 'mfr_linked' not in row


def test_typing_the_part_value_back_is_a_reset(doc):
    key = _row(doc, 'Stepper NEMA23')['key']
    doc = execute(doc, 'edit_bom_row', {'key': key, 'mfr': 'OTHER'})['document']
    doc = execute(doc, 'edit_bom_row', {'key': key, 'mfr': '57HS76-3004'})['document']
    assert 'mfr_edited' not in _row(doc, 'Stepper NEMA23')


def test_the_star_shows_in_the_editor_only_never_on_the_pdf(doc):
    key = _row(doc, 'Motor bracket')['key']
    doc = execute(doc, 'edit_bom_row', {'key': key, 'mfr': 'MCM-1234'})['document']
    scene = build_scene(doc, 's1')
    assert 'data-edited="%s"' % key in scene['svg']
    assert next(r for r in scene['bom'] if r['key'] == key)['mfr_edited'] is True
    assert bom_row_cells(_row(doc, 'Motor bracket'))[4] == 'MCM-1234'      # the PDF cell: no *
    assert 'Locked to the part file' in scene['svg']


def test_model_change_refreshes_locked_cells_keeps_typed_mfr_and_flags_rows(doc):
    keys = {r['desc']: r['key'] for r in doc['bom']}
    doc = execute(doc, 'edit_bom_row', {'key': keys['Stepper NEMA23'], 'mfr': 'TYPED-1'})['document']
    before = _balloons(doc)
    model_b = [
        MODEL_A[0],
        _rec(name='Bracket', part_number='PRT-0007', description='Motor bracket v2', material='6061-T6'),
        _rec(name='Motor', part_number='57HS76-3004', description='Stepper NEMA23', material='Aluminum'),
        _rec(name='Cover', part_number='PRT-0011', description='Cover plate', material='ABS'),
    ]
    from generate_sheet import model_bom_rows
    import tempfile
    folder = _read(tempfile.mkdtemp(), model_b, ['Bracket', 'Motor', 'Motor', 'Motor', 'Cover'])
    out = execute(doc, 'refresh_bom', {'components': model_bom_rows(folder)})
    doc, report = out['document'], out['result']
    bracket = next(r for r in doc['bom'] if r['key'] == keys['Motor bracket'])
    assert bracket['desc'] == 'Motor bracket v2' and bracket['review'] == {'state': 'changed', 'fields': ['desc'], 'was': {'desc': 'Motor bracket'}}
    motor = next(r for r in doc['bom'] if r['key'] == keys['Stepper NEMA23'])
    assert motor['qty'] == 3 and motor['mfr'] == 'TYPED-1' and motor['mfr_linked'] == '57HS76-3004'
    assert set(motor['review']['fields']) == {'qty', 'mat'}
    cover = _row(doc, 'Cover plate')
    assert cover['review']['state'] == 'added' and cover['item'] == 3     # the gap Spacer left is closed
    assert [r['item'] for r in doc['bom']] == [1, 2, 3]
    assert [r['desc'] for r in report['removed']] == ['Spacer 10 mm']
    assert all(r['key'] != keys['Spacer 10 mm'] for r in doc['bom'])
    after = _balloons(doc)
    assert keys['Spacer 10 mm'] not in after.values()                 # its balloon went with the row
    assert {b: k for b, k in before.items() if k != keys['Spacer 10 mm']} == after   # the rest still follow
    texts = [r['text'] for r in review_list(DrawingDocument.from_dict(doc))]
    assert any('DESCRIPTION Motor bracket to Motor bracket v2' in t for t in texts)
    assert any('new in the model' in t for t in texts)
    assert any(t.startswith('Was item 3') and 'no longer in the model' in t for t in texts)
    # Reset to linked brings the part's own value.
    doc = execute(doc, 'reset_bom_mfr', {'key': keys['Stepper NEMA23']})['document']
    assert next(r for r in doc['bom'] if r['key'] == keys['Stepper NEMA23'])['mfr'] == '57HS76-3004'
    # Checking clears the flags one at a time, then all.
    doc = execute(doc, 'check_bom_row', {'key': keys['Motor bracket']})['document']
    assert 'review' not in next(r for r in doc['bom'] if r['key'] == keys['Motor bracket'])
    doc = execute(doc, 'check_bom_row', {'removed': keys['Spacer 10 mm']})['document']
    assert not doc['properties'].get('bom_removed')
    doc = execute(doc, 'check_bom_row', {})['document']
    assert review_list(DrawingDocument.from_dict(doc)) == []


def test_same_model_refresh_changes_nothing(doc):
    from generate_sheet import model_bom_rows
    import tempfile
    folder = _read(tempfile.mkdtemp(), MODEL_A, ['Bracket', 'Motor', 'Motor', 'Spacer'])
    out = execute(doc, 'refresh_bom', {'components': model_bom_rows(folder)})
    assert out['result']['unchanged'] is True and out['document']['bom'] == doc['bom']


def _save(doc, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh)
    return path


def test_editor_reopens_a_drawing_beside_a_changed_model_and_refreshes(tmp_path, doc):
    key = _row(doc, 'Motor bracket')['key']
    doc = execute(doc, 'edit_bom_row', {'key': key, 'mfr': 'MCM-1234'})['document']
    model_b = [MODEL_A[0], _rec(name='Bracket', part_number='PRT-0007', description='Motor bracket v2',
                                material='6061-T6'), MODEL_A[2], MODEL_A[3]]
    folder = _read(str(tmp_path / 'read2'), model_b, ['Bracket', 'Motor', 'Motor', 'Spacer'])
    path = _save(doc, str(tmp_path / 'saved' / 'ASY-0001.json'))
    ses = Session(doc, path=path, work=flow.load_work(folder))
    row = next(r for r in ses.doc['bom'] if r['key'] == key)
    assert row['desc'] == 'Motor bracket v2' and row['mfr'] == 'MCM-1234'
    assert ses.dirty and ses.bom_note['changed'] == 1
    scene = ses.scene()
    assert scene['bom_review'][0]['state'] == 'changed'
    assert ' to ' in scene['bom_review'][0]['text']        # the old value and the new one
    ses.command('edit_bom_mfr', {'key': key, 'mfr': 'MCM-9'})
    assert next(r for r in ses.doc['bom'] if r['key'] == key)['mfr'] == 'MCM-9'
    with pytest.raises(ValueError, match='unknown command'):
        ses.command('edit_bom_row', {'key': key, 'desc': 'typed'})     # not an editor command at all
    ses.command('reset_bom_mfr', {'key': key})
    assert next(r for r in ses.doc['bom'] if r['key'] == key)['mfr'] == ''
    ses.command('check_bom_row', {'key': key})
    assert ses.scene()['bom_review'] == []


def test_another_designs_drawing_is_never_refreshed_from_this_model(tmp_path, doc):
    other = execute(doc, 'set_title', {'field': 'pn', 'value': 'ASY-0099'})['document']
    folder = _read(str(tmp_path / 'read3'), [MODEL_A[0]], [])
    path = _save(other, str(tmp_path / 'saved' / 'ASY-0099.json'))
    ses = Session(other, path=path, work=flow.load_work(folder))
    assert ses.doc['bom'] == other['bom'] and ses.bom_note is None and not ses.dirty


def test_a_part_drawing_gets_no_bom_from_a_refresh(tmp_path):
    # A part drawing has no BOM (ADR-121); opening it beside its read must not add one.
    folder = _read(str(tmp_path / 'read4'), [_rec(name='Bracket', part_number='PRT-0007', is_root=True)], ['Bracket'])
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_title', {'field': 'pn', 'value': 'PRT-0007'})['document']
    path = _save(doc, str(tmp_path / 'read4' / 'PRT-0007.json'))
    ses = Session(doc, path=path, work=flow.load_work(folder))
    assert ses.doc['bom'] == [] and ses.bom_note is None
