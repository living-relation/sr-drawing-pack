"""ADR-141 (Daniel f1a 2026-12-14: SOLIDWORKS Note parity): rich-text notes with bold, italic, underline, sizes,
superscript, subscript, bullets and drawing symbols, laid out by the engine into the sheet's own items so the screen
and the PDF print alike, with a leader tied to the model."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.canvas import Sheet  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.render import render_sheets  # noqa: E402
from sheet2d.richtext import draw_text_note, layout, normalize_paras, plain_text  # noqa: E402

PARAS = [
    {'runs': [{'t': 'NOTE: ', 'b': True}, {'t': 'break edges '}, {'t': '0.5', 'u': True}, {'t': ' max', 'i': True}]},
    {'bullet': True, 'runs': [{'t': '⌴⌀12 ↧6 ±0.1'}]},
    {'bullet': True, 'runs': [{'t': '10'}, {'t': '6', 'sup': True}, {'t': ' cycles, H'}, {'t': '2', 'sub': True},
                              {'t': 'O', 'h': 5}]},
]


def _doc(paras=PARAS, **extra):
    d = execute(None, 'add_sheet', {'id': 's1'})['document']
    args = dict({'sheet': 's1', 'x': 50, 'y': 200, 'paras': paras}, **extra)
    out = execute(d, 'place_text_note', args)
    return out['document'], out['result']


def _note(doc):
    return next(e for e in doc['sheets'][0]['elements'] if e.get('type') == 'text_note')


def test_paragraphs_are_checked_and_runs_of_one_look_join():
    got = normalize_paras([{'runs': [{'t': 'a', 'b': True}, {'t': 'b', 'b': True}, {'t': '', 'i': True},
                                     {'t': 'c', 'sup': True, 'sub': True, 'x': 1}]}])
    assert got == [{'bullet': False, 'runs': [{'t': 'ab', 'b': True}, {'t': 'c', 'sup': True}]}]
    assert normalize_paras(text='Line one\n- a bullet') == [
        {'bullet': False, 'runs': [{'t': 'Line one'}]}, {'bullet': True, 'runs': [{'t': 'a bullet'}]}]
    with pytest.raises(ValueError):
        normalize_paras([{'runs': [{'t': '  '}]}][:0])
    with pytest.raises(ValueError):
        normalize_paras([{'runs': [{'t': 'x', 'h': 50}]}])


def test_a_note_draws_its_styles_as_sheet_items():
    doc, result = _doc()
    assert result['text'].startswith('NOTE: break edges 0.5 max\n- ')
    sh = Sheet()
    draw_text_note(sh, _note(doc))
    texts = [it for it in sh.items if it[0] == 'tx']
    assert any(it[3].strip() == 'NOTE:' and it[8] for it in texts)                       # bold
    assert [it[3] for it in sh.items if it[0] == 'it'] == ['max']                  # italic, own item
    assert sum(1 for it in texts if it[3] == '•') == 2                        # two bullets
    six = next(it for it in texts if it[3] == '6')
    ten = next(it for it in texts if it[3] == '10')
    assert six[4] < ten[4] and six[2] > ten[2]                                    # superscript: smaller, raised
    two = next(it for it in texts if it[3] == '2')
    assert two[2] < six[2] - 1.0                                                  # subscript: lower
    big = next(it for it in texts if it[3] == 'O')
    assert big[4] == 5.0
    # underline: one thin line under "0.5"; counterbore and countersink are drawn as lines (no glyph)
    under = [it for it in sh.items if it[0] == 'pl' and it[2] == 'thin' and len(it[1]) == 2
             and abs(it[1][0][1] - it[1][1][1]) < 1e-9]
    assert under
    assert not any('⌴' in it[3] for it in texts)


def test_long_text_wraps_at_the_width_and_bullets_hang():
    words = {'bullet': True, 'runs': [{'t': 'word ' * 30}]}
    doc, _r = _doc([words], width=60)
    lines, box = layout(_note(doc))
    assert len(lines) > 3 and box[2] - box[0] <= 60.5
    assert lines[0]['bullet'] == 50.0 and all(ln['bullet'] is None for ln in lines[1:])
    assert {round(ln['pieces'][0][0], 3) for ln in lines} == {round(50 + 1.4 * 3.0, 3)}   # hanging indent


def test_the_screen_and_the_pdf_draw_the_same_items(tmp_path):
    doc, _r = _doc()
    sheet = render_sheets(DrawingDocument.from_dict(doc))[0]
    from sheet2d.scene import build_scene
    svg = build_scene(doc)['svg']
    assert 'skewX(-12)' in svg and '>max</text>' in svg
    from sheet2d.pdf import write_pdf
    path = str(tmp_path / 'note.pdf')
    assert write_pdf([sheet], path) == []                                          # every glyph drawn
    raw = open(path, 'rb').read()
    assert b'1 0 0.2126 1' in raw                                                  # the 12 degree italic slant                                              # the 12 degree italic slant


def test_a_leader_is_tied_to_the_model_and_follows_its_view():
    from test_anchored_dims import _plate  # an 80 x 40 plate's top view at 100, 100, 1:1
    doc = _plate('note-leader')
    view = next(e for e in doc['sheets'][0]['elements'] if e['id'] == 'v_top')
    tip = (float(view['x']), float(view['y']) + float(view['h']) / 2)   # on the view's left edge
    out = execute(doc, 'place_text_note', {'sheet': doc['sheets'][0]['id'], 'x': tip[0] - 40, 'y': tip[1] + 20,
                                           'text': 'SEE NOTE', 'ax': tip[0], 'ay': tip[1]})
    doc = out['document']
    assert out['result']['tied']
    el = _note(doc)
    doc = execute(doc, 'move_view', {'id': view['id'], 'x': float(view['x']) + 10})['document']
    moved = _note(doc)
    assert moved['ax'] == pytest.approx(el['ax'] + 10) and moved['x'] == pytest.approx(el['x'] + 10)
    sh = Sheet()
    draw_text_note(sh, moved)
    assert any(it[0] == 'tri' for it in sh.items)                                  # an arrow on the edge
    doc = execute(doc, 'move_text_note', {'id': moved['id'], 'leader': False})['document']
    assert 'ax' not in _note(doc) and 'anchors' not in _note(doc)


def test_the_editor_places_edits_and_undoes_a_note():
    from drawing_editor.session import Session
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    ses = Session(doc)
    made = ses.command('place_text_note', {'sheet': 's1', 'x': 40, 'y': 150, 'paras': PARAS})
    scene = ses.scene()
    note = scene['text_notes'][0]
    assert note['id'] == made['id'] and note['box'][0] == 40 and note['paras'][0]['runs'][0]['b']
    assert scene['note_options']['symbols'][0] == ['Diameter', '⌀']
    ses.command('move_text_note', {'id': made['id'], 'h': 5, 'x': 60})
    note = ses.scene()['text_notes'][0]
    assert note['h'] == 5 and note['x'] == 60
    ses.command('undo')
    ses.command('undo')
    assert ses.scene()['text_notes'] == []
    ses.command('place_text_note', {'x': 40, 'y': 150, 'text': 'NO SHEET GIVEN'})   # the editor's current sheet
    assert ses.scene()['text_notes'][0]['text'] == 'NO SHEET GIVEN'


def test_the_page_has_the_note_tool_and_toolbar():
    here = os.path.dirname(os.path.abspath(__file__))
    static = os.path.join(here, '..', 'SRDrawing', 'drawing_editor', 'static')
    page = open(os.path.join(static, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(static, 'editor.js'), encoding='utf-8').read()
    for cmd in ('bold', 'italic', 'underline', 'superscript', 'subscript', 'insertUnorderedList'):
        assert 'data-rt="%s"' % cmd in page
    assert 'id="note-tool"' in page and 'id="rt-size"' in page
    for needed in ("run('place_text_note'", "run('move_text_note'", 'rtParas', 'rtHtml'):
        assert needed in js


def test_plain_text_round_trip():
    assert plain_text(normalize_paras(text='A\n- b')) == 'A\n- b'
