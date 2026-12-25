"""Holes in a face along no X, Y or Z axis get an auxiliary view, square to that face, with their callouts and places (ADR-305,
handbuilt-cad rule 21c; real parts checked 2026-12-24: a strut's four countersinks were left out). Never a size on the rim a view shows
at an angle."""
import math
import os

import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import bent_parts as B  # noqa: E402
import thread_parts as tp  # noqa: E402
from sheet2d import auxview, partdims, smartdim  # noqa: E402
from sheet2d.annotate import hole_callout_lines  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d import anchors as A  # noqa: E402
from sheet2d.canvas import Sheet  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.viewsheet import build_step_sheet, clear_view_geometry  # noqa: E402
from test_hole_steps import sink, turned  # noqa: E402
from vieweng.features3d import model_features  # noqa: E402

needs_screen = pytest.mark.skipif(not os.environ.get('DISPLAY') and os.name != 'nt', reason='needs a screen (xvfb-run)')
T, DEG = 8.0, -35.0


def _bore(x, y, d, z0=-5.0, z1=T + 5.0):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z0), gp_Dir(0, 0, 1)), d / 2, z1 - z0).Shape()


def _moved(shape, x, y):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf, gp_Vec
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(x, y, 0))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def strut(extra=()):
    """A foot with one straight hole and an arm at 35 degrees: 2 countersunk from above, 2 from below, 2 plain."""
    arm = B.box(0, 0, 0, 100, 40, T)
    cuts = [_bore(x, y, d) for x, y, d in ((30, 10, 4.5), (30, 30, 4.5), (55, 10, 6.6), (55, 30, 6.6), (80, 10, 4.5), (80, 30, 4.5))]
    cuts += [_moved(sink(9.5, 4.5, 90, T), 30, y) for y in (10, 30)] + [_moved(sink(12.6, 6.6, 90, 0, up=False), 55, y) for y in (10, 30)]
    for cut in cuts + list(extra):
        arm = BRepAlgoAPI_Cut(arm, cut).Shape()
    foot = BRepAlgoAPI_Cut(B.box(-60, 0, 0, 64, 40, T), _bore(-40, 20, 5.0)).Shape()
    return BRepAlgoAPI_Fuse(foot, turned(arm, (0, 1, 0), DEG)).Shape()


def _callouts(doc, sheet='dims'):
    d = DrawingDocument.from_dict(doc)
    return sorted((e['view'], ' / '.join(hole_callout_lines(e, d.properties))) for s in doc['sheets'] if s['id'] == sheet
                  for e in s['elements'] if e['type'] == 'hole')


def _left(doc):
    return [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'no callout, because' in w]


def _views(doc):
    return [e for s in doc['sheets'] for e in s['elements'] if e.get('aux')]


def _sheet_of(doc, ident):
    return next(s for s in doc['sheets'] if any(e.get('id') == ident for e in s['elements']))


def _drawn(tmp_path, shape, name='part', **more):
    """(drawing with its dimensions sheets, step file) of one shape."""
    clear_view_geometry()
    step = str(tmp_path / (name + '.step'))
    tp.write_step(step, [(shape, name)])
    doc, _r = build_step_sheet(step, name.upper(), key=name, mode='exact', small_pct=0)
    if more:
        doc['properties'].update(more)
    return execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document'], step


def _changed(tmp_path, doc, shape, name):
    step = str(tmp_path / (name + '.step'))
    tp.write_step(step, [(shape, 'part')])
    return execute(doc, 'update_views', {'step': step})['document']


