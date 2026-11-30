"""The drawing editor shell (SRDrawingPDF/drawing_editor): view links, sheets, scale, file and exports.

Rules under test: docs/SPEC.md "Views" and "Sheets", ADR-037 (scale change keeps view positions,
deleting a parent frees its children) and ADR-059 (the editor saves an editable drawing file).
"""
import json
import os
import threading
import urllib.request

import pytest

from drawing_editor import docio, exports, links
from drawing_editor.session import Session
from sheet2d.commands import execute
from sheet2d.viewsheet import GAP, register_view_geometry


def _rect(u0, u1, v0, v1):
    pts = [(u0, v0), (u1, v0), (u1, v1), (u0, v1), (u0, v0)]
    return {'kind': 'poly', 'pts': pts, 'style': 'vis'}


# Deliberately different sizes, so a mixed-up width / height or view shows.
_EXT = {'front': (0.0, 100.0, 0.0, 50.0), 'top': (0.0, 100.0, 0.0, 40.0), 'right': (0.0, 30.0, 0.0, 50.0),
        'trimetric': (0.0, 80.0, 0.0, 70.0)}


def _geom(prefix='t'):
    for name, ext in _EXT.items():
        register_view_geometry('%s:%s' % (prefix, name), {'lines': [_rect(*ext)], 'extent': ext, 'name': name})


def _generated(prefix='t'):
    """A drawing shaped like the generator's: front, top above, right beside, trimetric, sheet scale 1:1."""
    _geom(prefix)
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_title', {'field': 'scale', 'value': '1:1'})['document']
    frames = {'front': (40.0, 80.0), 'top': (40.0, 146.0), 'right': (156.0, 80.0), 'trimetric': (250.0, 150.0)}
    for name, (x, y) in frames.items():
        u0, u1, v0, v1 = _EXT[name]
        doc = execute(doc, 'place_view', {'id': 'v_' + name, 'sheet': 's1', 'x': x, 'y': y, 'w': u1 - u0,
                                          'h': v1 - v0, 'label': name.upper(), 'geom': '%s:%s' % (prefix, name)})['document']
    return links.ensure_links(doc)


def _view(doc, vid):
    for sheet in doc['sheets']:
        for el in sheet['elements']:
            if el.get('id') == vid:
                return el
    return None


def _centre(el):
    return (round(el['x'] + el['w'] / 2.0, 3), round(el['y'] + el['h'] / 2.0, 3))


# ---- links ----

def test_generated_views_get_third_angle_links():
    doc = _generated()
    assert _view(doc, 'v_top')['link'] == {'parent': 'v_front', 'side': 'top', 'linked': True}
    assert _view(doc, 'v_right')['link'] == {'parent': 'v_front', 'side': 'right', 'linked': True}
    assert _view(doc, 'v_front')['link'] == {'parent': None, 'side': None, 'linked': False}
    assert _view(doc, 'v_trimetric')['link'] == {'parent': None, 'side': None, 'linked': False}


def test_links_already_in_the_file_are_kept():
    doc = _generated()
    doc, _ = links.break_link(doc, 'v_top')
    again = links.ensure_links(doc)
    assert _view(again, 'v_top')['link']['linked'] is False


def test_children_follow_the_parent():
    doc = _generated()
    top0, right0, tri0 = (_centre(_view(doc, v)) for v in ('v_top', 'v_right', 'v_trimetric'))
    doc, _ = links.drag_view(doc, 'v_front', 12.0, -7.0)
    assert _centre(_view(doc, 'v_front')) == (90.0 + 12.0, 105.0 - 7.0)
    assert _centre(_view(doc, 'v_top')) == (top0[0] + 12.0, top0[1] - 7.0)
    assert _centre(_view(doc, 'v_right')) == (right0[0] + 12.0, right0[1] - 7.0)
    assert _centre(_view(doc, 'v_trimetric')) == tri0


