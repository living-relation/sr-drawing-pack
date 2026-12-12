"""The drawing editor shell (SRDrawing/drawing_editor): view links, sheets, scale, file and exports.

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


def test_project_makes_every_side_but_not_from_a_pictorial_view():
    # ADR-120: left, bottom and back are drawn too; isometric and trimetric views have no projected views.
    doc = _generated()
    made_names = []

    def make(name, key=None):
        made_names.append(name)
        register_view_geometry('t:' + name, {'lines': [_rect(0, 30, 0, 50)], 'extent': (0, 30, 0, 50), 'name': name})
        return 't:' + name
    doc, made = links.project_view(doc, 'v_front', 'left', make_geometry=make)
    assert made_names == ['left'] and _view(doc, made)['label'] == 'LEFT'
    with pytest.raises(ValueError, match='isometric and trimetric'):
        links.project_view(doc, 'v_trimetric', 'right')


def _first_angle(prefix='f'):
    """A first-angle drawing shaped like the generator's: top below front, right left of it, no links yet."""
    _geom(prefix)
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_title', {'field': 'scale', 'value': '1:1'})['document']
    doc = execute(doc, 'set_projection', {'projection': 'first'})['document']
    frames = {'front': (100.0, 120.0), 'top': (100.0, 64.0), 'right': (54.0, 120.0)}
    for name, (x, y) in frames.items():
        u0, u1, v0, v1 = _EXT[name]
        doc = execute(doc, 'place_view', {'id': 'v_' + name, 'sheet': 's1', 'x': x, 'y': y, 'w': u1 - u0,
                                          'h': v1 - v0, 'label': name.upper(), 'geom': '%s:%s' % (prefix, name)})['document']
    return doc


def test_first_angle_views_get_first_angle_links():
    doc = links.ensure_links(_first_angle())
    assert _view(doc, 'v_top')['link'] == {'parent': 'v_front', 'side': 'bottom', 'linked': True}
    assert _view(doc, 'v_right')['link'] == {'parent': 'v_front', 'side': 'left', 'linked': True}


def test_sides_follow_the_projection():
    third = _generated()
    every = ['left', 'right', 'top', 'bottom']
    assert links.projectable_sides(_view(third, 'v_front'), 'third') == every    # ADR-120: all four sides
    assert links.projectable_sides(_view(third, 'v_trimetric'), 'third') == []
    first = links.ensure_links(_first_angle())
    assert links.projectable_sides(_view(first, 'v_front'), 'first') == every
    assert links.placed_name('front', 'top', 'first') == 'bottom'      # first angle: the view above is seen from below
    assert links.placed_name('front', 'left', 'first') == 'right'
    assert links.placed_name('front', 'left', 'third') == 'left'


def test_first_angle_projects_the_top_view_below_and_the_right_view_left():
    doc = links.ensure_links(_first_angle())
    front = _view(doc, 'v_front')
    doc, below = links.project_view(doc, 'v_front', 'bottom')
    child = _view(doc, below)
    assert child['geom'] == 'f:top' and child['label'] == 'TOP'
    assert child['link'] == {'parent': 'v_front', 'side': 'bottom', 'linked': True}
    assert _centre(child)[0] == _centre(front)[0]
    assert child['y'] + child['h'] == pytest.approx(front['y'] - GAP)
    doc, left = links.project_view(doc, 'v_front', 'left')
    child = _view(doc, left)
    assert child['geom'] == 'f:right' and child['label'] == 'RIGHT'
    assert child['x'] + child['w'] == pytest.approx(front['x'] - GAP)
    assert _centre(child)[1] == _centre(front)[1]


def test_first_angle_other_sides_are_bottom_and_left_views():
    # Above the front in first angle is the view seen from below (the bottom view), right of it the left view.
    doc = links.ensure_links(_first_angle())
    for side in ('top', 'right'):
        with pytest.raises(ValueError, match='model'):
            links.project_view(doc, 'v_front', side)


def test_first_angle_projects_front_back_from_the_top_view():
    doc = links.ensure_links(_first_angle(prefix='fb'))
    top = _view(doc, 'v_top')
    doc, made = links.project_view(doc, 'v_top', 'top')
    child = _view(doc, made)
    assert child['geom'] == 'fb:front'
    assert child['y'] == pytest.approx(top['y'] + top['h'] + GAP)