def _part_block(deg=35.0, holes=((14, 15), (14, 45)), wide=60.0):
    """A block with its top right edge cut to a face at `deg` from level, and through holes square into that face (along it, across it)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec
    a = math.radians(deg)
    x0, z1 = 100 - 48 * math.cos(a), 40 - 48 * math.sin(a)
    poly = BRepBuilderAPI_MakePolygon()
    for x, z in ((0, 0), (100, 0), (100, z1), (x0, 40), (0, 40)):
        poly.Add(gp_Pnt(x, 0, z))
    poly.Close()
    block = BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(poly.Wire()).Face(), gp_Vec(0, wide, 0)).Shape()
    for u, y in holes:
        at, d = (x0 + u * math.cos(a), y, 40 - u * math.sin(a)), (-math.sin(a), 0, -math.cos(a))
        block = BRepAlgoAPI_Cut(block, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*[p - 5 * c for p, c in zip(at, d)]), gp_Dir(*d)), 2.75, 120).Shape()).Shape()
    return block


def test_the_model_gives_each_hole_whole(tmp_path):
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut([_bore(90, 20, 5.0, z0=3.0)]), 'strut')])
    got = model_features(step)
    holes = [h for h in got['holes'] if h['axis'] is None]
    assert got['tilted'] == len(holes) == 7 and len(got['holes']) == len(got['bores']) == 8
    assert sorted((round(h['dia'], 3), h['through'], [(s['kind'], s['dia'], s['value']) for s in h['steps']]) for h in holes) == [
        (4.5, True, []), (4.5, True, []), (4.5, True, [('csk', 9.5, 90)]), (4.5, True, [('csk', 9.5, 90)]), (5.0, False, []),
        (6.6, True, [('csk', 12.6, 90)]), (6.6, True, [('csk', 12.6, 90)])]
    assert next(h['depth'] for h in holes if not h['through']) == pytest.approx(5.0, abs=1e-4)
    assert all(h['square'] and not h.get('nodepth') for h in holes)
    assert not got['unread']


@needs_screen
def test_a_view_square_to_an_angled_face(tmp_path):
    """VIEW A looks square at the arm, lined up with the front view and at its scale; only the arm's face is drawn, with a straight hole's
    callouts and the hole places from the face's corner. The front view gets the arrow A, the angle, and the end of the arm."""
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    doc, step = _drawn(tmp_path, strut())
    want = ['2X ⌀4.5 THRU', '2X ⌀4.5 THRU / ⌵ ⌀9.5 X 90°', '2X ⌀6.6 THRU / ⌵ ⌀12.6 X 90° FAR SIDE']
    for again in range(3):         # made, brought up to date, then every view drawn again from the model
        if again:
            doc = execute(doc, 'part_dimensions' if again < 2 else 'update_views', {'step': step})['document']
        view, = _views(doc)
        assert sorted(t for v, t in _callouts(doc) if v == view['id']) == want and len(_callouts(doc)) == 4 and not _left(doc)
        assert not [w for w in A.anchor_warnings(DrawingDocument.from_dict(doc)) if 'lost' in w]
    model = DrawingDocument.from_dict(doc)
    sheet = next(s for s in model.sheets if s['id'] == 'dims')
    el = next(e for e in sheet['elements'] if e['id'] == view['id'])
    parent = next(e for e in sheet['elements'] if e['id'] == 'd_front')
    assert el['letter'] == 'A' and el['aux']['parent'] == 'd_front' and auxview.scale_of(model, el) == A.view_place(model, sheet, parent)['s']
    # its rims are whole circles, and nothing but the face is drawn
    place = A.view_place(model, sheet, el)
    lines = [ln for ln in place['geom']['lines'] if ln['style'] == 'vis']
    assert {ln['kind'] for ln in lines} <= {'circle', 'arc', 'poly'} and sum(ln['kind'] == 'circle' for ln in lines) >= 6
    # the places are read along the face, from its corner
    dims = auxview.dims_of(sheet, el)
    texts = [str(part) for i in _items(model, 'dims') for part in i]
    assert dims and [t for t in ('HOLE 10.0', 'HOLE 30.0', 'HOLE 27.5', 'HOLE 52.5', 'HOLE 77.5') if t not in texts] == []
    angle = next(e for e in sheet['elements'] if e['id'] == el['angle'])
    assert A.measure(model, sheet, angle) == pytest.approx(35, abs=0.05) and angle['bind']['view'] == 'd_front'
    kept = str(tmp_path / 'strut.srdrawing')
    write_drawing_file(kept, doc)
    clear_view_geometry()
    back = read_drawing_file(kept)['document']
    assert _callouts(back) == _callouts(doc) and not auxview.due(DrawingDocument.from_dict(back), _views(back)[0])


def _items(model, ident):
    from sheet2d.render import render_sheets
    return render_sheets(model)[[s['id'] for s in model.sheets].index(ident)].items


