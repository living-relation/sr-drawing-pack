"""A size on the flat pattern that depends on a bend prints the drawing's normal decimals (ADR-326, handbuilt-cad DRAWING-RULES 50a)."""
import math

import pytest

from sheet2d import bendplaces as BP
from sheet2d import cutouts
from sheet2d.features import num
from sheet2d.units import shown_units, worked

UNITS = shown_units({'units': 'mm'})


def blank(poly, bends, cuts=()):
    """The state of a flat pattern: its outline, and its bends as (one end, the other end)."""
    line = lambda pts: [{'kind': 'line', 'a': a, 'b': b} for a, b in zip(pts, pts[1:] + pts[:1])]
    return {'blank': {'poly': poly, 'cutouts': [line(c) for c in cuts]}, 't_mm': 2.0, 'k': 0.4, 'radius': 2.0, 'bend_places': True, 'units': UNITS,
            'bends': [{'p0': p, 'p1': q, 'angle': 90.0, 'r': None} for p, q in bends]}


def test_a_size_that_depends_on_a_bend_prints_the_normal_decimals():
    assert [num(2.125, u) for u in (UNITS, worked(UNITS))] == ['2.125', '2.1'] and [num(50, u) for u in (UNITS, worked(UNITS))] == ['50.0', '50.0']
    inch = shown_units({'units': 'in', 'typed_sizes': [[25.4 * 2.1375, 'in', 4, '']]})
    assert [num(25.4 * 2.1375, u) for u in (inch, worked(inch))] == ['2.1375', '2.14']
    assert worked('mm') == 'mm'                                                 # a drawing from before typed decimals keeps its numbers


def test_only_what_lies_past_the_bend_depends_on_it():
    st = blank([(0, 0), (100, 0), (100, 40), (0, 40)], [((60, 0), (60, 40))])
    assert [BP.worked_out(st, (x, 20), 0) for x in (10, 57, 60, 63, 90)] == [False, False, True, True, True]
    assert not any(BP.worked_out(st, (x, 20), 1) for x in (10, 60, 90))         # the bend moves nothing up or down
    assert BP.crosses(st, (10, 10), (90, 10)) and not BP.crosses(st, (70, 10), (90, 30)) and not BP.crosses(st, (10, 10), (30, 30))
    st['bend_places'] = False                                                   # an issued drawing keeps its numbers
    assert not BP.worked_out(st, (90, 20), 0) and not BP.crosses(st, (10, 10), (90, 10))


def test_from_the_left_flange_the_base_depends_on_its_bend():
    st = blank([(0, 0), (100, 0), (100, 40), (0, 40)], [((20, 0), (20, 40)), ((80, 0), (80, 40))])
    assert [BP.worked_out(st, (x, 5), 0) for x in (5, 50, 95)] == [False, True, True] and not BP.crosses(st, (30, 5), (70, 5))


def test_a_flange_at_the_top_moves_nothing_across():
    """A base with a flange on its top edge and one on its right: each moves its own way only."""
    st = blank([(0, 0), (120, 0), (120, 50), (90, 50), (90, 90), (0, 90)], [((0, 60), (90, 60)), ((95, 0), (95, 50))])
    assert [BP.worked_out(st, (40, 80), k) for k in (0, 1)] == [False, True] and [BP.worked_out(st, (110, 20), k) for k in (0, 1)] == [True, False]
    assert not any(BP.worked_out(st, (40, 30), k) for k in (0, 1))


def test_the_end_of_a_notch_that_cuts_the_flange_in_two():
    """The notch runs 5 past the bend line: its end is the base's, which the flange below moves up as one."""
    st = blank([(0, 0), (40, 0), (40, 35), (60, 35), (60, 0), (100, 0), (100, 90), (0, 90)], [((0, 30), (100, 30))])
    assert [BP.worked_out(st, p, 1) for p in ((40, 35), (60, 35), (20, 80), (20, 10))] == [True, True, True, False]


def test_a_slanted_bend_moves_both_ways():
    st = blank([(0, 0), (100, 0), (100, 100), (0, 100)], [((40, 100), (100, 40))])
    assert all(BP.worked_out(st, (95, 95), k) and not BP.worked_out(st, (20, 20), k) for k in (0, 1))


