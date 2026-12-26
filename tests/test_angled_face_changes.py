"""The view square to an angled face after its model changed (ADR-328, found in Fusion 2026-12-25): a countersink that cuts the edge of the
face keeps its callout and its view whole; a callout never ends up on another size; the view's name keeps free paper under it."""
import math
import os

import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import thread_parts as tp  # noqa: E402
from sheet2d import anchors as A  # noqa: E402
from sheet2d import auxview  # noqa: E402
from sheet2d.draftcheck import problems  # noqa: E402
from sheet2d.layoutcheck import caption_box  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.partdims import _view_box, warnings  # noqa: E402
from test_angled_faces import _callouts, _changed, _drawn, _items, _left, _part_block, _views  # noqa: E402
from vieweng.features3d import model_features  # noqa: E402
from vieweng.holes import _whole  # noqa: E402

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')
SUNK = '2X ⌀6.6 THRU / ⌵ ⌀12.6 X 90°'


def block(deg=35.0, along=24.0):
    """A block with a face at `deg`: two countersunk holes `along` from its top edge and a blind one between them."""
    a, out = math.radians(deg), _part_block(deg, holes=())
    x0, d = 100 - 48 * math.cos(a), gp_Dir(-math.sin(a), 0, -math.cos(a))

    def at(q, y, up):
        return gp_Pnt(x0 + q * math.cos(a) + up * math.sin(a), y, 40 - q * math.sin(a) + up * math.cos(a))
    for y in (15, 45):
        out = BRepAlgoAPI_Cut(out, BRepPrimAPI_MakeCylinder(gp_Ax2(at(along, y, 5), d), 3.3, 150).Shape()).Shape()
        out = BRepAlgoAPI_Cut(out, BRepPrimAPI_MakeCone(gp_Ax2(at(along, y, 1), d), 7.3, 3.3, 4.0).Shape()).Shape()
    return BRepAlgoAPI_Cut(out, BRepPrimAPI_MakeCylinder(gp_Ax2(at(24, 30, 5), d), 2.5, 17).Shape()).Shape()


def _named(doc):
    return [line for line, _s, _e in problems(DrawingDocument.from_dict(doc), lambda _s, e: e.get('id') or 'x')]


def _overlaps(doc):
    return [line for line in _named(doc) if 'printed over' in line or 'line through it' in line]


@pytest.mark.parametrize('along', (6.0, 3.5))
def test_a_countersink_through_the_edge_of_its_face_is_read_whole(tmp_path, along):
    step = str(tmp_path / 'p.step')
    tp.write_step(step, [(block(along=along), 'p')])
    got = model_features(step)
    sunk = [h for h in got['holes'] if h['dia'] == pytest.approx(6.6)]
    assert [[(s['kind'], s['dia'], s['value']) for s in h['steps']] for h in sunk] == [[('csk', 12.6, 90)]] * 2 and not got['unread']
    # the face goes on to the edge it had before the countersinks: 48 by 60
    outlines = {tuple(map(tuple, h['face'][1])) for h in got['holes']}
    assert len(outlines) == 1
    pts = outlines.pop()
    assert max(math.dist(p, q) for p in pts for q in pts) == pytest.approx(math.hypot(48, 60), abs=1e-3)
    assert all(min(abs(p[1]), abs(p[1] - 60)) < 1e-6 or abs(p[2] - 40) < 1e-6 for p in pts)


def test_a_mouth_over_the_corner_of_a_face_gives_the_corner_back():
    """A 10 by 10 face with a mouth of 3 round (9, 9) cut out of its corner."""
    r = 3.0
    a0, a1 = math.atan2(1, -math.sqrt(8)), math.atan2(-math.sqrt(8), 1) + 2 * math.pi         # from the top edge round to the right one
    arc = [(9 + r * math.cos(a1 + (a0 - a1) * k / 40), 9 + r * math.sin(a1 + (a0 - a1) * k / 40), 0.0) for k in range(41)]
    face = ((0.0, 0.0, 1.0), 0.0, [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)] + arc + [(0.0, 10.0, 0.0)])
    hole = {'d': (0.0, 0.0, 1.0), 'lo': -5.0, 'hi': 0.0, 'square': [False, True], 'rims': [None, {'c': (9.0, 9.0, 0.0), 'x': (r, 0.0, 0.0)}]}
    _n, _at, pts = _whole(face, [hole])
    assert len(pts) < 10 and any(math.dist(p, (10, 10, 0)) < 1e-6 for p in pts)
    assert _whole(face, [dict(hole, square=[False, False])])[2] == face[2]


