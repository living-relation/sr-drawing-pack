"""Outlines drawn heavy (ADR-181); first views spread over the sheet and balloons with clear leaders (ADR-182)."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'SRDrawing'))

from sheet2d.callouts import crosses, off_bubbles, settle  # noqa: E402
from sheet2d.viewsheet import REGION, _overlap, layout  # noqa: E402

REV = (330.0, 262.0, 423.0, 272.0)
SLIM = {'front': (0, 150, 0, 306), 'top': (0, 150, 0, 155), 'right': (0, 155, 0, 306), 'trimetric': (0, 120, 0, 270)}
FLAT = {'front': (0, 120, 0, 38), 'top': (0, 120, 0, 120), 'right': (0, 120, 0, 38), 'trimetric': (0, 120, 0, 75)}


@pytest.mark.parametrize('ext', [SLIM, FLAT])
@pytest.mark.parametrize('projection', ['third', 'first'])
def test_the_first_views_leave_the_left_border_and_stay_in_line(ext, projection):
    out = layout(ext, REV, projection=projection)
    f = dict(out['frames'], trimetric=out['trimetric']['frame'])
    left = min(v[0] for v in f.values()) - REGION[0]
    assert left > 5.0
    assert max(v[0] + v[2] for v in f.values()) <= REGION[2] + 1e-6
    mid = {n: (v[0] + v[2] / 2.0, v[1] + v[3] / 2.0) for n, v in f.items()}
    assert mid['front'][0] == pytest.approx(mid['top'][0]) and mid['front'][1] == pytest.approx(mid['right'][1])
    names = list(f)
    assert not [1 for i, a in enumerate(names) for b in names[i + 1:]
                if _overlap((f[a]), (f[b]))]


def test_a_leader_moves_off_the_scale_text_and_other_balloons():
    text = (90.0, 90.0, 110.0, 95.0)
    placed = [(100.0, 80.0, 100.0, 120.0), (130.0, 80.0, 125.0, 120.0)]
    out = settle(placed, text, [text], (400.0, 280.0), 6.0)
    assert out[1] == placed[1] and out[0][2:] == placed[0][2:]
    box = [(90, 90), (110, 90), (110, 95), (90, 95)]
    assert not any(crosses(out[0][:2], out[0][2:], box[i], box[(i + 1) % 4]) for i in range(4))
    # the far balloon's leader ran through the near one
    line = off_bubbles([(50.0, 50.0, 90.0, 50.0, 'left'), (70.0, 50.0, 90.0, 80.0, 'left')], 6.0)
    assert sorted(p[:2] for p in line) == [(50.0, 50.0), (70.0, 50.0)]


def _crowd(seed, n=42):
    """An exploded view of `n` items on a size B sheet, most of them along its diagonal: (view, leader tips)."""
    import random
    r = random.Random(seed)
    w, h = r.uniform(120, 355), r.uniform(90, 175)
    x, y = (431.8 - w) / 2, 30 + (230 - h) / 2
    tips = []
    for _ in range(n):
        t = r.random()
        px, py = x + w * t + r.gauss(0, 8), y + h * t + r.gauss(0, h * .12)
        tips.append({'x': min(max(px, x), x + w), 'y': min(max(py, y), y + h)})
    return (x, y, w, h), tips


@pytest.mark.parametrize('seed', [3, 9, 30])
def test_forty_balloons_on_a_view_and_no_line_runs_over_another_one(seed):
    """ADR-345, look 20: with 42 balloons the lines of three ran over two others. A neighbor makes room; the engineer's own never does."""
    from sheet2d.callouts import _through
    from sheet2d.commands import execute
    (x, y, w, h), tips = _crowd(seed)
    doc = execute(execute(None, 'add_sheet', {'id': 's0'})['document'], 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v', 'x': x, 'y': y, 'w': w, 'h': h, 'label': ''})['document']
    doc = execute(doc, 'bom_from_components', {'components': [{'description': 'PART %d' % i} for i in range(43)]})['document']
    keys = [row['key'] for row in doc['bom']]
    ask = {'sheet': 's1', 'view': 'v', 'tips': dict(zip(keys, tips)), 'skip_untargeted': True}

    def look(doc):
        found = {e['bom_key']: (e['x'], e['y'], e['ax'], e['ay']) for e in doc['sheets'][1]['elements'] if e['type'] == 'balloon'}
        return found, [(a, b) for a in found for b in found if a != b and (
            _through(found[a], found[b], 5.2) or crosses(found[a][:2], found[a][2:], found[b][:2], found[b][2:]))]
    placed, over = look(execute(doc, 'auto_balloons', ask)['document'])
    assert len(placed) == 42 and over == []
    # the engineer's own balloon, right where the program would put one of its own
    at = placed[keys[0]]
    doc = execute(doc, 'place_balloon', {'sheet': 's1', 'view': 'v', 'bom_key': keys[42], 'x': at[0], 'y': at[1], 'ax': at[2], 'ay': at[3]})['document']
    again, _over = look(execute(doc, 'auto_balloons', ask)['document'])
    assert again[keys[42]] == at and len(again) == 43
    assert all((a[0] - at[0]) ** 2 + (a[1] - at[1]) ** 2 > 10.4 ** 2 for k, a in again.items() if k != keys[42])


def test_neighbors_make_room_for_a_balloon_a_rebuild_adds():
    """ADR-345: sheet 3 of the made-up 60-part assembly of look 20. Balloon 41 came with a Rebuild, no spot was free, and the lines of 38 and 39 ran over it."""
    from sheet2d.callouts import _through
    from sheet2d.commands import execute, make_room
    from sheet2d.model import DrawingDocument
    spots = {27: (248.7, 131.7, 349.2, 98.8), 35: (239.1, 149.0, 321.3, 160.1), 36: (247.6, 144.1, 336.0, 154.2), 37: (261.4, 137.0, 321.3, 142.3),
             38: (270.0, 132.6, 336.0, 134.3), 39: (278.6, 128.3, 344.0, 122.4), 40: (297.0, 118.9, 321.3, 116.4), 41: (291.5, 134.3, 305.2, 131.4)}
    doc = execute(execute(None, 'add_sheet', {'id': 's0'})['document'], 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'place_view', {'sheet': 's1', 'id': 'v', 'x': 118.7, 'y': 100.9, 'w': 194.5, 'h': 98.6, 'label': '', 'kind': 'exploded'})['document']
    doc = execute(doc, 'bom_from_components', {'components': [{'description': 'PART %d' % i} for i in range(1, 43)]})['document']
    keys = {row['item']: row['key'] for row in doc['bom']}
    for item, (ax, ay, x, y) in spots.items():
        doc = execute(doc, 'place_balloon', {'sheet': 's1', 'view': 'v', 'id': 'b%d' % item, 'bom_key': keys[item], 'x': x, 'y': y, 'ax': ax, 'ay': ay, 'auto': True})['document']

    def places(doc):
        return {e['id']: (e['x'], e['y'], e['ax'], e['ay']) for e in doc['sheets'][1]['elements'] if e['type'] == 'balloon'}

    def over(at, k):
        return [o for o in at if o != k and (_through(at[k], at[o], 5.65) or _through(at[o], at[k], 5.65) or crosses(at[k][:2], at[k][2:], at[o][:2], at[o][2:]))]

    def after(doc, ids):
        drawing = DrawingDocument.from_dict(doc)
        make_room(drawing, 'v', ids)
        return places(drawing.to_dict())
    was = places(doc)
    assert sorted(over(was, 'b41')) == ['b38', 'b39']
    assert after(doc, ['b40']) == was                       # nothing is in its way: nothing moves
    now = after(doc, ['b41'])
    assert not any(over(now, k) for k in now) and all(now[k][2:] == was[k][2:] for k in was)
    moved = {k for k in was if now[k] != was[k]}
    assert 'b41' in moved and 1 < len(moved) < 4
    by_hand = json.loads(json.dumps(doc))
    for e in by_hand['sheets'][1]['elements']:
        if e['id'] in moved - {'b41'}:
            e['by_hand'] = True                             # the engineer dragged these: they stay
    held = after(by_hand, ['b41'])
    assert all(held[k] == was[k] for k in moved - {'b41'})
    assert after(by_hand, list(moved - {'b41'})) == was


def test_the_edge_on_flat_of_a_rounded_box_is_outline(tmp_path):
    pytest.importorskip('vtk')
    BRepPrimAPI = pytest.importorskip('OCP.BRepPrimAPI')
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    box = BRepPrimAPI.BRepPrimAPI_MakeBox(60.0, 40.0, 30.0).Shape()
    fillet = BRepFilletAPI_MakeFillet(box)
    walk = TopExp_Explorer(box, TopAbs_EDGE)
    while walk.More():
        edge = (getattr(TopoDS, 'Edge_s', None) or TopoDS.Edge)(walk.Current())
        fillet.Add(5.0, edge)
        walk.Next()
    writer = STEPControl_Writer()
    writer.Transfer(fillet.Shape(), STEPControl_AsIs)
    path = str(tmp_path / 'round.step')
    writer.Write(path)
    from sheet2d.viewsheet import build_step_sheet, view_geometry
    doc, _ = build_step_sheet(path, 'round')
    front = next(e for e in doc['sheets'][0]['elements'] if e.get('id') == 'v_front')
    geom = view_geometry(front['geom'])
    u0, u1, v0, v1 = geom['extent']
    thin_on_outline = [ln for ln in geom['lines'] if ln['style'] == 'thin' and ln.get('pts')
                       and all(min(p[0] - u0, u1 - p[0], p[1] - v0, v1 - p[1]) < 0.1 for p in ln['pts'])]
    assert not thin_on_outline
    assert [ln for ln in geom['lines'] if ln['style'] == 'thin']        # the flat's edges inside stay tangent edges


def test_a_leader_never_runs_over_another_view():
    from sheet2d.callouts import _cuts, _hits_hull, hull
    frame, other = (100.0, 100.0, 200.0, 200.0), (100.0, 40.0, 200.0, 90.0)
    outline = hull([(150, 100), (200, 125), (200, 175), (150, 200), (100, 175), (100, 125), (150, 150)])
    assert len(outline) == 6 and _hits_hull(150, 150, 5, outline) and not _hits_hull(107, 107, 6, outline)
    # the ring under the view was full, so this balloon went under the other view
    placed = [(150.0, 30.0, 150.0, 100.0), (90.0, 150.0, 100.0, 150.0)]
    out = settle(placed, None, [frame, other], (400.0, 280.0), 6.0, frame, outline)
    assert out[1] == placed[1] and out[0][2:] == placed[0][2:]
    assert not _cuts(out[0][:2], out[0][2:], other) and not _hits_hull(out[0][0], out[0][1], 6.0, outline)
    assert abs(out[0][0] - 150.0) + abs(out[0][1] - 100.0) < 45.0
