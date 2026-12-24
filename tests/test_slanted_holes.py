"""A hole along no X, Y or Z axis gets a callout in the view that shows its rim as an oval (ADR-285; real parts checked
2026-12-24: a strut's four countersinks were left out)."""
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
from sheet2d import partdims, slantview  # noqa: E402
from sheet2d.canvas import Sheet  # noqa: E402
from sheet2d.annotate import hole_callout_lines  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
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
    return sorted((e['view'], ' / '.join(hole_callout_lines(e, d.hole_tol, d.properties))) for s in doc['sheets'] if s['id'] == sheet
                  for e in s['elements'] if e['type'] == 'hole')


def _slanted(doc):
    return [w for w in partdims.warnings(DrawingDocument.from_dict(doc)) if 'slanted' in w]


def test_the_model_gives_each_slanted_hole_whole(tmp_path):
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut([_bore(90, 20, 5.0, z0=3.0)]), 'strut')])
    got = model_features(step)
    holes = [h for h in got['holes'] if h['axis'] is None]
    assert got['tilted'] == len(holes) == 7 and len(got['holes']) == len(got['bores']) == 8
    assert sorted((round(h['dia'], 3), h['through'], [(s['kind'], s['dia'], s['value']) for s in h['steps']]) for h in holes) == [
        (4.5, True, []), (4.5, True, []), (4.5, True, [('csk', 9.5, 90)]), (4.5, True, [('csk', 9.5, 90)]), (5.0, False, []),
        (6.6, True, [('csk', 12.6, 90)]), (6.6, True, [('csk', 12.6, 90)])]
    assert next(h['depth'] for h in holes if not h['through']) == pytest.approx(5.0, abs=1e-4)
    assert all(h['square'] for h in holes) and not got['unread']


@needs_screen
def test_with_no_room_the_callouts_go_on_the_ovals(tmp_path, monkeypatch):
    monkeypatch.setattr(slantview, '_spot', lambda *_a: None)
    clear_view_geometry()
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut(), 'strut')])
    doc, _r = build_step_sheet(step, 'STRUT', key='strut', mode='exact', small_pct=0)
    want = [('2X ⌀4.5 THRU'), ('2X ⌀4.5 THRU / ⌵ ⌀9.5 X 90°'), ('2X ⌀6.6 THRU / ⌵ ⌀12.6 X 90° FAR SIDE'), ('⌀5.0 THRU')]
    for again in range(3):         # made, brought up to date, then every view drawn again from the model
        doc = execute(doc, 'part_dimensions' if again < 2 else 'update_views', {'step': step, 'overall': True} if again < 2 else {'step': step})['document']
        assert sorted(t for _v, t in _callouts(doc)) == want
        assert [w.split(',')[0] for w in _slanted(doc)] == ['6 slanted holes are called out on the oval']
    # the arrow ends on the oval that is drawn, not on the circle the hole would be from straight above
    sheet = next(s for s in doc['sheets'] if s['id'] == 'dims')
    slanted = [e for e in sheet['elements'] if e['type'] == 'hole' and e['feature'].get('slanted')]
    assert len(slanted) == 3
    for el in slanted:
        a = el['anchors']['a']
        assert a['kind'] == 'ellipse' and min(a['rx'], a['ry']) < 0.95 * max(a['rx'], a['ry'])
    # one the engineer deletes stays deleted, and Checks says what is missing
    less = execute(doc, 'delete_hole_callout', {'id': slanted[0]['id']})['document']
    less = execute(less, 'part_dimensions', {'step': step})['document']
    assert len(_callouts(less)) == 3
    assert _slanted(less)[0] == '2 slanted holes have no callout: add a note with the size'


@needs_screen
def test_a_step_in_a_face_that_is_not_square_gets_no_wrong_number(tmp_path):
    """A counterbore drilled at an angle into a flat face is deeper on one side: Checks asks for a note, and its
    bore is called out as a plain hole."""
    clear_view_geometry()
    block = B.box(0, 0, 0, 80, 40, 20)
    way = gp_Dir(math.sin(math.radians(25)), 0, math.cos(math.radians(25)))
    for x, r, z in ((20, 2.5, -20), (50, 2.5, -20), (50, 5.0, 14)):
        at = gp_Pnt(x + (z - 20) * math.tan(math.radians(25)), 20, z)
        block = BRepAlgoAPI_Cut(block, BRepPrimAPI_MakeCylinder(gp_Ax2(at, way), r, 60).Shape()).Shape()
    step = str(tmp_path / 'block.step')
    tp.write_step(step, [(block, 'block')])
    got = model_features(step)
    assert not any(h['square'] or h['steps'] for h in got['holes']) and [u[1] for u in got['unread']] == ['⌀10 counterbore in the ⌀5 hole']
    doc, _r = build_step_sheet(step, 'BLOCK', key='skew', mode='exact', small_pct=0)
    doc = execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']
    for _again in range(2):         # its rim is drawn as short lines: the callout stays on it when the views are drawn again
        assert _callouts(doc) == [('sl_a', '2X ⌀5.0 THRU')]
        assert not [e for s in doc['sheets'] for e in s['elements'] if ((e.get('anchors') or {}).get('a') or {}).get('lost')]
        doc = execute(doc, 'update_views', {'step': step})['document']
    assert not _slanted(doc) and any('counterbore' in w for w in partdims.warnings(DrawingDocument.from_dict(doc)))


