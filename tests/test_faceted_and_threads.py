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
    origin, axis, radius, z0, z1 = found
    assert abs(abs(axis[2]) - 1.0) < 1e-3
    assert abs(radius - 3.0) < 1e-2
    assert abs(origin[0] - 5.0) < 1e-2 and abs(origin[1] - 6.0) < 1e-2
    assert abs((z1 - z0) - 3.0) < 1e-2


def test_a_circle_and_a_wavy_loop_are_not_helices():
    t = np.linspace(0, 2 * math.pi, 200)
    assert xq._helix(np.c_[3 * np.cos(t), 3 * np.sin(t), np.zeros_like(t)]) is None
    wavy = (40 + 2 * np.sin(8 * t))
    assert xq._helix(np.c_[wavy * np.cos(t), wavy * np.sin(t), np.zeros_like(t)]) is None


THREAD = (np.zeros(3), np.array([0.0, 0.0, 1.0]), 2.5, 3.0, 0.0, 10.0, True)  # an M6 tapped hole


def _sweep(line):
    pts = np.array(line['pts'])
    turn = np.unwrap(np.arctan2(pts[:, 1], pts[:, 0]))
    return abs(float(turn[-1] - turn[0]))


def test_the_end_view_shows_a_three_quarter_circle_at_the_major_diameter():
    lines = xq._thread_lines([THREAD], (0, 0, 1), (1, 0, 0), (0, 1, 0), None, None, 1.0, 0.01, 0.01, wire=True)
    assert len(lines) == 1 and lines[0]['style'] == 'thr'
    radii = np.hypot(*np.array(lines[0]['pts']).T)
    assert np.allclose(radii, 3.0, atol=2e-3)
    assert abs(_sweep(lines[0]) - 1.5 * math.pi) < 0.05


def test_the_side_view_shows_two_lines_along_the_thread():
    lines = xq._thread_lines([THREAD], (0, -1, 0), (1, 0, 0), (0, 0, 1), None, None, 1.0, 0.01, 0.01, wire=True)
    assert len(lines) == 2
    xs = sorted(round(float(np.mean([p[0] for p in ln['pts']])), 6) for ln in lines)
    assert xs == [-3.0, 3.0]


def test_no_end_circle_where_a_chamfer_already_draws_one():
    rim = {'o': (0.0, 0.0, 10.0), 'r': 3.05}
    lines = xq._thread_lines([THREAD], (0, 0, 1), (1, 0, 0), (0, 1, 0), None, None, 1.0, 0.01, 0.01, wire=True,
                             analytic=[rim])
    assert lines == []


def test_thread_lines_keep_their_style():
    assert normalize_lines([{'kind': 'poly', 'style': 'thr', 'pts': [(0, 0), (1, 0)]}])[0]['style'] == 'thr'
