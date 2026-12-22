"""Company logo in the title block (ADR-149, Daniel 2026-12-15): a picture, or the company name as plain text."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'SRDrawing'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'SRDrawing', 'drawing_editor'))

from sheet2d import formats  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.sample import build_sample  # noqa: E402

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 40"><rect width="200" height="40" fill="#c00"/></svg>'


@pytest.fixture(autouse=True)
def _formats(tmp_path, monkeypatch):
    monkeypatch.setenv(formats.FORMATS_ENV, str(tmp_path / 'fm'))


def test_the_whole_top_row_is_the_company_and_there_is_no_project_box():
    boxes = formats.default_template('B')['boxes']
    by = {b['field']: b for b in boxes}
    assert by['logo']['label'] == 'COMPANY' and 'project' not in by
    assert abs(by['logo']['w'] - by['title']['w']) < 1e-6 and by['logo']['x'] == by['title']['x']   # full width
    assert formats.field_text('logo', {'company': 'SPARK ROBOTIC'}) == 'SPARK ROBOTIC'


def test_a_saved_company_name_is_used_when_the_drawing_has_none():
    formats.save_company_identity(name='Spark Robotic')
    assert formats.field_text('logo', {}) == 'Spark Robotic'
    assert formats.field_text('logo', {'company': 'Other'}) == 'Other'


def test_a_saved_picture_is_fitted_into_the_logo_box_and_replaces_the_text():
    template = formats.template_for({}, 'B')
    assert not template.get('logo')
    formats.save_company_identity(logo_name='logo.svg', logo_data=SVG)
    template = formats.template_for({}, 'B')
    box = next(b for b in template['boxes'] if b['field'] == 'logo')
    logo = template['logo']
    assert logo['kind'] == 'svg' and logo['name'] == 'logo.svg'
    assert box['x'] <= logo['x'] and logo['x'] + logo['w'] <= box['x'] + box['w']
    assert box['y'] <= logo['y'] and logo['y'] + logo['h'] <= box['y'] + box['h']
    svg = formats.template_svg(template, {'company': 'SPARK ROBOTIC'})
    assert 'data-logo="1"' in svg and 'SPARK ROBOTIC' not in svg      # the picture is the logo, no text over it
    formats.save_company_identity(clear_logo=True)
    assert not formats.template_for({}, 'B').get('logo')


def test_the_picture_must_be_png_or_svg_and_small(tmp_path):
    with pytest.raises(ValueError, match='PNG or SVG'):
        formats.save_company_identity(logo_data='data:image/gif;base64,AAAA')
    with pytest.raises(ValueError, match='too big'):
        formats.save_company_identity(logo_data='data:image/png;base64,' + 'A' * (formats.LOGO_MAX_BYTES + 1))
    assert formats.company_identity() == {'name': formats.COMPANY_NAME}


def test_a_damaged_company_file_counts_as_none():
    path = formats.company_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write('{not json')
    assert formats.company_identity() == {'name': formats.COMPANY_NAME}
    assert not formats.template_for({}, 'B').get('logo')


def test_a_file_saved_before_names_had_a_default_still_prints_the_company():
    path = formats.company_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('{"logo": null}')
    assert formats.company_identity() == {'name': formats.COMPANY_NAME, 'logo': None}


def test_the_editor_command_saves_and_reports_it():
    from drawing_editor.session import Session
    ses = Session(build_sample())
    assert ses.command('company_logo', {}) == {'text': formats.COMPANY_NAME, 'has_picture': False, 'picture_name': ''}
    out = ses.command('company_logo', {'text': 'Spark Robotic'})
    assert out['text'] == 'Spark Robotic' and not out['has_picture']
    out = ses.command('company_logo', {'data': SVG, 'name': 'logo.svg'})
    assert out['has_picture'] and out['picture_name'] == 'logo.svg'
    assert ses.scene()['company_logo']['has_picture']
    assert not ses.command('company_logo', {'clear': True})['has_picture']


def test_a_name_cleared_on_purpose_stays_blank():
    formats.save_company_identity(name='')
    assert formats.company_identity()['name'] == ''


def test_the_generated_drawing_carries_the_company():
    doc = build_sample()
    d = doc if isinstance(doc, dict) else doc.to_dict()
    d = execute(d, 'set_title', {'field': 'company', 'value': 'ACME'})['document']
    assert execute(d, 'title_block', {'sheet': 's1'})['result']['company'] == 'ACME'
