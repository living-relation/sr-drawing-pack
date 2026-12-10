"""A body made of flat facets draws as its outline, and a modeled thread draws as the thread symbol."""
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'SRDrawing'))

pytest.importorskip('OCP')

from vieweng import xq  # noqa: E402
from sheet2d.engines import normalize_lines  # noqa: E402


def _faceted_cylinder(sides=48, radius=10.0, height=20.0):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt, gp_Vec
    poly = BRepBuilderAPI_MakePolygon()
    for i in range(sides):
        a = 2 * math.pi * i / sides
        poly.Add(gp_Pnt(radius * math.cos(a), radius * math.sin(a), 0.0))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, height)).Shape()


def test_a_faceted_body_is_found_and_a_box_is_not():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    assert xq._facet_edges(BRepPrimAPI_MakeBox(10, 20, 30).Shape(), 0.5) is None
    data = xq._facet_edges(_faceted_cylinder(), 0.5)
    assert data is not None
    _points, counts, _tangent, _analytic, normals, crease = data
    assert len(counts) == 48 * 3
    assert int(crease.sum()) == 96  # the top and bottom rims; the 48 side seams are smooth


def test_a_faceted_body_keeps_its_rims_and_only_the_silhouette_seams():
    empty = xq._empty_edges()
    faceted = [('band', xq._facet_edges(_faceted_cylinder(), 0.5))]
    _points, counts, _tangent, _analytic = xq._with_facet_outline(*empty, faceted, (0.0, -1.0, 0.0))
    assert len(counts) == 96 + 2  # both rims plus the two seams on the left and right outline


def _helix(radius=3.0, pitch=1.0, turns=3.0, n=200):
    t = np.linspace(0, 2 * math.pi * turns, n)
    return np.c_[radius * np.cos(t), radius * np.sin(t), pitch * t / (2 * math.pi)]


def test_a_helix_is_found_with_its_axis_and_radius():
    found = xq._helix(_helix() + (5.0, 6.0, 7.0))
    assert found is not None
    origin, axis, radius, z0, z1, pitch = found
    assert abs(pitch - 1.0) < 1e-2
    assert abs(abs(axis[2]) - 1.0) < 1e-3
    assert abs(radius - 3.0) < 1e-2
    assert abs(origin[0] - 5.0) < 1e-2 and abs(origin[1] - 6.0) < 1e-2
    assert abs((z1 - z0) - 3.0) < 1e-2


def test_a_circle_and_a_wavy_loop_are_not_helices():
    t = np.linspace(0, 2 * math.pi, 200)
    assert xq._helix(np.c_[3 * np.cos(t), 3 * np.sin(t), np.zeros_like(t)]) is None
    wavy = (40 + 2 * np.sin(8 * t))
    assert xq._helix(np.c_[wavy * np.cos(t), wavy * np.sin(t), np.zeros_like(t)]) is None


# An M6 tapped hole: open at z=10, stops in material at z=0 (ADR-114 thread-end line there).
THREAD = (np.zeros(3), np.array([0.0, 0.0, 1.0]), 2.5, 3.0, 0.0, 10.0, True, 1.0, (True, False))
SCREW = (np.zeros(3), np.array([0.0, 0.0, 1.0]), 2.5, 3.0, 0.0, 10.0, False, 1.0, (False, True))


def _sweep(line):
    pts = np.array(line['pts'])
    turn = np.unwrap(np.arctan2(pts[:, 1], pts[:, 0]))
    return abs(float(turn[-1] - turn[0]))


def test_the_end_view_shows_a_three_quarter_circle_at_the_major_diameter():
    lines, infos = xq._thread_lines([THREAD], (0, 0, 1), (1, 0, 0), (0, 1, 0), None, None, 1.0, 0.01, 0.01,
                                    wire=True)
    assert infos == []
    assert len(lines) == 1 and lines[0]['style'] == 'thr'
    radii = np.hypot(*np.array(lines[0]['pts']).T)
    assert np.allclose(radii, 3.0, atol=2e-3)
    assert abs(_sweep(lines[0]) - 1.5 * math.pi) < 0.05


def _mean_x(line):
    return round(float(np.mean([p[0] for p in line['pts']])), 6)


def test_a_tapped_hole_from_the_side_is_thick_minor_thin_major_and_one_end_line():
    lines, infos = xq._thread_lines([THREAD], (0, -1, 0), (1, 0, 0), (0, 0, 1), None, None, 1.0, 0.01, 0.01,
                                    wire=True)
    thick = sorted(_mean_x(ln) for ln in lines if ln['thread_part'] == 'minor')
    thin = sorted(_mean_x(ln) for ln in lines if ln['thread_part'] == 'major')
    ends = [ln for ln in lines if ln['thread_part'] == 'end']
    assert thick == [-2.5, 2.5] and all(ln['style'] == 'vis' for ln in lines if ln['thread_part'] == 'minor')
    assert thin == [-3.0, 3.0] and all(ln['style'] == 'thr' for ln in lines if ln['thread_part'] == 'major')
    assert len(ends) == 1 and all(abs(p[1]) < 1e-9 for p in ends[0]['pts'])  # at z=0, the bottom
    assert len(infos) == 1 and infos[0]['internal'] and infos[0]['pitch'] == 1.0


