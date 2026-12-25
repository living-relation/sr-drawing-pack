"""Slots and cut-outs in bent sheet metal are sized and placed on the flat pattern sheet only (ADR-308, handbuilt-cad DRAWING-RULES 81a)."""
import math

import pytest

from sheet2d import cutouts as C


def poly(pts, r=0.0):
    """A closed outline with straight sides, every corner rounded to r, its edges out of order and some of them turned round."""
    out, n = [], len(pts)
    cut = {}
    for i, p in enumerate(pts):
        a, b = pts[i - 1], pts[(i + 1) % n]
        ua, ub = ([(q[k] - p[k]) / math.dist(p, q) for k in (0, 1)] for q in (a, b))
        half = math.acos(ua[0] * ub[0] + ua[1] * ub[1]) / 2
        back = r / math.tan(half)
        cut[i] = [tuple(p[k] + u[k] * back for k in (0, 1)) for u in (ua, ub)]
        if r:
            mid = [ua[k] + ub[k] for k in (0, 1)]
            c = tuple(p[k] + mid[k] / math.hypot(*mid) * r / math.sin(half) for k in (0, 1))
            a0, a1 = (math.atan2(q[1] - c[1], q[0] - c[0]) for q in cut[i])
            turn = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            out.append({'kind': 'arc', 'c': c, 'r': r, 'a0': a0, 'a1': a0 + turn})
    lines = [{'kind': 'line', 'a': cut[i][1], 'b': cut[(i + 1) % n][0]} for i in range(n)]
    lines[1] = {'kind': 'line', 'a': lines[1]['b'], 'b': lines[1]['a']}
    return lines[::2] + out[::-1] + lines[1::2]


def turned(edges, deg, at=(31.0, 17.0)):
    a = math.radians(deg)
    p = lambda q: (at[0] + q[0] * math.cos(a) - q[1] * math.sin(a), at[1] + q[0] * math.sin(a) + q[1] * math.cos(a))
    return [dict(e, **{k: p(e[k]) for k in ('a', 'b', 'c') if k in e}, **{k: e[k] + a for k in ('a0', 'a1') if k in e}) for e in edges]


def slot(w, l):
    h, r = l / 2 - w / 2, w / 2
    return [{'kind': 'line', 'a': (-h, -r), 'b': (h, -r)}, {'kind': 'arc', 'c': (h, 0.0), 'r': r, 'a0': -math.pi / 2, 'a1': 0.0},
            {'kind': 'arc', 'c': (h, 0.0), 'r': r, 'a0': 0.0, 'a1': math.pi / 2}, {'kind': 'line', 'a': (-h, r), 'b': (h, r)},
            {'kind': 'arc', 'c': (-h, 0.0), 'r': r, 'a0': math.pi / 2, 'a1': 1.5 * math.pi}]


def rect(w, h, r=0.0):
    return poly([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], r)


@pytest.mark.parametrize('deg, lean', [(0, None), (90, None), (150, 30)])
def test_a_slot_is_its_size_and_its_centre(deg, lean):
    q = C.read(turned(slot(6, 20), deg))
    assert q['kind'] == 'slot' and (q['w'], q['h']) == pytest.approx((6, 20)) and not q['radii'] and not q['odd']
    assert (q['lean'] is None) == (lean is None) and (lean is None or q['lean'] == pytest.approx(lean))
    assert q['at'] == [q['c']] and q['c'] == pytest.approx((31.0, 17.0))
    assert [a[0] for a in q['anchors']] == [q['c'] + (True,), q['c'][::-1] + (True,)]


def places(q):
    return [sorted({round(p[k], 2) + 0.0 for p in q['at'] if p[k] is not None}) for k in (0, 1)]


@pytest.mark.parametrize('r', (0.0, 3.0))
def test_a_rectangle_is_its_four_sides_and_one_radius(r):
    """The owner on HB's sample, 2026-12-24: dimension lines for all four sides and one radius for the corners."""
    q = C.read(rect(12, 30, r))
    assert q['kind'] == 'shape' and q['c'] is None and places(q) == [[-6, 6], [-15, 15]] and not q['centers'] and not q['meet']
    assert [a[0] for a in q['radii']] == ([r] * 4 if r else [])
    assert {(round(v, 6), abs(round(w, 6)), c) for v, w, c in q['anchors'][0]} == {(x, 15 - r, False) for x in (-6, 6)}      # on the sides themselves


