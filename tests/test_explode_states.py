"""Hidden parts and saved explode states (X4a, ADR-131): the 3D explode window hides parts; a state keeps a name,
hidden parts, steps and line choices in the drawing; a state placed on the sheet makes a view, and a change to the
state draws all its views again."""
import pytest

from sheet2d.commands import execute
from sheet2d.exploded import carry_edits, drawn_of, element_explode
from test_exploded_views import _boxes_step, _variant


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


@pytest.fixture(scope='module')
def boxes(tmp_path_factory):
    return _boxes_step(str(tmp_path_factory.mktemp('st') / 'boxes.step'))


def _session(step, tmp_path, monkeypatch):
    from drawing_editor.session import Session
    from sheet2d.viewsheet import clear_view_geometry
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    clear_view_geometry()
    doc, _ = _go(None, 'add_sheet')
    ses = Session(doc, step=step)
    ses.explode.start(wait=True)
    ses.command('explode_plan', {'plan': {'version': 1, 'model': 'k', 'parts': 3, 'variants': [_variant()]}})
    return ses


def _view(ses, vid):
    from drawing_editor import links
    return links.find_view(ses.doc, vid)[1]


def _extent(ses, vid):
    from sheet2d.viewsheet import view_geometry
    return view_geometry(_view(ses, vid)['geom'])['extent']


def _nlines(ses, vid):
    from sheet2d.viewsheet import view_geometry
    lines = view_geometry(_view(ses, vid)['geom'])['lines']
    return sum(len(v) for v in lines.values()) if isinstance(lines, dict) else len(lines)


NO_LINES = {'simple': [], 'all': []}


def test_hidden_parts_are_left_out_and_carried_over_a_model_change_by_name():
    ex = element_explode(_variant(), 1, 'k', 'sha')
    assert drawn_of(ex, 3) is None
    ex['hidden'] = [1]
    assert drawn_of(ex, 3) == [0, 2]
    ex['shown'] = [1, 2]
    assert drawn_of(ex, 3) == [2]
    old = element_explode(_variant(), 1, 'k', 'sha')
    old['hidden'], old['hidden_names'] = [2], {'2': 'Pin'}
    new = element_explode(_variant(), 1, 'k', 'sha2')
    # The new model lists the parts in another order: the Pin is solid 0 now.
    assert carry_edits(old, new, ['Pin', 'Plate', 'Block']) == []
    assert new['hidden'] == [0] and new['hidden_names'] == {'0': 'Pin'} and new['lines_stale']


def test_hiding_a_part_draws_the_view_without_it(boxes, tmp_path, monkeypatch):
    from sheet2d.model import DrawingDocument
    from sheet2d.partpick import part_at
    ses = _session(boxes, tmp_path, monkeypatch)
    made = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0})
    before = _nlines(ses, made['id'])
    data = ses.command('explode_editor_data', {'id': made['id']})
    assert data['hidden'] == [] and data['state'] is None
    # Hide the Pin (solid 2): the view is drawn again without its edges.
    ses.command('set_explode_steps', {'id': made['id'], 'paths': data['paths'], 'picks': {}, 'edited': {},
                                      'hidden': [2], 'hidden_names': {'2': 'Pin'}, 'lines': NO_LINES})
    el = _view(ses, made['id'])
    assert el['explode']['hidden'] == [2] and el['explode']['hidden_names'] == {'2': 'Pin'}
    assert 0 < _nlines(ses, made['id']) < before
    # A hidden part takes no balloon: nothing of it is on the view to click.
    from sheet2d.partpick import _frame, _geom, picture
    ids, _e, _n = picture(boxes, el, _geom(el))
    assert 2 not in set(ids.ravel().tolist()) and 1 in set(ids.ravel().tolist())
    with pytest.raises(ValueError):
        ses.command('set_explode_steps', {'id': made['id'], 'paths': {}, 'hidden': [7], 'lines': NO_LINES})
    del part_at, DrawingDocument, _frame


