"""Title-block formats: edit the boxes, keep a logo, one template per sheet size."""
import os
import sys

import pytest

from sheet2d.commands import execute
from sheet2d.formats import (
    SIZES, add_box, attach_template, box_problems, default_template, field_text, label_rect, load_template,
    move_box, remove_box, resize_box, save_template, set_logo, template_for, template_svg,
    two_line_place, value_place,
)
from sheet2d.font import text_width_mm
from sheet2d.model import DrawingDocument, size_of
from sheet2d.render import render_sheets

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'dev'))
from title_editor import Editor  # noqa: E402


def _overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def test_values_sit_clear_of_labels():
    info = {
        'project': 'Spark Robotic / Rig 4', 'title': 'BRACKET', 'pn': 'SR-14',
        'rev': 'A', 'material': 'AL 6061', 'scale': '1:2', 'units': 'mm',
        'size': 'B', 'date': '2026-11-26', 'drawn': 'DL', 'drawn_date': '2026-11-26', 'approved': 'RB',
        'approved_date': '2026-11-27', 'source': 'FUSION',
    }
    for size in SIZES:
        tpl = default_template(size)
        for box in tpl['boxes']:
            if box['field'] in ('angle', 'tol', 'logo'):
                continue
            value = field_text(box['field'], info, 1, 1, box.get('text') or '')
            place = value_place(box['w'], box['h'], value, 4.6 if box['field'] == 'title' else 3.2, False)
            assert place is not None, box['id']
            assert not _overlap(label_rect(box['w'], box['h'], box['label']), place['rect']), box['id']
    sheet = next(b for b in default_template('B')['boxes'] if b['id'] == 'sheet')
    place = value_place(sheet['w'], sheet['h'], '1 OF 1', 3.2, False)
    label = label_rect(sheet['w'], sheet['h'], 'SHEET')
    assert place['rect'][1] + place['rect'][3] <= label[1]


def test_sizes_include_ansi_and_metric():
    for name in ('A', 'B', 'C', 'D', 'A4', 'A3', 'A2', 'A1', 'A0'):
        assert name in SIZES
    doc = DrawingDocument()
    assert size_of(doc, 'A3')['width'] == 420.0
    assert size_of(doc, 'D')['height'] == 558.8


def test_edit_boxes_logo_and_save(tmp_path):
    tpl = default_template('B')
    assert any(b['field'] == 'tol' for b in tpl['boxes'])
    assert any(b['label'] == 'COMPANY' for b in tpl['boxes'])
    tpl = move_box(tpl, 'tol', 30, 12)
    tpl = resize_box(tpl, 'tol', 80, 40)
    tol = next(b for b in tpl['boxes'] if b['id'] == 'tol')
    assert (tol['x'], tol['y'], tol['w'], tol['h']) == (30, 12, 80, 40)
    tpl = add_box(tpl, field='static', label='CAGE', text='1ABC2')
    assert any(b['label'] == 'CAGE' for b in tpl['boxes'])
    added = next(b for b in tpl['boxes'] if b['label'] == 'CAGE')
    tpl = remove_box(tpl, added['id'])
    assert all(b['label'] != 'CAGE' for b in tpl['boxes'])
    logo = set_logo(tpl, 'mark.svg', '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>')
    assert logo['logo']['kind'] == 'svg'
    path = tmp_path / 'B.json'
    save_template(logo, str(path))
    again = load_template(str(path))
    assert again['logo']['name'] == 'mark.svg'
    assert field_text('project', {'project': ''}) == ''
    assert field_text('project', {'project': 'Spark Robotic'}) == 'Spark Robotic'


def test_sheet_uses_the_template_for_its_size():
    doc = execute(None, 'add_sheet', {'id': 's1', 'size': 'B'})['document']
    tpl = add_box(default_template('B'), field='static', label='CAGE CODE', text='1ABC2')
    doc = attach_template(doc, tpl)
    # attach_template returns a dict; the document object needs the same formats.
    loaded = DrawingDocument.from_dict(doc)
    assert 'B' in loaded.formats
    texts = []
    for sh in render_sheets(loaded):
        texts.extend(it[3] for it in sh.items if it[0] == 'tx')
    blob = '\n'.join(texts)
    assert 'CAGE CODE' in blob and '1ABC2' in blob
    assert 'COMPANY' in blob and 'PROJECT' not in blob
    assert template_for(loaded, 'A3')['size'] == 'A3'
    svg = template_svg(tpl, {'title': 'BRACKET'})
    assert 'data-box="tol"' in svg and 'BRACKET' in svg


