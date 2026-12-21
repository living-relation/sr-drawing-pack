"""ADR-167 (Daniel, 2026-12-21; handbuilt-cad DRAWING-RULES 15): a centre mark is a small cross inside its circle."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sheet2d.canvas import Sheet, draw_center_mark  # noqa: E402
from sheet2d.viewsheet import center_marks  # noqa: E402


def _cross(r):
    sh = Sheet()
    n = len(sh.items)
    draw_center_mark(sh, 100.0, 80.0, r)
    return sh.items[n:]


@pytest.mark.parametrize('r, arm', [(20.0, 2.5), (1.5, 0.9), (0.6, 0.36)])
def test_the_cross_is_thin_and_stays_inside_the_circle(r, arm):
    lines = _cross(r)
    assert len(lines) == 2
    for line in lines:
        assert 'thin' in line and 'ctr' not in line
        pts = next(part for part in line if isinstance(part, (list, tuple)) and len(part) == 2)
        for x, y in pts:
            assert math.hypot(x - 100, y - 80) == pytest.approx(arm) and arm < r


def test_circles_on_one_centre_get_one_mark_sized_to_the_smallest():
    lines = [{'kind': 'circle', 'c': (0.0, 0.0), 'r': r, 'style': 'vis'} for r in (6.0, 3.0, 9.0)]
    assert [(r, arc) for _c, r, arc in center_marks(lines, 1.0)] == [(3.0, False)]


def test_a_dimensioned_counterbore_keeps_its_cross_inside_the_hole():
    from sheet2d.model import DrawingDocument, find_element
    from sheet2d.render import _mark_radius
    from test_anchored_dims import _go, _plate, _sheet_pt
    ring = [{'kind': 'circle', 'c': (20.0, 20.0), 'r': r, 'style': 'vis'} for r in (6.0, 1.5)]
    doc = _plate('xd:cbore', lines=ring)
    x, y = _sheet_pt(doc, 26, 20)
    doc, _ = _go(doc, 'smart_dimension', id='d1', picks=[{'x': x, 'y': y}], at={'x': x + 15, 'y': y + 15})
    d = DrawingDocument.from_dict(doc)
    mark = next(el for el in d.sheets[0]['elements'] if el.get('type') == 'center_mark')
    assert mark['r'] == 6.0 and _mark_radius(d, find_element(d, mark['id'])[0], mark) == 1.5


def test_a_hole_that_nearly_fills_a_detail_stays_a_circle_with_its_cross():
    from sheet2d.detail import clip_lines
    from sheet2d.viewsheet import center_marks
    hole = {'kind': 'circle', 'c': (0.4, 0.8), 'r': 7.3, 'style': 'vis'}
    ring = {'boundary': 'circle', 'center': (0.0, 0.0), 'r': 10.0}
    lines = clip_lines([hole], ring)
    assert lines == [hole]
    assert center_marks(lines, 2.0) == [((0.4, 0.8), 7.3, False)]
    assert clip_lines([dict(hole, r=9.9)], ring)[0]['kind'] == 'poly'     # a hole the boundary cuts


def test_a_drawn_detail_view_has_the_small_cross(tmp_path):
    from sheet2d.render import render_sheets
    from sheet2d.viewsheet import refresh_details
    from test_detail_sharp import _doc
    step, doc, _c = _doc(tmp_path, 'cmdet:')
    refresh_details(doc, step)
    arms = [it[1] for it in render_sheets(doc)[0].items if it[0] in ('pl', 'ln') and len(it[1]) == 2
            and all(abs(x - 280) < 4 and abs(y - 140) < 4 for x, y in it[1])]
    # The 1 mm radius hole prints at 4 mm radius: two arms of 0.6 x 4 = 2.4 mm each way.
    assert sorted(round(max(abs(a[0] - b[0]), abs(a[1] - b[1])), 1) for a, b in arms) == [4.8, 4.8]
