"""Exploded views (ADR-123, ADR-108 Phase 3): sparkCAD's explode plan drawn on the sheet from the model with the
parts moved, smart explode lines in three modes, hand-drawn explode lines kept over a redraw, "Out of date" when the
plan or the model changes, the planner's model copy, and the editor's Model views panel entries."""
import json
import os
import shutil
import struct
import subprocess

import pytest

from sheet2d.commands import execute
from sheet2d.exploded import (element_explode, line_mode, moves_of, shown_of, snap_orthogonal, solid_index,
                              trail_lines)


def _go(doc, name, **args):
    out = execute(doc, name, args)
    return out['document'], out['result']


# ---- the plan, no model needed ----

def test_part_ids_map_to_engine_solids_and_split_pieces_move_with_their_solid():
    assert solid_index('p12') == 12 and solid_index('p12.3') == 12 and solid_index('n.1') is None
    paths = [['p0', [[0, 0, 10], [5, 0, 0]]], ['p2.1', [[0, 0, 99]]], ['p2', [[0, 0, -4]]], ['p3.1', [[1, 0, 0]]]]
    moves = moves_of(paths)
    assert moves[0] == (5.0, 0.0, 10.0)
    assert moves[2] == (0.0, 0.0, -4.0)        # the solid's own piece wins over a split piece
    assert moves[3] == (1.0, 0.0, 0.0)         # only a split piece planned: it carries the solid
    assert shown_of(None) is None and shown_of(['p4', 'p4.1', 'p1']) == [1, 4]


def test_element_record_keeps_moves_lines_and_a_clean_caption():
    variant = {'id': 'g:sub:n.2', 'label': 'Exploded: Driver Board, V2.0:1', 'partIds': ['p1', 'p2'],
               'paths': [['p1', [[0, 0, 12.345678]]], ['p2', []]],
               'lines': {'simple': [[[0, 0, 0], [0, 0, 12.3]]], 'all': [[[0, 0, 0], [0, 0, 12.3]]]}}
    ex = element_explode(variant, 1, 'abc', 'sha')
    assert ex['label'] == 'Exploded: Driver Board, V2.0'   # Fusion's ':1' instance number is not printed
    assert ex['moves'] == {'1': [0.0, 0.0, 12.3457], '2': [0.0, 0.0, 0.0]}
    assert ex['shown'] == [1, 2] and ex['step'] == 'sha' and ex['planner'] == 1
    assert ex['lines']['simple'] == [[[0.0, 0.0, 0.0], [0.0, 0.0, 12.3]]]


def test_hand_lines_snap_to_the_nearest_model_axis_on_the_view():
    from sheet2d.project import basis_of
    basis = basis_of('trimetric')
    end = snap_orthogonal(basis, (0.0, 0.0), (1.0, 30.0))
    # Model Z points straight up a trimetric view: a nearly vertical stroke becomes exactly vertical.
    assert abs(end[0]) < 1e-9 and abs(end[1] - 30.0) < 1e-9
    t, r, u = basis
    end = snap_orthogonal(basis, (0.0, 0.0), (r[0] * 40 + 1.0, u[0] * 40))
    k = end[0] / r[0]
    assert abs(end[1] - k * u[0]) < 1e-9        # along model X's picture on the sheet


def test_line_mode_defaults_to_simple():
    assert line_mode({}) == 'simple' and line_mode({'explode_lines': 'all'}) == 'all'
    assert line_mode({'explode_lines': 'bogus'}) == 'simple'
    geom = {'explode_lines': {'simple': [[(0, 0), (0, 5)]], 'all': [[(0, 0), (0, 5)], [(1, 1), (2, 1)]]}}
    el = {'explode_lines': 'off', 'sketch': [{'pts': [[0, 0], [3, 0]]}]}
    assert trail_lines(el, geom) == [[(0.0, 0.0), (3.0, 0.0)]]
    assert len(trail_lines({'explode_lines': 'all'}, geom)) == 2


# ---- drawn from a model ----

def _boxes_step(path):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    plate = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(80, 50, 10)).Shape()
    block = BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 10), gp_Pnt(40, 40, 30)).Shape()
    pin = BRepPrimAPI_MakeBox(gp_Pnt(55, 20, 10), gp_Pnt(65, 30, 40)).Shape()
    tp.write_step(path, [(plate, 'Plate'), (block, 'Block'), (pin, 'Pin')])
    return path