def test_an_outline_goes_round_a_mouth_past_its_edge():
    square = [[0, 0], [10, 0], [10, 10], [0, 10]]
    assert auxview._with_mouths(square, [[5, 5, 2]]) == square == auxview._with_mouths(square, [])
    for loop in (square, square[::-1]):
        got = auxview._with_mouths(loop, [[5, 9, 3]])
        assert max(p[1] for p in got) == pytest.approx(12, abs=0.05) and min(p[1] for p in got) == 0 and [0, 0] in got
    corner = auxview._with_mouths(square, [[9, 9, 3]])
    assert [10, 10] not in corner and max(max(p) for p in corner) == pytest.approx(12, abs=0.05)


@needs_screen
def test_the_view_stays_whole_when_the_countersinks_cut_the_edge(tmp_path):
    doc, _step = _drawn(tmp_path, block())
    before, = _views(doc)
    now = _changed(tmp_path, doc, block(along=6.0), 'edge')
    for n in range(2):
        made = _drawn(tmp_path, block(along=6.0), 'fresh')[0] if n else now
        view, = _views(made)            # no second view from below
        assert sorted(t for v, t in _callouts(made) if v == view['id']) == [SUNK, '⌀5 ↧ 12'] and not _left(made)
        assert not [w for w in A.anchor_warnings(DrawingDocument.from_dict(made)) if 'lost' in w] and not _overlaps(made)
        model = DrawingDocument.from_dict(made)
        sheet = next(s for s in model.sheets if s['id'] == 'dims')
        el = next(e for e in sheet['elements'] if e['id'] == view['id'])
        lines = [ln for ln in A.view_place(model, sheet, el)['geom']['lines'] if ln['style'] == 'vis']
        bores = {(round(ln['c'][0], 1), round(ln['c'][1], 1)) for ln in lines if ln['kind'] == 'circle' and abs(ln['r'] - 3.3) < .02}
        assert len(bores) == 2, lines
        texts = [str(p) for i in _items(model, 'dims') for p in i]
        assert not [t for t in ('HOLE 6', 'HOLE 15', 'HOLE 30', 'HOLE 45', 'HOLE 24') if t not in texts]
        assert A.measure(model, sheet, next(e for e in sheet['elements'] if e['id'] == el['angle'])) == pytest.approx(35, abs=0.05)
    assert _views(now)[0]['id'] == before['id']


@needs_screen
@pytest.mark.parametrize('deg', (25.0, 48.0))
def test_a_callout_goes_clear_when_its_face_turns(tmp_path, deg):
    doc, _step = _drawn(tmp_path, block())
    assert not _overlaps(doc)
    now = _changed(tmp_path, doc, block(deg), 'turned')
    view, = _views(now)
    assert len([1 for v, _t in _callouts(now) if v == view['id']]) == 2 and not _overlaps(now) and 'went' not in view['aux']


@needs_screen
def test_checks_names_a_callout_on_a_turned_size(tmp_path):
    doc, _step = _drawn(tmp_path, block())
    model = DrawingDocument.from_dict(doc)
    size = next(i for i in _items(model, 'dims') if i[0] == 'tx' and i[3] == 'HOLE 45')
    assert size[7] not in (0, 90)
    hole = next(e for s in doc['sheets'] for e in s['elements'] if e['type'] == 'hole' and e['count'] == 2)
    hole['x'], hole['y'] = size[1] - 2, size[2] - 1
    assert [line for line in _named(doc) if hole['id'] in line and 'printed over' in line]


