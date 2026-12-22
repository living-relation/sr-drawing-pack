"""The editable drawing file (<part number>.srdrawing, ADR-059): write, read, round trip, no STEP needed."""
import hashlib
import json

import pytest

from sheet2d import drawingfile
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.render import render_sheets
from sheet2d.viewsheet import clear_view_geometry, register_view_geometry, view_geometry


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def _lines():
    return [
        {'kind': 'poly', 'pts': [(0.0, 0.0), (80.0, 0.0), (80.0, 40.0)], 'style': 'vis', 'closed': False},
        {'kind': 'circle', 'c': (20.0, 20.0), 'r': 5.123456789, 'style': 'vis'},
        {'kind': 'arc', 'c': (60.0, 20.0), 'r': 8.0, 'a0': 0.0, 'a1': 1.5, 'style': 'thin'},
        {'kind': 'ellipse', 'c': (40.0, 30.0), 'rx': 6.0, 'ry': 3.0, 'rot': 0.25, 'style': 'vis'},
    ]


def _drawing():
    clear_view_geometry('df:')
    register_view_geometry('df:front', {'name': 'front', 'lines': _lines(), 'extent': (0.0, 80.0, 0.0, 40.0),
                                        'style': 'visible'})
    register_view_geometry('df:top', {'name': 'top', 'lines': _lines()[:1], 'extent': (0.0, 80.0, 0.0, 40.0),
                                      'style': 'wireframe'})
    doc, _ = _go(None, 'add_sheet', id='s1')
    doc, _ = _go(doc, 'add_sheet', id='s2')
    doc, _ = _go(doc, 'set_title', field='pn', value='PRT-0042')
    doc, _ = _go(doc, 'set_title', field='title', value='BRACKET')
    doc, _ = _go(doc, 'set_title', field='scale', value='1:1')
    doc, _ = _go(doc, 'place_view', id='v_front', sheet='s1', x=40, y=90, w=80, h=40, geom='df:front')
    doc, _ = _go(doc, 'place_view', id='v_top', sheet='s1', x=40, y=150, w=80, h=40, geom='df:top',
                 link={'parent': 'v_front', 'side': 'top', 'linked': True})
    doc, _ = _go(doc, 'add_detail_view', id='v_det', sheet='s2', parent='v_front', x=100, y=120, w=60, h=60,
                 cx=60, cy=110, r=8, scale_mode='custom', scale='2:1')
    doc, _ = _go(doc, 'place_dimension', id='d1', sheet='s1', x1=40, y1=90, x2=120, y2=90, orient='h', offset=-8,
                 view='v_front')
    doc, _ = _go(doc, 'add_bom_row', key='r1', item=1, qty=2, pn='PRT-0007', desc='PLATE')
    doc, _ = _go(doc, 'place_bom', id='bom1', sheet='s1', anchor='bottom_left')
    doc, _ = _go(doc, 'add_note', key='n1', text='BREAK SHARP EDGES')
    doc, _ = _go(doc, 'place_notes', id='notes1', sheet='s2', x=20, y=200)
    return doc


def test_file_name_is_the_part_number():
    assert drawingfile.file_name('PRT-0042') == 'PRT-0042.srdrawing'
    with pytest.raises(ValueError):
        drawingfile.file_name('  ')
    with pytest.raises(ValueError):
        drawingfile.file_name('PRT/0042')


def test_step_fingerprint_is_the_sha256_of_the_file(tmp_path):
    step = tmp_path / 'model.step'
    step.write_bytes(b'ISO-10303-21; not a real model')
    assert drawingfile.step_fingerprint(str(step)) == hashlib.sha256(step.read_bytes()).hexdigest()