@pytest.fixture(scope='module')
def boxes(tmp_path_factory):
    return _boxes_step(str(tmp_path_factory.mktemp('ex') / 'boxes.step'))


def _variant(lift=40.0):
    return {'id': 'all', 'label': 'Exploded', 'partIds': None,
            'paths': [['p0', []], ['p1', [[0, 0, lift]]], ['p2', [[0, 0, 20], [30, 0, 0]]]],
            'lines': {'simple': [[[25, 25, 20], [25, 25, 20 + lift]]],
                      'all': [[[25, 25, 20], [25, 25, 20 + lift]], [[60, 25, 25], [60, 25, 45], [90, 25, 45]]]}}


def _placed(step, variant=None, **extra):
    from sheet2d.viewsheet import clear_view_geometry
    from vieweng.xq import _hash
    clear_view_geometry()
    doc, sheet = _go(None, 'add_sheet')
    ex = element_explode(variant or _variant(), 1, 'key', _hash(step))
    args = dict(id='vx', sheet=sheet['id'], kind='exploded', view='trimetric', explode=ex, x=60, y=80, w=200,
                h=150, scale='1:2')
    args.update(extra)
    doc, _ = _go(doc, 'place_view', **args)
    return doc


def _el(doc):
    return next(el for el in doc['sheets'][0]['elements'] if el.get('id') == 'vx')


def _texts(doc):
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    return [item[3] for item in render_sheets(DrawingDocument.from_dict(doc))[0].items if item[0] == 'tx']


def _expl(doc):
    from sheet2d.model import DrawingDocument
    from sheet2d.render import render_sheets
    return [item for item in render_sheets(DrawingDocument.from_dict(doc))[0].items if 'expl' in item]


def test_exploded_view_moves_the_parts_and_draws_its_lines(boxes):
    from sheet2d.render import EXPLODE_OUT_OF_DATE as OUT_OF_DATE
    from sheet2d.viewsheet import refresh_exploded, refresh_views, view_geometry
    from vieweng.xq import render_exploded
    doc = _placed(boxes)
    assert refresh_views(doc, boxes) == ['vx']       # the plain view refresh skips it; the exploded refresh draws it
    geom = view_geometry(_el(doc)['geom'])
    assert geom['name'] == 'exploded' and geom['explode_sig']
    assembled, _t = render_exploded(boxes, 'trimetric', {})
    # Moving the block 40 up makes the view taller than the assembled model.
    e, a = geom['extent'], assembled['extent']
    assert e[3] - e[2] > a[3] - a[2] + 20 and e != a
    assert len(geom['explode_lines']['simple']) == 1 and len(geom['explode_lines']['all']) == 2
    texts = _texts(doc)
    assert 'EXPLODED' not in texts and 'EXPLODED VIEW' not in texts and OUT_OF_DATE not in texts    # no caption (HB rule 44, ADR-222)
    assert refresh_exploded(doc, boxes) == []          # nothing changed: not drawn again


def test_line_modes_and_hand_lines_need_no_redraw_and_survive_one(boxes):
    from sheet2d.viewsheet import refresh_exploded, view_geometry
    doc = _placed(boxes)
    refresh_exploded(doc, boxes)
    simple = len(_expl(doc))
    doc, _ = _go(doc, 'place_view', id='vx', explode_lines='all')
    assert len(_expl(doc)) > simple and refresh_exploded(doc, boxes) == []
    el = _el(doc)
    cx, cy = float(el['x']) + float(el['w']) / 2, float(el['y']) + float(el['h']) / 2
    doc, got = _go(doc, 'add_explode_line', id='vx', a=[cx, cy], b=[cx + 2, cy + 25])
    assert got['count'] == 1
    pts = _el(doc)['sketch'][0]['pts']
    assert abs(pts[1][0] - pts[0][0]) < 1e-6            # bent onto model Z: straight up the sheet
    doc, _ = _go(doc, 'place_view', id='vx', style='hidden_dashed')
    assert refresh_exploded(doc, boxes) == ['vx']       # a display change draws it again...
    assert _el(doc)['sketch'][0]['pts'] == pts          # ...and the hand line stays where it was
    doc, got = _go(doc, 'explode_lines_to_hand', id='vx')
    assert got['copied'] == 2 and _el(doc)['explode_lines'] == 'off' and got['count'] == 3
    doc, got = _go(doc, 'delete_explode_line', id='vx', index=0)
    assert got['count'] == 2
    assert view_geometry(_el(doc)['geom']) is not None


