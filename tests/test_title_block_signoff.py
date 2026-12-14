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
        assert 'date' not in fields
        assert not any('CHECK' in (b.get('label') or '') for b in default_template(size)['boxes'])
    labels = {b['field']: b['label'] for b in default_template('B')['boxes']}
    assert labels['approved'] == 'APPROVED BY'
    assert labels['angle'] == ''   # the symbol and 3RD ANGLE say it; no word PROJECTION (Daniel 2026-12-14)


def test_sign_off_boxes_show_initials_then_date():
    info = {'drawn': 'DG', 'drawn_date': '2026-12-06', 'approved': 'RB', 'approved_date': '2026-12-08'}
    assert field_text('drawn', info) == 'DG  2026-12-06'
    assert field_text('approved', info) == 'RB  2026-12-08'
    assert field_text('approved', {'approved_date': '2026-12-08'}) == ''
    assert field_text('drawn', {'drawn': 'DG'}) == 'DG'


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


def test_drawn_date_comes_from_rev_a():
    doc = DrawingDocument.from_dict(execute(None, 'add_sheet', {'id': 's1', 'size': 'B'})['document'])
    doc.revlog = [{'rev': 'A', 'desc': 'RELEASED', 'by': 'DG', 'date': '2026-12-06'}]
    info = resolved_title(doc, doc.sheets[0], 1, 1)
    assert info['drawn'] == 'DG' and info['drawn_date'] == '2026-12-06'


def test_approved_by_takes_initials_only():
    doc = execute(None, 'add_sheet', {'id': 's1', 'size': 'B'})['document']
    out = execute(doc, 'set_title', {'field': 'approved', 'value': 'rb'})
    assert out['result']['value'] == 'RB'
    with pytest.raises(ValueError):
        execute(doc, 'set_title', {'field': 'approved', 'value': 'Claude'})


def test_template_defaults_are_inches_with_standard_sizes_and_no_surface_finish():
    """Daniel 2026-12-14: inches by default, DRAWN BY, no PROJECTION word, no surface finish, one value size."""
    from sheet2d import annotate, canvas, formats
    assert field_text('units', {}) == 'inches' and field_text('units', {'units': 'mm'}) == 'mm'
    assert formats.value_size('pn', 'ASY-0004') == formats.value_size('units') == formats.VALUE_H
    assert formats.value_size('source', 'x.step') == formats.SOURCE_H < formats.VALUE_H < formats.TITLE_H
    labels = {b['field']: b['label'] for b in default_template('B')['boxes']}
    assert labels['drawn'] == 'DRAWN BY' and labels['angle'] == ''
    assert annotate.units_key(None) == 'in' and annotate.block_text({}).startswith('DIMENSIONS ARE IN INCHES')
    assert 'SURFACE FINISH' not in annotate.block_text({}) + canvas.DEFAULT_TOL
    assert '.X ±.1' in canvas.DEFAULT_TOL and 'ANGLES ±1°' in canvas.DEFAULT_TOL