def test_right_child_slides_left_right_only_and_top_child_up_down_only():
    doc = _generated()
    right0, top0, front0 = (_centre(_view(doc, v)) for v in ('v_right', 'v_top', 'v_front'))
    doc, _ = links.drag_view(doc, 'v_right', 9.0, 25.0)
    assert _centre(_view(doc, 'v_right')) == (right0[0] + 9.0, right0[1])
    doc, _ = links.drag_view(doc, 'v_top', 25.0, 6.0)
    assert _centre(_view(doc, 'v_top')) == (top0[0], top0[1] + 6.0)
    assert _centre(_view(doc, 'v_front')) == front0


def test_break_link_frees_the_child():
    doc = _generated()
    doc, _ = links.break_link(doc, 'v_right')
    right0 = _centre(_view(doc, 'v_right'))
    doc, _ = links.drag_view(doc, 'v_front', 10.0, 0.0)
    assert _centre(_view(doc, 'v_right')) == right0
    doc, _ = links.drag_view(doc, 'v_right', 4.0, 30.0)
    assert _centre(_view(doc, 'v_right')) == (right0[0] + 4.0, right0[1] + 30.0)
    assert _view(doc, 'v_right')['link'] == {'parent': None, 'side': None, 'linked': False}


def test_break_link_a_child_marked_unlinked_in_a_file_stays_put():
    doc = _generated()
    _view(doc, 'v_right')['link'] = {'parent': 'v_front', 'side': 'right', 'linked': False}
    right0 = _centre(_view(doc, 'v_right'))
    doc, _ = links.drag_view(doc, 'v_front', 10.0, 3.0)
    assert _centre(_view(doc, 'v_right')) == right0


def test_deleting_a_parent_leaves_free_children():
    doc = _generated()
    top0 = _centre(_view(doc, 'v_top'))
    doc, _ = links.delete_view(doc, 'v_front')
    assert _view(doc, 'v_front') is None
    top = _view(doc, 'v_top')
    assert top is not None and _centre(top) == top0
    assert top['link'] == {'parent': None, 'side': None, 'linked': False}
    assert _view(doc, 'v_right')['link']['linked'] is False
    doc, _ = links.drag_view(doc, 'v_top', 5.0, 5.0)
    assert _centre(_view(doc, 'v_top')) == (top0[0] + 5.0, top0[1] + 5.0)


def test_sheet_scale_change_keeps_view_positions():
    doc = _generated()
    before = {v: _centre(_view(doc, v)) for v in ('v_front', 'v_top', 'v_right', 'v_trimetric')}
    doc, result = links.set_sheet_scale(doc, 's1', '1:2')
    assert doc['properties']['scale'] == '1:2'
    for vid, centre in before.items():
        assert _centre(_view(doc, vid)) == centre, vid
    assert _view(doc, 'v_front')['w'] == pytest.approx(50.0)
    assert _view(doc, 'v_right')['h'] == pytest.approx(25.0)
    assert 'problems' in result


def test_view_scale_change_keeps_view_positions():
    doc = _generated()
    before = {v: _centre(_view(doc, v)) for v in ('v_front', 'v_top', 'v_right', 'v_trimetric')}
    doc, _ = links.set_view_scale(doc, 'v_trimetric', '1:2')
    assert _view(doc, 'v_trimetric')['scale'] == '1:2'
    for vid, centre in before.items():
        assert _centre(_view(doc, vid)) == centre, vid


def test_project_right_view_from_front_reuses_lines_and_links_it():
    doc, s2 = links.add_sheet(_generated())
    doc = execute(doc, 'place_view', {'id': 'v_right', 'sheet': s2})['document']   # its lines now only on sheet 2
    front = _view(doc, 'v_front')
    doc, made = links.project_view(doc, 'v_front', 'right')
    child = _view(doc, made)
    assert child['geom'] == 't:right'
    assert child['link'] == {'parent': 'v_front', 'side': 'right', 'linked': True}
    assert _centre(child)[1] == _centre(front)[1]
    assert child['x'] == pytest.approx(front['x'] + front['w'] + GAP)
    assert (child['w'], child['h']) == (30.0, 50.0)