@needs_screen
def test_the_view_follows_the_model(tmp_path):
    doc, step = _drawn(tmp_path, _part_block())
    view, = _views(doc)
    assert [t for v, t in _callouts(doc) if v == view['id']] == ['2X ⌀5.5 THRU']
    # lined up: the middle of the view lies straight off the middle of the face, in the direction the face looks
    model = DrawingDocument.from_dict(doc)
    sheet = next(s for s in model.sheets if s['id'] == 'dims')
    front = A.view_place(model, sheet, next(e for e in sheet['elements'] if e['id'] == 'd_front'))
    a, mid = math.radians(35), auxview.middle(view)
    foot = A.to_sheet(front, 100 - 24 * math.cos(a), 40 - 24 * math.sin(a))
    assert (mid[0] - foot[0]) / (mid[1] - foot[1]) == pytest.approx(math.tan(a), abs=1e-3) and mid[1] > foot[1]
    more = _changed(tmp_path, doc, _part_block(holes=((14, 15), (14, 45), (34, 30))), 'more')
    assert [t for v, t in _callouts(more) if v == view['id']] == ['3X ⌀5.5 THRU'] and not _left(more)
    # another angle: the same view, still square to the face, with the new angle in the front view
    turned_ = _changed(tmp_path, doc, _part_block(deg=42), 'turned')
    now, = _views(turned_)
    assert now['id'] == view['id'] and now['aux']['toward'][0] == pytest.approx(math.sin(math.radians(42)), abs=1e-4)
    model = DrawingDocument.from_dict(turned_)
    sheet = next(s for s in model.sheets if s['id'] == 'dims')
    angles = [A.measure(model, sheet, e) for e in sheet['elements'] if e.get('measure') == 'angle']
    assert angles == [pytest.approx(42, abs=0.05)]
    assert [t for v, t in _callouts(turned_) if v == view['id']] == ['2X ⌀5.5 THRU'] and not _left(turned_)
    # no hole in the face any more: the view goes, with all that belongs to it
    gone = _changed(tmp_path, doc, _part_block(holes=()), 'gone')
    assert not _views(gone) and not _callouts(gone)
    assert not [e for s in gone['sheets'] for e in s['elements'] if view['id'] in (e.get('view'), (e.get('bind') or {}).get('view'))]
    # one the engineer deletes stays deleted, and Checks says what is missing
    less = execute(execute(doc, 'delete_view', {'id': view['id']})['document'], 'update_views', {'step': step})['document']
    assert not _views(less) and not _callouts(less) and len(_left(less)) == 1 and _left(less)[0].startswith('2 holes in an angled face have no callout')


@needs_screen
def test_no_size_on_a_rim_seen_at_an_angle(tmp_path):
    doc, step = _drawn(tmp_path, _part_block())
    model = DrawingDocument.from_dict(doc)
    sheet = next(s for s in model.sheets if s['id'] == 'dims')
    top = A.view_place(model, sheet, next(e for e in sheet['elements'] if e['id'] == 'd_top'))
    rim = max((ln for ln in top['geom']['lines'] if ln['kind'] == 'ellipse'), key=lambda ln: ln['rx'])
    x, y = A.to_sheet(top, rim['c'][0], rim['c'][1] + max(rim['rx'], rim['ry']))
    for measure in ('auto', 'diameter', 'radius', 'note'):
        with pytest.raises(ValueError, match='at an angle'):
            execute(doc, 'smart_dimension', {'sheet': 'dims', 'picks': [{'x': x, 'y': y}], 'at': {'x': x + 20, 'y': y + 20}, 'measure': measure, 'step': step})
    assert smartdim.ALONE and not [e for e in sheet['elements'] if ((e.get('anchors') or {}).get('a') or {}).get('kind') == 'ellipse']


