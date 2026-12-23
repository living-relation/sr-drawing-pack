"""Steps too small to read get a line in Checks until a detail opens them up (handbuilt-cad DRAWING-RULES 48, ADR-240)."""
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.smallsteps import small_steps, step_checks
from sheet2d.viewsheet import register_view_geometry


def _poly(*pts):
    return [{'kind': 'poly', 'style': 'vis', 'pts': [a, b]} for a, b in zip(pts, pts[1:])]


def _lines(lip, gap=0.0):
    """The front of a 300 x 40 base with a lip step at u = 20; gap moves the low face away along the view."""
    return _poly((0, 0), (300, 0), (300, 40), (20, 40), (20, 40 - lip)) + _poly((20 - gap, 40 - lip), (0, 40 - lip), (0, 0))


def _doc(tag, lip=1.5, scale='1:2', gap=0.0, bom=False):
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': 'mm', 'source': 'fusion'})['document']
    key = register_view_geometry('ss-' + tag, {'name': 'front', 'extent': (0.0, 300.0, 0.0, 40.0), 'lines': _lines(lip, gap)})
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'front', 'x': 40, 'y': 120, 'w': 150, 'h': 20, 'geom': key,
                                      'label': 'FRONT', 'scale': scale})['document']
    doc['properties']['model_steps'] = [[2, 0.0], [2, 40.0 - lip], [2, 40.0]]
    if bom:
        doc = execute(doc, 'load_bom_components', {'components': [{'component_name': 'A', 'part_number': 'A', 'qty': 1}]})['document']
    return doc


def _steps(doc):
    return [round(s[0], 3) for s in small_steps(DrawingDocument.from_dict(doc))]


def test_a_lip_too_small_to_read_names_its_view_and_a_scale():
    from drawing_editor.session import Session
    doc = _doc('lip')
    (text, _sheet, view), = step_checks(DrawingDocument.from_dict(doc))
    assert text == 'a step of 1.5 in the front view on sheet 1 is too small to read at its scale: add a detail there, about 2:1'
    assert view['id'] == 'front'
    line, = [c for c in Session(doc).scene()['sheet_checks'] if 'too small to read' in c['text']]
    assert (line['id'], line['kind']) == ('front', 'view')


def test_what_can_be_read_or_is_no_step_is_not_listed():
    assert _steps(_doc('big', lip=4.0)) == []
    assert _steps(_doc('full', scale='1:1')) == []              # 1.5 mm apart on the sheet
    assert _steps(_doc('far', gap=15.0)) == []                  # the two faces do not meet: 7.5 mm apart along the view
    assert _steps(_doc('asm', bom=True)) == []                  # an assembly drawing gives no part sizes


def test_the_thickness_of_a_sheet_is_no_step():
    from sheet2d.sheetmetal import KEY
    doc = _doc('sheet')
    assert _steps(doc) == [1.5]
    doc['properties'][KEY] = {'facts': {'thickness': 1.5}, 'answers': {}}
    assert _steps(doc) == []


def test_a_detail_that_shows_the_step_clears_the_line():
    doc = _doc('cleared')
    assert _steps(doc) == [1.5]
    doc = execute(doc, 'add_detail_view', {'id': 'vd', 'sheet': 's1', 'parent': 'front', 'cx': 50, 'cy': 139, 'r': 6,
                                           'x': 250, 'y': 120, 'w': 60, 'h': 60, 'scale_mode': 'custom', 'scale': '2:1'})['document']
    assert _steps(doc) == [1.5]                                 # not drawn yet
    view = next(e for e in doc['sheets'][0]['elements'] if e['id'] == 'vd')
    view['geom'] = register_view_geometry('ss-detail', {'name': 'front', 'extent': (8.0, 32.0, 26.0, 50.0), 'lines': _lines(1.5),
                                                        'basis': [[0, -1, 0], [1, 0, 0], [0, 0, 1]]})
    assert _steps(doc) == []


def _lipped(folder, monkeypatch):
    """A Session on the new part drawing of a 900 x 180 x 120 block with a 1.5 mm lip along one end."""
    import json

    import pytest
    pytest.importorskip('OCP')
    monkeypatch.setenv('SRDP_CACHE', str(folder / 'cache'))
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt

    import generate_sheet
    import thread_parts
    from drawing_editor.session import Session
    from srdp_lifecycle.flow import write_work
    shape = BRepAlgoAPI_Cut(BRepPrimAPI_MakeBox(900.0, 180.0, 120.0).Shape(),
                            BRepPrimAPI_MakeBox(gp_Pnt(-1, -1, 118.5), gp_Pnt(60, 181, 121)).Shape()).Shape()
    step = str(folder / 'lip.step')
    thread_parts.write_step(step, [(shape, 'Lip')])
    (folder / 'occurrences.json').write_text(json.dumps({
        'document': 'Lip', 'length_units': 'mm', 'bodies': [{'key': 'a', 'name': 'Lip'}], 'parts': [],
        'placements': [{'key': 'a', 'occ': ''}]}))
    write_work(str(folder), {'step': step, 'records': [{'name': 'Lip', 'has_children': False}], 'render_mode': 'Quick Look'})
    return Session(generate_sheet.build_drawing(str(folder)), step=step)


def test_one_click_adds_the_detail_and_the_line_goes_away(tmp_path, monkeypatch):
    """ADR-248: Add detail in Checks draws the step enlarged in an empty place, as one undo step."""
    import pytest

    from drawing_editor.agent import _boxes
    ses = _lipped(tmp_path, monkeypatch)

    def asked():
        return [c for c in ses.scene()['sheet_checks'] if 'too small to read' in c['text']]
    line, = asked()
    assert line['detail'] is True
    made = ses.command('add_step_detail', {'id': line['id']})
    assert made['scale'] == '2:1' and ses.selected_view == made['id'] and ses.sheet_id == line['sheet']
    assert asked() == []
    boxes = [b for b in _boxes(ses) if b[4].split(' ')[-1] != made['id']]
    x0, y0, x1, y1 = next(b[:4] for b in _boxes(ses) if b[4] == 'view %s' % made['id'])
    assert not [b[4] for b in boxes if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0]
    with pytest.raises(ValueError, match='can be read now'):
        ses.command('add_step_detail', {'id': line['id']})
    ses.command('undo')
    assert len(asked()) == 1


def test_the_circle_takes_in_the_steps_beside_it_and_opens_the_smallest():
    from sheet2d.smallsteps import detail_for
    doc = _doc('two')
    view = doc['sheets'][0]['elements'][-1]
    lines = _poly((0, 0), (300, 0), (300, 40), (20, 40), (20, 38.5), (12, 38.5), (12, 37.9), (0, 37.9), (0, 0))
    view['geom'] = register_view_geometry('ss-two-steps', {'name': 'front', 'extent': (0.0, 300.0, 0.0, 40.0), 'lines': lines})
    doc['properties']['model_steps'] = [[2, 0.0], [2, 37.9], [2, 38.5], [2, 40.0]]
    got = detail_for(DrawingDocument.from_dict(doc), 'front')
    assert got['scale'] == '5:1'                                # 0.6 mm opened to 3 mm
    assert got['r'] == 2.5 and detail_for(DrawingDocument.from_dict(doc), 'other') is None
