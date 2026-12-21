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