@needs_screen
def test_a_slanted_tapped_hole_prints_its_thread(tmp_path):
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
    assert 'M3x0.5 - 6H ↧ 5.0 / ⌀2.5 ↧ 7.0' in [t for v, t in _callouts(doc) if v.startswith('sl_')] and not _slanted(doc)


def test_a_cut_thread_does_not_hide_a_slanted_hole(tmp_path):
    """The edges of a thread cut in the model were taken for a mouth that is not square (a real flange and saddle, 2026-12-24)."""
    block = BRepAlgoAPI_Cut(tp.tapped_block(), _moved(sink(7.0, 4.0, 90, 20.0), 0, 0)).Shape()
    step = str(tmp_path / 'tapped.step')
    tp.write_step(step, [(turned(block, (0, 1, 0), 30), 'tapped')])
    hole, = [h for h in model_features(step)['holes'] if h.get('rims')]
    assert hole['thread'] and hole['square'] and not hole['through']
    assert [(s['kind'], s['dia'], s['value']) for s in hole['steps']] == [('csk', 7.0, 90)]


def test_a_countersink_in_a_curved_face_is_not_square(tmp_path):
    bar = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, -30, 0), gp_Dir(0, 1, 0)), 10.0, 60.0).Shape()
    for cut in (_bore(0, 0, 4.0, -20, 20), sink(12.0, 4.0, 90, 12.0)):
        bar = BRepAlgoAPI_Cut(bar, cut).Shape()
    step = str(tmp_path / 'bar.step')
    tp.write_step(step, [(turned(bar, (0, 1, 0), 30), 'bar')])
    hole, = [h for h in model_features(step)['holes'] if h['axis'] is None]
    assert not hole['square'] and not hole['steps']


def test_plain_holes_in_a_slanted_flange_stay_on_the_flat_pattern(tmp_path):
    """A flange at 30 degrees: its plain hole is round on the flat pattern sheet and sized there, not again on its oval
    (handbuilt-cad rules 21c, 81); its countersunk one keeps its callout."""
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
    sunk, plain = '⌀6.0 THRU / ⌵ ⌀10.0 X 90°', '⌀5.0 THRU'
    assert sorted(t for _v, t in _callouts(generate_sheet.place_part_dimensions(bare, step))) == sorted([sunk, plain])
    doc = generate_sheet.place_part_dimensions(bare, step, flat=True)
    doc = generate_sheet.place_sheet_metal(doc, facts(), None)
    assert any(s['id'] == 'flat' for s in doc['sheets'])
    assert [t for _v, t in _callouts(doc)] == [sunk] and not _slanted(doc)
    again = execute(doc, 'part_dimensions', {'step': step})['document']         # a changed model
    assert [t for _v, t in _callouts(again)] == [sunk] and not _slanted(again)
    for s in doc['sheets']:
        s['elements'] = [e for e in s['elements'] if e['type'] != 'hole']
    assert _slanted(doc) == ['1 slanted hole has no callout: add a note with the size']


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


def _views(doc):
    return [e for s in doc['sheets'] for e in s['elements'] if e.get('slant')]