@needs_screen
def test_a_face_turned_two_ways(tmp_path):
    """A cube's corner cut square to its long diagonal: no standard view shows the face edge-on, and the hole is still sized square to it."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeHalfSpace
    from OCP.gp import gp_Pln
    q, p = 1 / math.sqrt(3), 38.0
    tool = BRepPrimAPI_MakeHalfSpace(BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(p, -p, p), gp_Dir(q, -q, q))).Face(), gp_Pnt(100, -100, 100)).Solid()
    cube = BRepAlgoAPI_Cut(B.box(0, -60, 0, 60, 60, 60), tool).Shape()
    cube = BRepAlgoAPI_Cut(cube, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(p - 20 * q, -p + 20 * q, p - 20 * q), gp_Dir(q, -q, q)), 4.0, 40).Shape()).Shape()
    doc, _step = _drawn(tmp_path, cube)
    view, = _views(doc)
    assert [t for v, t in _callouts(doc) if v == view['id']] == ['⌀8.0 ↧ 20.0'] and not view.get('angle') and not _left(doc)


@needs_screen
def test_with_no_room_on_the_sheet_the_view_gets_a_sheet_with_its_parent(tmp_path, monkeypatch):
    real = auxview._in_line, auxview._free
    full = lambda real_: lambda *a, **k: None if not made() else real_(*a, **k)
    made = lambda: any(str(s.get('id')).startswith('aux') for s in docs[0].sheets) if docs else False
    docs, place = [], auxview.place
    monkeypatch.setattr(auxview, 'place', lambda doc, *a, **k: (docs.clear(), docs.append(doc), place(doc, *a, **k))[2])
    monkeypatch.setattr(auxview, '_in_line', full(real[0]))
    monkeypatch.setattr(auxview, '_free', full(real[1]))
    doc, _step = _drawn(tmp_path, _part_block())
    view, = _views(doc)
    own = _sheet_of(doc, view['id'])
    assert own['id'] == 'aux' and any(e['type'] == 'view' and e['id'] == view['aux']['parent'] for e in own['elements'])
    assert [t for v, t in _callouts(doc, 'aux') if v == view['id']] == ['2X ⌀5.5 THRU'] and not _left(doc)
    gone = execute(doc, 'delete_view', {'id': view['id']})['document']
    assert [s['id'] for s in gone['sheets']] == [s['id'] for s in doc['sheets'] if s['id'] != 'aux']


@needs_screen
def test_a_hole_not_square_to_its_face_prints_no_depth(tmp_path):
    """Drilled at an angle into a flat face it is deeper on one side: the view looks straight into the hole, and Checks asks for the depth
    and the counterbore."""
    block = B.box(0, 0, 0, 80, 40, 20)
    way = gp_Dir(math.sin(math.radians(25)), 0, math.cos(math.radians(25)))
    for x, r, z in ((20, 2.5, -20), (50, 2.5, -20), (50, 5.0, 14)):
        at = gp_Pnt(x + (z - 20) * math.tan(math.radians(25)), 20, z)
        block = BRepAlgoAPI_Cut(block, BRepPrimAPI_MakeCylinder(gp_Ax2(at, way), r, 60).Shape()).Shape()
    doc, step = _drawn(tmp_path, block)
    for _again in range(2):
        view, = _views(doc)
        assert {v for v, _t in _callouts(doc)} == {view['id']} and not view.get('angle')
        assert all('↧' not in t and '⌴' not in t for _v, t in _callouts(doc)) and len(_callouts(doc)) >= 1
        assert not [e for s in doc['sheets'] for e in s['elements'] if ((e.get('anchors') or {}).get('a') or {}).get('lost')]
        assert not auxview.dims_of(_sheet_of(doc, view['id']), view)       # its face is not parallel to the view: no places there
        assert [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'not square' in w]
        doc = execute(doc, 'update_views', {'step': step})['document']


@needs_screen
def test_a_tapped_hole_in_an_angled_face_prints_its_thread(tmp_path):
    from sheet2d.tapped import unplaced
    clear_view_geometry()
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut([_bore(92, 20, 2.5, z0=1.0)]), 'strut')])
    got = model_features(step)
    low, high = next(ends for h, ends in zip(got['holes'], got['bores']) if abs(h['dia'] - 2.5) < 0.01)
    doc, _r = build_step_sheet(step, 'STRUT', key='tap', mode='exact', small_pct=0)
    doc['properties']['tapped'] = [{'a': high, 'b': low, 'dia': 2.5, 'major': 3.0, 'designation': 'M3x0.5', 'class': '6H', 'length': 5.0,
                                    'drill': 2.5, 'starts': 'a'}]
    assert unplaced(got, doc['properties']) == 0
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    assert (_views(doc)[0]['id'], 'M3x0.5 - 6H ↧ 5.0 / ⌀2.5 ↧ 7.0') in _callouts(doc) and not _left(doc)


def test_a_cut_thread_does_not_hide_a_hole(tmp_path):
    """The edges of a thread cut in the model were taken for a mouth that is not square (a real flange and saddle, 2026-12-24)."""
    block = BRepAlgoAPI_Cut(tp.tapped_block(), _moved(sink(7.0, 4.0, 90, 20.0), 0, 0)).Shape()
    step = str(tmp_path / 'tapped.step')
    tp.write_step(step, [(turned(block, (0, 1, 0), 30), 'tapped')])
    hole, = [h for h in model_features(step)['holes'] if h.get('rims')]
    assert hole['thread'] and not hole.get('nodepth') and not hole['through']
    assert [(s['kind'], s['dia'], s['value']) for s in hole['steps']] == [('csk', 7.0, 90)]


def test_a_countersink_in_a_curved_face_is_not_square(tmp_path):
    bar = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, -30, 0), gp_Dir(0, 1, 0)), 10.0, 60.0).Shape()
    for cut in (_bore(0, 0, 4.0, -20, 20), sink(12.0, 4.0, 90, 12.0)):
        bar = BRepAlgoAPI_Cut(bar, cut).Shape()
    step = str(tmp_path / 'bar.step')
    tp.write_step(step, [(turned(bar, (0, 1, 0), 30), 'bar')])
    assert [h['square'] for h in model_features(step)['holes'] if h['axis'] is None] == [False]


def test_holes_in_a_flange_that_cannot_be_laid_flat_keep_their_callouts(tmp_path):
    """A flange at 30 degrees that meets its base in a sharp corner has no flat pattern sheet, so the formed views give its holes (ADR-304)."""
    import generate_sheet
    from sheet_metal_sample import facts
    clear_view_geometry()
    flange = B.box(0, 0, 0, 60, 40, T)
    for cut in (_bore(30, 10, 5.0), _bore(45, 30, 6.0), _moved(sink(10.0, 6.0, 90, T), 45, 30)):
        flange = BRepAlgoAPI_Cut(flange, cut).Shape()
    part = BRepAlgoAPI_Fuse(B.box(-60, 0, 0, 64, 40, T), turned(flange, (0, 1, 0), -30)).Shape()
    step = str(tmp_path / 'flange.step')
    tp.write_step(step, [(part, 'flange')])
    bare, _r = build_step_sheet(step, 'FLANGE', key='flange', mode='exact', small_pct=0)
    doc = generate_sheet.place_sheet_metal(bare, dict(facts(), flat=None), step)
    doc = generate_sheet.place_part_dimensions(doc, step)
    assert not any(s['id'] == 'flat' for s in doc['sheets'])
    assert sorted(t for _v, t in _callouts(doc)) == sorted(['⌀6.0 THRU / ⌵ ⌀10.0 X 90°', '⌀5.0 THRU'])


def _ring(n):
    """A round boss with n plain holes drilled in at 30 degrees all round."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax1, gp_Trsf
    ring = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 40.0, 30.0).Shape()
    for k in range(n):
        tool = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(60, 0, 15 + 60 * math.tan(math.pi / 6)), gp_Dir(-math.cos(math.pi / 6), 0, -.5)), 2.5, 50.0).Shape()
        t = gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), math.radians(20 + 360 * k / n))
        ring = BRepAlgoAPI_Cut(ring, BRepBuilderAPI_Transform(tool, t, True).Shape()).Shape()
    return ring


