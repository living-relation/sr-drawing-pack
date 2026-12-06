"""Holes, arcs and ellipses print round: no printed chord strays more than CHORD_TOL_MM from the true curve."""
import math

from sheet2d.canvas import Sheet
from sheet2d.engines.curves import CHORD_TOL_MM, segments_for
from sheet2d.viewsheet import draw_view_lines


def _worst_gap(points, center, r):
    worst = 0.0
    for a, b in zip(points, points[1:]):
        mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        worst = max(worst, r - math.hypot(mid[0] - center[0], mid[1] - center[1]))
    return worst


def _draw(lines, scale):
    sh = Sheet()
    el = {'x': 0.0, 'y': 0.0, 'w': 100.0, 'h': 100.0}
    geom = {'lines': lines, 'extent': (-50.0, 50.0, -50.0, 50.0)}
    draw_view_lines(sh, el, geom, scale, min_mm=0, small_mm=0)
    return [item[1] for item in sh.items if item[0] == 'pl']


def test_segment_count_keeps_the_chord_within_tolerance():
    for r in (0.2, 1.0, 3.24, 20.0, 150.0):
        n = segments_for(r)
        assert r * (1.0 - math.cos(math.pi / n)) <= CHORD_TOL_MM + 1e-12
    assert segments_for(3.24) > 12  # the old count printed a 20 mm hole at 1:3 as a 12-sided shape


def test_a_hole_prints_round_at_any_scale():
    for scale in (1.0 / 3.0, 1.0, 4.0):
        (pts,) = _draw([{'kind': 'circle', 'c': (5.0, 2.0), 'r': 9.72, 'style': 'vis'}], scale)
        center, r = (50.0 + 5.0 * scale, 50.0 + 2.0 * scale), 9.72 * scale
        assert _worst_gap(pts, center, r) <= CHORD_TOL_MM + 1e-9


def test_an_arc_prints_round_and_keeps_its_ends():
    line = {'kind': 'arc', 'c': (0.0, 0.0), 'r': 40.0, 'a0': 0.3, 'a1': 2.2, 'style': 'vis'}
    (pts,) = _draw([line], 1.0)
    assert _worst_gap(pts, (50.0, 50.0), 40.0) <= CHORD_TOL_MM + 1e-9
    assert math.isclose(pts[0][0], 50.0 + 40.0 * math.cos(0.3), abs_tol=1e-9)
    assert math.isclose(pts[-1][1], 50.0 + 40.0 * math.sin(2.2), abs_tol=1e-9)


def test_a_large_ellipse_gets_more_pieces_than_a_small_one():
    small = {'kind': 'ellipse', 'c': (0.0, 0.0), 'rx': 2.0, 'ry': 1.0, 'rot': 0.0, 'style': 'vis'}
    big = dict(small, rx=45.0, ry=20.0)
    (a,), (b,) = _draw([small], 1.0), _draw([big], 1.0)
    assert len(b) > len(a) > 8