def test_a_saved_state_makes_views_and_a_change_redraws_every_view_of_it(boxes, tmp_path, monkeypatch):
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    ses = _session(boxes, tmp_path, monkeypatch)
    v1 = ses.command('place_exploded_view', {'variant': 'all', 'x': 150.0, 'y': 150.0})['id']
    data = ses.command('explode_editor_data', {'id': v1})
    # Done with "Save as new state": the view joins the new state.
    got = ses.command('set_explode_steps', {'id': v1, 'paths': data['paths'], 'picks': {'1': False},
                                            'pick_names': {'1': 'Block'}, 'edited': {}, 'hidden': [2],
                                            'hidden_names': {'2': 'Pin'}, 'lines': NO_LINES, 'line_mode': 'off',
                                            'new_state': 'Step 1: block off'})
    sid = got['state']
    summary = ses.explode.summary(ses.doc)
    assert [s['name'] for s in summary['states']] == ['Step 1: block off'] and summary['states'][0]['on_sheet']
    assert _view(ses, v1)['label'] == 'Step 1: block off' and _view(ses, v1)['explode']['state'] == sid
    # The state, dragged onto the sheet, makes a second view with the same hidden parts, picks and line choice.
    v2 = ses.command('place_exploded_view', {'state': sid, 'x': 320.0, 'y': 150.0})['id']
    el2 = _view(ses, v2)
    assert el2['explode']['hidden'] == [2] and el2['explode']['picks'] == {'1': False}
    assert el2['explode_lines'] == 'off' and el2['label'] == 'Step 1: block off'
    e1 = _extent(ses, v2)
    # The state is opened and changed on its own (no view): both views take the new steps and are drawn again.
    sdata = ses.command('explode_editor_data', {'state': sid})
    assert sdata['state'] == {'id': sid, 'name': 'Step 1: block off'} and sdata['hidden'] == [2]
    got = ses.command('set_explode_steps', {'state': sid, 'paths': {'1': [[0, 0, 150]]}, 'picks': {},
                                            'edited': {'1': 'Block'}, 'hidden': [2], 'hidden_names': {'2': 'Pin'},
                                            'lines': NO_LINES})
    assert sorted(got['views']) == sorted([v1, v2])
    for vid in (v1, v2):
        assert _view(ses, vid)['explode']['moves']['1'] == [0.0, 0.0, 150.0]
    e2 = _extent(ses, v2)
    assert e2[3] - e2[2] > e1[3] - e1[2] + 50          # drawn again, taller
    # One undo puts both views and the state back.
    ses.command('undo', {})
    assert _view(ses, v2)['explode']['moves']['1'] == [0.0, 0.0, 40.0]
    ses.command('redo', {}) if hasattr(ses, 'redo') else None
    # Rename shows on the views; the drawing file keeps the state.
    ses.command('rename_explode_state', {'state': sid, 'name': 'Block off'})
    assert _view(ses, v1)['label'] == 'Block off'
    path = str(tmp_path / 's.srdrawing')
    write_drawing_file(path, ses.doc, step_path=boxes)
    again = read_drawing_file(path)['document']
    assert [s['name'] for s in again['properties']['explode_states']] == ['Block off']
    # Delete: the views stay, as plain exploded views.
    ses.command('delete_explode_state', {'state': sid})
    assert ses.explode.summary(ses.doc)['states'] == []
    assert 'state' not in _view(ses, v1)['explode'] and _view(ses, v1)['explode']['hidden'] == [2]
    with pytest.raises(ValueError):
        ses.command('set_explode_steps', {'state': sid, 'paths': {}, 'lines': NO_LINES})


