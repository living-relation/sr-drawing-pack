"""Numbered notes per sheet and their flags (ADR-098, ADR-180)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'SRDrawing'))

from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument, document_warnings, notes_with_auto, note_number  # noqa: E402
from sheet2d.scene import build_scene  # noqa: E402


def run(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


def two_sheets():
    doc, a = run(None, 'add_sheet', size='B')
    doc, b = run(doc, 'add_sheet')
    return doc, a['id'], b['id']


def printed(doc, sheet):
    d = DrawingDocument.from_dict(doc)
    return [n['text'] for n in notes_with_auto(d, next(s for s in d.sheets if s['id'] == sheet))]


def test_each_sheet_numbers_its_own_notes():
    doc, a, b = two_sheets()
    doc, one = run(doc, 'add_note', sheet=a, text='GENERAL')
    doc, two = run(doc, 'add_note', sheet=b, text='ONLY HERE')
    doc, three = run(doc, 'add_note', sheet=a, text='GENERAL TWO')
    assert (one['number'], two['number'], three['number']) == (1, 1, 2)
    assert printed(doc, a) == ['GENERAL', 'GENERAL TWO'] and printed(doc, b) == ['ONLY HERE']
    assert [sum(e['type'] == 'notes' for e in s['elements']) for s in doc['sheets']] == [1, 1]
    rows = build_scene(doc, b)['numbered_notes']['rows']
    assert [(r['number'], r['text'], r['auto']) for r in rows] == [(1, 'ONLY HERE', False)]


def test_a_note_first_typed_on_sheet_2_leaves_the_general_notes_on_sheet_1():
    doc, a, b = two_sheets()
    doc, _ = run(doc, 'add_note', sheet=b, text='ONLY HERE')
    doc, _ = run(doc, 'add_note', sheet=a, text='GENERAL')
    assert printed(doc, a) == ['GENERAL'] and printed(doc, b) == ['ONLY HERE']


def test_an_older_drawing_prints_the_same_list_wherever_its_block_stands():
    doc, a, b = two_sheets()
    doc, note = run(doc, 'add_note', text='OLD')
    doc, _ = run(doc, 'place_notes', sheet=b, x=20, y=90)
    assert printed(doc, b) == ['OLD']
    assert note_number(DrawingDocument.from_dict(doc), note['key']) == 1


def test_a_deleted_note_takes_its_flags_and_a_sheets_empty_block():
    doc, a, b = two_sheets()
    doc, note = run(doc, 'add_note', sheet=b, text='ONLY HERE')
    doc, flag = run(doc, 'place_note_flag', sheet=b, note_key=note['key'], x=100, y=150, ax=80, ay=140)
    assert flag['number'] == 1 and not [w for w in warnings(doc) if 'note flag' in w]
    doc, _ = run(doc, 'delete_note', key=note['key'])
    assert doc['sheets'][1]['elements'] == [] and doc['notes'] == []


def test_the_check_names_a_flag_whose_note_is_on_another_sheet():
    doc, a, b = two_sheets()
    doc, note = run(doc, 'add_note', sheet=a, text='GENERAL')
    doc, _ = run(doc, 'place_note_flag', sheet=b, note_key=note['key'], x=100, y=150, ax=80, ay=140)
    assert [w for w in warnings(doc) if 'its note is on another sheet' in w]


def test_a_removed_sheet_takes_its_own_notes():
    doc, a, b = two_sheets()
    doc, _ = run(doc, 'add_note', sheet=a, text='GENERAL')
    doc, _ = run(doc, 'add_note', sheet=b, text='ONLY HERE')
    doc, _ = run(doc, 'remove_sheet', id=b)
    assert [n['text'] for n in doc['notes']] == ['GENERAL']


def test_a_long_list_stays_inside_the_border():
    doc, a, _b = two_sheets()
    for i in range(14):
        doc, _ = run(doc, 'add_note', sheet=a, text='NOTE %d' % i)
    assert build_scene(doc, a)['numbered_notes']['box'][1] >= 10.0


def warnings(doc):
    return document_warnings(DrawingDocument.from_dict(doc))


def test_notes_never_print_over_a_table_on_a_full_sheet():
    """A sheet filled by views and a BOM: the first note goes over a view at worst, never over the BOM (AOI)."""
    from sheet2d.weldment import _bom_boxes, _notes_height
    doc, _a = run(None, 'add_sheet', size='B')
    sid = doc['sheets'][0]['id']
    rows = [{'component_name': 'Part %d' % i, 'name': 'Part %d' % i, 'part_number': 'P-%d' % i, 'qty': 1} for i in range(12)]
    doc = execute(doc, 'bom_from_components', {'sheet': sid, 'components': rows, 'replace': True,
                                               'anchor': 'bottom_left', 'continue_sheets': True})['document']
    doc = execute(doc, 'place_view', {'sheet': sid, 'view': 'front', 'x': 12, 'y': 62, 'w': 400, 'h': 200})['document']
    doc = execute(doc, 'add_note', {'sheet': sid, 'text': 'BREAK ALL SHARP EDGES.'})['document']
    d = DrawingDocument.from_dict(doc)
    el = next(e for e in d.sheets[0]['elements'] if e['type'] == 'notes')
    box = (el['x'], el['y'] - _notes_height(d, el['width'], d.sheets[0]), el['x'] + el['width'], el['y'])
    boxes = _bom_boxes(d, d.sheets[0])
    assert boxes and not any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in boxes)


def test_a_long_part_name_breaks_between_its_parts():
    from sheet2d.canvas import _wrap
    lines = _wrap('SFHCS_M6x1.0x16_A2-70_SS', 30.0, 2.0)
    assert len(lines) > 1 and ''.join(lines) == 'SFHCS_M6x1.0x16_A2-70_SS'
    assert all(line[-1] in '_-' for line in lines[:-1])
    assert ''.join(_wrap('A' * 60, 26.0, 2.0)) == 'A' * 60
