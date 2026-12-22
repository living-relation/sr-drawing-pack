"""ADR-190: the Checks tab names what does not fit, in the engineer's words, and never on a fresh, clean sheet."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _session(views):
    from drawing_editor.session import Session
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    doc = execute(DrawingDocument().to_dict(), 'add_sheet', {'size': 'B'})['document']
    sheet = doc['sheets'][0]['id']
    for ident, x, y, w, h in views:
        doc = execute(doc, 'place_view', {'sheet': sheet, 'id': ident, 'x': x, 'y': y, 'w': w, 'h': h,
                                          'label': ident[2:].upper(), 'kind': 'standard'})['document']
    return Session(doc)


def test_views_apart_are_no_problem():
    assert _session([('v_front', 40, 120, 60, 40), ('v_right', 130, 120, 60, 40)]).scene()['sheet_checks'] == []


def test_views_on_top_of_each_other_are_named_and_can_be_picked():
    got = _session([('v_front', 40, 120, 60, 40), ('v_right', 80, 130, 60, 40)]).scene()['sheet_checks']
    assert [c['text'] for c in got] == ['RIGHT is on top of FRONT']
    assert got[0]['id'] == 'v_right' and got[0]['kind'] == 'view'


def test_frames_that_only_just_meet_are_fine():
    assert _session([('v_front', 40, 120, 60, 40), ('v_right', 99, 120, 60, 40)]).scene()['sheet_checks'] == []


def test_a_view_on_the_title_block_or_over_the_border_is_named():
    texts = [c['text'] for c in _session([('v_front', 340, 20, 60, 40), ('v_top', 2, 120, 60, 40)]).scene()['sheet_checks']]
    assert 'FRONT is on the title block' in texts and 'TOP runs over the border' in texts


def test_a_click_on_a_check_finds_the_item():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, '..', 'SRDrawing', 'drawing_editor', 'static', 'editor.js'), encoding='utf-8') as f:
        js = f.read()
    assert 'function goTo(c)' in js and 'scene.sheet_checks' in js