def test_project_needs_the_model_when_no_view_has_those_lines():
    _geom('p')
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'id': 'v_front', 'sheet': 's1', 'x': 40, 'y': 80, 'w': 100, 'h': 50,
                                      'geom': 'p:front'})['document']
    doc = links.ensure_links(doc)
    with pytest.raises(ValueError, match='model'):
        links.project_view(doc, 'v_front', 'top')
    made_names = []

    def make(name):
        made_names.append(name)
        return 'p:' + name
    doc, made = links.project_view(doc, 'v_front', 'top', make_geometry=make)
    assert made_names == ['top']
    assert _view(doc, made)['link']['side'] == 'top'


def test_project_refuses_a_direction_the_engine_cannot_draw():
    doc = _generated()
    with pytest.raises(ValueError, match='front, top, right'):
        links.project_view(doc, 'v_front', 'left')


def test_add_and_remove_sheets_and_sheet_one_stays():
    doc = _generated()
    doc, sid = links.add_sheet(doc)
    assert [s['id'] for s in doc['sheets']] == ['s1', sid]
    with pytest.raises(ValueError, match='title block'):
        links.remove_sheet(doc, 's1')
    doc, _ = links.remove_sheet(doc, sid)
    assert [s['id'] for s in doc['sheets']] == ['s1']
    with pytest.raises(ValueError):
        links.remove_sheet(doc, 'nope')


# ---- file ----

def test_save_and_open_round_trip(tmp_path):
    doc = _generated()
    doc, _ = links.break_link(doc, 'v_top')
    path = os.path.join(str(tmp_path), 'bracket.json')
    docio.save(doc, path)
    again = docio.load(path)
    assert again == doc
    assert _view(again, 'v_top')['link']['linked'] is False


def test_srdrawing_waits_for_the_schema(tmp_path):
    path = os.path.join(str(tmp_path), 'bracket.srdrawing')
    with pytest.raises(NotImplementedError, match='srdrawing-schema'):
        docio.save(_generated(), path)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('{}')
    with pytest.raises(NotImplementedError, match='srdrawing-schema'):
        docio.load(path)


def test_restore_geometry_remakes_lost_view_lines():
    doc = _generated(prefix='gone')
    from sheet2d.viewsheet import clear_view_geometry, view_geometry
    clear_view_geometry('gone:')
    asked = []

    def make(name, key):
        asked.append((name, key))
        register_view_geometry(key, {'lines': [_rect(*_EXT[name])], 'extent': _EXT[name], 'name': name})
        return key
    done = docio.restore_geometry(doc, make)
    assert sorted(asked) == sorted(('%s' % n, 'gone:%s' % n) for n in ('front', 'top', 'right', 'trimetric'))
    assert sorted(done) == sorted(['v_front', 'v_top', 'v_right', 'v_trimetric'])
    assert view_geometry('gone:front')['name'] == 'front'


# ---- exports ----

def test_export_pdf_through_the_engine(tmp_path):
    out = exports.export_pdf(_generated(), os.path.join(str(tmp_path), 'd.pdf'))
    assert out['pages'] == 1
    with open(out['path'], 'rb') as handle:
        assert handle.read(5) == b'%PDF-'


def test_export_dxf_is_the_same_item_list(tmp_path):
    doc = _generated()
    doc = execute(doc, 'set_title', {'field': 'title', 'value': 'BRACKET ±0.1'})['document']
    out = exports.export_dxf(doc, os.path.join(str(tmp_path), 'd.dxf'))
    assert out['paths'] == [os.path.join(str(tmp_path), 'd.dxf')]
    text = open(out['paths'][0], encoding='ascii').read()
    assert text.startswith('  0\nSECTION\n')
    assert text.rstrip().endswith('EOF')
    assert '$INSUNITS\n 70\n4\n' in text
    assert 'BRACKET %%p0.1' in text
    # The front view outline at 1:1: the 100 x 50 rectangle from 40,80.
    assert '\n 10\n40\n 20\n80\n' in text and '\n 10\n140\n 20\n130\n' in text
    assert '\nVISIBLE\n' in text and '\nBORDER\n' in text