def test_a_detail_of_an_exploded_view_shows_its_explode_lines(boxes):
    """BACKLOG 2026-12-21 (ADR-236): the lines inside the circle, cut at it, and never outside."""
    from sheet2d.viewsheet import refresh_details, refresh_exploded, view_geometry
    doc = _placed(boxes)
    refresh_exploded(doc, boxes)
    el = _el(doc)
    before = len(_expl(doc))
    geom = view_geometry(el['geom'])
    (u0, v0), (u1, v1) = geom['explode_lines']['simple'][0][0], geom['explode_lines']['simple'][0][-1]
    e = geom['extent']
    cx = el['x'] + el['w'] / 2 + ((u0 + u1) / 2 - (e[0] + e[1]) / 2) * 0.5             # the view is at 1:2
    cy = el['y'] + el['h'] / 2 + ((v0 + v1) / 2 - (e[2] + e[3]) / 2) * 0.5
    doc, _ = _go(doc, 'add_detail_view', id='det', sheet=doc['sheets'][0]['id'], parent='vx', cx=cx, cy=cy, r=4.0, scale='2:1',
                 x=300, y=100, w=32, h=32)
    next(x for x in doc['sheets'][0]['elements'] if x['id'] == 'det')['geom'] = 'detail:det'      # the editor keeps it so
    assert refresh_details(doc, boxes) == ['det']
    lines = _expl(doc)
    assert len(lines) == before + 1
    inside = lines[-1][1]
    assert all(((x - 316) ** 2 + (y - 116) ** 2) ** 0.5 <= 16.01 for x, y in inside)
    assert abs(((inside[0][0] - inside[-1][0]) ** 2 + (inside[0][1] - inside[-1][1]) ** 2) ** 0.5 - 32) < 0.1    # right across
    doc, _ = _go(doc, 'place_view', id='vx', explode_lines='off')
    assert _expl(doc) == []                                                           # off in the view, off in the detail


def test_a_new_plan_or_a_new_model_shows_out_of_date_never_old_lines(boxes, tmp_path):
    from sheet2d.render import EXPLODE_OUT_OF_DATE as OUT_OF_DATE
    from sheet2d.viewsheet import refresh_exploded
    doc = _placed(boxes)
    refresh_exploded(doc, boxes)
    ex = element_explode(_variant(lift=60.0), 1, 'key', _el(doc)['explode']['step'])
    doc, _ = _go(doc, 'place_view', id='vx', explode=ex)
    assert OUT_OF_DATE in _texts(doc)
    assert refresh_exploded(doc, boxes) == ['vx'] and OUT_OF_DATE not in _texts(doc)
    # The model changed (another STEP): the plan is for the old one, so it waits for the editor to plan it again.
    other = str(tmp_path / 'other.step')
    shutil.copy(boxes, other)
    with open(other, 'a') as handle:
        handle.write('\n')
    assert refresh_exploded(doc, other) == []
    assert OUT_OF_DATE in _texts(doc)


def test_the_drawing_file_keeps_the_view_its_lines_and_hand_lines(boxes, tmp_path):
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    from sheet2d.viewsheet import clear_view_geometry, refresh_exploded, view_geometry
    doc = _placed(boxes, explode_lines='all')
    refresh_exploded(doc, boxes)
    el = _el(doc)
    doc, _ = _go(doc, 'add_explode_line', id='vx', a=[float(el['x']) + 20, float(el['y']) + 20],
                 b=[float(el['x']) + 60, float(el['y']) + 22])
    before = len(_expl(doc))
    path = str(tmp_path / 'x.srdrawing')
    write_drawing_file(path, doc, step_path=boxes)
    clear_view_geometry()
    got = read_drawing_file(path)
    geom = view_geometry(_el(got['document'])['geom'])
    assert geom['explode_sig'] and len(geom['explode_lines']['all']) == 2
    assert len(_expl(got['document'])) == before
    assert refresh_exploded(got['document'], boxes) == []   # same plan, same model: the saved lines stand


