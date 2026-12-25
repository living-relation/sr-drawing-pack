"""The stamp map: where the vault writes REV, APPROVED BY and its date at release (ADR-126, IAP V4a)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'SRDrawing'))

from sheet2d.commands import execute  # noqa: E402
from sheet2d.formats import attach_template, default_template  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.pdf import MM  # noqa: E402
from sheet2d.render import render_sheets  # noqa: E402
from sheet2d.stampmap import stamp_map  # noqa: E402


def _doc(sheets=1, size='B'):
    doc = execute(None, 'add_sheet', {'id': 's1', 'size': size})['document']
    for n in range(2, sheets + 1):
        doc = execute(doc, 'add_sheet', {'id': 's%d' % n, 'size': size})['document']
    return DrawingDocument.from_dict(doc)


def _inside(item, box):
    x, y = item[1] * MM, item[2] * MM
    return box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]


def test_one_page_per_sheet_with_the_page_size_in_points():
    sm = stamp_map(_doc(2))
    assert sm['version'] == 1 and sm['unit'] == 'pt' and sm['origin'] == 'bottom-left'
    assert [p['page'] for p in sm['pages']] == [1, 2]
    assert abs(sm['pages'][0]['width'] - 431.8 * MM) < 0.01 and abs(sm['pages'][0]['height'] - 279.4 * MM) < 0.01


def test_sheet_one_has_rev_and_approved_and_the_continuation_sheet_only_rev():
    sm = stamp_map(_doc(2))
    assert set(sm['pages'][0]['fields']) == {'rev', 'approved', 'date', 'drawn', 'part_number'}
    assert sm['pages'][0]['fields']['date']['format'] == 'yyyy-mm-dd'
    assert set(sm['pages'][1]['fields']) == {'rev', 'part_number'}


def test_the_boxes_are_empty_in_the_pdf_content_before_release():
    doc = _doc(2)
    sm = stamp_map(doc)
    sheets = render_sheets(doc)
    for page, sheet in zip(sm['pages'], sheets):
        for name, f in page['fields'].items():
            assert f['blank'] is True
            texts = [it for it in sheet.items if it[0] == 'tx' and it[3] and _inside(it, f['box'])]
            # only the box's own label (small, at the top) may be inside; the value area holds nothing
            value_top = f['center'][1] + f['size']
            assert [t for t in texts if t[2] * MM < value_top and t[2] * MM > f['box'][1]] == [], name


def test_the_value_goes_inside_its_box_under_the_label():
    for size in ('A', 'B', 'D', 'A3'):
        sm = stamp_map(_doc(1, size))
        for name, f in sm['pages'][0]['fields'].items():
            x, y, w, h = f['box']
            cx, cy = f['center']
            assert x < cx < x + w and y < cy < y + h
            assert f['max_width'] <= w
            assert cy + f['size'] * 0.36 < y + h - 2.8 * MM          # below the label band (1 + 1.8 mm)
            assert cy - f['size'] * 0.36 > y
    assert sm['pages'][0]['fields']['rev']['bold'] is True


def test_a_field_already_filled_is_not_blank():
    doc = _doc()
    doc.properties['rev'] = 'B'
    doc.properties['approved'] = 'RB'
    doc.properties['approved_date'] = '2026-12-08'
    fields = stamp_map(doc)['pages'][0]['fields']
    assert fields['rev']['blank'] is False and fields['approved']['blank'] is False and fields['date']['blank'] is False
    assert fields['drawn']['blank'] is True
    doc.properties['drawn'] = 'DG'
    assert stamp_map(doc)['pages'][0]['fields']['drawn']['blank'] is False


def test_a_company_format_with_moved_boxes_moves_the_map_and_a_format_without_them_gives_none():
    doc = _doc()
    tpl = default_template('B')
    for b in tpl['boxes']:
        if b['field'] == 'rev':
            b['x'] += 5
    sm = stamp_map(DrawingDocument.from_dict(attach_template(doc.to_dict(), tpl)))
    base = stamp_map(doc)['pages'][0]['fields']['rev']['box'][0]
    assert abs(sm['pages'][0]['fields']['rev']['box'][0] - base - 5 * MM) < 0.01
    bare = dict(tpl, boxes=[b for b in tpl['boxes'] if b['field'] not in ('rev', 'approved', 'date', 'drawn')])
    none = stamp_map(DrawingDocument.from_dict(attach_template(doc.to_dict(), bare)))
    assert set(none['pages'][0]['fields']) <= {'part_number'}
