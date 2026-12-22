"""Model views (ADR-120): the eight standard views and the model's custom views (Fusion Named Views), drawn from the
STEP in the background, shown in the editor's Model views panel, placed by drag; projected views on every side."""
import json
import math
import types

import pytest

from sheet2d import palette
from sheet2d.project import (STANDARD_VIEWS, VIEW_NAMES, basis_of, direction_name, is_axis_view, is_view_name,
                             projected_name)


def _close(a, b, tol=1e-6):
    return all(abs(x - y) < tol for x, y in zip(a, b))


# ---- directions ----

def test_first_sheet_views_keep_their_directions():
    # The first sheet's four views are unchanged by the new names (drawings already made read the same).
    assert VIEW_NAMES == ('front', 'top', 'right', 'trimetric')
    assert _close(basis_of('front')[1], (1, 0, 0)) and _close(basis_of('front')[2], (0, 0, 1))
    assert _close(basis_of('top')[2], (0, 1, 0))
    assert _close(basis_of('right')[1], (0, 1, 0))


@pytest.mark.parametrize('name,toward,right,up', [
    ('left', (-1, 0, 0), (0, -1, 0), (0, 0, 1)),
    ('back', (0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    ('bottom', (0, 0, -1), (1, 0, 0), (0, -1, 0)),   # front edge toward the front view, as it sits under it
])
def test_new_standard_views_line_up_with_the_front(name, toward, right, up):
    t, r, u = basis_of(name)
    assert _close(t, toward) and _close(r, right) and _close(u, up)


def test_isometric_looks_down_the_cube_diagonal():
    t, _r, u = basis_of('isometric')
    k = 1 / math.sqrt(3)
    assert _close(t, (k, -k, k))
    assert u[2] > 0.8


def test_every_side_of_the_front_is_a_standard_view():
    assert {s: projected_name('front', s) for s in ('left', 'right', 'top', 'bottom')} == \
        {'left': 'left', 'right': 'right', 'top': 'top', 'bottom': 'bottom'}
    assert projected_name('right', 'right') == 'back'
    assert projected_name('left', 'left') == 'back'
    assert projected_name('top', 'bottom') == 'front'
    assert projected_name('bottom', 'top') == 'front'


def test_pictorial_views_have_no_projected_view():
    assert projected_name('trimetric', 'right') is None
    assert projected_name('isometric', 'top') is None


def test_direction_names_round_trip_and_project():
    name = direction_name((1, 0, 1), (-1, 0, 1))
    assert name.startswith('dir|') and ':' not in name
    assert is_view_name(name) and not is_axis_view(name)
    t, r, u = basis_of(name)
    k = 1 / math.sqrt(2)
    assert _close(t, (k, 0, k), 1e-4) and _close(r, (0, 1, 0), 1e-4)
    side = projected_name(name, 'right')
    assert is_view_name(side)
    assert _close(basis_of(side)[0], r, 1e-4)
    # A direction that is a standard view gets its name.
    assert direction_name((0, -5, 0), (0, 0, 3)) == 'front'
    assert is_view_name('front') and not is_view_name('dir|1,0,0|1,0,0') and not is_view_name('side')


def test_bad_directions_are_refused():
    with pytest.raises(ValueError):
        direction_name((0, 0, 1), (0, 0, 2))
    with pytest.raises(ValueError):
        basis_of('dir|x,0,0|0,0,1')


# ---- Fusion Named Views -> the drawing's custom views ----

def test_custom_views_from_named_view_cameras():
    cams = [
        {'name': 'Mount face', 'eye': [10, 0, 10], 'target': [0, 0, 0], 'up': [-1, 0, 1]},
        {'name': 'mount  FACE', 'eye': [0, 10, 0], 'target': [0, 0, 0], 'up': [1, 1, 5]},   # same label, other view
        {'name': 'Front again', 'eye': [0, -50, 0], 'target': [0, 0, 0], 'up': [0, 0, 1]},  # a standard view: skipped
        {'name': 'Broken', 'eye': [0, 0, 0], 'target': [0, 0, 0], 'up': [0, 0, 1]},           # no direction: skipped
        {'name': 'Bad', 'eye': 'x'},
    ]
    out = palette.custom_from_cameras(cams)
    assert [o['label'] for o in out] == ['MOUNT FACE', 'MOUNT FACE 2']
    assert all(is_view_name(o['view']) for o in out)


def test_fusion_read_takes_only_the_named_view_directions():
    from fusion_read import named_view_cameras

    def pt(x, y, z):
        return types.SimpleNamespace(x=x, y=y, z=z)

    cam = types.SimpleNamespace(eye=pt(1, 2, 3), target=pt(0, 0, 0), upVector=pt(0, 0, 1))

    class Views(object):
        count = 4
        homeNamedView = types.SimpleNamespace(name='HOME')

        def item(self, i):
            if i == 1:
                raise RuntimeError('unreadable')
            if i == 2:
                return types.SimpleNamespace(name='HOME', camera=cam)       # built-in: left out
            if i == 3:
                return types.SimpleNamespace(name='FRONT', camera=cam)      # built-in by name when not offered
            return types.SimpleNamespace(name='Mount face', camera=cam)

    got = named_view_cameras(types.SimpleNamespace(namedViews=Views()))
    assert got == [{'name': 'Mount face', 'eye': [1.0, 2.0, 3.0], 'target': [0.0, 0.0, 0.0], 'up': [0.0, 0.0, 1.0]}]
    assert named_view_cameras(object()) == []


def test_panel_entries_are_the_eight_standard_views_then_custom():
    props = {'model_views': [{'label': 'MOUNT FACE', 'view': direction_name((1, 0, 1), (-1, 0, 1))},
                             {'label': 'junk', 'view': 'nope'}]}
    got = palette.entries(props)
    assert [e['view'] for e in got[:8]] == list(STANDARD_VIEWS)
    assert [e['label'] for e in got[8:]] == ['MOUNT FACE']
    assert got[8]['custom'] is True
    with pytest.raises(ValueError):
        palette.check_model_views([{'label': 'x', 'view': 'nope'}])


def test_model_views_are_kept_in_the_drawing_dict():
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc['properties']['model_views'] = [{'label': 'MOUNT FACE', 'view': 'dir|0.7071,0,0.7071|-0.7071,0,0.7071'}]
    again = DrawingDocument.from_dict(doc).to_dict()
    assert again['properties']['model_views'] == doc['properties']['model_views']


def test_thumbnail_has_the_lines_the_sheet_draws():
    geom = {'extent': (0, 100, 0, 50), 'lines': [
        {'kind': 'poly', 'pts': [(0, 0), (100, 0), (100, 50)], 'style': 'vis'},
        {'kind': 'poly', 'pts': [(0, 10), (100, 10)], 'style': 'hid'},
        {'kind': 'poly', 'pts': [(0, 20), (100, 20)], 'style': 'thin'},    # a tangent edge
        {'kind': 'arc', 'c': (50, 25), 'r': 5, 'a0': 0, 'a1': 3, 'style': 'thr'},
        {'kind': 'circle', 'c': (50, 25), 'r': 10, 'style': 'vis'},
        {'kind': 'poly', 'pts': [(1, 1), (1.01, 1.01)], 'style': 'vis'},   # too small to see
    ]}
    pic = palette.thumbnail(geom)
    assert pic['w'] == palette.THUMB_W
    assert [pic[p].count('M') for p in ('d', 'thin', 'dash')] == [2, 1, 2]
    assert palette.thumbnail({'extent': (0, 1, 0, 1), 'lines': []}) is None


def test_a_thumbnail_over_its_limit_drops_the_smallest_lines(monkeypatch):
    big = {'kind': 'poly', 'pts': [(0, 0), (100, 0)], 'style': 'vis'}
    small = {'kind': 'poly', 'pts': [(0, 5), (3, 5)], 'style': 'vis'}
    monkeypatch.setattr(palette, 'THUMB_MAX_POINTS', 3)
    pic = palette.thumbnail({'extent': (0, 100, 0, 50), 'lines': [small, small, big]})
    assert pic['d'].count('M') == 1 and pic['d'].endswith('L292.0 %.1f' % (200 - (200 - 50 * 2.84) / 2))


# ---- with the model: the panel, placing, projecting, saving ----

def _bracket_step(tmp_path):
    """A plate with an upright at +X, a hole down through the plate and one along Y through the upright: every
    side looks different, so a wrong direction shows."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    shape = BRepAlgoAPI_Fuse(BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(60, 30, 10)).Shape(),
                             BRepPrimAPI_MakeBox(gp_Pnt(45, 0, 10), gp_Pnt(60, 30, 40)).Shape()).Shape()
    shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20, 15, -1), gp_Dir(0, 0, 1)), 5, 20)
                            .Shape()).Shape()
    shape = BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(52, -1, 30), gp_Dir(0, 1, 0)), 4, 40)
                            .Shape()).Shape()
    step = tmp_path / 'bracket.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


@pytest.fixture(scope='module')
def bracket(tmp_path_factory):
    return _bracket_step(tmp_path_factory.mktemp('mv'))


def _session(step, key):
    from drawing_editor.session import Session
    from sheet2d.viewsheet import build_step_sheet
    doc, _report = build_step_sheet(step, 'BRACKET', key=key, mode='quick')
    doc['properties']['model_views'] = palette.custom_from_cameras(
        [{'name': 'Upright 45', 'eye': [10, 0, 10], 'target': [0, 0, 0], 'up': [-1, 0, 1]}])
    return Session(doc, step=step)


def _circles(geom):
    return [ln for ln in geom['lines'] if ln['kind'] in ('circle', 'ellipse') and ln['style'] == 'vis']


def test_panel_draws_every_view_and_reuses_the_sheet_views(bracket):
    from sheet2d.viewsheet import view_geometry
    ses = _session(bracket, 'mv1')
    ses.panel.start(wait=True)
    s = ses.scene()['model_views']
    assert s['state'] == 'ready' and s['model'] is True
    assert [v['view'] for v in s['views']][:8] == list(STANDARD_VIEWS) and len(s['views']) == 9
    assert all(v['ready'] for v in s['views'])
    placed = {v['view']: v['on_sheet'] for v in s['views']}
    assert placed['front'] and placed['trimetric'] and not placed['left'] and not placed['isometric']
    # The upright is at +X: the right view shows its Y hole as a circle on the right half; the left view sees the
    # same hole through the part as hidden, the bottom view sees the plate hole, the back view mirrors the front.
    left = view_geometry(ses.panel.ready['left'])
    assert left['extent'][0] < -29 and left['extent'][1] < 1e-6   # model Y runs right-to-left from the left side
    front, back = view_geometry(ses.panel.ready['front']), view_geometry(ses.panel.ready['back'])
    assert any(c for c in _circles(front))
    fc = _circles(front)[0]['c'][0]
    bc = _circles(back)[0]['c'][0]
    assert fc > 40 and bc < -40   # the hole is at x = 52: right of centre from the front, left of it from behind
    bottom = view_geometry(ses.panel.ready['bottom'])
    assert _circles(bottom) and _circles(bottom)[0]['c'][1] < 0   # bottom view: Y runs down the paper
    pics = ses.panel.pictures()
    assert set(pics['pictures']) == {v['view'] for v in s['views']}


def test_place_a_model_view_then_project_on_every_side(bracket):
    from drawing_editor import links
    from sheet2d.viewsheet import view_geometry
    ses = _session(bracket, 'mv2')
    ses.panel.start(wait=True)
    n0 = len(links.views(ses.doc['sheets'][0]))
    made = ses.command('place_model_view', {'view': 'left', 'x': 330.0, 'y': 120.0})
    _s, el = links.find_view(ses.doc, made['id'])
    assert el['label'] == 'LEFT' and el['link']['parent'] is None
    assert abs(float(el['x']) + float(el['w']) / 2 - 330.0) < 1e-6
    assert len(links.views(ses.doc['sheets'][0])) == n0 + 1
    assert view_geometry(el['geom'])['name'] == 'left'
    assert ses.selected_view == made['id']
    # One undo step.
    ses.command('undo')
    assert len(links.views(ses.doc['sheets'][0])) == n0
    # Every side of the front makes a view now, left and bottom too.
    front = next(e for e in links.views(ses.doc['sheets'][0]) if links.view_name(e) == 'front')
    frame = next(f for f in ses.scene()['frames'] if f['id'] == front['id'])
    assert frame['sides'] == ['left', 'right', 'top', 'bottom']
    tri = next(f for f in ses.scene()['frames'] if f['name'] == 'trimetric')
    assert tri['sides'] == []
    got = ses.command('project_view', {'id': front['id'], 'side': 'bottom'})
    _s, child = links.find_view(ses.doc, got['id'])
    assert links.view_name(child) == 'bottom' and child['label'] == 'BOTTOM'
    assert child['link'] == {'parent': front['id'], 'side': 'bottom', 'linked': True}


def test_custom_view_places_and_survives_save_and_reopen(bracket, tmp_path):
    from drawing_editor import docio, links
    from drawing_editor.session import Session
    ses = _session(bracket, 'mv3')
    ses.panel.start(wait=True)
    custom = ses.doc['properties']['model_views'][0]
    made = ses.command('place_model_view', {'view': custom['view'], 'x': 300.0, 'y': 100.0})
    _s, el = links.find_view(ses.doc, made['id'])
    assert el['label'] == 'UPRIGHT 45'
    path = str(tmp_path / 'DRAFT-BRACKET.srdrawing')
    ses.command('save', {'path': path})
    opened = docio.open_file(path)
    again = Session(opened['document'], path=path, step=None, source=opened['source'])
    assert again.doc['properties']['model_views'] == ses.doc['properties']['model_views']
    _s, el2 = links.find_view(again.doc, made['id'])
    assert links.view_name(el2) == custom['view']   # its lines came back from the file, no model needed
    again.panel.start()
    s = again.scene()['model_views']
    assert s['state'] == 'no_model' and s['model'] is False
    with pytest.raises(ValueError):
        again.command('place_model_view', {'view': 'isometric', 'x': 10, 'y': 10})
    # With the model, the file's custom view is in the panel again.
    third = Session(opened['document'], path=path, step=bracket, source=opened['source'])
    third.panel.start(wait=True)
    assert [v['label'] for v in third.scene()['model_views']['views']][-1] == 'UPRIGHT 45'


def test_place_needs_a_known_view_and_a_whole_point_or_none(bracket):
    ses = _session(bracket, 'mv4')
    with pytest.raises(ValueError):
        ses.command('place_model_view', {'view': 'side', 'x': 1, 'y': 1})
    with pytest.raises(ValueError):
        ses.command('place_model_view', {'view': 'left', 'x': 5})
    # Not drawn yet (no background run): placing draws it now.
    made = ses.command('place_model_view', {'view': 'isometric', 'x': 300, 'y': 100})
    assert made['label'] == 'ISOMETRIC'
    # No point (a double-click): it goes in a free place, clear of the one just placed (ADR-192).
    free = ses.command('place_model_view', {'view': 'left'})
    from drawing_editor import links
    one, two = (links.find_view(ses.doc, i)[1] for i in (made['id'], free['id']))
    assert (one['x'] + one['w'] <= two['x'] or two['x'] + two['w'] <= one['x']
            or one['y'] + one['h'] <= two['y'] or two['y'] + two['h'] <= one['y'])


def test_generate_sheet_keeps_the_named_views(tmp_path, monkeypatch):
    import generate_sheet
    (tmp_path / 'occurrences.json').write_text(json.dumps({
        'document': 'Plate', 'bodies': [], 'placements': [],
        'named_views': [{'name': 'Mount face', 'eye': [10, 0, 10], 'target': [0, 0, 0], 'up': [-1, 0, 1]}]}))
    monkeypatch.setattr(generate_sheet, 'view_step', lambda out_dir: None)
    doc = generate_sheet.build_drawing(str(tmp_path))
    assert doc['properties']['model_views'][0]['label'] == 'MOUNT FACE'


def test_projected_views_reuse_the_panel_lines(bracket, monkeypatch):
    from drawing_editor import links, session as session_mod
    ses = _session(bracket, 'mv5')
    ses.panel.start(wait=True)
    made = ses.command('place_model_view', {'view': 'front', 'x': 120, 'y': 140})
    calls = []
    monkeypatch.setattr(session_mod, 'project_display', lambda *a, **k: calls.append(a) or None)
    got = ses.command('project_view', {'id': made['id'], 'side': 'left'})
    _s, el = links.find_view(ses.doc, got['id'])
    assert links.view_name(el) == 'left' and calls == []   # no engine run: the panel had the left view
