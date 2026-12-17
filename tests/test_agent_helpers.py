"""ADR-144 (Daniel f1a 2026-12-14): agent helpers. A batch of editor commands is one undo step, a dry run or a
failing command leaves the drawing as it was, queries give stable ids, the sheet renders to a PNG, and the check
names overlapping views and notes."""
import base64
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')


def _sample():
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    return Session(build_sample())


def _note(x, y, text='CHECK'):
    return {'name': 'place_text_note', 'args': {'x': x, 'y': y, 'paras': [{'runs': [{'t': text}]}]}}


def _notes(ses):
    return [e for s in ses.doc['sheets'] for e in s.get('elements') or [] if e.get('type') == 'text_note']


def test_a_batch_is_one_undo_step():
    ses = _sample()
    depth = len(ses.undo_stack)
    out = ses.command('agent_apply', {'commands': [_note(40, 200, 'A'), _note(40, 180, 'B'), _note(40, 160, 'C')]})
    assert out['changed'] and [r['name'] for r in out['results']] == ['place_text_note'] * 3
    assert len(_notes(ses)) == 3 and len(ses.undo_stack) == depth + 1
    ses.command('undo')
    assert _notes(ses) == []


def test_a_dry_run_changes_nothing_and_says_what_would_change():
    ses = _sample()
    before = json.dumps(ses.doc, sort_keys=True)
    depth, dirty = len(ses.undo_stack), ses.dirty
    out = ses.command('agent_apply', {'dry_run': True, 'commands': [_note(40, 200)]})
    assert out == {'dry_run': True, 'results': out['results'], 'would_change': True}
    assert json.dumps(ses.doc, sort_keys=True) == before
    assert len(ses.undo_stack) == depth and ses.dirty == dirty


def test_a_failing_command_stops_the_batch_and_keeps_nothing():
    ses = _sample()
    before = json.dumps(ses.doc, sort_keys=True)
    with pytest.raises(ValueError) as err:
        ses.command('agent_apply', {'commands': [_note(40, 200), {'name': 'drag_view', 'args': {'id': 'nope',
                                                                                             'dx': 1, 'dy': 0}}]})
    assert 'command 2 (drag_view)' in str(err.value)
    assert json.dumps(ses.doc, sort_keys=True) == before


def test_undo_save_and_nested_batches_are_refused():
    ses = _sample()
    for name in ('undo', 'save', 'export_pdf', 'agent_apply', 'sign_in'):
        with pytest.raises(ValueError):
            ses.command('agent_apply', {'commands': [{'name': name, 'args': {}}]})
    with pytest.raises(ValueError):
        ses.command('agent_apply', {'commands': []})


def test_a_long_batch_stays_one_step_past_the_undo_depth():
    from drawing_editor.session import UNDO_DEPTH
    ses = _sample()
    for i in range(UNDO_DEPTH):
        ses.command('place_text_note', {'x': 30, 'y': 30 + i, 'paras': [{'runs': [{'t': 'x'}]}]})
    ses.command('agent_apply', {'commands': [_note(60, 100 + i) for i in range(5)]})
    assert len(ses.undo_stack) == UNDO_DEPTH
    ses.command('undo')
    assert len(_notes(ses)) == UNDO_DEPTH


def test_summary_views_free_space_and_check():
    ses = _sample()
    s = ses.command('agent_query', {})
    assert s['sheet'] == ses.sheet_id and s['size'][0] > s['size'][1] > 0
    x0, y0, x1, y1 = s['inside_border']
    assert x0 == y0 == 10.0 and s['views']
    free = ses.command('agent_query', {'what': 'free_space'})['free']
    assert free and all(x0 <= f['x'] and f['x'] + f['w'] <= x1 and y0 <= f['y'] and f['y'] + f['h'] <= y1
                        for f in free)
    from drawing_editor.agent import _boxes, _overlap
    taken = [b for b in _boxes(ses)]
    for f in free:
        box = (f['x'], f['y'], f['x'] + f['w'], f['y'] + f['h'])
        assert not any(_overlap(box, b) for b in taken), f
    # a note put in the biggest free space has nothing to complain about; one on a view does
    big = free[0]
    ses.command('agent_apply', {'commands': [_note(big['x'] + 2, big['y'] + big['h'] - 4, 'FREE')]})
    assert not [w for w in ses.command('agent_check', {})['layout'] if 'FREE' in w]
    v = s['views'][0]
    ses.command('place_text_note', {'x': v['x'] + 2, 'y': v['y'] + v['h'] / 2, 'paras': [{'runs': [{'t': 'ON'}]}]})
    layout = ses.command('agent_check', {})['layout']
    assert any(('view %s' % v['id']) in w and 'text_note' in w for w in layout)


def test_the_sheet_renders_to_a_png():
    pytest.importorskip('matplotlib')
    ses = _sample()
    out = ses.command('agent_render', {'dpi': 40})
    png = base64.b64decode(out['png_base64'])
    assert png[:8] == b'\x89PNG\r\n\x1a\n' and out['bytes'] == len(png)
    with pytest.raises(ValueError):
        ses.command('agent_render', {'sheet': 'nope'})


