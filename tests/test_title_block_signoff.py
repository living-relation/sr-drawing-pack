"""Title block sign-off boxes (DRAWN, APPROVED BY), the logo box and the company's saved formats."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'SRDrawing'))

from sheet2d.commands import execute  # noqa: E402
from sheet2d.formats import (  # noqa: E402
    FORMATS_ENV, add_box, company_template, default_template, field_text, save_template, set_logo, template_for,
)
from sheet2d.model import DrawingDocument, resolved_title  # noqa: E402

WIDE_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 100"><rect width="600" height="100"/></svg>'


def test_sheet_one_has_drawn_and_approved_by_and_a_logo_box():
    for size in ('A', 'B', 'D', 'A3'):
        fields = [b['field'] for b in default_template(size)['boxes']]
        assert 'drawn' in fields and 'approved' in fields and 'logo' in fields
        assert fields.index('drawn') < fields.index('approved') < fields.index('date')    # Daniel 2026-12-22
        assert not any('CHECK' in (b.get('label') or '') for b in default_template(size)['boxes'])
    labels = {b['field']: b['label'] for b in default_template('B')['boxes']}
    assert labels['approved'] == 'APPROVED BY'
    assert labels['angle'] == ''   # the symbol and 3RD ANGLE say it; no word PROJECTION (Daniel 2026-12-14)


def test_sign_off_boxes_show_initials_only():
    info = {'drawn': 'DG', 'approved': 'RB', 'approved_date': '2026-12-08'}
    assert field_text('drawn', info) == 'DG'
    assert field_text('approved', info) == 'RB'
    assert field_text('approved', {'approved_date': '2026-12-08'}) == ''
    assert field_text('drawn', {'drawn': 'DG'}) == 'DG'


def test_the_date_box_shows_the_approval_date_and_never_the_drawn_date():
    """Daniel 2026-12-24: "There is no date for drawn by we don't need it." (ADR-306)"""
    from sheet2d.canvas import Sheet
    from sheet2d.formats import draw_template
    info = {'drawn': 'DG', 'drawn_date': '2026-12-22', 'approved': 'RB', 'approved_date': '2026-12-23'}
    texts = []
    sheet = Sheet()
    sheet.txt = lambda x, y, text, **kw: texts.append(text)
    draw_template(sheet, default_template('B'), info, 1, 1)
    assert 'DG' in texts and 'RB' in texts and texts.count('2026-12-23') == 1 and not any('2026-12-22' in t for t in texts)
    assert field_text('date', {'drawn': 'DG', 'drawn_date': '2026-12-22', 'date': '2026-12-22'}) == ''      # an older drawing's


def test_the_logo_fits_the_logo_box_and_keeps_its_shape():
    tpl = set_logo(default_template('B'), 'spark.svg', WIDE_SVG)
    cell = next(b for b in tpl['boxes'] if b['field'] == 'logo')
    logo = tpl['logo']
    assert abs(logo['w'] / logo['h'] - 6.0) < 1e-6
    assert cell['x'] < logo['x'] and logo['x'] + logo['w'] < cell['x'] + cell['w']
    assert cell['y'] < logo['y'] and logo['y'] + logo['h'] < cell['y'] + cell['h']


def test_the_company_format_is_used_when_the_drawing_has_none(tmp_path, monkeypatch):
    monkeypatch.setenv(FORMATS_ENV, str(tmp_path))
    assert company_template('B') is None
    saved = add_box(default_template('B'), field='static', label='CAGE CODE', text='1ABC2')
    save_template(saved, str(tmp_path / 'B.json'))
    assert any(b['label'] == 'CAGE CODE' for b in template_for(None, 'B')['boxes'])
    assert not any(b['label'] == 'CAGE CODE' for b in template_for(None, 'B', continuation=True)['boxes'])
    (tmp_path / 'B-continuation.json').write_text('not json')
    assert template_for(None, 'B', continuation=True)['kind'] == 'continuation'


def test_drawn_by_comes_from_rev_a_and_date_waits_for_approval():
    doc = DrawingDocument.from_dict(execute(None, 'add_sheet', {'id': 's1', 'size': 'B'})['document'])
    doc.revlog = [{'rev': 'A', 'desc': 'RELEASED', 'by': 'DG', 'date': '2026-12-06'}]
    info = resolved_title(doc, doc.sheets[0], 1, 1)
    assert info['drawn'] == 'DG' and field_text('date', info) == ''


def test_approved_by_takes_initials_only():
    doc = execute(None, 'add_sheet', {'id': 's1', 'size': 'B'})['document']
    out = execute(doc, 'set_title', {'field': 'approved', 'value': 'rb'})
    assert out['result']['value'] == 'RB'
    with pytest.raises(ValueError):
        execute(doc, 'set_title', {'field': 'approved', 'value': 'Claude'})


def test_template_follows_the_model_unit_and_has_standard_sizes_and_no_surface_finish():
    """Daniel 2026-12-14/15: UNITS and the tolerance note follow the model's unit (never fixed to inches or mm);
    DRAWN BY, DESCRIPTION, no PROJECTION word, no surface finish, one value size."""
    from sheet2d import annotate, canvas, formats
    assert field_text('units', {'units': 'in'}) == 'inches' and field_text('units', {'units': 'mm'}) == 'mm'
    assert field_text('units', {}) == '' and field_text('units', {'units': ''}) == ''   # blank until read
    assert formats.value_size('pn') == formats.value_size('units') == formats.VALUE_H
    assert formats.value_size('source') == formats.SOURCE_H < formats.VALUE_H < formats.TITLE_H
    labels = {b['field']: b['label'] for b in default_template('B')['boxes']}
    assert labels['drawn'] == 'DRAWN BY' and labels['angle'] == '' and labels['title'] == 'DESCRIPTION'
    assert annotate.block_text({'units': 'in'}).startswith('DIMENSIONS ARE IN INCHES')
    assert annotate.block_text({'units': 'mm'}).startswith('DIMENSIONS ARE IN MILLIMETERS')
    assert annotate.block_text({}).split('\n') == ['UNITS NOT SET: SEE MODEL', 'TOLERANCES:', '  ANGLES ±1°',
                                                   'INTERPRET PER ASME Y14.5-2018']   # unit unknown: no guess
    assert 'SURFACE FINISH' not in annotate.block_text({}) + canvas.default_tol()
    assert '.X    ±.1' in annotate.block_text({'units': 'in'}) and 'ANGLES ±1°' in annotate.block_text({'units': 'in'})
    assert 'ISO' not in annotate.block_text({'units': 'mm'}).replace('INTERPRET', '') and 'X.X   ±0.3' in annotate.block_text({'units': 'mm'})


def test_description_leaves_out_the_part_number():
    """Daniel 2026-12-15: a number appears only in the part number box, never repeated in the description."""
    from generate_sheet import description_of
    assert description_of('FH-200 Filament Holder Assembly v3', 'ASY-0004') == 'Filament Holder Assembly'
    assert description_of('FH-200_Filament_Holder_Assembly_revA', 'FH-200') == 'Filament Holder Assembly'
    assert description_of('FH-200 Filament Holder Assembly', '') == 'FH-200 Filament Holder Assembly'
    assert description_of('Filament Holder', 'ASY-0004') == 'Filament Holder'


def test_source_is_the_models_full_file_name():
    """Daniel 2026-12-15: SOURCE is tied to the model's full file name, not the STEP copy's name."""
    from generate_sheet import source_file_name
    assert source_file_name('FH-200 Filament Holder Assembly v3') == 'FH-200 Filament Holder Assembly.f3d'
    assert source_file_name('Bracket') == 'Bracket.f3d' and source_file_name('') == ''