def test_a_turned_rectangle_is_its_corners_as_if_sharp():
    q = C.read(turned(rect(12, 30, 2), 20))
    assert q['sharp'] and len(q['at']) == 4 and len(q['meet']) == 8 and all(any(b == pytest.approx(p) for p in q['at']) for _a, b in q['meet'])
    assert sorted(a[0] for a in q['anchors'][0]) == pytest.approx(sorted(p[0] for p in q['at']))


ELL = [(-8, -6), (8, -6), (8, 0), (0, 0), (0, 8), (-8, 8)]


@pytest.mark.parametrize('r', (0.0, 1.5))
def test_another_shape_is_its_corners_as_if_sharp_and_its_radii(r):
    q = C.read(poly(ELL, r))
    assert q['kind'] == 'shape' and places(q) == [[-8, 0, 8], [-6, 0, 8]] and not q['sharp']
    assert [a[0] for a in q['radii']] == ([r] * 6 if r else [])


def test_a_corner_on_an_arc_is_not_given_twice():
    a = math.asin(2 / 5)
    key = [{'kind': 'arc', 'c': (0.0, 0.0), 'r': 5.0, 'a0': -math.pi / 2 + a, 'a1': 1.5 * math.pi - a}, {'kind': 'line', 'a': (-2, -5 * math.cos(a)), 'b': (-2, -14)},
           {'kind': 'line', 'a': (-2, -14), 'b': (2, -14)}, {'kind': 'line', 'a': (2, -14), 'b': (2, -5 * math.cos(a))}]
    q = C.read(key)
    assert places(q) == [[-2, 0, 2], [-14, 0]] and [r for r, _p in q['radii']] == [5.0] and q['centers'] == [((0.0, 0.0), 5.0)]


def test_unequal_corners_are_not_one_callout():
    edges = poly([(-6, -15), (6, -15), (6, 15), (-6, 15)], 2.0)
    mixed = [e for e in edges if e['kind'] == 'line' or e['c'][1] > 0]          # the two lower corners sharp again
    for e in mixed:
        if e['kind'] == 'line':
            for k in 'ab':
                x, y = e[k]
                if y < -12.9:
                    e[k] = (math.copysign(6, x), -15.0)
    q = C.read(mixed)
    assert q['kind'] == 'shape' and len(q['radii']) == 2 and places(q) == [[-6, 6], [-15, 15]]


def test_a_side_that_is_no_arc_gives_how_far_it_reaches():
    pts = [(8 * math.cos(math.radians(a)), 4 * math.sin(math.radians(a))) for a in range(0, 361, 5)]
    q = C.read([{'kind': 'curve', 'pts': pts}])
    assert q['odd'] and [v[0] for v in places(q)] == [-8, -4] and [v[-1] for v in places(q)] == [8, 4]


def test_a_leader_ends_on_the_edge():
    q = C.read(rect(12, 30))
    assert C.edge_toward(q['poly'], (0.0, 0.0), (40.0, 0.0)) == pytest.approx((6.0, 0.0))
    ell = C.read(poly(ELL))['poly']
    x, y = C.inside(ell)
    assert -8 < x < 8 and -6 < y < 8 and not (x > 0 and y > 0)


pytest.importorskip('OCP')
pytest.importorskip('vtk')
import bent_parts as B  # noqa: E402
from sheet2d import flatsheet as FS  # noqa: E402
from sheet2d import ownsize  # noqa: E402
from sheet2d import sheetmetal as SM  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from test_formed_views import D, drawn, on_flat  # noqa: E402
from test_unfold import _drawing, _flat_sheet  # noqa: E402


def slot_at(x, y, w, l):
    h = l / 2 - w / 2
    return (B.box(x - h, y - w / 2, -5, 2 * h, w, 20), B.drill(x - h, y, w / 2, -5, 20), B.drill(x + h, y, w / 2, -5, 20))


def part(*tools):
    return B.cut(B.strip([90, 90, 30], 70), *tools)