def test_engine_copy_has_one_node_per_solid_in_solid_order(boxes, tmp_path):
    from vieweng.explode_copy import write_view_copy
    out = str(tmp_path / 'copy.glb')
    got = write_view_copy(boxes, out)
    assert got['parts'] == 3 and got['names'] == ['Plate', 'Block', 'Pin']
    with open(out, 'rb') as handle:
        data = handle.read()
    magic, version, total = struct.unpack('<4sII', data[:12])
    assert magic == b'glTF' and version == 2 and total == len(data)
    n = struct.unpack('<I', data[12:16])[0]
    gltf = json.loads(data[20:20 + n])
    # Pre-order walk of the nodes gives the meshes in solid order: the planner's p0, p1, p2.
    order = []

    def walk(i):
        node = gltf['nodes'][i]
        if 'mesh' in node:
            order.append(gltf['meshes'][node['mesh']]['name'])
        for c in node.get('children') or []:
            walk(c)
    for root in gltf['scenes'][0]['nodes']:
        walk(root)
    assert order == ['Plate', 'Block', 'Pin']
    assert all(m['extras']['brepFaces'] and len(m['extras']['brepFaces']) == 12 for m in gltf['meshes'])


SPARKCAD_FILES = ('cad-model', 'explode-plan', 'explode-groups', 'explode-file', 'explode-steps', 'view-copy')


def test_shipped_planner_names_the_sparkcad_files_it_was_built_from(monkeypatch):
    """W4a: the editor ships a built copy of sparkCAD's planner. Its banner carries the IAP commit and one sha256 per
    sparkCAD file, which the IAP deploy compares with sparkCAD's own files (scripts/deploy_scad_drawing_worker.sh)."""
    import re
    from drawing_editor import explode_panel
    monkeypatch.delenv('SRDP_EXPLODE_PLANNER', raising=False)
    path = explode_panel.planner_path()
    assert path == explode_panel.PLANNER_SHIPPED
    with open(path, encoding='utf-8') as handle:
        head = ''.join(handle.readline() for _ in range(12))
    assert re.search(r'IAP commit [0-9a-f]{40}', head)
    for name in SPARKCAD_FILES:
        assert re.search(r'^//   [0-9a-f]{64}  %s\.ts$' % re.escape(name), head, re.M), name
    assert 'var SRExplode' in head


@pytest.mark.skipif(not shutil.which('node'), reason='needs Node')
def test_sparkcad_planner_plans_the_engine_copy(boxes, tmp_path):
    from drawing_editor.explode_panel import planner_path
    from vieweng.explode_copy import write_view_copy
    glb = str(tmp_path / 'copy.glb')
    write_view_copy(boxes, glb)
    out = str(tmp_path / 'plan.json')
    runner = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dev', 'explode_plan.cjs')
    subprocess.run(['node', runner, planner_path(), glb, out], check=True, capture_output=True)
    with open(out, encoding='utf-8') as handle:
        plan = json.load(handle)
    assert plan['parts'] == 3 and plan['variants'][0]['id'] == 'all'
    moves = moves_of(plan['variants'][0]['paths'])
    assert any(any(abs(c) > 1 for c in d) for d in moves.values())   # something moves
    for _pid, steps in plan['variants'][0]['paths']:
        for s in steps:
            assert sum(1 for c in s if abs(c) > 1e-6) <= 1        # every step runs along one model axis (ADR-111)


# ---- the editor ----

