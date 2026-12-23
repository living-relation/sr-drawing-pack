"""Every annotation leader ends in the one small filled arrowhead (ADR-239, handbuilt-cad DRAWING-RULES 108)."""
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'SRDrawing'))

from sheet2d import canvas, flatsheet, richtext, weldment  # noqa: E402

TIP = (60.0, 40.0)


def _balloon(sh):
    canvas.draw_balloon(sh, 90.0, 70.0, *TIP, 7)


def _flag(sh):
    canvas.draw_note_flag(sh, 90.0, 70.0, *TIP, 3)


def _hole(sh):
    canvas.draw_hole_callout(sh, {'x': 90.0, 'y': 70.0, 'ax': TIP[0], 'ay': TIP[1]}, ['4X \u23005.00 THRU'])


def _chamfer(sh):
    canvas.draw_leader_note(sh, {'x1': TIP[0], 'y1': TIP[1], 'tx': 90.0, 'ty': 70.0}, '1.00 X 45\u00b0')


def _radius(sh):
    canvas.draw_radial_dimension(sh, {'x1': TIP[0] - 5.0, 'y1': TIP[1], 'r': 5.0, 'tx': 90.0, 'ty': TIP[1],
                                      'measure': 'diameter'}, '\u230010.00')


def _note(kind):
    def draw(sh):
        richtext.draw_text_note(sh, {'x': 90.0, 'y': 70.0, 'text': 'SEE NOTE', 'ax': TIP[0], 'ay': TIP[1],
                                     'anchors': {'a': {'kind': kind}}})
    return draw


def _problem(sh):
    flatsheet._problem_box(sh, (90.0, 70.0), 1, TIP)


def _weld(sh):
    weldment.draw_symbol(sh, {'x': 90.0, 'y': 70.0, 'ax': TIP[0], 'ay': TIP[1], 'kind': 'fillet', 'size': 3.0},
                         {'units': 'mm', 'weldment': {'on': True, 'material': 'steel'}})


@pytest.mark.parametrize('draw', [_balloon, _flag, _hole, _chamfer, _radius, _note('edge'), _note('point'), _problem, _weld],
                         ids=['balloon', 'flag', 'hole', 'chamfer', 'diameter', 'note on an edge', 'note on a face', 'problem',
                              'weld'])
def test_a_leader_ends_in_the_one_arrowhead_on_its_tip(draw):
    sh = canvas.Sheet()
    draw(sh)
    heads = [t for t in _triangles(sh) if math.dist(t[0], TIP) < 1e-6]
    assert len(heads) == 1 and len(_triangles(sh)) == 1
    tip, a, b = heads[0]
    back = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    assert math.dist(tip, back) == pytest.approx(3.0) and math.dist(a, b) == pytest.approx(1.0)
    assert back[0] > tip[0] - 1e-9 and back[1] > tip[1] - 1e-9          # it points along the leader, away from the text


def _triangles(sh):
    return [it[1] for it in sh.items if it[0] == 'tri']