def test_agent_commands_need_an_engineer():
    from drawing_editor.access import Access, AccessError
    from drawing_editor.session import Session
    from sheet2d.sample import build_sample
    ses = Session(build_sample(), access=Access(lambda: None, 12))
    for name in ('agent_query', 'agent_apply'):
        with pytest.raises(AccessError):
            ses.command(name, {})


@needs_screen
def test_query_ids_are_stable_across_a_redraw_and_name_true_sizes(tmp_path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from sheet2d.viewsheet import build_step_sheet, clear_view_geometry
    from drawing_editor.session import Session
    from test_section_tool import _plate_step
    clear_view_geometry()
    step = _plate_step(tmp_path)
    doc, _r = build_step_sheet(step, 'PLATE', key='agent', mode='exact', small_pct=0)
    ses = Session(doc, step=step)
    top = next(v for v in ses.command('agent_query', {'what': 'views'})['views'] if v['name'] == 'top')
    g = ses.command('agent_query', {'what': 'geometry', 'view': top['id']})
    dias = sorted({r['dia'] for r in g['rounds'] if r['kind'] == 'circle'})
    assert 6.0 in dias and 8.0 in dias and 12.0 in dias
    assert g['edges'][0]['length'] == 80.0
    ids = {r['id'] for r in g['rounds']}
    # a top view stays in line with the front view, so it moves up and down only
    ses.command('agent_apply', {'commands': [{'name': 'drag_view', 'args': {'id': top['id'], 'dx': 0, 'dy': 10}}]})
    g2 = ses.command('agent_query', {'what': 'geometry', 'view': top['id']})
    assert {r['id'] for r in g2['rounds']} == ids
    moved = {r['id']: r['y'] for r in g2['rounds']}
    shifts = {round(moved[r['id']] - r['y'], 6) for r in g['rounds']}
    assert len(shifts) == 1 and abs(shifts.pop() - 10) < 1e-6, shifts
    holes = ses.command('agent_query', {'what': 'holes'})['holes']
    assert sorted(h['dia'] for h in holes)[:2] == [6.0, 8.0] and all(h['id'].startswith('hole/') for h in holes)


# ---- the MCP server over a running editor ----
@pytest.fixture
def editor():
    import threading
    from drawing_editor.server import make_server
    ses = _sample()
    httpd = make_server(ses, port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], ses
    httpd.shutdown()
    httpd.server_close()


def _mcp(port, *messages):
    import io
    from drawing_editor.mcp_server import serve
    out = io.StringIO()
    serve(port, io.StringIO(''.join(json.dumps(m) + '\n' for m in messages)), out)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_the_mcp_server_lists_its_tools_and_drives_the_editor(editor):
    port, ses = editor
    init, listed, applied, checked, picture, cmds = _mcp(
        port,
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}},
        {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
        {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call',
         'params': {'name': 'drawing_apply', 'arguments': {'commands': [_note(40, 200, 'MCP')]}}},
        {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'drawing_check', 'arguments': {}}},
        {'jsonrpc': '2.0', 'id': 5, 'method': 'tools/call',
         'params': {'name': 'drawing_render', 'arguments': {'dpi': 30}}},
        {'jsonrpc': '2.0', 'id': 6, 'method': 'tools/call', 'params': {'name': 'drawing_commands'}})
    assert init['result']['protocolVersion'] == '2025-06-18' and 'tools' in init['result']['capabilities']
    names = [t['name'] for t in listed['result']['tools']]
    assert names == ['drawing_query', 'drawing_apply', 'drawing_render', 'drawing_check', 'drawing_commands']
    assert not applied['result']['isError'] and [n['paras'] for n in _notes(ses)]
    assert 'warnings' in json.loads(checked['result']['content'][0]['text'])
    img = picture['result']['content'][0]
    assert img['type'] == 'image' and base64.b64decode(img['data'])[:4] == b'\x89PNG'
    listed_cmds = json.loads(cmds['result']['content'][0]['text'])['commands']
    assert 'place_text_note' in listed_cmds and 'undo' not in listed_cmds


def test_the_mcp_server_reports_a_signed_out_editor_and_a_missing_one(editor):
    from drawing_editor.access import Access
    port, ses = editor
    ses.access = Access(lambda: None, 12)
    (out,) = _mcp(port, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                         'params': {'name': 'drawing_query', 'arguments': {}}})
    assert out['result']['isError'] and 'Engineer sign-in' in out['result']['content'][0]['text']
    (out,) = _mcp(1, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                      'params': {'name': 'drawing_query', 'arguments': {}}})
    assert out['result']['isError'] and 'no drawing editor' in out['result']['content'][0]['text']
    (out,) = _mcp(port, {'jsonrpc': '2.0', 'id': 9, 'method': 'resources/list'})
    assert out['error']['code'] == -32601


def test_every_listed_command_is_one_the_session_runs_and_has_a_doc():
    import inspect
    from drawing_editor import agent
    from drawing_editor.session import ENGINE_EDITS, Session
    src = inspect.getsource(Session._command)
    docs = agent.command_docs()
    for name, doc in docs.items():
        assert name in ENGINE_EDITS or ("name == '%s'" % name) in src, name
        assert doc, name
    assert 'smart_dimension' in docs and 'place_text_note' in docs and 'undo' not in docs