def test_the_paper_beside_a_small_hole_is_free_for_the_arrow(monkeypatch):
    """A real flange had no place left for the letter, because each hole counted as a square 2 mm bigger than its circle."""
    from types import SimpleNamespace
    from sheet2d import anchors
    ring = {'kind': 'circle', 'c': (0.0, 0.0), 'r': 2.9}
    monkeypatch.setattr(anchors, 'snap_index', lambda _geom: SimpleNamespace(edges=[], rounds=[ring], curves=[]))
    monkeypatch.setattr(anchors, 'to_sheet', lambda _place, u, v: (u, v))
    hit = lambda x, y, boxes: any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes)
    place = {'geom': None, 's': 1.0}
    square, line = partdims._line_boxes(place), partdims._line_boxes(place, room=None)
    assert all(hit(2.9 * math.cos(a / 9), 2.9 * math.sin(a / 9), boxes) for a in range(57) for boxes in (square, [tuple(v + d for v, d in zip(b, (-.2, -.2, .2, .2))) for b in line]))
    assert hit(4.0, 0.0, square) and not hit(4.0, 0.0, line) and hit(0.0, 0.0, square) and not hit(0.0, 0.0, line)


@needs_screen
def test_holes_all_round_a_ring_share_one_view(tmp_path):
    clear_view_geometry()
    step, more = str(tmp_path / 'ring.step'), str(tmp_path / 'more.step')
    tp.write_step(step, [(_ring(6), 'ring')])
    tp.write_step(more, [(_ring(9), 'ring')])
    doc, _r = build_step_sheet(step, 'RING', key='ring', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    assert len(_views(doc)) == 1 and [t[:2] for _v, t in _callouts(doc)] == ['6X'] and not _left(doc)
    doc = execute(doc, 'update_views', {'step': step})['document']
    assert [t[:2] for _v, t in _callouts(doc)] == ['6X'] and not _left(doc)
    doc = execute(doc, 'update_views', {'step': more})['document']
    assert [t[:2] for _v, t in _callouts(doc)] == ['9X'] and not _left(doc)
    # with too few left to share a view, each hole gets its own: the count never stays behind
    few = str(tmp_path / 'few.step')
    tp.write_step(few, [(_ring(2), 'ring')])
    doc = execute(doc, 'update_views', {'step': few})['document']
    assert sorted(t for _v, t in _callouts(doc)) == ['\u23005.0', '\u23005.0'] and not _left(doc)


def _blind_ring(up, n=6):
    """A round boss with n blind holes drilled into its round side, sloping down (up 1) or up (up -1) on their way in."""
    boss = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 40.0, 44.0).Shape()
    for k in range(n):
        a = math.radians(20 + 360 * k / n)
        d = (-math.cos(math.pi / 6) * math.cos(a), -math.cos(math.pi / 6) * math.sin(a), -.5 * up)
        at = [m - 15 * c for m, c in zip((40 * math.cos(a), 40 * math.sin(a), 22), d)]
        boss = BRepAlgoAPI_Cut(boss, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*at), gp_Dir(*d)), 2.5, 35.0).Shape()).Shape()
    return boss


