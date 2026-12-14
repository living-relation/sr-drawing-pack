"""ADR-142 (Daniel f1a 2026-12-14: SOLIDWORKS parity): the 3D explode window's "Use this angle" draws the exploded
view on the sheet from the window's own viewing direction, and its move-and-rotate handle turns parts about their own
centres; the engine turns the B-rep the same way before the part's steps."""
import os

import pytest

from sheet2d.exploded import _turn, carry_edits, element_explode, set_steps
from test_explode_states import NO_LINES, _extent, _session, _view, boxes  # noqa: F401  (boxes is a fixture)
from test_exploded_views import _variant

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')


def test_turns_are_checked_and_whole_turns_drop_out():
    assert _turn({'at': [1, 2, 3], 'r': [[0, 90], [2, 360]]}) == {'at': [1.0, 2.0, 3.0], 'r': [[0, 90.0]]}
    assert _turn({'at': [0, 0, 0], 'r': [[1, 720]]}) is None
    for bad in ({'at': [0, 0], 'r': []}, {'at': [0, 0, 0], 'r': [[3, 10]]}, {'at': [0, 0, 0], 'r': 'x'}, [1, 2]):
        with pytest.raises(ValueError):
            _turn(bad)
    ex = element_explode(_variant(), 1, 'k', 'sha')
    set_steps(ex, ex['paths'], turns={'1': {'at': [25, 25, 20], 'r': [[0, 90]]}})
    assert ex['turns'] == {'1': {'at': [25.0, 25.0, 20.0], 'r': [[0, 90.0]]}}
    set_steps(ex, ex['paths'])            # no turns given: the record keeps its own
    assert ex['turns']['1']['r'] == [[0, 90.0]]
    with pytest.raises(ValueError):
        set_steps(ex, ex['paths'], turns={'9': {'at': [0, 0, 0], 'r': [[0, 5]]}}) if ex.get('shown') else \
            set_steps(ex, ex['paths'], turns={'-1': {'at': [0, 0, 0], 'r': [[0, 5]]}})


def test_a_turned_part_keeps_its_turn_over_a_model_change_by_name():
    old = element_explode(_variant(), 1, 'k', 'sha')
    set_steps(old, old['paths'], edited={'1': 'Block'}, turns={'1': {'at': [25, 25, 20], 'r': [[2, 45]]}})
    new = element_explode(_variant(), 1, 'k', 'sha2')
    assert carry_edits(old, new, ['Pin', 'Block', 'Plate']) == []
    assert new['turns'] == {'1': {'at': [25.0, 25.0, 20.0], 'r': [[2, 45.0]]}}


@needs_screen
def test_the_engine_turns_a_part_about_its_centre_before_its_steps(boxes, tmp_path, monkeypatch):
    ses = _session(boxes, tmp_path, monkeypatch)
    made = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0, 'view': 'front'})
    data = ses.command('explode_editor_data', {'id': made['id']})
    assert data['turns'] == {}

    def top():
        # The block (solid 1, z 10..30, lifted 40) is the highest part: turned 90 degrees about X around its centre
        # it spans z 5..35, so the view's top edge rises by 5 mm (lines from the turned B-rep, not a picture).
        return round(_extent(ses, made['id'])[3], 2)

    before = top()
    ses.command('set_explode_steps', {'id': made['id'], 'paths': data['paths'], 'edited': {'1': 'Block'},
                                      'turns': {'1': {'at': [25, 25, 20], 'r': [[0, 90]]}}, 'lines': NO_LINES})
    assert _view(ses, made['id'])['explode']['turns']['1']['r'] == [[0, 90.0]]
    assert top() == pytest.approx(before + 5.0, abs=0.05)
    ses.command('undo')
    before = top()


@needs_screen
def test_use_this_angle_turns_the_sheet_view_in_the_same_undo_step(boxes, tmp_path, monkeypatch):
    ses = _session(boxes, tmp_path, monkeypatch)
    made = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0})
    before = _view(ses, made['id']).get('view')
    data = ses.command('explode_editor_data', {'id': made['id']})
    args = {'id': made['id'], 'paths': data['paths'], 'lines': NO_LINES}
    ses.command('set_explode_steps', dict(args, angle={'toward': [0, -1, 0], 'up': [0, 0, 1]}))
    assert _view(ses, made['id'])['view'] == 'front'
    ses.command('set_explode_steps', dict(args, angle={'toward': [0.5774, -0.5774, 0.5774], 'up': [0, 0.7071, 0.7071]}))
    assert _view(ses, made['id'])['view'].startswith('dir|')
    ses.command('undo')
    assert _view(ses, made['id'])['view'] == 'front'
    ses.command('undo')
    assert _view(ses, made['id']).get('view') == before
    with pytest.raises(ValueError):
        ses.command('set_explode_steps', dict(args, angle={'toward': [0, 0, 1], 'up': [0, 0, 1]}))
    with pytest.raises(ValueError):
        ses.command('set_explode_steps', {'state': 'st1', 'paths': {}, 'lines': NO_LINES,
                                          'angle': {'toward': [0, -1, 0], 'up': [0, 0, 1]}})


def test_the_window_has_the_angle_button_and_the_handle():
    here = os.path.dirname(os.path.abspath(__file__))
    static = os.path.join(here, '..', 'SRDrawing', 'drawing_editor', 'static')
    page = open(os.path.join(static, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(static, 'editor.js'), encoding='utf-8').read()
    bundle = open(os.path.join(static, 'explode-editor.js'), encoding='utf-8').read()
    for needed in ('id="x3d-angle"', 'id="x3d-turns"', 'id="x3d-unturn"'):
        assert needed in page
    for needed in ('viewAngle()', 'args.angle', 'turns: r.turns', 'clearTurns('):
        assert needed in js
    for needed in ('viewAngle', 'addTurn', 'clearTurns', 'placeTurns'):
        assert needed in bundle
