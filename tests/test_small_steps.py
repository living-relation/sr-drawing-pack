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