@needs_screen
@pytest.mark.parametrize('up', (1, -1))
def test_the_arrow_points_at_the_opening_of_a_blind_hole_in_a_round_side(tmp_path, up):
    """Its only round edge is its floor, 20 mm in: the arrow went there (found in work Fusion). It goes to a hole the viewer sees."""
    clear_view_geometry()
    step = str(tmp_path / 'boss.step')
    tp.write_step(step, [(_blind_ring(up), 'boss')])
    doc, _r = build_step_sheet(step, 'BOSS', key='boss', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    more = str(tmp_path / 'more.step')
    tp.write_step(more, [(_blind_ring(up, 9), 'boss')])
    for n in (6, 9):                    # with 9 holes the view looks into another one, and its arrow goes along
        if n == 9:
            doc = execute(doc, 'update_views', {'step': more})['document']
        view, = _views(doc)
        assert [t[:2] for _v, t in _callouts(doc)] == ['%dX' % n]
        at, toward = view['arrow']['at'], view['aux']['toward']
        assert math.hypot(at[0], at[1]) == pytest.approx(40, abs=0.05) and at[2] == pytest.approx(22, abs=0.05)
        assert toward[2] == pytest.approx(up / 2, abs=1e-4) and view['arrow']['gap'] < auxview.FAR_TIP
        looks_at = {'d_front': (0, -1, 0), 'd_right': (1, 0, 0)}[view['arrow']['view']]
        assert sum(a * b for a, b in zip(toward, looks_at)) > -1e-6


@needs_screen
def test_the_editor_changes_and_undoes_an_auxiliary_view(tmp_path):
    from drawing_editor import links
    from drawing_editor.session import Session
    clear_view_geometry()
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut(), 'strut')])
    doc, _r = build_step_sheet(step, 'STRUT', key='strut', mode='exact', small_pct=0)
    ses = Session(links.ensure_links(execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']),
                  path=str(tmp_path / 'strut.srdrawing'), step=step)
    words = _callouts(ses.doc)
    for name, args in (('set_view_scale', {'id': 'ax_a', 'scale': '1:2'}), ('set_view_display', {'id': 'ax_a', 'style': 'hidden_dashed'}),
                       ('drag_view', {'id': 'ax_a', 'dx': 5, 'dy': -5}), ('undo', {}), ('undo', {}), ('undo', {})):
        ses.command(name, args)
        view, = _views(ses.doc)
        assert _callouts(ses.doc) == words and not auxview.due(DrawingDocument.from_dict(ses.doc), view), name
    ses.command('delete_view', {'id': 'ax_a'})
    assert [t for _v, t in _callouts(ses.doc)] == ['\u23005.0 THRU'] and not links.projectable_sides(view)