def test_editor_panel_places_an_exploded_view_and_replans_after_a_model_change(boxes, tmp_path, monkeypatch):
    from drawing_editor import links
    from drawing_editor.session import Session
    from sheet2d.viewsheet import clear_view_geometry
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    clear_view_geometry()
    doc, _ = _go(None, 'add_sheet')
    ses = Session(doc, step=boxes)
    ses.explode.start(wait=True)
    s = ses.scene()['explode']
    assert s['state'] == 'ready' and s['parts'] == 3 and not s['planned']
    assert ses.explode.copy_bytes()[:4] == b'glTF'
    ses.command('explode_plan', {'plan': {'version': 1, 'model': 'k', 'parts': 3, 'variants': [_variant()],
                                          'file': {'big': True}}})
    s = ses.scene()['explode']
    assert s['planned'] and s['views'] == [{'id': 'all', 'label': 'Exploded', 'parts': 3, 'on_sheet': False}]
    made = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0})
    _s, el = links.find_view(ses.doc, made['id'])
    assert el['kind'] == 'exploded' and abs(float(el['x']) + float(el['w']) / 2 - 200.0) < 1e-3
    frame = next(f for f in ses.scene()['frames'] if f['id'] == made['id'])
    assert frame['sides'] == [] and frame['explode_lines'] == 'simple' and frame['direction'] == 'trimetric'
    assert ses.scene()['explode']['views'][0]['on_sheet']
    ses.command('set_explode_lines', {'id': made['id'], 'lines': 'all'})
    ses.command('set_explode_direction', {'id': made['id'], 'view': 'isometric'})
    _s, el = links.find_view(ses.doc, made['id'])
    assert el['explode_lines'] == 'all' and el['view'] == 'isometric'
    # The model changes: the placed view is out of date until the page's new plan comes in; then it takes it.
    el['explode']['step'] = 'old'
    assert ses.scene()['explode']['stale'] == [made['id']]
    result = ses.command('replan_exploded', {})
    assert result == {'updated': [made['id']], 'missing': [], 'gone': {}} and ses.scene()['explode']['stale'] == []
    ses.command('undo', {})
    assert ses.scene()['explode']['stale'] == [made['id']]
    ses.command('replan_exploded', {})
    # The editor ships a newer sparkCAD planner (W4a): views planned by the old one are offered for re-planning.
    _s, el = links.find_view(ses.doc, made['id'])
    el['explode']['planner'] = 0
    assert ses.scene()['explode']['stale'] == [made['id']]
    assert ses.command('replan_exploded', {})['updated'] == [made['id']]
    assert ses.scene()['explode']['stale'] == []


def test_without_the_planner_the_panel_says_so(boxes, monkeypatch, tmp_path):
    from drawing_editor.session import Session
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(tmp_path / 'missing.js'))
    doc, _ = _go(None, 'add_sheet')
    ses = Session(doc, step=boxes)
    ses.explode.start(wait=True)
    assert ses.scene()['explode']['state'] == 'no_planner'
    with pytest.raises(ValueError):
        ses.command('place_exploded_view', {'variant': 'all', 'x': 1, 'y': 1})


# ---- the 3D explode window (ADR-129, ADR-108 Phase 2) ----

def test_window_steps_set_the_moves_and_are_checked():
    from sheet2d.exploded import set_steps
    ex = element_explode({'id': 'g:1', 'label': 'x', 'partIds': ['p1', 'p2'], 'paths': [['p1', [[0, 0, 5]]]],
                          'lines': {}, 'holds': [['p2', ['p1']]], 'blocks': []}, 1, 'k', 's')
    assert ex['paths'] == {'1': [[0.0, 0.0, 5.0]]} and ex['holds'] == [['p2', ['p1']]] and ex['edited'] == {}
    set_steps(ex, {'1': [[0, 0, 10], [0, 5, 0], [0, 0, 0]], '2': [[3, 4, 0]]}, {'2': False}, {'1': 'Block'},
              {'simple': [[[0, 0, 0], [0, 0, 10]]], 'all': []}, {'2': 'Screw'})
    assert ex['moves'] == {'1': [0.0, 5.0, 10.0], '2': [3.0, 4.0, 0.0]}   # a screw's step may run along its own axis
    assert ex['paths']['1'] == [[0.0, 0.0, 10.0], [0.0, 5.0, 0.0]]       # a zero step is dropped
    assert ex['picks'] == {'2': False} and ex['pick_names'] == {'2': 'Screw'} and ex['edited'] == {'1': 'Block'}
    with pytest.raises(ValueError):
        set_steps(ex, {'3': [[0, 0, 1]]})          # solid 3 is not in this view
    with pytest.raises(ValueError):
        set_steps(ex, {'1': [[0, 'x', 1]]})
    with pytest.raises(ValueError):
        set_steps(ex, {'1': [[0, 0, float('inf')]]})