def test_a_screw_from_the_side_is_thick_major_thin_minor_and_its_end_line():
    lines, _infos = xq._thread_lines([SCREW], (0, -1, 0), (1, 0, 0), (0, 0, 1), None, None, 1.0, 0.01, 0.01,
                                     wire=True)
    assert sorted(_mean_x(ln) for ln in lines if ln['style'] == 'vis' and ln['thread_part'] == 'major') == [-3.0, 3.0]
    assert sorted(_mean_x(ln) for ln in lines if ln['style'] == 'thr') == [-2.5, 2.5]
    ends = sorted((ln for ln in lines if ln['thread_part'] == 'end'), key=lambda ln: ln['pts'][0][1])
    # z=0 is the tip, where the thread runs out: its outline closes the screw across the major diameter.
    # z=10 is where the thread stops on the shank: the thread-end line.
    assert [round(ln['pts'][0][1], 6) for ln in ends] == [0.0, 10.0]
    assert all(abs(abs(ln['pts'][0][0]) - 3.0) < 1e-9 and abs(abs(ln['pts'][-1][0]) - 3.0) < 1e-9 for ln in ends)


def test_a_slanted_screw_shows_both_ends_at_its_major_diameter():
    t = np.array([0.0, -0.8, 0.6])
    lines, _infos = xq._thread_lines([SCREW], t, (1, 0, 0), np.cross(t, (1, 0, 0)), None, None, 1.0, 0.01, 0.01,
                                     wire=True)
    assert len([ln for ln in lines if ln['thread_part'] == 'end' and ln['style'] == 'vis']) == 2


def test_thread_teeth_silhouettes_are_dropped_from_the_side():
    segs = np.array([[[3.0, 0, 5], [2.9, 0, 5.2]],     # on the thread: dropped
                     [[3.0, 0, 15], [3.0, 0, 16]],     # past the thread's end: kept
                     [[8.0, 0, 5], [8.0, 0, 6]]])      # far outside: kept
    assert list(xq._thread_zone(segs, [SCREW], [0])) == [True, False, False]


def test_no_end_circle_where_a_chamfer_already_draws_one():
    rim = {'o': (0.0, 0.0, 10.0), 'r': 3.05}
    lines, _infos = xq._thread_lines([THREAD], (0, 0, 1), (1, 0, 0), (0, 1, 0), None, None, 1.0, 0.01, 0.01,
                                     wire=True, analytic=[rim])
    assert lines == []


def test_thread_lines_keep_their_style():
    assert normalize_lines([{'kind': 'poly', 'style': 'thr', 'pts': [(0, 0), (1, 0)]}])[0]['style'] == 'thr'


def test_a_screw_end_on_keeps_its_major_circle_thick_and_its_minor_arc_thin():
    lines, _infos = xq._thread_lines([SCREW], (0, 0, 1), (1, 0, 0), (0, 1, 0), None, None, 1.0, 0.01, 0.01,
                                     wire=True)
    thick = [ln for ln in lines if ln['style'] == 'vis']
    thin = [ln for ln in lines if ln['style'] == 'thr']
    assert len(thick) == 1 and np.allclose(np.hypot(*np.array(thick[0]['pts']).T), 3.0, atol=2e-3)
    assert len(thin) == 1 and abs(_sweep(thin[0]) - 1.5 * math.pi) < 0.05


def test_a_slanted_screw_keeps_its_outline_lines():
    t = np.array([0.0, -0.8, 0.6])
    lines, infos = xq._thread_lines([SCREW], t, (1, 0, 0), np.cross(t, (1, 0, 0)), None, None, 1.0, 0.01, 0.01,
                                    wire=True)
    assert infos == [] and len([ln for ln in lines if ln['thread_part'] == 'major']) == 2


def test_a_round_edge_square_to_the_thread_stays():
    """The screw's tip circle and the shank under the head lie in the thread's zone but are real ends."""
    ring = np.array([[2.5 * math.cos(a), 2.5 * math.sin(a), 10.0] for a in np.linspace(0, 2 * math.pi, 40)])
    assert xq._end_circle(ring, [SCREW], [0])
    seam = np.array([[2.5, 0.0, z] for z in np.linspace(1.0, 9.0, 40)])
    assert not xq._end_circle(seam, [SCREW], [0])


def test_a_modeled_screw_keeps_its_tip_and_its_thread_end_in_every_view():
    import thread_parts as tp
    import tempfile
    from sheet2d.engines import normalize_lines  # noqa: F401
    path = os.path.join(tempfile.mkdtemp(), 'screw.step')
    tp.write_step(path, [(tp.screw(), 'M6 screw')])
    views, _ = xq._render(path, ['front', 'trimetric'], workers=1, small_pct=0)[:2]
    front = [ln for ln in views['front']['lines'] if ln.get('thread_part') == 'end']
    # Tip at z=16 and the thread's end near z=1, each across the major diameter (6 mm).
    ys = sorted(round(np.mean([p[1] for p in ln['pts']]), 1) for ln in front)
    assert len(ys) == 2 and ys[1] - ys[0] > 13
    for ln in front:
        xs = [p[0] for p in ln['pts']]
        assert max(xs) - min(xs) > 5.5
    assert len([ln for ln in views['trimetric']['lines'] if ln.get('thread_part') == 'end']) >= 2