def test_round_trip_keeps_everything_and_opens_without_the_step(tmp_path):
    doc = _drawing()
    step = tmp_path / 'model.step'
    step.write_bytes(b'ISO-10303-21; model A')
    path = tmp_path / drawingfile.file_name('PRT-0042')
    drawingfile.write_drawing_file(str(path), doc, step_path=str(step))
    raw = json.loads(path.read_text(encoding='utf-8'))
    assert raw['format'] == 'srdrawing' and raw['version'] == 0
    assert raw['source'] == {'step_name': 'model.step',
                             'step_sha256': hashlib.sha256(b'ISO-10303-21; model A').hexdigest(),
                             'model_sha256': drawingfile.model_fingerprint(str(step))}
    # Only views with lines are stored; a detail view is drawn from its parent's lines.
    assert sorted(raw['views']) == ['df:front', 'df:top']
    front = raw['views']['df:front']
    assert front['name'] == 'front' and front['style'] == 'visible'
    assert front['direction']['toward'] == pytest.approx([0.0, -1.0, 0.0])
    assert [ln['kind'] for ln in front['lines']] == ['poly', 'circle', 'arc', 'ellipse']
    assert front['lines'][1]['r'] == pytest.approx(5.1235, abs=1e-9)  # stored to 0.1 micron

    pdf_before = [c.items for c in render_sheets(DrawingDocument.from_dict(doc))]
    clear_view_geometry('df:')
    assert view_geometry('df:front') is None
    opened = drawingfile.read_drawing_file(str(path))
    assert opened['source']['step_name'] == 'model.step'
    assert opened['document'] == json.loads(json.dumps(doc))
    top = next(e for e in opened['document']['sheets'][0]['elements'] if e['id'] == 'v_top')
    assert top['link'] == {'parent': 'v_front', 'side': 'top', 'linked': True}
    assert view_geometry('df:front')['lines'][0]['pts'][2] == pytest.approx((80.0, 40.0))
    pdf_after = [c.items for c in render_sheets(DrawingDocument.from_dict(opened['document']))]
    assert len(pdf_after) == len(pdf_before) == 2
    assert [len(items) for items in pdf_after] == [len(items) for items in pdf_before]

    again = tmp_path / 'again.srdrawing'
    drawingfile.write_drawing_file(str(again), opened['document'], step_sha256=opened['source']['step_sha256'],
                                   step_name=opened['source']['step_name'],
                                   model_sha256=opened['source']['model_sha256'])
    assert again.read_text(encoding='utf-8') == path.read_text(encoding='utf-8')


def test_fingerprint_check_has_three_outcomes(tmp_path):
    doc = _drawing()
    step = tmp_path / 'model.step'
    step.write_bytes(b'model A')
    path = tmp_path / 'PRT-0042.srdrawing'
    drawingfile.write_drawing_file(str(path), doc, step_path=str(step))
    info = drawingfile.read_drawing_file(str(path), register=False)
    assert drawingfile.check_fingerprint(info, str(step)) == 'match'
    step.write_bytes(b'model B')
    assert drawingfile.check_fingerprint(info, str(step)) == 'changed'
    bare = tmp_path / 'bare.srdrawing'
    drawingfile.write_drawing_file(str(bare), doc)
    assert drawingfile.check_fingerprint(drawingfile.read_drawing_file(str(bare), register=False),
                                         str(step)) == 'unknown'


def test_reader_refuses_other_files(tmp_path):
    bad = tmp_path / 'x.srdrawing'
    bad.write_text(json.dumps({'format': 'something', 'version': 0}), encoding='utf-8')
    with pytest.raises(ValueError):
        drawingfile.read_drawing_file(str(bad))
    bad.write_text(json.dumps({'format': 'srdrawing', 'version': 99}), encoding='utf-8')
    with pytest.raises(ValueError):
        drawingfile.read_drawing_file(str(bad))


def test_commands_save_and_open_the_drawing_file(tmp_path):
    doc = _drawing()
    path = tmp_path / 'PRT-0042.srdrawing'
    doc, saved = _go(doc, 'save_drawing_file', path=str(path))
    assert saved['views'] == 2 and saved['path'] == str(path)
    clear_view_geometry('df:')
    fresh, opened = _go(None, 'open_drawing_file', path=str(path))
    assert opened['sheets'] == 2 and opened['views'] == 2
    assert fresh['properties']['pn'] == 'PRT-0042'
    assert view_geometry('df:top')['style'] == 'wireframe'