def test_save_to_vault_sends_the_states_and_their_3d_copy_for_sparkcad(boxes, tmp_path, monkeypatch):
    """ADR-136: the named states go to the vault as <name>.explode-states.json with the 3D copy they were made on,
    in the format sparkCAD's viewer reads (part p<i> = solid i, plans as explode-file.ts StoredPlan)."""
    import hashlib
    import json
    import os
    from drawing_editor import explode_export
    from srdp_lifecycle import package
    ses = _session(boxes, tmp_path, monkeypatch)
    pdf = tmp_path / 'out' / 'ASY-0001.pdf'
    pdf.parent.mkdir()
    pdf.write_bytes(b'%PDF-1.4\n')
    assert ses._explode_pair({'drawing_pdf': str(pdf)}) == ''          # no state: nothing sent, nothing said
    v1 = ses.command('place_exploded_view', {'variant': 'all', 'x': 150.0, 'y': 150.0})['id']
    data = ses.command('explode_editor_data', {'id': v1})
    ses.command('set_explode_steps', {'id': v1, 'paths': data['paths'], 'picks': {'1': False},
                                      'pick_names': {'1': 'Block'}, 'edited': {}, 'hidden': [2],
                                      'hidden_names': {'2': 'Pin'}, 'lines': NO_LINES, 'line_mode': 'off',
                                      'turns': {'1': {'at': [25, 25, 20], 'r': [[2, 30]]}},
                                      'new_state': 'Block off'})
    files = {'drawing_pdf': str(pdf)}
    assert ses._explode_pair(files) == ''
    assert os.path.basename(files['explode_copy']) == 'ASY-0001.explode.glb'
    assert os.path.basename(files['explode_states']) == 'ASY-0001.explode-states.json'
    assert all(package.role_fits(r, files[r]) for r in ('explode_copy', 'explode_states'))
    with open(files['explode_states'], encoding='utf-8') as f:
        got = json.load(f)
    with open(files['explode_copy'], 'rb') as f:
        copy_sha = hashlib.sha256(f.read()).hexdigest()
    assert got['schema'] == 'sparkcad-explode-states' and got['version'] == 1 and got['parts'] == 3
    assert got['copy'] == 'ASY-0001.explode.glb' and got['copy_sha256'] == copy_sha
    assert got['step_sha256'] == ses.explode.sha
    st, = got['states']
    assert st['name'] == 'Block off' and st['line_mode'] == 'off'
    assert st['hidden'] == ['p2'] and st['picks'] == [['p1', False]]
    plan = st['plan']
    assert dict((k, v) for k, v in plan['offsets'])['p1'] == [0.0, 0.0, 40.0]
    assert dict((k, v) for k, v in plan['paths'])['p1'] == [[0.0, 0.0, 40.0]]
    assert 'p2' not in dict(plan['paths'])                         # a hidden part has no steps in the viewer
    assert st['turns'] == [['p1', {'at': [25.0, 25.0, 20.0], 'r': [[2, 30.0]]}]]     # ADR-142: turns travel too
    # A state planned on another version of the model is not sent.
    ses.doc['properties']['explode_states'][0]['explode']['step'] = '0' * 64
    assert explode_export.write_pair(ses.doc, ses.explode.copy, ses.explode.sha, str(tmp_path / 'x'), 'A') is None


def test_the_states_file_carries_turns_of_drawn_parts_only():
    """ADR-142: each drawn, turned part's turns go into the states file for sparkCAD's viewer; a hidden part's and an
    empty turn are left out, and a state with no turns writes an empty list."""
    from drawing_editor.explode_export import state_entry
    ex = element_explode(_variant(), 1, 'k', 'sha')
    ex['hidden'] = [2]
    ex['turns'] = {'2': {'at': [0, 0, 0], 'r': [[0, 90]]}, '0': {'at': [1, 2, 3], 'r': [[0, 90], [2, -15.5]]},
                   '1': {'at': [0, 0, 0], 'r': []}}
    got = state_entry({'id': 'st1', 'name': 'Turned', 'explode': ex}, 3)
    assert got['turns'] == [['p0', {'at': [1.0, 2.0, 3.0], 'r': [[0, 90.0], [2, -15.5]]}]]
    ex.pop('turns')
    assert state_entry({'id': 'st1', 'name': 'Plain', 'explode': ex}, 3)['turns'] == []
