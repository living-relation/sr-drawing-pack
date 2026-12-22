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


def _box(template):
    return next(b for b in template['boxes'] if b['field'] == 'logo')


def test_a_spark_design_always_shows_the_spark_logo_on_every_sheet():
    """ADR-204: nothing saved before, on the PC, in the format or in the drawing, wins over it."""
    os.makedirs(formats.formats_dir())
    with open(os.path.join(formats.formats_dir(), 'company.json'), 'w', encoding='utf-8') as handle:
        handle.write('{"name": "Other", "logo": {"name": "old.svg", "data": "<svg/>"}}')
    d = attach({'properties': {'company': 'ACME'}}, formats.set_logo(formats.default_template('B'), 'old.svg', SVG))
    template = formats.template_for(d, 'B')
    assert not template['logo'] and formats.field_text('logo', {'company': 'ACME'}, static=_box(template)['text']) == 'SPARK ROBOTIC'
    assert formats.keep_spark_logo(SVG)
    for later in (False, True):
        template = formats.template_for(d, 'B', continuation=later)
        box, logo = _box(template), template['logo']
        assert logo['name'] == formats.LOGO_FILE and logo['data'] == SVG
        assert box['x'] <= logo['x'] and logo['x'] + logo['w'] <= box['x'] + box['w']
        assert box['y'] <= logo['y'] and logo['y'] + logo['h'] <= box['y'] + box['h']
    svg = formats.template_svg(template, {})
    assert 'data-logo="1"' in svg and 'SPARK ROBOTIC' not in svg      # the picture is the logo, no text over it


def attach(doc, template):
    return formats.attach_template(doc, template)


def test_a_logo_that_cannot_be_drawn_is_not_kept():
    for bad in ('', '<html></html>', '<svg', 'data:image/gif;base64,AAAA', '<svg>' + 'A' * formats.LOGO_MAX_BYTES):
        assert not formats.keep_spark_logo(bad)
    assert formats.spark_logo() is None


def test_the_drawing_file_carries_the_logo_to_a_pc_that_has_none(tmp_path):
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    doc = build_sample()
    doc = doc if isinstance(doc, dict) else doc.to_dict()
    formats.keep_spark_logo(SVG)
    path = str(tmp_path / 'a.srdrawing')
    write_drawing_file(path, doc)
    os.remove(os.path.join(formats.formats_dir(), formats.LOGO_FILE))
    assert formats.template_for(read_drawing_file(path)['document'], 'B')['logo']['data'] == SVG
    assert not formats.template_for(doc, 'B')['logo']


def test_only_a_customers_design_takes_another_name_or_logo():
    from drawing_editor.session import Session
    ses = Session(build_sample())
    formats.keep_spark_logo(SVG)
    assert ses.scene()['owner'] == {'name': 'SPARK ROBOTIC', 'picture': formats.LOGO_FILE, 'spark': True}
    theirs = SVG.replace('#c00', '#00c')
    with pytest.raises(ValueError, match='keeps the Spark logo'):
        ses.command('set_customer', {'data': theirs, 'picture': 'x.svg'})
    ses.command('set_customer', {'name': 'ACME'})
    template = formats.template_for(ses.doc, 'B')
    assert not template['logo'] and _box(template)['text'] == 'ACME'
    with pytest.raises(ValueError, match='PNG or SVG'):
        ses.command('set_customer', {'data': 'data:image/gif;base64,AAAA'})
    ses.command('set_customer', {'data': theirs, 'picture': 'acme.svg'})
    assert ses.scene()['owner'] == {'name': 'ACME', 'picture': 'acme.svg', 'spark': False}
    assert formats.template_for(ses.doc, 'B', continuation=True)['logo']['data'] == theirs
    ses.command('set_customer', {'clear': True})
    assert not ses.scene()['owner']['picture']
    ses.command('undo')
    ses.command('set_customer', {'name': ''})
    assert ses.scene()['owner']['spark'] and 'customer' not in ses.doc['properties']


def test_the_logo_comes_with_the_sign_in():
    from srdp_lifecycle import vault_client

    class Vault:
        svg = SVG

        def company_logo(self):
            return self.svg
    assert vault_client.keep_logo(Vault()) and formats.spark_logo() == SVG
    Vault.svg = None                                                   # an older server: the kept copy stays
    assert not vault_client.keep_logo(Vault()) and not vault_client.keep_logo(None) and formats.spark_logo() == SVG