def test_they_are_on_the_flat_pattern_only(tmp_path):
    doc, _s = drawn(tmp_path, part(*slot_at(22, 16, 6, 20), *slot_at(22, 54, 6, 20), B.box(50, 12, -5, 12, 30, 20), B.drill(8, 35, 2.5)))
    assert on_flat(doc) == {'⌀5.0 THRU': 1, 'SLOT 6.0 X 20.0 OVERALL THRU': 2}
    text = _flat_sheet(doc)
    assert '2X SLOT 6.0 X 20.0 OVERALL THRU' in text and 'HOLES AND CUTOUTS ARE SIZED AND PLACED HERE, BEFORE BENDING.' in text and 'SLOTS ARE LOCATED BY THEIR CENTERS.' in text and 'WIDE' not in text
    st = SM.state(D(doc).properties)
    xs, ys = FS.ordinate_values(st)
    assert xs == pytest.approx([0, 8, 22, 50, 62, st['blank']['w']]) and ys == pytest.approx([0, 12, 16, 35, 42, 54, 70])
    assert [s['id'] for s in doc['sheets']] == ['s1', 'flat']           # the overall sizes on sheet 1 are all that bending makes here
    assert ('k', 'HOLE AND CUTOUT SIZES AND LOCATIONS, FLAT PATTERN AND BEND TABLE ON THE FLAT PATTERN SHEET. K = .40; SHOP MAY USE ITS OWN BEND DEDUCTION.') \
        in SM._generated(st, 'part', D(doc))


def test_a_part_with_slots_and_no_holes(tmp_path):
    doc = _drawing(tmp_path, part(*slot_at(40, 35, 6, 20)))
    assert ' CUTOUTS ARE SIZED AND PLACED HERE' in _flat_sheet(doc) and 'HOLES' not in _flat_sheet(doc)


def test_a_curved_side_is_noted_and_listed(tmp_path):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeWire
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Ax2, gp_Dir, gp_Elips, gp_Pnt, gp_Vec
    edge = BRepBuilderAPI_MakeEdge(gp_Elips(gp_Ax2(gp_Pnt(40, 35, -5), gp_Dir(0, 0, 1)), 8.0, 4.0)).Edge()
    face = BRepBuilderAPI_MakeFace(BRepBuilderAPI_MakeWire(edge).Wire()).Face()
    doc = _drawing(tmp_path, part(BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, 20)).Shape()))
    assert on_flat(doc) == {'CUTOUT THRU, CURVED SIDE PER 3D MODEL': 1}
    line, = [w for w in SM.warnings(D(doc).properties, D(doc)) if 'no arc' in w]
    assert 'X 40.0, Y 35.0' in line and all(t in _flat_sheet(doc) for t in ('32.0', '48.0', '31.0', '39.0'))


def test_the_engineers_words_and_tolerance_on_a_slot(tmp_path):
    doc = _drawing(tmp_path, part(*slot_at(22, 16, 6, 20)))
    row, = [r for r in ownsize.readouts(D(doc), D(doc).sheets[-1]) if 'SLOT' in r['text']]
    assert [p['name'] for p in row['parts']] == ['Width', 'Overall length']


def test_an_older_drawing_keeps_its_slot_words(tmp_path):
    doc = _drawing(tmp_path, part(*slot_at(22, 16, 6, 20)))
    del doc['properties']['sheet_metal']['cut_words']
    assert on_flat(doc) == {'SLOT 6.0 X 20.0 THRU': 1}


def test_words_typed_on_a_slot_of_a_formed_view_move(tmp_path):
    doc, _s = drawn(tmp_path, B.cut(B.strip([90, 90, 30, 90, 40], 70), *slot_at(22, 16, 6, 20)))
    pd = next(e for s in doc['sheets'] for e in s['elements'] if e['type'] == 'part_dims')
    pd['own'] = [{'k': 'slot', 'p': [6.0, 20.0], 'tol': {'kind': 'dev', 'plus': .2, 'minus': 0}}]
    doc = execute(doc, 'sheet_metal', {})['document']
    (text, n), = on_flat(doc).items()
    assert n == 1 and '+0.2' in text and text.startswith('SLOT 6.') and not any(e.get('own') for s in doc['sheets'] for e in s['elements'] if e['type'] == 'part_dims')