@needs_screen
def test_a_view_straight_into_the_slanted_holes(tmp_path):
    """VIEW A looks straight down them, so they are round, with a straight hole's callouts beside it and the arrow A at the hole
    on the view that shows the lean (ADR-286, handbuilt-cad rule 21c). It follows the model, and a saved drawing keeps it."""
    from sheet2d.drawingfile import read_drawing_file, write_drawing_file
    clear_view_geometry()
    step, other = str(tmp_path / 'strut.step'), str(tmp_path / 'moved.step')
    tp.write_step(step, [(strut(), 'strut')])
    tp.write_step(other, [(BRepAlgoAPI_Cut(strut(), turned(_bore(90, 20, 4.5), (0, 1, 0), DEG)).Shape(), 'strut')])
    doc, _r = build_step_sheet(step, 'STRUT', key='strut', mode='exact', small_pct=0)
    want = ['2X ⌀4.5 THRU', '2X ⌀4.5 THRU / ⌵ ⌀9.5 X 90°', '2X ⌀6.6 THRU / ⌵ ⌀12.6 X 90° FAR SIDE']
    for again in range(3):
        doc = execute(doc, 'part_dimensions' if again < 2 else 'update_views', {'step': step, 'overall': True} if again < 2 else {'step': step})['document']
        view, = _views(doc)
        assert sorted(t for v, t in _callouts(doc) if v == view['id']) == want and len(_callouts(doc)) == 4 and not _slanted(doc)
    assert view['letter'] == 'A' and view['look']['view'] == 'd_front'
    model = DrawingDocument.from_dict(doc)
    _v, tip, tail, _at = slantview.arrow(model, model.sheets[1]['elements'][[e['id'] for e in model.sheets[1]['elements']].index(view['id'])])
    assert math.degrees(math.atan2(tip[1] - tail[1], tip[0] - tail[0])) == pytest.approx(DEG - 90 + 2 * -DEG, abs=0.1)
    assert view['look']['gap'] < 6      # close to a hole, where the nearest one's letter would sit on a size line
    # farther off, a centerline joins it to its hole
    far = DrawingDocument.from_dict(doc)
    for gap, joined in ((1.5, 0), (18.0, 1)):
        next(e for s in far.sheets for e in s['elements'] if e.get('id') == view['id'])['look']['gap'] = gap
        sheet = Sheet()
        slantview.draw_marks(far, far.sheets[1], sheet)
        assert [i[2] for i in sheet.items if i[0] == 'pl'].count('ctr') == joined
    kept = str(tmp_path / 'strut.srdrawing')
    write_drawing_file(kept, doc)
    clear_view_geometry()
    back = read_drawing_file(kept)['document']
    assert _callouts(back) == _callouts(doc)
    assert not slantview.due(DrawingDocument.from_dict(back), _views(back)[0])
    # one the engineer deletes takes its callouts along and stays deleted, and Checks says what is missing
    less = execute(execute(doc, 'delete_view', {'id': view['id']})['document'], 'update_views', {'step': step})['document']
    assert not _views(less) and [t for _v, t in _callouts(less)] == ['⌀5.0 THRU']
    assert _slanted(less) == ['6 slanted holes have no callout: add a note with the size']
    new = execute(doc, 'update_views', {'step': other})['document']
    assert '3X ⌀4.5 THRU' in [t for _v, t in _callouts(new)] and not _slanted(new)
    gone = str(tmp_path / 'plain.step')
    tp.write_step(gone, [(B.box(-60, 0, 0, 142, 40, 64), 'strut')])
    flat = execute(doc, 'update_views', {'step': gone})['document']
    assert not _views(flat) and not any(v == view['id'] for v, _t in _callouts(flat))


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
    assert len(_views(doc)) == 1 and [t[:2] for _v, t in _callouts(doc)] == ['6X'] and not _slanted(doc)
    doc = execute(doc, 'update_views', {'step': step})['document']
    assert [t[:2] for _v, t in _callouts(doc)] == ['6X'] and not _slanted(doc)
    doc = execute(doc, 'update_views', {'step': more})['document']
    assert [t[:2] for _v, t in _callouts(doc)] == ['9X'] and not _slanted(doc)
    # with too few left to share a view, each hole gets its own: the count never stays behind
    few = str(tmp_path / 'few.step')
    tp.write_step(few, [(_ring(2), 'ring')])
    doc = execute(doc, 'update_views', {'step': few})['document']
    assert sorted(t for _v, t in _callouts(doc)) == ['\u23005.0', '\u23005.0'] and not _slanted(doc)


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
        at, toward = view['slant']['at'], view['slant']['toward']
        assert math.hypot(at[0], at[1]) == pytest.approx(40, abs=0.05) and at[2] == pytest.approx(22, abs=0.05)
        assert toward[2] == pytest.approx(up / 2, abs=1e-4) and view['look']['gap'] < 3
        looks_at = {'d_front': (0, -1, 0), 'd_right': (1, 0, 0)}[view['look']['view']]
        assert sum(a * b for a, b in zip(toward, looks_at)) > -1e-6


@needs_screen
def test_the_editor_changes_and_undoes_a_view_straight_in(tmp_path):
    from drawing_editor import links
    from drawing_editor.session import Session
    clear_view_geometry()
    step = str(tmp_path / 'strut.step')
    tp.write_step(step, [(strut(), 'strut')])
    doc, _r = build_step_sheet(step, 'STRUT', key='strut', mode='exact', small_pct=0)
    ses = Session(links.ensure_links(execute(doc, 'part_dimensions', {'step': step, 'overall': True})['document']),
                  path=str(tmp_path / 'strut.srdrawing'), step=step)
    words = _callouts(ses.doc)
    for name, args in (('set_view_scale', {'id': 'sl_a', 'scale': '1:2'}), ('set_view_display', {'id': 'sl_a', 'style': 'hidden_dashed'}),
                       ('drag_view', {'id': 'sl_a', 'dx': 5, 'dy': -5}), ('undo', {}), ('undo', {}), ('undo', {})):
        ses.command(name, args)
        view, = _views(ses.doc)
        assert _callouts(ses.doc) == words and not slantview.due(DrawingDocument.from_dict(ses.doc), view), name
    ses.command('delete_view', {'id': 'sl_a'})
    assert [t for _v, t in _callouts(ses.doc)] == ['\u23005.0 THRU'] and not links.projectable_sides(view)