def test_a_model_change_keeps_hand_edited_steps_by_part_name():
    from sheet2d.exploded import carry_edits, set_steps
    old = element_explode(_variant(), 1, 'k', 'old')
    set_steps(old, {'0': [], '1': [[0, 0, 99]], '2': [[0, 0, 20], [30, 0, 0]]}, {'2': False}, {'1': 'Block'},
              {'simple': [], 'all': []}, {'2': 'Pin'})
    new = element_explode(_variant(lift=60.0), 1, 'k2', 'new')
    # The new model lists its solids in another order and has lost nothing.
    gone = carry_edits(old, new, ['Block:1', 'Plate:1', 'Pin:1'])
    assert gone == []
    assert new['paths']['0'] == [[0.0, 0.0, 99.0]] and new['edited'] == {'0': 'Block'}   # Block is solid 0 now
    assert new['picks'] == {'2': False} and new['pick_names'] == {'2': 'Pin'}
    assert new['lines_stale'] is True
    new2 = element_explode(_variant(lift=60.0), 1, 'k2', 'new')
    assert carry_edits(old, new2, ['Plate', 'Pin', 'Other']) == ['Block']                # flagged for review
    assert new2['edited'] == {} and new2['paths']['1'] == [[0.0, 0.0, 60.0]]            # unedited parts: new plan


@pytest.mark.skipif(not shutil.which('node'), reason='needs Node')
def test_window_lines_match_the_planner_lines_for_unchanged_steps(boxes, tmp_path):
    """The 3D window works out smart lines with the same sparkCAD code as the planner: same steps, same lines."""
    from drawing_editor.explode_panel import EDITOR_SHIPPED, planner_path
    from vieweng.explode_copy import write_view_copy
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    glb = str(tmp_path / 'copy.glb')
    write_view_copy(boxes, glb)
    plan_out = str(tmp_path / 'plan.json')
    subprocess.run(['node', os.path.join(root, 'dev', 'explode_plan.cjs'), planner_path(), glb, plan_out], check=True,
                   capture_output=True)
    with open(plan_out, encoding='utf-8') as handle:
        variant = json.load(handle)['variants'][0]
    ex = element_explode(variant, 1, 'k', 's')
    src = tmp_path / 'in.json'
    src.write_text(json.dumps({k: ex[k] for k in ('paths', 'shown', 'holds', 'blocks')}))
    out = tmp_path / 'out.json'
    subprocess.run(['node', os.path.join(root, 'dev', 'explode_lines.cjs'), EDITOR_SHIPPED, glb, str(src), str(out)],
                   check=True, capture_output=True)
    got = json.loads(out.read_text())

    def key(lines):
        return sorted(tuple(tuple(round(c, 2) for c in p) for p in line) for line in lines)
    assert key(got['simple']) == key(ex['lines']['simple']) and key(got['all']) == key(ex['lines']['all'])


def test_window_result_redraws_the_view_and_undo_puts_the_old_steps_back(boxes, tmp_path, monkeypatch):
    from drawing_editor import links
    from drawing_editor.session import Session
    from sheet2d.viewsheet import clear_view_geometry, view_geometry
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    clear_view_geometry()
    doc, _ = _go(None, 'add_sheet')
    ses = Session(doc, step=boxes)
    ses.explode.start(wait=True)
    ses.command('explode_plan', {'plan': {'version': 1, 'model': 'k', 'parts': 3, 'variants': [_variant()]}})
    made = ses.command('place_exploded_view', {'variant': 'all', 'x': 200.0, 'y': 150.0})
    data = ses.command('explode_editor_data', {'id': made['id']})
    assert data['paths'] == {'0': [], '1': [[0.0, 0.0, 40.0]], '2': [[0.0, 0.0, 20.0], [30.0, 0.0, 0.0]]}
    assert data['planned'] == data['paths'] and data['edited'] == {} and data['line_mode'] == 'simple'
    _s, el = links.find_view(ses.doc, made['id'])
    before = view_geometry(el['geom'])['extent']
    ses.command('set_explode_steps', {'id': made['id'], 'paths': {'1': [[0, 0, 120]], '2': data['paths']['2']},
                                      'picks': {}, 'edited': {'1': 'Block'},
                                      'lines': {'simple': [[[25, 25, 20], [25, 25, 140]]], 'all': []}})
    _s, el = links.find_view(ses.doc, made['id'])
    assert el['explode']['moves']['1'] == [0.0, 0.0, 120.0] and el['explode']['edited'] == {'1': 'Block'}
    after = view_geometry(el['geom'])['extent']
    assert after != before                                     # drawn again from the model with the new steps
    ses.command('undo', {})
    _s, el = links.find_view(ses.doc, made['id'])
    assert el['explode']['moves']['1'] == [0.0, 0.0, 40.0] and el['explode']['edited'] == {}
    with pytest.raises(ValueError):
        ses.command('set_explode_steps', {'id': made['id'], 'paths': {'1': [[0, 0, 1]]}})   # no lines
