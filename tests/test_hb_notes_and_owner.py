"""handbuilt-cad rules 19 and 43 as SR Drawing keeps them (ADR-233): no edge note of its own, the engineer's note word
for word, and no Spark logo on a design that carries another name."""
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'SRDrawing'))

from sheet2d import formats  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.sample import build_sample  # noqa: E402

# handbuilt-cad drawing/part.py EDGE_NOTE
EDGE_NOTE = re.compile(r"\b(BREAK\b.*\bEDGES?|EDGES?\b.*\bBREAK|SHARP\s+EDGES?|DEBURR|DE-BURR|CHAMFER\s+ALL|ALL\s+EDGES|BURRS?\b)",
                       re.I)
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 2"><path d="M0 0h10v2z" fill="#c00"/></svg>'


def test_no_note_sr_drawing_writes_is_about_edges():
    folder = os.path.join(ROOT, 'SRDrawing', 'sheet2d')
    for name in sorted(os.listdir(folder)):
        if name.endswith('.py'):
            with open(os.path.join(folder, name), encoding='utf-8') as handle:
                strings = re.findall(r"'([A-Z][^'\n]{5,})'", handle.read())
            assert not [t for t in strings if t.isupper() and EDGE_NOTE.search(t)], name


def test_an_engineers_note_keeps_every_word():
    text = 'DEBURR ALL EDGES. DO NOT REMOVE THE TIN.'
    doc = build_sample()
    doc = execute(doc, 'add_note', {'sheet': doc['sheets'][0]['id'], 'text': text})['document']
    assert text in str(doc)


def test_a_personal_design_carries_its_own_name_and_no_spark_logo(tmp_path, monkeypatch):
    monkeypatch.setenv(formats.FORMATS_ENV, str(tmp_path))
    from drawing_editor.session import Session
    ses = Session(build_sample())
    formats.keep_spark_logo(SVG)
    assert formats.template_for(ses.doc, 'B')['logo']
    ses.command('set_customer', {'name': 'GARAGE PROJECT'})
    for later in (False, True):
        assert not formats.template_for(ses.doc, 'B', continuation=later)['logo']
    assert ses.scene()['owner'] == {'name': 'GARAGE PROJECT', 'picture': '', 'spark': False}