def test_session_offers_first_angle_sides():
    ses = Session(links.ensure_links(_first_angle(prefix='fs')))
    frames = {f['id']: f for f in ses.scene()['frames']}
    assert frames['v_front']['sides'] == ['left', 'right', 'top', 'bottom']
    made = ses.command('project_view', {'id': 'v_front', 'side': 'bottom'})['id']
    assert _view(ses.doc, made)['geom'] == 'fs:top'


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


def _plain(value):
    return json.loads(json.dumps(value))


def test_srdrawing_round_trip_keeps_links_and_view_lines_without_the_step(tmp_path):
    from sheet2d.viewsheet import clear_view_geometry, view_geometry
    doc = _generated(prefix='rt')
    doc, _ = links.break_link(doc, 'v_top')
    doc, _ = links.drag_view(doc, 'v_front', 3.5, 0.0)
    path = os.path.join(str(tmp_path), 'PRT-0001.srdrawing')
    source = {'step_name': 'PRT-0001.step', 'step_sha256': 'ab' * 32}
    docio.save(doc, path, source=source)
    clear_view_geometry('rt:')                                   # a new editor: no lines, no STEP
    assert view_geometry('rt:front') is None
    opened = docio.open_file(path)
    assert opened['document'] == doc
    assert opened['source'] == source
    assert _view(opened['document'], 'v_top')['link']['linked'] is False
    for name, ext in _EXT.items():
        geom = view_geometry('rt:%s' % name)
        assert geom is not None and geom['name'] == name
        assert list(geom['extent']) == list(ext)
        assert _plain(geom['lines']) == _plain([_rect(*ext)])
    assert docio.load(path) == doc
    with open(path, encoding='utf-8') as handle:
        raw = json.load(handle)
    assert raw['format'] == 'srdrawing' and sorted(raw['views']) == sorted('rt:%s' % n for n in _EXT)


def test_srdrawing_with_no_fingerprint_says_so(tmp_path):
    path = os.path.join(str(tmp_path), 'd.srdrawing')
    docio.save(_generated(prefix='nf'), path)
    assert docio.open_file(path)['source'] == {'step_name': None, 'step_sha256': None}


def test_a_file_that_is_not_a_drawing_is_refused(tmp_path):
    path = os.path.join(str(tmp_path), 'bracket.srdrawing')
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('{}')
    with pytest.raises(ValueError, match='not a drawing file'):
        docio.load(path)


def test_session_saves_and_reopens_srdrawing_without_the_model(tmp_path):
    from sheet2d.viewsheet import clear_view_geometry
    path = os.path.join(str(tmp_path), 'PRT-0002.srdrawing')
    source = {'step_name': 'PRT-0002.step', 'step_sha256': 'cd' * 32}
    ses = Session(_generated(prefix='ss'), path=path, source=source)
    ses.command('save', {})
    clear_view_geometry('ss:')
    again = Session(_generated(prefix='other'))
    again.command('open', {'path': path})
    frames = {f['id']: f for f in again.scene()['frames']}
    assert frames['v_front']['name'] == 'front'                  # the name comes from the lines in the file
    assert 'right' in frames['v_front']['sides']
    again.command('drag_view', {'id': 'v_front', 'dx': 2, 'dy': 0})
    again.command('save', {})
    with open(path, encoding='utf-8') as handle:
        assert json.load(handle)['source'] == source              # the fingerprint survives open and save


def test_server_fingerprints_the_step_it_was_given(tmp_path):
    import hashlib
    from drawing_editor.server import source_of
    step = os.path.join(str(tmp_path), 'PRT-0003.step')
    with open(step, 'wb') as handle:
        handle.write(b'ISO-10303-21;\nEND-ISO-10303-21;\n')
    assert source_of(step) == {'step_name': 'PRT-0003.step',
                               'step_sha256': hashlib.sha256(b'ISO-10303-21;\nEND-ISO-10303-21;\n').hexdigest()}
    assert source_of(None) is None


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
