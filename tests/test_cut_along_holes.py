"""A hole that no view can show is called out in a section along it (handbuilt-cad DRAWING-RULES 21c, 21d; ADR-309)."""
import math
import os

import pytest

pytest.importorskip('OCP')

from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import bent_parts as B  # noqa: E402
import thread_parts as tp  # noqa: E402
from sheet2d import cutview, partdims  # noqa: E402
from sheet2d import anchors as A  # noqa: E402
from sheet2d.annotate import hole_callout_lines  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.viewsheet import build_step_sheet, clear_view_geometry  # noqa: E402

pytestmark = pytest.mark.skipif(os.name != 'nt' and not os.environ.get('DISPLAY'), reason='needs a display')


def drill(p, d, dia, deep):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p), gp_Dir(*d)), dia / 2, deep).Shape()


def box(tmp_path, name, *tools, wall=True):
    """A box open at the top; wall: with its left wall, so a hole in the right one is covered."""
    s = B.cut(B.box(0, 0, 0, 80, 60, 40), B.box(10 if wall else -1, 10, 5, 60 if wall else 71, 40, 40))
    step = str(tmp_path / (name + '.step'))
    tp.write_step(step, [(B.cut(s, *tools) if tools else s, name)])
    return step


def draw(step, **props):
    clear_view_geometry()
    doc, _r = build_step_sheet(step, 'BOX', key='cuts', mode='exact', small_pct=0)
    for k, v in props.items():
        doc = execute(doc, k, v)['document']
    return execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']


def cuts(doc):
    """[(letter, callout, where its arrow is in the model along the section's right and up)]"""
    d, out = DrawingDocument.from_dict(doc), []
    for sheet in d.sheets:
        for el in sheet['elements']:
            if cutview.is_cut(el):
                call, = [e for e in sheet['elements'] if cutview.is_callout(e)]
                place = A.view_place(d, sheet, el)
                assert not call['anchors']['a'].get('lost') and call['anchors']['a']['kind'] == 'edge'
                out.append((el['letter'], ' / '.join(hole_callout_lines(call, d.properties)), tuple(round(c, 2) for c in A.to_model(place, call['ax'], call['ay']))))
    return out


def checks(doc):
    return [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'hole' in w.lower()]


right = lambda z=15, dia=4, deep=7, y=20: drill((70, y, z), (1, 0, 0), dia, deep)


def test_a_hole_inside_a_box_gets_one_callout_in_a_section(tmp_path):
    doc = draw(box(tmp_path, 'a', right(), right(y=40)))
    assert [s['id'] for s in doc['sheets']] == ['s1', 'dims', 'cut']
    (letter, text, (x, z)), = cuts(doc)
    assert (letter, text) == ('A', '2X ⌀4.0 ↧ 7.0') and 70 < x < 77 and z == 17
    line, = checks(doc)                     # its size is given, its place is asked for
    assert 'SECTION A-A' in line and 'place' in line
    d = DrawingDocument.from_dict(doc)
    from sheet2d.draftcheck import problems
    assert not [w for w, s, _e in problems(d, lambda _s, e: e['id']) if s and s.get('id') == 'cut']


def test_each_direction_has_its_section(tmp_path):
    part = B.cut(B.box(0, 0, 0, 80, 60, 40), B.box(10, 10, 5, 60, 40, 30))          # closed all round
    tools = [right(), drill((40, 50, 12), (0, 1, 0), 5, 6), drill((25, 25, 5), (0, 0, -1), 3, 2)]
    step = str(tmp_path / 'closed.step')
    tp.write_step(step, [(B.cut(part, *tools), 'closed')])
    assert sorted(t for _l, t, _p in cuts(draw(step))) == ['⌀3.0 ↧ 2.0', '⌀4.0 ↧ 7.0', '⌀5.0 ↧ 6.0']


def test_the_section_stands_where_the_projection_asks(tmp_path):
    step = box(tmp_path, 'p', right())
    for projection, below in (('third', True), ('first', False)):
        doc = draw(step, set_projection={'projection': projection})
        sheet = next(s for s in doc['sheets'] if s['id'] == 'cut')
        parent, cut = sheet['elements'][:2]
        assert (cut['y'] < parent['y']) == below and abs((cut['x'] + cut['w'] / 2) - (parent['x'] + parent['w'] / 2)) < 0.01


def test_the_section_follows_the_model(tmp_path):
    doc = draw(box(tmp_path, 'a', right()))
    moved = box(tmp_path, 'b', right(y=35, z=22))
    doc = execute(doc, 'update_views', {'step': moved})['document']
    assert cuts(doc) == [('A', '⌀4.0 ↧ 7.0', cuts(doc)[0][2])] and cuts(doc)[0][2][1] == 24
    el = next(e for s in doc['sheets'] for e in s['elements'] if e['id'] == 'sec_a')
    assert el['along']['at'][1] == 35
    bigger = box(tmp_path, 'c', right(y=35, z=22, dia=6, deep=5), right(y=20, z=22, dia=6, deep=5))
    doc = execute(doc, 'update_views', {'step': bigger})['document']
    assert [(a, t) for a, t, _p in cuts(doc)] == [('A', '2X ⌀6.0 ↧ 5.0')] and cuts(doc)[0][2][1] == 25
    gone = box(tmp_path, 'd')
    doc = execute(doc, 'update_views', {'step': gone})['document']
    assert cuts(doc) == [] and [s['id'] for s in doc['sheets']] == ['s1', 'dims'] and checks(doc) == []


def test_a_hole_that_can_be_seen_now_loses_its_section(tmp_path):
    doc = draw(box(tmp_path, 'a', right()))
    doc = execute(doc, 'update_views', {'step': box(tmp_path, 'open', right(), wall=False)})['document']
    assert cuts(doc) == []
    assert checks(doc)          # the drawing has no left view yet: Checks asks for one


def test_a_section_the_engineer_deleted_stays_deleted(tmp_path):
    step = box(tmp_path, 'a', right())
    doc = execute(draw(step), 'delete_view', {'id': 'sec_a'})['document']
    assert not any(e['type'] == 'hole' for s in doc['sheets'] if s['id'] != 'dims' for e in s['elements'])
    doc = execute(doc, 'update_views', {'step': step})['document']
    assert cuts(doc) == [] and checks(doc)


def test_a_covered_hole_in_an_angled_face(tmp_path):
    """The slanting wall of a closed cavity: no view square to it sees the hole either."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec
    poly = BRepBuilderAPI_MakePolygon()
    for x, z in ((20, 10), (60, 10), (60, 50), (40, 50)):
        poly.Add(gp_Pnt(x, 10, z))
    poly.Close()
    cavity = BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(poly.Wire()).Face(), gp_Vec(0, 40, 0)).Shape()
    part = lambda y: B.cut(B.box(0, 0, 0, 80, 60, 60), cavity, drill((30, y, 30), (-2 / math.sqrt(5), 0, 1 / math.sqrt(5)), 5, 8))
    step, other = str(tmp_path / 'w.step'), str(tmp_path / 'v.step')
    tp.write_step(step, [(part(30), 'w')])
    tp.write_step(other, [(part(22), 'w')])
    doc = draw(step)
    assert [t for _l, t, _p in cuts(doc)] == ['⌀5.0 ↧ 8.0'] and ['place' in w for w in checks(doc)] == [True]
    doc = execute(doc, 'update_views', {'step': other})['document']
    assert [t for _l, t, _p in cuts(doc)] == ['⌀5.0 ↧ 8.0'] and ['place' in w for w in checks(doc)] == [True]