@needs_screen
def test_the_name_is_not_read_as_the_name_of_the_view_below(tmp_path):
    """At 50 degrees the view stands over the right view: its name used to end 5 mm above that one."""
    doc, _step = _drawn(tmp_path, _part_block(50))
    model = DrawingDocument.from_dict(doc)
    sheet = next(s for s in model.sheets if s['id'] == 'dims')
    view = next(e for e in sheet['elements'] if e.get('aux'))
    name = caption_box(model, sheet, view)
    under = [b for b in (_view_box(A.view_place(model, sheet, e)) for e in sheet['elements'] if e['type'] == 'view' and e is not view)
             if b[0] < name[2] and name[0] < b[2] and b[3] < name[1]]
    assert under and all(name[1] - b[3] > 10 for b in under)


def _angles(doc):
    model = DrawingDocument.from_dict(doc)
    return [round(A.measure(model, s, e), 2) for s in model.sheets for e in s['elements'] if e.get('type') == 'dim' and e.get('measure') == 'angle']


def _of_a_view(doc):
    return [w for w in warnings(DrawingDocument.from_dict(doc)) if w.startswith('VIEW')]


@needs_screen
@pytest.mark.parametrize('along', (0.0, -1.0))
def test_a_hole_on_the_very_edge_of_its_face_keeps_the_face_its_places_and_its_angle(tmp_path, along):
    """At 30 degrees the middle of the hole fell just outside the face, by rounding: the view showed a scrap of it and no size (work Fusion 2026-12-25)."""
    doc, step = _drawn(tmp_path, block(30.0, along))
    assert all(h['face'][1] for h in model_features(step)['holes'])
    view, = _views(doc)
    model = DrawingDocument.from_dict(doc)
    u0, u1, v0, v1 = auxview._box(view)
    assert view['aux']['flat'] and (u1 - u0) * (v1 - v0) > 48 * 60
    texts = [i[3] for i in _items(model, 'dims') if i[0] == 'tx' and i[3].startswith('HOLE')]
    past = {-along} - {0.0}           # past the edge it is a place like any other (work Fusion 2026-12-26: 1.0 mm was nowhere on the drawing)
    assert {15, 45} | past <= {float(t[5:]) for t in texts} and _angles(doc) == [30.0] and _of_a_view(doc) == []
    sheet = next(s for s in model.sheets if s['id'] == 'dims')
    el = next(e for e in sheet['elements'] if e['id'] == view['id'])
    rows = auxview.places(model, el, auxview.dims_of(sheet, el))
    assert all(box for _axis, _item, box in rows) and [i['along'] for _a, i, _b in rows if i['along'] < 0] == pytest.approx(sorted(-p for p in past), abs=0.01)


@needs_screen
def test_the_angle_comes_back_when_a_level_edge_is_drawn_a_hair_off_level(tmp_path):
    """The program draws a long edge up to 0.02 mm off: at 30 degrees the top edge counted as not level, so there was nothing to measure from."""
    doc, _step = _drawn(tmp_path, block(35.0))
    now = _changed(tmp_path, doc, block(30.0), 'less')
    assert _angles(doc) == [35.0] and _angles(now) == [30.0]
    assert _angles(_drawn(tmp_path, block(30.0), 'fresh')[0]) == [30.0]


@needs_screen
def test_checks_names_an_angle_and_hole_places_the_drawing_gives_nowhere(tmp_path):
    doc, _step = _drawn(tmp_path, block())
    view, = _views(doc)
    assert _of_a_view(doc) == []
    for sheet in doc['sheets']:
        sheet['elements'] = [e for e in sheet['elements'] if e.get('id') not in (view['angle'], 'pd_' + view['id'])]
    assert _of_a_view(doc) == ['VIEW A: the angle of its face is nowhere on the drawing. Dimension it in the view with arrow A',
                               'VIEW A: nothing says where its holes are. Dimension them in VIEW A']


@needs_screen
def test_the_name_stays_below_the_hole_places_of_a_turned_view(tmp_path):
    doc, _step = _drawn(tmp_path, block(along=38.0))
    now = _changed(tmp_path, doc, block(25.0, 38.0), 'turned')
    view, = _views(now)
    model = DrawingDocument.from_dict(now)
    sheet = next(s for s in model.sheets if s['id'] == 'dims')
    el = next(e for e in sheet['elements'] if e['id'] == view['id'])
    low = min(b[1] for _axis, _item, b in auxview.places(model, el, auxview.dims_of(sheet, el)) if b)
    assert caption_box(model, sheet, el)[3] <= low + 0.01