def test_export_dxf_one_file_per_sheet(tmp_path):
    doc, _ = links.add_sheet(_generated())
    out = exports.export_dxf(doc, os.path.join(str(tmp_path), 'd.dxf'))
    names = [os.path.basename(p) for p in out['paths']]
    assert names == ['d-sheet1.dxf', 'd-sheet2.dxf']


# ---- session and server ----

def test_session_undo_and_bad_command_leave_the_drawing_alone(tmp_path):
    ses = Session(_generated(), path=os.path.join(str(tmp_path), 'd.json'))
    first = json.dumps(ses.doc, sort_keys=True)
    ses.command('drag_view', {'id': 'v_front', 'dx': 10, 'dy': 0})
    assert ses.can_undo()
    with pytest.raises(ValueError):
        ses.command('drag_view', {'id': 'nope', 'dx': 1, 'dy': 1})
    ses.command('undo', {})
    assert json.dumps(ses.doc, sort_keys=True) == first
    assert not ses.can_undo()


def test_session_scene_has_frames_links_and_file(tmp_path):
    ses = Session(_generated(), path=os.path.join(str(tmp_path), 'd.json'))
    scene = ses.scene()
    assert scene['svg'].startswith('<svg')
    frames = {f['id']: f for f in scene['frames']}
    assert frames['v_top']['link'] == {'parent': 'v_front', 'side': 'top', 'linked': True}
    assert frames['v_front']['name'] == 'front'
    assert 'right' in frames['v_front']['sides']
    assert scene['file']['name'] == 'd.json' and scene['file']['dirty'] is False
    ses.command('drag_view', {'id': 'v_front', 'dx': 1, 'dy': 0})
    assert ses.scene()['file']['dirty'] is True
    ses.command('save', {})
    assert ses.scene()['file']['dirty'] is False
    assert os.path.isfile(os.path.join(str(tmp_path), 'd.json'))


def test_server_round_trip(tmp_path):
    from drawing_editor.server import make_server
    ses = Session(_generated(), path=os.path.join(str(tmp_path), 'd.json'))
    httpd = make_server(ses, port=0)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        base = 'http://127.0.0.1:%d' % port
        page = urllib.request.urlopen(base + '/').read().decode('utf-8')
        assert 'editor.js' in page
        scene = json.loads(urllib.request.urlopen(base + '/api/scene').read())
        assert scene['sheet']['id'] == 's1'
        body = json.dumps({'command': 'drag_view', 'args': {'id': 'v_front', 'dx': 5, 'dy': 0}}).encode('utf-8')
        req = urllib.request.Request(base + '/api/command', body, {'Content-Type': 'application/json'})
        moved = json.loads(urllib.request.urlopen(req).read())
        front = next(f for f in moved['frames'] if f['id'] == 'v_front')
        assert front['x'] == pytest.approx(45.0)
        body = json.dumps({'command': 'export_pdf', 'args': {}}).encode('utf-8')
        req = urllib.request.Request(base + '/api/command', body, {'Content-Type': 'application/json'})
        out = json.loads(urllib.request.urlopen(req).read())
        assert out['result']['path'].endswith('d.pdf')
        pdf = urllib.request.urlopen(base + '/api/file?kind=pdf').read()
        assert pdf[:5] == b'%PDF-'
        bad = urllib.request.Request(base + '/api/command', json.dumps({'command': 'nope'}).encode('utf-8'),
                                     {'Content-Type': 'application/json'})
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(bad)
        assert err.value.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_server_refuses_a_busy_port():
    from drawing_editor.server import make_server
    ses = Session(_generated())
    first = make_server(ses, port=0)
    try:
        with pytest.raises(OSError):
            make_server(ses, port=first.server_address[1])
    finally:
        first.server_close()