def test_editor_moves_a_box_and_remembers_the_size(tmp_path):
    editor = Editor(str(tmp_path))
    body = editor.command('boot', {})
    assert body['template']['size'] == 'B'
    assert 'COMPANY' in body['svg'] and 'PROJECT' not in body['svg']
    moved = editor.command('move', {'id': 'title', 'x': 40, 'y': 50})
    title = next(b for b in moved['template']['boxes'] if b['id'] == 'title')
    assert title['x'] == 40 and title['y'] == 50
    sized = editor.command('resize', {'id': 'title', 'w': 60, 'h': 18})
    title = next(b for b in sized['template']['boxes'] if b['id'] == 'title')
    assert title['w'] == 60 and title['h'] == 18
    editor.command('add', {'field': 'static', 'label': 'CAGE'})
    editor.command('save', {})
    fresh = Editor(str(tmp_path))
    loaded = fresh.command('size', {'size': 'B'})
    assert any(b['label'] == 'CAGE' for b in loaded['template']['boxes'])
    other = fresh.command('size', {'size': 'A3'})
    assert other['template']['size'] == 'A3'
    assert all(b['label'] != 'CAGE' for b in other['template']['boxes'])


def test_a_long_material_name_breaks_at_its_brackets_instead_of_shrinking():
    from sheet2d.formats import VALUE_H, material_lines
    name = 'HP 3D HR CB PA 12 (with HP Jet Fusion 580 Color 3D Printer)'
    assert material_lines(name, 68, 10, VALUE_H) == ['HP 3D HR CB PA 12', '(with HP Jet Fusion 580 Color 3D Printer)']
    assert material_lines(name, 40, 10, VALUE_H) == ['HP 3D HR CB PA 12']        # brackets too small to read there
    for short in ('Aluminum 6061 (T6)', 'Steel', ''):
        assert material_lines(short, 68, 10, VALUE_H) == [short]
    # no brackets: broken at a space before it is shrunk (handbuilt-cad `dwg.material_value`), shortest first line
    assert material_lines('Aluminum 6061-T6 Anodized Black Type II Class 2', 68, 10, VALUE_H) == [
        'Aluminum', '6061-T6 Anodized Black Type II Class 2']
    assert material_lines('Polyoxymethylenecopolymerblacknaturalgradeextruded', 68, 10, VALUE_H)[1:] == []


@pytest.mark.parametrize('size', sorted(SIZES))
@pytest.mark.parametrize('later', [False, True])
def test_every_value_stays_inside_its_own_box(size, later):
    """handbuilt-cad DRAWING-RULES 13a, 43 and 98 (ADR-241): 1 mm clear each side, and never over the label."""
    long = 'A VERY LONG VALUE THAT NO TITLE BLOCK BOX HOLDS AT ITS STANDARD SIZE, 2026-12-23'
    template = default_template(size, continuation=later)
    for box in template['boxes']:
        if box['field'] in ('angle', 'tol'):
            continue
        for value in ('AS SHOWN', long):
            left, bottom, w, h = value_place(box['w'], box['h'], value, 3.2, True)['rect']
            assert left >= 1.0 - 1e-6 and left + w <= box['w'] - 1.0 + 1e-6 and bottom >= 0, (box['id'], value)
            assert bottom + h <= label_rect(box['w'], box['h'], box['label'])[1]
        if box['field'] == 'material':
            for lines in (['3.00 x 15.00 COPPER C110', 'FLAT BAR, UNS C11000, ASTM B187'], [long, '(SPEC)']):
                put = two_line_place(box['w'], box['h'], lines)
                wide = [text_width_mm(t, put['size']) for t in lines]
                top = put['y'] + 2.6 * put['size']
                assert max(wide) <= box['w'] - 2.0 + 1e-6 and top < box['h']
                label = label_rect(box['w'], box['h'], 'MATERIAL')
                assert (box['w'] - wide[0]) / 2 > label[0] + label[2] or top <= label[1]
    assert box_problems(template, {'title': long, 'pn': long, 'scale': 'AS SHOWN'}, 2, 2) == []


def test_as_shown_prints_at_the_standard_size_on_the_strip():
    scale = next(b for b in default_template('B', continuation=True)['boxes'] if b['id'] == 'scale')
    assert scale['w'] == 24.0 and value_place(24.0, scale['h'], 'AS SHOWN', 3.2)['size'] > 2.7


def test_a_changed_format_whose_box_is_too_small_is_listed():
    template = resize_box(resize_box(default_template('B'), 'rev', 3, 10), 'units', 20, 4)
    found = box_problems(template, {'units': 'mm', 'rev': 'A'})
    assert found == ['the label REV is wider than its box', 'UNITS does not fit under its label']