def test_a_hole_on_the_bend_line_and_a_tab_cut_free_inside():
    square = [(0, 0), (100, 0), (100, 40), (0, 40)]
    hole = [(55, 15), (65, 15), (65, 25), (55, 25)]
    st = blank(square, [((60, 0), (60, 15)), ((60, 25), (60, 40))], [hole])
    assert BP.worked_out(st, (90, 20), 0) and not BP.worked_out(st, (30, 20), 0)
    slit = [(30, 10), (31, 10), (31, 29), (59, 29), (59, 10), (60, 10), (60, 30), (30, 30)]     # a U; its tab is bent where the U is open
    st = blank([(0, 0), (100, 0), (100, 60), (0, 60)], [((31, 10), (59, 10))], [slit])
    assert BP.worked_out(st, (45, 25), 1) and not BP.worked_out(st, (45, 50), 1) and not BP.worked_out(st, (80, 25), 1)


def test_a_slots_ends():
    poly = [(10 + 3 * math.cos(a), (20 if math.sin(a) > 0 else 10) + 3 * math.sin(a)) for a in (math.pi * i / 18 for i in range(36))]
    p, q = cutouts.long_ends({'c': (10, 15), 'poly': poly})
    assert {round(p[1]), round(q[1])} == {7, 23}


pytest.importorskip('OCP')
pytest.importorskip('vtk')
import bent_parts as B  # noqa: E402
from sheet2d import sheetmetal as SM  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from test_unfold import _drawing, _flat_sheet  # noqa: E402


def test_the_sheet_prints_the_models_number_only_where_no_bend_is_between(tmp_path):
    """A 60.125 flange, then a 40 one: the hole at 12.375 is the model's; the one past the bend is not, nor the blank's length."""
    doc = _drawing(tmp_path, B.cut(B.strip([90, 60], 40.125), B.drill(12.375, 20.25, 2.5)))
    st = SM.state(DrawingDocument.from_dict(doc).properties)
    text = _flat_sheet(doc)
    assert '12.375' in text and '20.25' in text and '40.125' in text
    long = max(st['blank']['w'], st['blank']['h'])
    assert '%.1f X 40.125' % long in text and '%.2f' % long not in text
    assert all('%.1f B1' % b['p0'][0] in text for b in st['bends'])


def test_a_dimension_placed_across_a_bend(tmp_path):
    from sheet2d.render import value_text
    doc = DrawingDocument.from_dict(_drawing(tmp_path, B.strip([90, 60], 40.125)))
    st, sheet = SM.state(doc.properties), next(s for s in doc.sheets if s['id'] == 'flat')
    w = st['blank']['w']
    dim = lambda a, b, way: {'id': 'd', 'type': 'dim', 'orient': way, 'bind': {'view': 'v_flat'},
                             'anchors': {k: {'u': p[0], 'v': p[1], 'view': 'v_flat'} for k, p in (('p1', a), ('p2', b))}}
    assert value_text(doc, sheet, dim((0, 0), (w, 0), 'h')) == '%.1f' % w
    assert value_text(doc, sheet, dim((0, 0), (0, 40.125), 'v')) == value_text(doc, sheet, dim((0, 0), (w, 40.125), 'v')) == '40.125'


def test_against_the_same_part_unfolded_with_another_k_factor(tmp_path):
    """A plate with three flanges, one of them cut in two and one at an angle: what moves with K is what depends on a bend."""
    from test_unfold import _step
    from vieweng.unfold import unfold_step
    step = _step(tmp_path, B.tray())
    (bends, one), (_b, other) = (SM.placed_flat(unfold_step(step, k)['flat']) for k in (0.40, 0.45))
    st = {'blank': one, 'bends': bends, 't_mm': B.T, 'k': 0.40, 'radius': B.R, 'bend_places': True}
    spots = list(zip(one['poly'], other['poly'])) + [(a['c'], b['c']) for a, b in zip(one['holes'], other['holes'])]
    moved = {(a, k): abs(a[k] - b[k]) > 1e-4 for a, b in spots for k in (0, 1)}
    assert {key: BP.worked_out(st, *key) for key in moved} == moved and set(moved.values()) == {True, False}


def test_a_flat_pattern_from_fusion_prints_the_same(tmp_path):
    doc = _drawing(tmp_path, B.strip([90, 60], 40.125))
    ours, data = _flat_sheet(doc), doc['properties'][SM.KEY]
    data['facts']['flat'] = data['unfolded']['flat']
    st = SM.state(DrawingDocument.from_dict(doc).properties)
    line = next(t for t in ours.split('\n') if 'BLANK' in t).split('  (')[0]
    assert not st['from_model'] and line in _flat_sheet(doc) and '40.125' in line
