"""ADR-142 (Daniel f1a 2026-12-14: SOLIDWORKS parity): the 3D explode window's "Use this angle" draws the exploded
view on the sheet from the window's own viewing direction, and a handle's arrows move the selected parts along a model
axis. ADR-147 (Daniel 2026-12-15): parts never turn in an exploded view; turns kept in an older drawing are dropped."""
import os

import pytest

from sheet2d.exploded import carry_edits, element_explode, set_steps
from test_explode_states import NO_LINES, _extent, _session, _view, boxes  # noqa: F401  (boxes is a fixture)
from test_exploded_views import _variant

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')
OLD_TURN = {'1': {'at': [25, 25, 20], 'r': [[0, 90]]}}


def test_a_new_record_has_no_turns_and_an_old_records_turns_are_dropped():
    ex = element_explode(_variant(), 1, 'k', 'sha')
    assert 'turns' not in ex
    ex['turns'] = dict(OLD_TURN)              # a drawing saved while turns existed (ADR-142)
    set_steps(ex, ex['paths'])
    assert 'turns' not in ex
    with pytest.raises(TypeError):
        set_steps(ex, ex['paths'], turns=OLD_TURN)   # nothing takes turns any more


def test_a_model_change_carries_no_turns():
    old = element_explode(_variant(), 1, 'k', 'sha')
    set_steps(old, old['paths'], edited={'1': 'Block'})
    old['turns'] = dict(OLD_TURN)
    new = element_explode(_variant(), 1, 'k', 'sha2')
    assert carry_edits(old, new, ['Pin', 'Block', 'Plate']) == []
    assert 'turns' not in new


@needs_screen
def test_the_engine_ignores_turns_kept_in_an_older_drawing(boxes, tmp_path, monkeypatch):
    ses = _session(boxes, tmp_path, monkeypatch)
    made = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0, 'view': 'front'})
    data = ses.command('explode_editor_data', {'id': made['id']})
    assert 'turns' not in data
    before = round(_extent(ses, made['id'])[3], 2)
    # Done with a stray `turns` (an old page) draws the parts unturned: the block's top stays where it was.
    ses.command('set_explode_steps', {'id': made['id'], 'paths': data['paths'], 'edited': {'1': 'Block'},
                                      'turns': OLD_TURN, 'lines': NO_LINES})
    assert 'turns' not in _view(ses, made['id'])['explode']
    assert round(_extent(ses, made['id'])[3], 2) == pytest.approx(before, abs=0.05)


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


def test_the_window_has_the_angle_button_and_the_move_handle_but_no_turning():
    here = os.path.dirname(os.path.abspath(__file__))
    static = os.path.join(here, '..', 'SRDrawing', 'drawing_editor', 'static')
    page = open(os.path.join(static, 'index.html'), encoding='utf-8').read()
    js = open(os.path.join(static, 'editor.js'), encoding='utf-8').read()
    bundle = open(os.path.join(static, 'explode-editor.js'), encoding='utf-8').read()
    assert 'id="x3d-angle"' in page
    assert 'viewAngle()' in js and 'args.angle' in js
    assert 'viewAngle' in bundle and 'buildHandle' in bundle
    for gone in ('id="x3d-turns"', 'id="x3d-unturn"', 'drag a ring'):
        assert gone not in page
    for gone in ('turns: r.turns', 'clearTurns(', 'st.turn'):
        assert gone not in js
    for gone in ('addTurn', 'clearTurns', 'placeTurns'):
        assert gone not in bundle
