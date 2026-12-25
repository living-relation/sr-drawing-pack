"""Hole leaders on the flat pattern sheet keep off bend lines, words and each other (ADR-329, handbuilt-cad DRAWING-RULES 81, found in
Fusion 2026-12-25: they crossed bend line B2, and a slot's ran through the size of the blank)."""
import pytest

pytest.importorskip('OCP')

import bent_parts as B  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402
from sheet2d import flatsheet as FS  # noqa: E402
from sheet2d import sheetmetal as SM  # noqa: E402
from sheet2d.anchors import to_sheet, view_place  # noqa: E402
from sheet2d.draftcheck import _in_text, _letters  # noqa: E402
from sheet2d.render import render_sheets  # noqa: E402
from test_formed_views import D, drawn  # noqa: E402


def _slot(x, y, w=8.0, long=24.0):
    a = (long - w) / 2
    return B.join(B.box(x - a, y - w / 2, -5, 2 * a, w, 20), B.drill(x - a, y, w / 2, -5, 20), B.drill(x + a, y, w / 2, -5, 20))


def _bracket():
    """A base, a flange at 90 with two holes close to both its bends, and one at 45."""
    side = [BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(95, y, 35), gp_Dir(1, 0, 0)), 2.25, 20).Shape() for y in (30, 70)]
    return B.cut(B.strip([100, 90, 60, -45, 50], w=100), *side, _slot(60, 60), _slot(60, 40), B.box(30, 40, -5, 12, 20, 20),
                 *[B.drill(x, y, 3.3, -5, 20) for x, y in ((20, 20), (20, 80), (80, 20))])


def _narrow():
    return B.cut(B.strip([30, 90, 25, 90, 25, -90, 30], w=80), B.drill(15, 20, 2.2, -5, 8), B.drill(15, 60, 2.2, -5, 8), B.drill(15, 40, 3.2, -5, 8))


def _side(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _meet(a, b, p, q):
    return _side(a, b, p) * _side(a, b, q) < 0 and _side(p, q, a) * _side(p, q, b) < 0


@pytest.mark.parametrize('part, count', ((_bracket, 3), (_narrow, 2), (B.tray, 1)))
def test_a_leader_crosses_no_bend_line_and_no_words(tmp_path, part, count):
    doc = D(drawn(tmp_path, part())[0])
    FS._PLACED.clear()
    at = next(i for i, s in enumerate(doc.sheets) if s['id'] == FS.SHEET)
    canvas = render_sheets(doc)[at]
    placed, = FS._PLACED.values()
    assert len(placed) == count
    place = view_place(doc, doc.sheets[at], next(e for e in doc.sheets[at]['elements'] if e['type'] == 'view'))
    folds = [(to_sheet(place, *b['p0']), to_sheet(place, *b['p1'])) for b in SM.state(doc.properties)['bends']]
    for n, (text, tip, spot, _key) in enumerate(placed):
        assert not [f for f in folds if _meet(tip, spot, *f)], text
        assert not [it[3] for it in canvas.items if it[0] == 'tx' and it[3].strip() and it[3] not in text and not it[9]
                    and _in_text(tip, spot, _letters(it)) > .5], text
        assert not [o[0] for o in placed[n + 1:] if _meet(tip, spot, o[1], o[2])], text


def test_a_drawing_issued_before_keeps_its_leaders(tmp_path):
    """Only a sheet made with this release's words (cut_words) has the new places."""
    doc = drawn(tmp_path, _bracket())[0]
    del doc['properties'][SM.KEY]['cut_words']
    FS._PLACED.clear()
    render_sheets(D(doc))
    (text, tip, spot, _key), *_rest = next(iter(FS._PLACED.values()))
    assert text == '2X ⌀4.5 THRU' and spot[0] > tip[0] and abs(spot[1] - tip[1]) < 20        # beside the hole, over B2
