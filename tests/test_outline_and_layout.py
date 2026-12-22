"""Outlines drawn heavy (ADR-181); first views spread over the sheet and balloons with clear leaders (ADR-182)."""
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
