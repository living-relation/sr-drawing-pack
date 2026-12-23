"""Title-block formats: edit the boxes, keep a logo, one template per sheet size."""
import os
import sys

import pytest

from sheet2d.commands import execute
from sheet2d.formats import (
    SIZES, add_box, attach_template, box_problems, cell_text, default_template, field_text, label_rect, load_template,
    move_box, remove_box, resize_box, save_template, set_logo, template_for, template_svg,
    two_line_place, value_place, value_size,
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
    assert material_lines(name, 34, 10, VALUE_H) == ['HP 3D HR CB PA 12']        # brackets too small to read there
    for short in ('Aluminum 6061 (T6)', 'Steel', ''):
        assert material_lines(short, 68, 10, VALUE_H) == [short]
    # no brackets: broken at a space before it is shrunk (handbuilt-cad `dwg.material_value`), shortest first line
    assert material_lines('Aluminum 6061-T6 Anodized Black Type II Class 2', 68, 10, VALUE_H) == [
        'Aluminum', '6061-T6 Anodized Black Type II Class 2']
    assert material_lines('Polyoxymethylenecopolymerblacknaturalgradeextruded', 68, 10, VALUE_H)[1:] == []


@pytest.mark.parametrize('size', sorted(SIZES))
@pytest.mark.parametrize('later', [False, True])
def test_every_value_stays_inside_its_own_box(size, later):
    """handbuilt-cad DRAWING-RULES 13a, 43 and 98 (ADR-241, ADR-258): 0.5 mm clear each side, and never over the label."""
    long = 'A VERY LONG VALUE THAT NO TITLE BLOCK BOX HOLDS AT ITS STANDARD SIZE, 2026-12-23'
    template = default_template(size, continuation=later)
    for box in template['boxes']:
        if box['field'] in ('angle', 'tol'):
            continue
        for value in ('AS SHOWN', long):
            left, bottom, w, h = value_place(box['w'], box['h'], value, 3.2, True)['rect']
            assert left >= 0.5 - 1e-6 and left + w <= box['w'] - 0.5 + 1e-6 and bottom >= 0, (box['id'], value)
            assert bottom + h <= label_rect(box['w'], box['h'], box['label'])[1]
        if box['field'] == 'material':
            for lines in (['3.00 x 15.00 COPPER C110', 'FLAT BAR, UNS C11000, ASTM B187'], [long, '(SPEC)']):
                put = two_line_place(box['w'], box['h'], lines)
                wide = [text_width_mm(t, put['size']) for t in lines]
                top = put['y'] + 2.6 * put['size']
                assert max(wide) <= box['w'] - 1.0 + 1e-6 and top < box['h']
                label = label_rect(box['w'], box['h'], 'MATERIAL')
                assert (box['w'] - wide[0]) / 2 > label[0] + label[2] or top <= label[1]
    assert box_problems(template, {'title': long, 'pn': long, 'scale': 'AS SHOWN'}, 2, 2) == []


USUAL = {'title': 'BRACKET', 'pn': 'ST185-FB-119', 'material': 'Aluminum 6061-T6', 'scale': 'AS SHOWN', 'units': 'in', 'rev': 'A',
         'size': 'B', 'date': '2026-12-23', 'drawn': 'DG', 'approved': 'DG', 'source': 'fb-119.step'}
LONG = dict(USUAL, title='FUSE BOX LOWER HOUSING ASSEMBLY, LEFT HAND, WITH COVER AND THREE GASKETS', pn='ST185-FB-100P-LONGER-NUMBER-FOR-ALL-SHEETS',
            material='HP 3D HR CB PA 12 (with HP Jet Fusion 580 Color 3D Printer)',
            source='a-very-long-model-file-name-for-the-fuse-box-lower-housing-assembly-left-hand-rev-c-with-cover-and-gaskets-2026.step')


def _printed(info, later, size='B'):
    """[(field, box, value asked for, how it prints)] of a format's boxes, the logo row with the owner's name."""
    out = []
    for box in default_template(size, continuation=later)['boxes']:
        value = '' if box['field'] in ('angle', 'tol') else field_text(box['field'], dict(info, has_date_box=True), 2 if later else 1, 14)
        if value:
            out.append((box['field'], box, value, cell_text(box['field'], box['w'], box['h'], value)))
    return out


@pytest.mark.parametrize('later', [False, True])
def test_usual_values_print_at_the_one_standard_size(later):
    """The owner, 2026-12-23: one size and font on every template (ADR-258)."""
    rows = _printed(USUAL, later)
    assert len(rows) == (13 if not later else 8)
    assert [(f, put['text'], put['size']) for f, _b, value, put in rows if put['size'] != value_size(f) or put['text'] != value] == []


@pytest.mark.parametrize('size', ['B', 'A', 'A4', 'D'])
@pytest.mark.parametrize('later', [False, True])
def test_a_value_changes_only_when_it_is_too_long_for_its_box(size, later):
    """It is broken into two lines or shrunk, whichever prints larger, and stays inside its box and off its label."""
    changed = {}
    for field, box, value, put in _printed(LONG, later, size):
        fits = text_width_mm(value, value_size(field), put['bold']) <= box['w'] - 1.0 + 1e-6
        assert fits == (put['text'] == value and put['size'] == value_size(field)), (field, put)
        assert max(text_width_mm(line, put['size'], put['bold']) for line in put['text'].split('\n')) <= box['w'] - 1.0 + 1e-6
        assert put['text'].replace('\n', ' ') == value
        if not fits:
            changed[field] = put['text'].count('\n')
    assert changed.get('pn') == 0 and (later or changed.get('title') == 1 and changed.get('material') == 1)
    if not later:
        title = next(put for field, _b, _v, put in _printed(LONG, later, 'B') if field == 'title')
        assert title['size'] > 3.4 and title['text'] == 'FUSE BOX LOWER HOUSING ASSEMBLY, LEFT\nHAND, WITH COVER AND THREE GASKETS'


def test_lines_the_engineer_broke_stay_and_a_break_before_a_bracket_wins():
    put = cell_text('title', 178.0, 14.0, 'FRAME\nLEFT HAND')
    assert put['text'] == 'FRAME\nLEFT HAND' and 3.4 < put['size'] < 4.6
    assert cell_text('title', 60.0, 14.0, 'HOUSING LOWER (LEFT HAND)')['text'] == 'HOUSING LOWER\n(LEFT HAND)'
    assert cell_text('scale', 26.0, 10.0, '') is None


def test_the_size_box_prints_just_the_letter():
    """handbuilt-cad template 4400b5550496, rule 43: `B`, not `B (11x17)`, on sheet 1 as on the strip."""
    for later in (False, True):
        assert [put['text'] for field, _b, _v, put in _printed(USUAL, later) if field.startswith('size')] == ['B']


def test_the_strips_box_widths():
    strip = {b['id']: b['w'] for b in default_template('B', continuation=True)['boxes']}
    assert (strip['scale'], strip['units'], strip['pn'], sum(strip.values())) == (27.0, 18.0, 45.0, 270.0)


def test_a_changed_format_whose_box_is_too_small_is_listed():
    template = resize_box(resize_box(default_template('B'), 'rev', 3, 10), 'units', 20, 4)
    found = box_problems(template, {'units': 'mm', 'rev': 'A'})
    assert found == ['the label REV is wider than its box', 'UNITS does not fit under its label']
